from datetime import datetime, timedelta, timezone
import re
from .contract import validate

def render(value, source):
    at = validate(value)
    stamp = at.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    body = ""
    for kind, title, cols in [
        ("review","검사 제안에 대한 마지막 반응",{"total":"노출","accepted":"수락","edited":"수정","skipped":"넘김"}),
        ("gap","새 이력서에서 근거가 확인된 공고 요건",{"total":"근거 변화 건수"}),
        ("application","근거 변화 이후 같은 공고에 지원한 기록",{"total":"연결된 지원","progress":"서류 통과 또는 이후 단계","offers":"제안 도달"}),
    ]:
        rows = [r for r in value["rows"] if r["kind"] == kind]
        body += f"<section><h2>{title}</h2>"
        if not rows:
            body += "<p>현재 집계 조건에 맞는 기록이 없습니다.</p>"
        else:
            body += "<table><tr><th>규칙 / 프롬프트</th>" + "".join(f"<th>{t}</th>" for t in cols.values()) + "</tr>"
            for row in rows:
                body += "<tr><td>" + " / ".join(filter(None,[row["rule"],row["prompt"]])) + "</td>"
                body += "".join(f"<td>{row[k]}</td>" for k in cols) + "</tr>"
            body += "</table>"
        body += "</section>"
    return f"""<!doctype html><html lang=ko><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1">
<meta name=snapshot content="{at.isoformat()}"><title>AI 검사 관리실 · 집계</title>
<style>body{{background:#f6f7fb;color:#232443;font:16px/1.6 'Malgun Gothic',sans-serif;max-width:950px;margin:5vh auto;padding:16px}}section{{background:white;border:1px solid #dde1ec;border-radius:14px;padding:20px;margin:15px 0;overflow:auto}}h2{{font-size:18px}}table{{width:100%;text-align:left}}td,th{{padding:10px;border-bottom:1px solid #ddd}}small,p{{color:#546077}}</style>
<b>AI 검사 관리실　/　{source}</b><h1>최근 30일 검사와 지원 기록</h1>
<small>집계 시각 {stamp} KST · 선택 동의 이후 자료 · 저장된 시점의 보고서</small>
{body}<p>근거 변화는 공고 요건별로 셉니다. 지원은 같은 회원·이력서·공고에서 지원일 이전에 발생한 마지막 변화에 한 번만 연결합니다. 당일 변화와 수동 지원은 제외합니다. 진행 중이거나 단계가 불명확한 기록을 불합격으로 간주하지 않습니다. 이 수치로 추천 효과나 개인별 합격 확률을 추정할 수 없습니다.</p></html>"""

def save(value, directory, source):
    at = validate(value)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "index.html"
    if target.exists():
        old = re.search(r'<meta name=snapshot content="([^"]+)">', target.read_text("utf8"))
        if old and datetime.fromisoformat(old[1]) >= at:
            return
    temp = target.with_suffix(".tmp")
    temp.write_text(render(value, source), encoding="utf8")
    temp.replace(target)
