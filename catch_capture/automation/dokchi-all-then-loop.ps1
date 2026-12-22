# 독취사 옛 글 전부 읽기 -> 끝나면 4시간 새 글 감시 예약 작업을 켠다. 세션과 무관하게 돈다.
Set-Location 'C:\Users\farmin\jobseeker\catch_capture'
$env:PYTHONIOENCODING = 'utf-8'
# PowerShell 5 의 *>> 는 UTF-16 으로 덧붙여 UTF-8 로그가 깨졌다 — 예약 작업처럼 cmd 로 바이트 그대로 덧붙인다.
cmd /c "`"C:\Users\farmin\jobseeker\catch_capture\.venv\Scripts\python.exe`" -u -m careers.dokchi all >> `"C:\Users\farmin\jobseeker\catch_capture\var\careers\dokchi_all.log`" 2>&1"
Start-ScheduledTask -TaskName 'jobseeker-dokchi'
Add-Content 'C:\Users\farmin\jobseeker\catch_capture\var\careers\dokchi_all.log' ("4시간 감시 작업 다시 켬 " + (Get-Date -Format s))
