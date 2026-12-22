# 직무 역설계(role-engine) — 정리 후 중지 (2026-12-17)

토큰을 너무 많이 써서(2026-12-16 하루 Claude 사용량의 약 66%, 출력 토큰 77%) 자동 루프를 없앴다.
**만든 결과물(풀이 JSON 1,093개, 뷰어 화면, `engine/roles/` 검사기·PROMPT)은 그대로 둔다.** 없앤 것은 "자동으로 계속 돌리는 장치"뿐이다.

## 무엇이었나
- 공고(회사 × 직무) 하나를 골라, 주요업무·자격요건·우대사항 **모든 줄**에 `short · why · actually · how_far` 와 공부 자료·연봉·복지·위치를 출처와 함께 채우는 Claude 루프.
- 절차: `engine/roles/PROMPT.md` / 형식: `engine/roles/schema.json` / 검사·집기: `engine/roles/validate.py` (`--claim`, `--gaps`, `--only`, `--release`, `--relink`)
- 산출물: `jd-viewer/public/roles/items/<id>.json`, `jd-viewer/public/roles/index.json`, 로그 `engine/roles/state/LOG.md`
- 회차 뒤 러너가 Claude 없이 `validate.py --relink` → `python -m store.ingest.docs` (DB 반영)
- 회차 기록: `catch_capture/var/loops/role-engine/runs.jsonl`, 러너 로그 `runner*.log`

## 어떻게 돌았나
Windows 작업 스케줄러(도커 아님). 로그온 때 시작, 1분 쉬고 다음 회차, 일꾼 여러 개 동시. 모델 Opus 5.5.

| 작업 | 일꾼 | 명령 |
|---|---|---|
| jobseeker-roles | 1~6 | `python -m automation.loops repeat role-engine --every 1m --workers 6 --first 1` (ANTHROPIC_MODEL=claude-opus-5-5) |
| jobseeker-roles-2 | 7~9 | `... --workers 3 --first 7` → runner2.log |
| jobseeker-roles-3 | 10~12 | `... --workers 3 --first 10` → runner3.log |

작업 실행 형식(cwd `catch_capture`):
```
cmd.exe /c set PYTHONIOENCODING=utf-8& set ANTHROPIC_MODEL=claude-opus-5-5& cd /d "C:\Users\farmin\jobseeker\catch_capture" && "C:\Users\farmin\jobseeker\catch_capture\.venv\Scripts\python.exe" -m automation.loops repeat role-engine --every 1m --workers 6 --first 1 >> "...\var\loops\role-engine\runner.log" 2>&1
```
등록 스크립트 `deploy/install-windows-roles.ps1` (삭제함 — 내용은 아래 부록).
메모: Sonnet 5.5 시험(2026-11-25) 때 건당 $0.3~1.2 로 쌌지만 처음 보는 회사에서 조사를 덜 하고 포기(6건 중 3건)해서 Opus 로 되돌렸었다.

## 쓴 양 (runs.jsonl, 러너가 적은 cost_usd 기준)
| 날짜 | 회차 | 성공 | 비용(USD 환산) |
|---|---|---|---|
| 2026-11-23 | 264 | 228 | $778.3 |
| 2026-11-25 | 308 | 301 | $820.8 |
| 2026-11-26 | 47 | 47 | $140.8 |
| 2026-12-10 | 323 | 321 | $813.6 |
| 2026-12-11 | 84 | 65 | $155.3 |
| 2026-12-12 | 18 | 0 | $0.0 |
| 2026-12-14 | 18 | 0 | $0.0 |
| 2026-12-16 | 372 | 372 | $979.4 |
| **합계** | 1434 | 1334 | **$3688.2** |

2026-12-16 하루: Claude Code 기록 기준 전체 토큰 22.3억 중 14.6억(65.6%), 세션 384개.

## 없앤 것
1. 작업 스케줄러 `jobseeker-roles`, `jobseeker-roles-2`, `jobseeker-roles-3` 등록 해제
2. `catch_capture/automation/loops.py` 의 `Loop("role-engine", ...)` 항목 삭제 (원문은 아래 부록)
3. `deploy/install-windows-roles.ps1` 삭제 (원문은 아래 부록)

## 다시 켜려면
1. 아래 부록의 `Loop(...)` 블록을 `loops.py` 의 `algo-engine` 다음 자리에 다시 넣는다.
2. 부록의 ps1 을 `deploy/install-windows-roles.ps1` 로 되살리고 `powershell -ExecutionPolicy Bypass -File deploy\install-windows-roles.ps1 -Workers 1` 처럼 **일꾼 수를 줄여** 등록한다(예전엔 12개였음).
3. 비용을 줄이려면 `--every` 를 늘리거나 `-Model` 로 더 싼 모델을 쓴다.

## 부록 A — loops.py 의 Loop 항목 (원문)
```python
    # 직무 역설계 — 공고 한 줄 한 줄이 왜 필요하고 실제로 무슨 일인지. 회사 발표 영상은 강의 노트의 fetch.py 로 자막을 읽는다.
    Loop("role-engine", "직무 역설계(공고 풀이)", "claude-loop", "any", "일꾼 3개 · 1분 쉬고 바로(repeat)", 72,
         "python -m automation.loops repeat role-engine --every 1m --workers 3",
         ["engine/roles/state/LOG.md", "jd-viewer/public/roles/index.json"],
         check="python engine/roles/validate.py --gaps",
         owns=["jd-viewer/public/roles/", "engine/roles/state/"],
         # 회차 뒤: 줄이 전부 기존 풀이에 있는 새 공고를 Claude 없이 이어 붙이고(relink) → DB 로 옮긴다.
         after=[["../engine/roles/validate.py", "--relink"], ["-m", "store.ingest.docs"]], backlog="roles",
         prompt=(
             "직무 역설계 한 사이클: engine/roles/PROMPT.md 절차를 그대로 따른다(본보기 jd-viewer/public/roles/items/"
             "tossbank-finance-data-system.json 을 먼저 읽는다). 대상은 `python engine/roles/validate.py --claim` 이 집어 주는 공고 하나(일꾼 여럿이 같이 돈다 — --gaps 맨 위를 직접 고르지 않는다). "
             "--claim 출력에 '★ 갱신 모드'가 있으면 새로 조사하지 않는다 — 적힌 기존 풀이 파일의 jobs 에 공고 키를 더하고 '+' 로 적힌 새 줄만 "
             "조사해 lines 에 덧붙인다(PROMPT '갱신 모드'). 커밋 메시지는 feat(roles): <회사> <직무> 새 공고 줄 추가. "
             "공고의 주요업무·자격요건·우대사항 모든 줄에 short·why·actually·how_far 를 쓴다 — 읽는 사람은 그 공고를 보는 개발자다. "
             "공부 자료(resources — 존재를 확인한 책·강의·문서만)·줄마다 study·준비 로드맵(study_path)까지 채운다(PROMPT 4-1). "
             "연봉(초봉·평균 — 기준과 출처를 줄마다)·복지(회사 공식)·회사 위치(도로명 주소)도 찾아 넣는다(PROMPT 4-2). "
             "회사가 직접 말한 근거(기술 블로그·컨퍼런스 발표 — 영상은 `python lecture-engine/fetch.py <id>` 로 자막을 받아 전부 "
             "읽는다)를 먼저 찾고, 공개되지 않은 부분은 다른 곳의 공개 문서로 '보통 이런 것'을 보인다. 문장마다 [n] 출처, "
             "근거 없는 판단은 {추론}. 지어낸 1인칭 생각·원문 전재 금지. 코드 예시는 직접 돌려 출력을 확인한다. "
             "`python engine/roles/validate.py --only <내 id>` 가 통과하면 state/LOG.md 에 한 줄 쓰고 feat(roles) 로 커밋한다 — git add 는 "
             "내 파일 jd-viewer/public/roles/items/<id>.json · jd-viewer/public/roles/index.json · engine/roles/state/LOG.md 만(다른 일꾼이 쓰는 "
             "파일을 섞지 않는다, git add -A 금지). git 이 index.lock 으로 막히면 몇 초 뒤 다시 한다. 커밋 뒤 "
             "`python engine/roles/validate.py --release <공고 키>` 로 집기를 푼다. DB 옮기기(store.ingest.docs)는 회차가 끝나면 러너가 한다 — 직접 돌리지 않는다. "
             "받은 영상 재료(catch_capture/var/lectures/<id>)는 다 읽은 뒤 지운다. 푸시하지 않는다. 무엇을 했는지 한두 줄로 보고한다.")),
```

## 부록 B — deploy/install-windows-roles.ps1 (원문)
```powershell
# 직무 역설계(공고 풀이) 러너를 윈도우 작업 스케줄러에 올린다 — Claude Code 세션 밖에서 돌아
# 세션이 닫히거나 메모리 정리로 백그라운드 작업이 끊겨도 계속 간다(2026-11-23).
#   powershell -ExecutionPolicy Bypass -File deploy\install-windows-roles.ps1 [-Workers 6]
#   powershell -ExecutionPolicy Bypass -File deploy\install-windows-roles.ps1 -Remove
#   일꾼을 더 붙일 때(도는 것을 끊지 않고): -Workers 3 -First 7 -Suffix 2  → 작업 jobseeker-roles-2, 일꾼 7~9
#   모델: 기본 claude-opus-5-5. Sonnet 5.5 를 시험했더니(2026-11-25) 건당 $0.3~1.2 로 싸지만 처음 보는 회사에서
#   조사를 덜 하고 빨리 포기해(6건 중 3건) Opus 로 되돌렸다. -Model 로 바꿀 수 있다.
param([int]$Workers = 6, [int]$First = 1, [string]$Suffix = "", [string]$Model = "claude-opus-5-5", [switch]$Remove)

$Name = if ($Suffix) { "jobseeker-roles-$Suffix" } else { "jobseeker-roles" }
$Root = Split-Path -Parent $PSScriptRoot
$Cc = Join-Path $Root "catch_capture"
$Py = Join-Path $Cc ".venv\Scripts\python.exe"
$LogDir = Join-Path $Cc "var\loops\role-engine"

if ($Remove) {
    Stop-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
    "removed $Name"
    return
}

New-Item -ItemType Directory -Force $LogDir | Out-Null
$cmd = "/c set PYTHONIOENCODING=utf-8& set ANTHROPIC_MODEL=$Model& cd /d `"$Cc`" && `"$Py`" -m automation.loops repeat role-engine --every 1m --workers $Workers --first $First >> `"$LogDir\runner$Suffix.log`" 2>&1"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $cmd -WorkingDirectory $Cc
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $Name
"registered $Name (model $Model, workers $First..$($First+$Workers-1)) — log $LogDir\runner$Suffix.log"
```
