"""움직이는 코테 풀이 검사.

    python algo-engine/validate.py            # 전 주제: 형식 · Java 출력 재실행 대조 · 대표 문제 풀이 예제 · 장면 테스트(vitest)
    python algo-engine/validate.py --only <key>
    python algo-engine/validate.py --gaps     # 다음 일감(state/QUEUE.md 의 맨 위 미완료 주제)
    python algo-engine/validate.py --no-test  # vitest 를 건너뛴다(빠르게) · --no-lint 는 tsc·eslint 를 건너뛴다

실패가 하나라도 있으면 exit 1. 새 주제는 이 검사를 통과해야 끝난 것이다(PROMPT.md).
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent
TOPICS = ROOT / 'topics'
PUB = REPO / 'jd-viewer' / 'public' / 'lectures' / 'algo'
QUEUE = ROOT / 'state' / 'QUEUE.md'
EXPLAIN_KEYS = ['title', 'oneLine', 'analogy', 'steps', 'why', 'pitfalls', 'keywords', 'types', 'combos', 'problemSet']
PROBLEM_KEYS = ['id', 'site', 'num', 'title', 'url', 'type', 'limit', 'stat', 'summary', 'signal', 'graph', 'state', 'size', 'changes', 'traps', 'java']
fails: list[str] = []


def bad(msg: str) -> None:
    fails.append(msg)
    print('  ✗', msg)


def run_solution(d: pathlib.Path) -> None:
    """solutions/<id>/ — Main.java(백준) 또는 Solution.java+Main.java(프로그래머스) + examples.json [{in, out}]."""
    ex = d / 'examples.json'
    if not ex.exists():
        bad(f'{d.relative_to(ROOT)}: examples.json 없음')
        return
    cases = json.loads(ex.read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as tmp:
        for j in d.glob('*.java'):
            shutil.copy(j, tmp)
        c = subprocess.run(['javac', '-nowarn', '-Xlint:none', *[p.name for p in d.glob('*.java')]], cwd=tmp, capture_output=True, text=True)
        if c.returncode:
            bad(f'{d.name}: 컴파일 실패 {c.stderr[:200]}')
            return
        for i, case in enumerate(cases):
            r = subprocess.run(['java', 'Main'], cwd=tmp, input=case.get('in', ''), capture_output=True, text=True, timeout=30)
            got = '\n'.join(x.rstrip() for x in r.stdout.strip().splitlines())
            want = '\n'.join(x.rstrip() for x in case['out'].strip().splitlines())
            if got != want:
                bad(f'{d.name} 예제 {i + 1}: 기대 {want[:60]!r} 실제 {got[:60]!r}')


def check_topic(key: str) -> None:
    print(f'· {key}')
    t = TOPICS / key
    meta = json.loads((t / 'meta.json').read_text(encoding='utf-8'))
    for k in ('title', 'kicker', 'scene', 'meta', 'variants', 'index'):
        if k not in meta:
            bad(f'{key}: meta.json 에 {k} 없음')
    for v in meta.get('variants', []):
        if not (t / 'java' / v['file']).exists():
            bad(f'{key}: java/{v["file"]} 없음')
    # 공개 JSON 의 Java 출력 = 지금 다시 실행한 출력
    r = subprocess.run([sys.executable, str(ROOT / 'build.py'), '--check'], capture_output=True, text=True, encoding='utf-8', errors='replace')
    line = next((x for x in r.stdout.splitlines() if x.startswith(key + ' ') or x.split()[:1] == [key]), '')
    if 'ok' not in line:
        bad(f'{key}: build --check → {line or r.stdout[-200:]}')
    pub = PUB / f'{key}.json'
    if not pub.exists():
        bad(f'{key}: {pub.name} 없음 — python algo-engine/build.py {key}')
        return
    spec = json.loads(pub.read_text(encoding='utf-8'))
    e = spec.get('explain') or {}
    for k in EXPLAIN_KEYS:
        if not e.get(k):
            bad(f'{key}: explain.{k} 비어 있음')
    n_lines = len(spec['variants'][0]['src'].split('\n'))
    for s in e.get('steps', []):
        for num in re.findall(r'\d+', str(s.get('lines', ''))):
            if not 1 <= int(num) <= n_lines:
                bad(f'{key}: steps 줄 번호 {num} 가 코드 밖(1~{n_lines})')
    for p in e.get('problemSet', []):
        miss = [k for k in PROBLEM_KEYS if k not in p or p[k] in (None, '')]
        if miss and miss != ['stat']:
            bad(f'{key}/{p.get("id")}: problemSet 빈 칸 {miss}')
        r = p.get('reason')
        if r:  # 왜 이 알고리즘인가 — 없으면 --gaps 가 먼저 채우라고 한다(2026-12-03 CEO 요청)
            if len(r.get('clues', [])) < 3 or not r.get('so') or not r.get('notThis') or not r.get('map'):
                bad(f'{key}/{p["id"]}: reason 은 clues 3개 이상 · notThis · so · map 이 다 있어야 한다')
            n = len(p.get('java', '').split('\n'))
            for m in r.get('map', []):
                a, b2 = m.get('lines', [0, 0])
                if not 1 <= a <= b2 <= n:
                    bad(f'{key}/{p["id"]}: reason.map 줄 {a}-{b2} 가 풀이 밖(1~{n}) — tools/add_reason.py 로 find 에서 다시 계산')
    if not spec.get('complexity', {}).get('story'):
        bad(f'{key}: complexity.story 비어 있음')
    sol = t / 'solutions'
    if sol.exists():
        for d in sorted(x for x in sol.iterdir() if x.is_dir()):
            run_solution(d)
    elif not meta.get('legacySolutions'):
        bad(f'{key}: solutions/ 없음(대표 문제 풀이 + examples.json)')
    idx = json.loads((PUB / 'index.json').read_text(encoding='utf-8'))
    if key not in [x['key'] for x in idx['items']]:
        bad(f'{key}: index.json 에 없음')


def missing_reason() -> list[str]:
    out = []
    for t in sorted(TOPICS.iterdir()):
        f = PUB / f'{t.name}.json'
        if not f.exists():
            continue
        ps = (json.loads(f.read_text(encoding='utf-8')).get('explain') or {}).get('problemSet') or []
        if ps and any(not p.get('reason') for p in ps):
            out.append(t.name)
    return out


def missing_lineage() -> list[str]:
    """갈래(group)마다 '어떻게 나왔나'(public/lectures/algo/lineage.json) 에 칸이 없는 주제"""
    lf = PUB / 'lineage.json'
    lin = json.loads(lf.read_text(encoding='utf-8')).get('groups', {}) if lf.exists() else {}
    have = {i['key'] for g in lin.values() for i in g.get('items', [])}
    idx = json.loads((PUB / 'index.json').read_text(encoding='utf-8'))
    return [x['key'] for x in idx['items'] if x['key'] not in have]


def check_lineage() -> None:
    lf = PUB / 'lineage.json'
    if not lf.exists():
        return
    for gk, g in json.loads(lf.read_text(encoding='utf-8')).get('groups', {}).items():
        for i in g.get('items', []):
            miss = [k for k in ('key', 'name', 'who', 'problem', 'idea', 'limit', 'src') if not i.get(k)]
            if miss:
                bad(f'lineage/{gk}/{i.get("key")}: 빈 칸 {miss}')
            if i.get('year') is not None and not 1000 < int(i['year']) < 2100:
                bad(f'lineage/{gk}/{i.get("key")}: year {i["year"]}')


def gaps() -> None:
    miss = missing_reason()
    if miss:
        print(f'먼저: 대표 문제의 "왜 이 알고리즘인가"(reason) 채우기 — {", ".join(miss)} (한 회차에 3~4주제, PROMPT.md 6-1)')
        return
    lmiss = missing_lineage()
    if lmiss:
        print(f'먼저: "어떻게 나왔나"(lineage.json) 채우기 — {", ".join(lmiss)} (갈래별로 한 회차에, PROMPT.md 6-2)')
        return
    for ln in QUEUE.read_text(encoding='utf-8').splitlines():
        m = re.match(r'- \[ \] `([a-z0-9-]+)`\s*(.*)', ln)
        if m:
            print(f'다음 일감: {m.group(1)} — {m.group(2)}')
            return
    print('대기열이 비었다 — PROMPT.md 0단계: 백준·프로그래머스 유형을 분석해 QUEUE.md 에 새 주제를 더한다.')


if __name__ == '__main__':
    args = sys.argv[1:]
    if '--gaps' in args:
        gaps()
        sys.exit(0)
    keys = sorted(p.name for p in TOPICS.iterdir() if (p / 'meta.json').exists())
    if '--only' in args:
        keys = [args[args.index('--only') + 1]]
    for k in keys:
        check_topic(k)
    check_lineage()
    if '--no-test' not in args:
        print('· 장면 테스트 (vitest frames.test.ts)')
        r = subprocess.run('npx vitest run src/features/lectures/utils/frames.test.ts', cwd=REPO / 'jd-viewer', shell=True,
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        tail = [x for x in r.stdout.splitlines() if 'Tests' in x or 'FAIL' in x or '×' in x]
        print('  ', *tail[-5:], sep='\n   ')
        if r.returncode:
            bad('vitest frames.test.ts 실패')
    if '--no-lint' not in args:
        # 타입·린트 — 루프는 npx 를 직접 못 불러서 여기서 부른다. 린트는 이 기능 폴더만, 원래 있던 오류(useLectures.ts)는 뺀다.
        print('· tsc -b')
        r = subprocess.run('npx tsc -b', cwd=REPO / 'jd-viewer', shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode:
            print(r.stdout[-1500:]); bad('tsc 실패')
        print('· eslint src/features/lectures')
        r = subprocess.run('npx eslint src/features/lectures', cwd=REPO / 'jd-viewer', shell=True, capture_output=True, text=True, encoding='utf-8', errors='replace')
        errs = [x for x in r.stdout.splitlines() if ' error ' in x]
        files = [x for x in r.stdout.splitlines() if x.strip().endswith(('.ts', '.tsx'))]
        new = [f for f in files if 'useLectures.ts' not in f]
        if len(errs) > 1 or new:
            print(r.stdout[-1500:]); bad('eslint 새 오류')
    print('RESULT:', 'PASS' if not fails else f'FAIL {len(fails)}')
    sys.exit(1 if fails else 0)
