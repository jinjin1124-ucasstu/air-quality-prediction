
# -*- coding: utf-8 -*-

"""
2021 年 Parquet 数据 Spark 兼容转换

输入：
data/processed/china_air_2021.parquet

输出：
data/processed_spark/china_air_2021.parquet

处理：
timestamp[ns] -> timestamp[us]

采用分批读取和写入，避免一次性加载全部数据。
原始文件不会被覆盖。
"""

import os
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc


# 项目根按脚本位置自动推算：<repo>/src/airdata/src/preprocessing/02_*.py
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..")
)

INPUT_PATH = os.path.join(
    PROJECT_ROOT, "data", "processed", "china_air_2021.parquet"
)

OUTPUT_DIR = os.path.join(
    PROJECT_ROOT, "data", "processed_spark"
)

OUTPUT_PATH = os.path.join(
    OUTPUT_DIR,
    "china_air_2021.parquet"
)

BATCH_SIZE = 250000


def main():

    print("=" * 70)
    print("2021 年 Parquet Spark 兼容转换")
    print("=" * 70)

    if not os.path.exists(INPUT_PATH):
        raise FileNotFoundError(
            "找不到输入文件：" + INPUT_PATH
        )

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    if os.path.exists(OUTPUT_PATH):
        raise FileExistsError(
            "输出文件已经存在，为防止覆盖，程序停止："
            + OUTPUT_PATH
        )

    parquet_file = pq.ParquetFile(INPUT_PATH)

    source_schema = parquet_file.schema_arrow

    print("\n原始 Schema：")
    print(source_schema)

    if "time" not in source_schema.names:
        raise ValueError("数据中不存在 time 字段")

    time_index = source_schema.get_field_index("time")
    time_type = source_schema.field("time").type

    if not pa.types.is_timestamp(time_type):
        raise TypeError(
            "time 字段不是 timestamp 类型："
            + str(time_type)
        )

    if time_type.unit != "ns":
        raise ValueError(
            "预期 time 为 timestamp[ns]，实际为："
            + str(time_type)
        )

    target_fields = list(source_schema)
    target_fields[time_index] = pa.field(
        "time",
        pa.timestamp("us"),
        nullable=source_schema.field("time").nullable,
        metadata=source_schema.field("time").metadata
    )

    target_schema = pa.schema(
        target_fields,
        metadata=source_schema.metadata
    )

    print("\n目标 Schema：")
    print(target_schema)

    writer = None
    total_rows = 0

    try:
        writer = pq.ParquetWriter(
            OUTPUT_PATH,
            target_schema,
            compression="snappy",
            use_dictionary=True
        )

        for batch_number, batch in enumerate(
            parquet_file.iter_batches(
                batch_size=BATCH_SIZE
            ),
            start=1
        ):

            arrays = list(batch.columns)

            converted_time = pc.cast(
                arrays[time_index],
                pa.timestamp("us")
            )

            arrays[time_index] = converted_time

            converted_batch = pa.RecordBatch.from_arrays(
                arrays,
                schema=target_schema
            )

            writer.write_batch(converted_batch)

            total_rows += batch.num_rows

            print(
                "已处理批次：{}，累计记录数：{:,}".format(
                    batch_number,
                    total_rows
                )
            )

    finally:
        if writer is not None:
            writer.close()

    # 转换结果验证
    print("\n开始验证转换结果")

    output_file = pq.ParquetFile(OUTPUT_PATH)
    output_schema = output_file.schema_arrow

    output_rows = output_file.metadata.num_rows
    output_time_type = output_schema.field("time").type

    print("原始记录数：", parquet_file.metadata.num_rows)
    print("转换记录数：", output_rows)
    print("转换后时间类型：", output_time_type)
    print(
        "输出文件大小（MB）：",
        round(os.path.getsize(OUTPUT_PATH) / 1024 / 1024, 2)
    )

    if output_rows != parquet_file.metadata.num_rows:
        raise RuntimeError("转换前后记录数不一致")

    if output_time_type != pa.timestamp("us"):
        raise RuntimeError("时间字段转换失败")

    if output_schema.names != source_schema.names:
        raise RuntimeError("转换前后字段名称不一致")

    print("\n" + "=" * 70)
    print("2021 年数据转换成功！")
    print("输出文件：", OUTPUT_PATH)
    print("=" * 70)


if __name__ == "__main__":
    main()

