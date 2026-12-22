# AI 검사·첨삭 상시 실행 — 윈도우 작업 스케줄러에 넷을 등록한다(로그온할 때 뜨고, 죽으면 1분 뒤 다시 뜬다).
#
#   jobseeker-review-worker   backend: python -m app.features.resume_review.worker   (이력서 문장 AI 점검 대기열)
#   jobseeker-gap-ideas       backend: python -m app.features.resume_gap.ideas       (공고 줄 길잡이·프로젝트 초안 대기열)
#   jobseeker-aicheck-learn   backend: python -m ai_check_learn.main loop 30         (줄 종류 분류기 학습 회차)
#   jobseeker-aicheck-console backend: python -m ai_check_learn.main serve           (학습 콘솔 127.0.0.1:8777)
#   jobseeker-verdict-learn   ..\catch_capture\automation\loops.py repeat verdict-learn --every 30m (서류 판정 자율 학습 — claude CLI 필요)
#   jobseeker-spec-pu         backend: python -m ai_check_learn.spec_pu loop       (독취사 스펙 모형 — 6시간마다, 자료가 늘었을 때만 다시 학습)
#
# 왜: 워커를 손으로 띄워 두면 재부팅·창 닫힘 뒤 아무도 다시 띄우지 않는다(2026-12-10 이후 초안 대기열이 멈춰 있었다).
# 모델은 이 PC 의 Ollama(qwen3:14b) 하나를 같이 쓴다 — Ollama 가 요청을 차례로 처리한다.
# careers 쪽 작업은 catch_capture\careers\install-windows-tasks.ps1 이 따로 맡는다(이 스크립트는 건드리지 않는다).
#
#   powershell -ExecutionPolicy Bypass -File backend\ai_check_learn\install-windows-tasks.ps1
#   powershell -ExecutionPolicy Bypass -File backend\ai_check_learn\install-windows-tasks.ps1 -Remove
#
# 로그: backend\var\ai_workers\*.log
param([switch]$Remove)

$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot
$root = Split-Path -Parent $backend
$py = Join-Path $root "catch_capture\.venv\Scripts\python.exe"
$logDir = Join-Path $backend "var\ai_workers"
$jobs = [ordered]@{
    "jobseeker-review-worker"   = @("-m app.features.resume_review.worker", "review-worker.log", "이력서 문장 AI 점검 대기열을 처리한다")
    "jobseeker-gap-ideas"       = @("-m app.features.resume_gap.ideas", "gap-ideas.log", "공고 줄 길잡이·프로젝트 AI 초안 대기열을 처리한다")
    "jobseeker-aicheck-learn"   = @("-m ai_check_learn.main loop 30", "aicheck-learn.log", "AI 검사 줄 종류 분류기 학습 회차(30분)")
    "jobseeker-aicheck-console" = @("-m ai_check_learn.main serve", "aicheck-console.log", "AI 검사 학습 콘솔 127.0.0.1:8777")
    "jobseeker-spec-pu"         = @("-m ai_check_learn.spec_pu loop", "spec-pu.log", "독취사 스펙 모형 다시 학습(6시간마다, 자료가 늘었을 때만)")
    "jobseeker-verdict-learn"   = @("..\catch_capture\automation\loops.py repeat verdict-learn --every 30m", "verdict-learn.log", "서류 판정 자율 학습(AI 채점자 → 학습) 30분마다")
}

if ($Remove) {
    foreach ($n in $jobs.Keys) {
        Stop-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $n -Confirm:$false -ErrorAction SilentlyContinue
    }
    Write-Output "지웠다: $($jobs.Keys -join ', ')"
    return
}

if (-not (Test-Path $py)) { throw "가상환경이 없다: $py" }
New-Item -ItemType Directory -Force $logDir | Out-Null

foreach ($n in $jobs.Keys) {
    $args_, $log, $desc = $jobs[$n]
    $cmd = "`"$py`" -B -u $args_ >> `"$logDir\$log`" 2>&1"
    $action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c chcp 65001 >nul & set PYTHONIOENCODING=utf-8& $cmd" -WorkingDirectory $backend
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $n -Description $desc -Action $action -Trigger $trigger -Settings $settings `
        -Principal $principal -Force | Out-Null
    Start-ScheduledTask -TaskName $n
    Write-Output "등록·시작: $n"
}
