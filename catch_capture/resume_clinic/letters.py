"""공고 본문에서 지원 서류 안내를 추린다. 지원자 이력서나 답변은 읽지 않는다."""
from __future__ import annotations

import json
import re
from . import store

DOCUMENT = re.compile(r"자기\s*소개서|자소서|지원\s*동기|자기\s*소개\s*문항")
REQUEST = re.compile(r"지원\s*동기|지원.{0,8}이유|입사\s*후|기여(?:도|할)|역할|직무\s*강점|"
                     r"문제\s*해결|해결한|프로젝트|협업|업무\s*경험|역량|보유\s*기술|성과|갈등")
ACTION = re.compile(r"작성|적어\s*주|기재|명시|기술해|기술하|담아|소개해|알려\s*주|제출|포함|중심|서술|설명해")
PRIVATE = re.compile(r"@|https?://|(?:0\d{1,2})[-. ]?\d{3,4}[-. ]?\d{4}|카카오톡|담당자\s*[:：]")


def instructions(text: str) -> list[str]:
    found = []
    for raw in text.splitlines():
        line = raw.strip(" \t•·-*※ㆍ\ufeff")
        if not 5 <= len(line) <= 165 or PRIVATE.search(line) or not REQUEST.search(line):
            continue
        if re.search(r"면접에서|이야기|나누는 자리|지원\s*동기인|우대사항|채용절차|연봉|입사\s*후\s*제출|서류\s*합격자", line):
            continue
        if not re.search(r"지원\s*동기|지원.{0,8}이유|기재|명시|기술해|소개해|적어\s*주|알려\s*주|중심|작성해|포함해|작성\s*시", line):
            continue
        if not (ACTION.search(line) or re.fullmatch(r"(?:\d+[.)]\s*)?지원\s*동기(?:\s*및\s*입사\s*후\s*포부)?", line)):
            continue
        if not (DOCUMENT.search(line) or re.search(r"이력서|지원서|기술해\s*주|적어\s*주|알려\s*주|소개해\s*주|기재해\s*주", line)):
            continue
        if line not in found:
            found.append(line)
    return found[:4]


def collect(jobs: list[dict]) -> dict:
    rows = []
    seen = set()
    for job in jobs:
        if job.get("status") != "active" or not job.get("company") or not job.get("title"):
            continue
        key = f"{job['site']}-{job['pid']}"
        if key in seen:
            continue
        text = job.get("full_jd") or ""
        hints = instructions(text)
        if not hints and not DOCUMENT.search(text):
            continue
        seen.add(key)
        rows.append({"id": key, "company": job["company"], "title": job["title"],
                     "deadline": job.get("deadline_date") or "", "hints": hints})
    rows.sort(key=lambda r: (not r["hints"], not any(DOCUMENT.search(h) for h in r["hints"]),
                             not bool(re.search(r"개발자|프로그래머|엔지니어|백엔드|프론트", r["title"]))))
    return {"date": store.today().isoformat(), "jobs": rows}


def publish(jobs: list[dict]) -> None:
    doc = collect(jobs)
    if not doc["jobs"]:
        raise ValueError("지원서 안내를 찾지 못했습니다")
    store.save_json(store.PUBLIC / "letters.json", doc)
    print(f"[letters] 공고 {len(doc['jobs'])}건, 구체적인 안내 {sum(bool(j['hints']) for j in doc['jobs'])}건")


if __name__ == "__main__":
    publish(json.loads((store.VIEWER_PUBLIC / "all_jobs_enriched.json").read_text(encoding="utf-8")))
