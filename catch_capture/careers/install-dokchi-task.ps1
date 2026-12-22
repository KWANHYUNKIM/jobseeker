# 독취사 스펙 수집 상시 실행 — 윈도우 작업 스케줄러에 jobseeker-dokchi 하나만 등록한다(취업후기 회차와 따로).
#
#   jobseeker-dokchi   python -m careers.dokchi loop   (4시간마다 새 글 + 옛 쪽 거슬러 읽기, 회차당 15건)
#
# 먼저 한 번: python -m careers.dokchi login 으로 전용 크롬(var/careers/dokchi-chrome)에 네이버 로그인('로그인 상태 유지').
#
#   powershell -ExecutionPolicy Bypass -File catch_capture\careers\install-dokchi-task.ps1
#   powershell -ExecutionPolicy Bypass -File catch_capture\careers\install-dokchi-task.ps1 -Remove
#
# 로그: catch_capture\var\careers\dokchi.log
param([switch]$Remove)

$ErrorActionPreference = "Stop"
$catch = Split-Path -Parent $PSScriptRoot
$py = Join-Path $catch ".venv\Scripts\python.exe"
$log = Join-Path $catch "var\careers\dokchi.log"
$name = "jobseeker-dokchi"

if ($Remove) {
    Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output "지웠다: $name"
    return
}
if (-not (Test-Path $py)) { throw "가상환경이 없다: $py" }

$cmd = "`"$py`" -B -u -m careers.dokchi loop >> `"$log`" 2>&1"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c chcp 65001 >nul & set PYTHONIOENCODING=utf-8& $cmd" -WorkingDirectory $catch
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Description "독취사 합격·지원 스펙 수집(4시간마다, 칸 값만)" -Action $action -Trigger $trigger `
    -Settings $settings -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName $name
Write-Output "등록·시작: $name"
