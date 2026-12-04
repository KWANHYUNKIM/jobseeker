"""문제 페이지를 읽어 사실(제한·통계·입력 범위·예제)을 뽑는다 — 분석용. 본문은 화면에 옮기지 않는다(요약은 직접 쓴다).

    python algo-engine/fetch_problem.py boj 2178
    python algo-engine/fetch_problem.py pg 1844
    python algo-engine/fetch_problem.py boj-tag <태그 번호>      # 백준 알고리즘 분류 목록(유형 분석용), 앞쪽 문제 번호·제목

robots.txt 확인(2026-12-03): 백준은 /problem/<번호>·/problem/tag 허용(/status·/submit 등만 막음),
프로그래머스는 /learn 허용. solved.ac 는 자동 요청을 막아서(봇 검사) 쓰지 않는다 — 우회하지 않는다.
요청 사이 1초 쉬고, state/cache/ 에 저장해 같은 페이지를 두 번 받지 않는다.
"""
from __future__ import annotations

import html
import json
import pathlib
import re
import sys
import time
import urllib.request

CACHE = pathlib.Path(__file__).resolve().parent / 'state' / 'cache'
UA = 'Mozilla/5.0 (algo-engine; coding-test study notes)'


def get(url: str) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / (re.sub(r'\W+', '_', url)[-120:] + '.html')
    if f.exists():
        return f.read_text(encoding='utf-8')
    time.sleep(1.0)
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'ko'})
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read().decode('utf-8', errors='replace')
    f.write_text(body, encoding='utf-8')
    return body


def text(fragment: str) -> str:
    s = re.sub(r'<(script|style)[\s\S]*?</\1>', '', fragment)
    s = re.sub(r'<br\s*/?>|</p>|</li>|</tr>|</h\d>', '\n', s)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html.unescape(s)
    return re.sub(r'[ \t]+', ' ', re.sub(r'\n\s*\n+', '\n', s)).strip()


def section(page: str, sid: str) -> str:
    m = re.search(rf'id="{sid}"[^>]*>([\s\S]*?)</(?:div|section)>', page)
    return text(m.group(1)) if m else ''


def boj(num: str) -> dict:
    page = get(f'https://www.acmicpc.net/problem/{num}')
    title = text(re.search(r'<span id="problem_title">([\s\S]*?)</span>', page).group(1)) if 'problem_title' in page else ''
    info = re.search(r'<table[^>]*id="problem-info"[\s\S]*?<tbody>([\s\S]*?)</tbody>', page)
    cells = [text(c) for c in re.findall(r'<td[^>]*>([\s\S]*?)</td>', info.group(1))] if info else []
    samples = []
    for i in range(1, 10):
        si = re.search(rf'id="sample-input-{i}"[^>]*>([\s\S]*?)</pre>', page)
        so = re.search(rf'id="sample-output-{i}"[^>]*>([\s\S]*?)</pre>', page)
        if not si or not so:
            break
        samples.append({'in': html.unescape(si.group(1)).strip() + '\n', 'out': html.unescape(so.group(1)).strip()})
    source = section(page, 'source')
    return {
        'site': '백준', 'num': num, 'title': title, 'url': f'https://www.acmicpc.net/problem/{num}',
        'limit_raw': cells[:2], 'stat_raw': cells[2:6],  # 시간·메모리 / 제출·정답·맞힌 사람·정답 비율
        'input': section(page, 'problem_input'), 'output': section(page, 'problem_output'),
        'description_for_reading_only': section(page, 'problem_description')[:1500],
        'source': source[:200], 'samples': samples,
    }


def pg(lesson: str) -> dict:
    page = get(f'https://school.programmers.co.kr/learn/courses/30/lessons/{lesson}')
    title = text(re.search(r'<title>([\s\S]*?)</title>', page).group(1)).replace('코딩테스트 연습 - ', '').split('|')[0].strip()
    guide = re.search(r'<div class="guide-section-description">([\s\S]*?)<div class="guide-section ', page)
    body = text(guide.group(1)) if guide else text(page)[:4000]
    cat = re.search(r'<ol class="breadcrumb">([\s\S]*?)</ol>', page)
    return {'site': '프로그래머스', 'num': lesson, 'title': title, 'url': f'https://school.programmers.co.kr/learn/courses/30/lessons/{lesson}',
            'category': text(cat.group(1)) if cat else '', 'statement_for_reading_only': body[:4000]}


def boj_tag(tag: str) -> list[dict]:
    page = get(f'https://www.acmicpc.net/problemset?sort=ac_desc&algo={tag}')
    rows = re.findall(r'<td class="list_problem_id">(\d+)</td>\s*<td><a href="/problem/\d+"[^>]*>([\s\S]*?)</a>', page)
    return [{'num': n, 'title': text(t)} for n, t in rows[:30]]


if __name__ == '__main__':
    kind, arg = sys.argv[1], sys.argv[2]
    out = boj(arg) if kind == 'boj' else pg(arg) if kind == 'pg' else boj_tag(arg)
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(out, ensure_ascii=False, indent=1))
