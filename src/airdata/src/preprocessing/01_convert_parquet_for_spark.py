
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
空气质量 Parquet 文件 Spark 兼容转换程序

转换范围：
    2022—2026 年

输入目录：
    <repo>/data/processed

输出目录：
    <repo>/data/processed_spark

主要功能：
    1. 只处理 2022—2026 年空气质量数据
    2. 将顶层 timestamp[ns] 安全转换为 timestamp[us]
    3. 使用 Snappy 压缩重新写出 Parquet
    4. 保留原始文件，不覆盖原始数据
    5. 分批读取，降低内存占用
    6. 验证转换前后的记录数和时间戳精度
    7. 转换失败时清理临时文件
"""

import os
from pathlib import Path
import sys
import traceback

import pyarrow as pa
import pyarrow.parquet as pq


# ============================================================
# 1. 基本配置
# ============================================================

# 项目根目录按脚本位置自动推算：<root>/src/airdata/src/preprocessing/01_*.py
PROJECT_ROOT = Path(__file__).resolve().parents[4]

INPUT_DIR = PROJECT_ROOT / "data" / "processed"

OUTPUT_DIR = PROJECT_ROOT / "data" / "processed_spark"

# 默认转换 2022—2026；可用环境变量 AQI_YEARS="2022,2023" 只转换指定年份
_years_env = os.getenv("AQI_YEARS", "").strip()
YEARS = (
    [int(y) for y in _years_env.replace("，", ",").split(",") if y.strip()]
    if _years_env
    else list(range(2022, 2027))
)

BATCH_SIZE = 65536

COMPRESSION = "snappy"


# ============================================================
# 2. 构建转换后的 Schema
# ============================================================

def build_target_schema(source_schema):
    """
    将顶层 timestamp[ns] 转换为 timestamp[us]。

    其他字段保持原有类型。
    """

    target_fields = []

    for field in source_schema:
        field_type = field.type

        if pa.types.is_timestamp(field_type):
            if field_type.unit == "ns":
                print(
                    f"发现纳秒时间戳字段：{field.name}"
                    f"，准备转换为微秒"
                )

                field_type = pa.timestamp(
                    "us",
                    tz=field_type.tz
                )

        target_fields.append(
            pa.field(
                field.name,
                field_type,
                nullable=field.nullable,
                metadata=field.metadata
            )
        )

    return pa.schema(
        target_fields,
        metadata=source_schema.metadata
    )


# ============================================================
# 3. 检查是否存在嵌套纳秒时间戳
# ============================================================

def find_nested_ns_timestamp(data_type, field_path):
    """
    递归检查 struct、list、map 中的纳秒时间戳。

    当前转换程序针对空气质量数据的顶层时间戳字段。
    如果发现嵌套纳秒时间戳，则停止转换，避免遗漏。
    """

    if pa.types.is_timestamp(data_type):
        if data_type.unit == "ns":
            return field_path

    elif pa.types.is_struct(data_type):
        for child in data_type:
            result = find_nested_ns_timestamp(
                child.type,
                f"{field_path}.{child.name}"
            )

            if result:
                return result

    elif (
        pa.types.is_list(data_type)
        or pa.types.is_large_list(data_type)
        or pa.types.is_fixed_size_list(data_type)
    ):
        return find_nested_ns_timestamp(
            data_type.value_type,
            f"{field_path}[]"
        )

    elif pa.types.is_map(data_type):
        result = find_nested_ns_timestamp(
            data_type.key_type,
            f"{field_path}.key"
        )

        if result:
            return result

        return find_nested_ns_timestamp(
            data_type.item_type,
            f"{field_path}.value"
        )

    return None


def check_nested_timestamp(schema):
    """
    检查所有字段是否存在嵌套纳秒时间戳。
    """

    for field in schema:
        if (
            pa.types.is_struct(field.type)
            or pa.types.is_list(field.type)
            or pa.types.is_large_list(field.type)
            or pa.types.is_fixed_size_list(field.type)
            or pa.types.is_map(field.type)
        ):
            result = find_nested_ns_timestamp(
                field.type,
                field.name
            )

            if result:
                raise RuntimeError(
                    f"发现嵌套纳秒时间戳字段：{result}。"
                    "当前脚本不会跳过或静默处理该字段，"
                    "请先检查 Schema。"
                )


# ============================================================
# 4. 检查输入文件
# ============================================================

def get_input_files():
    """
    只获取 2022—2026 年指定文件。
    """

    if not INPUT_DIR.exists():
        raise FileNotFoundError(
            f"输入目录不存在：{INPUT_DIR}"
        )

    files = []

    print("\n========== 输入文件检查 ==========")

    for year in YEARS:
        file_path = INPUT_DIR / f"china_air_{year}.parquet"

        if not file_path.is_file():
            raise FileNotFoundError(
                f"缺少年度文件：{file_path}"
            )

        files.append(file_path)

        print(f"[存在] {file_path.name}")

    print(f"\n待转换文件数量：{len(files)}")

    return files


# ============================================================
# 5. 转换单个 Parquet 文件
# ============================================================

def convert_one_file(input_path):
    """
    分批读取并转换单个 Parquet 文件。
    """

    output_path = OUTPUT_DIR / input_path.name

    temp_path = output_path.with_name(
        output_path.name + ".tmp"
    )

    if output_path.exists():
        raise FileExistsError(
            f"目标文件已经存在，为防止覆盖而停止：{output_path}"
        )

    if temp_path.exists():
        raise FileExistsError(
            f"临时文件已经存在，请先检查：{temp_path}"
        )

    print("\n" + "=" * 70)
    print(f"开始处理：{input_path.name}")
    print("=" * 70)

    parquet_file = pq.ParquetFile(input_path)

    source_schema = parquet_file.schema_arrow

    source_rows = parquet_file.metadata.num_rows

    print(f"原始记录数：{source_rows:,}")
    print(f"原始 Schema：\n{source_schema}")

    # 检查嵌套时间戳
    check_nested_timestamp(source_schema)

    # 构建目标 Schema
    target_schema = build_target_schema(source_schema)

    # 检查是否确实需要转换
    has_ns_timestamp = any(
        pa.types.is_timestamp(field.type)
        and field.type.unit == "ns"
        for field in source_schema
    )

    if has_ns_timestamp:
        print("\n检测到 timestamp[ns]，执行 ns -> us 转换。")
    else:
        print("\n未发现顶层 timestamp[ns]，仍重新写出兼容 Parquet。")

    writer = None
    total_rows = 0

    try:
        writer = pq.ParquetWriter(
            where=str(temp_path),
            schema=target_schema,
            compression=COMPRESSION,
            version="1.0",
            use_deprecated_int96_timestamps=False
        )

        batch_number = 0

        for batch in parquet_file.iter_batches(
            batch_size=BATCH_SIZE
        ):
            batch_number += 1

            # safe=True：不允许时间戳精度损失
            converted_batch = batch.cast(
                target_schema,
                safe=True
            )

            writer.write_batch(converted_batch)

            total_rows += converted_batch.num_rows

            if batch_number % 20 == 0:
                print(
                    f"已处理批次：{batch_number}，"
                    f"累计记录数：{total_rows:,}"
                )

        writer.close()
        writer = None

        # 检查转换记录数
        if total_rows != source_rows:
            raise RuntimeError(
                f"记录数不一致！原始：{source_rows:,}，"
                f"转换后：{total_rows:,}"
            )

        # 检查临时文件
        converted_file = pq.ParquetFile(str(temp_path))

        converted_rows = converted_file.metadata.num_rows

        if converted_rows != source_rows:
            raise RuntimeError(
                f"输出文件记录数错误：{converted_rows:,}"
            )

        converted_schema = converted_file.schema_arrow

        # 检查顶层时间戳
        remaining_ns_fields = []

        for field in converted_schema:
            if (
                pa.types.is_timestamp(field.type)
                and field.type.unit == "ns"
            ):
                remaining_ns_fields.append(field.name)

        if remaining_ns_fields:
            raise RuntimeError(
                "转换后仍存在纳秒时间戳字段："
                + ", ".join(remaining_ns_fields)
            )

        # 检查嵌套时间戳
        check_nested_timestamp(converted_schema)

        # 必须先关闭校验用的文件句柄：Windows 上句柄未释放时 rename 会报
        # [WinError 32] 另一个程序正在使用此文件（Linux 允许重命名打开中的文件，故不易暴露）
        converted_file.close()

        # 临时文件验证成功后再正式命名
        temp_path.replace(output_path)

        print("\n转换成功！")
        print(f"输出文件：{output_path}")
        print(f"记录数：{converted_rows:,}")
        print(f"文件大小：{output_path.stat().st_size / 1024 / 1024:.2f} MB")
        print(f"输出 Schema：\n{converted_schema}")

        return {
            "file": input_path.name,
            "rows": converted_rows,
            "size_mb": output_path.stat().st_size / 1024 / 1024,
            "status": "SUCCESS"
        }

    except Exception:
        if writer is not None:
            try:
                writer.close()
            except Exception:
                pass

        if temp_path.exists():
            temp_path.unlink()

        raise


# ============================================================
# 6. 主程序
# ============================================================

def main():

    print("=" * 70)
    print("空气质量 Parquet Spark 兼容转换程序")
    print("=" * 70)

    print(f"PyArrow 版本：{pa.__version__}")
    print(f"输入目录：{INPUT_DIR}")
    print(f"输出目录：{OUTPUT_DIR}")
    print(f"转换年份：{YEARS}")
    print(f"批次大小：{BATCH_SIZE:,}")

    # 获取指定年度文件
    input_files = get_input_files()

    # 创建输出目录
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # 预检查目标文件，防止部分覆盖
    for input_path in input_files:
        output_path = OUTPUT_DIR / input_path.name

        if output_path.exists():
            raise FileExistsError(
                f"目标文件已存在：{output_path}\n"
                "为保护已有数据，本次转换停止。"
            )

    # 开始逐年转换
    results = []

    for index, input_path in enumerate(input_files, start=1):

        print(
            f"\n\n当前进度：{index}/{len(input_files)}"
        )

        result = convert_one_file(input_path)

        results.append(result)

    # 汇总结果
    print("\n\n" + "=" * 70)
    print("全部转换完成")
    print("=" * 70)

    total_rows = 0
    total_size = 0.0

    for result in results:
        total_rows += result["rows"]
        total_size += result["size_mb"]

        print(
            f"{result['file']} | "
            f"记录数：{result['rows']:,} | "
            f"大小：{result['size_mb']:.2f} MB | "
            f"{result['status']}"
        )

    print("-" * 70)
    print(f"成功文件数：{len(results)}")
    print(f"总记录数：{total_rows:,}")
    print(f"输出总大小：{total_size:.2f} MB")
    print(f"输出目录：{OUTPUT_DIR}")
    print("=" * 70)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:
        print("\n程序执行失败！")
        print(f"错误信息：{error}")
        traceback.print_exc()
        sys.exit(1)

