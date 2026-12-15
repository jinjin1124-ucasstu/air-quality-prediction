<#
.SYNOPSIS
    在单机 Docker 里跑通 Hive 数仓：ODS 建表 → 按日分区加载 → DWD → DWS → 校验

.DESCRIPTION
    为什么用「一次性容器 + Hive CLI」而不是常驻 HiveServer2：
      这个镜像的 HiveServer2 首次启动要 2~4 分钟、在 Windows 上还容易卡在会话初始化；
      答辩演示只需要跑几条 SQL，一次性容器更快也更可控。数据与仓库目录都挂在
      data/hive 上，容器删了不丢。

    容器内实际执行的脚本是 src/storage/hive/run_all.sh（已随仓库提供），
    这样 Windows / Linux 下命令完全一致。

.PARAMETER KeepLog
    保留上一次的日志（默认覆盖）

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File src/storage/hive/run_hive.ps1
#>

param([switch]$KeepLog)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
Set-Location $root

$log = Join-Path $root "docs\hive_运行日志.txt"

Write-Host "[1/5] 检查 Docker ..."
docker version --format "Server {{.Server.Version}}" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Docker 未启动，请先打开 Docker Desktop" }

Write-Host "[2/5] 检查分区 CSV ..."
$partitions = @(Get-ChildItem (Join-Path $root "data\hive\ods") -Directory -ErrorAction SilentlyContinue)
if ($partitions.Count -eq 0) {
    throw "data\hive\ods 为空，请先运行：python src/storage/export_hive_ods.py --year 2024 --months 1-3"
}
Write-Host "      发现 $($partitions.Count) 个日分区"

Write-Host "[3/5] 准备 MySQL JDBC 驱动 ..."
$jarDir = Join-Path $root "src\storage\hive\lib"
$jar = Join-Path $jarDir "mysql-connector-j-8.4.0.jar"
if (-not (Test-Path $jar)) {
    New-Item -ItemType Directory -Force -Path $jarDir | Out-Null
    Write-Host "      下载 mysql-connector-j-8.4.0.jar（约 2.4 MB）..."
    Invoke-WebRequest -Uri "https://repo1.maven.org/maven2/com/mysql/mysql-connector-j/8.4.0/mysql-connector-j-8.4.0.jar" -OutFile $jar -TimeoutSec 120
}
Write-Host "      驱动就绪：$jar"

Write-Host "[4/5] 启动容器执行（首次约 10~20 分钟，取决于机器）..."
Write-Host "      日志实时写入：$log"
$dockerArgs = @(
    "run", "--rm", "--user", "root", "--entrypoint", "bash",
    "-v", "$root\data\hive:/data/hive",
    "-v", "${jar}:/opt/hive/lib/mysql-connector-j-8.4.0.jar",
    "-v", "$root\src\storage\hive:/sql",
    "apache/hive:3.1.3",
    "-c", "bash /sql/run_all.sh 2>&1"
)
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"     # 容器 stderr（SLF4J 警告）不该中断脚本
if ($KeepLog) {
    & docker @dockerArgs | Tee-Object -FilePath $log -Append
} else {
    & docker @dockerArgs | Tee-Object -FilePath $log
}
$ErrorActionPreference = $prevEap

# Tee-Object 在 PowerShell 5.1 下写 UTF-16，统一转成 UTF-8 方便入库
if (Test-Path $log) {
    $text = Get-Content $log -Encoding Unicode -ErrorAction SilentlyContinue
    if ($null -ne $text) { $text | Out-File $log -Encoding utf8 }
}

Write-Host ""
Write-Host "[5/5] 完成。核对日志中的关键行："
Select-String -Path $log -Pattern "FAILED|ODS|DWD|DWS|dt=2024-01-01" |
    Select-Object -First 12 |
    ForEach-Object { $_.Line }
