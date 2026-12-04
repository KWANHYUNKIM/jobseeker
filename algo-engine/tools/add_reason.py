"""대표 문제마다 '왜 이 알고리즘인가' 를 explain.json 에 넣는다.

    python algo-engine/tools/add_reason.py <key> <reasons.json>

reasons.json = {"<문제 id>": {"clues": [{"said", "means"}], "notThis": [{"algo", "why"}], "so",
                "map": [{"clue", "find": ["풀이 코드 속 글자", ...]}]}}
map 의 find 는 풀이(problemSet[].java)에서 그 글자가 든 줄을 찾아 lines 로 바꾼다 — 줄 번호를 손으로 적지 않는다.
"""
import json, pathlib, sys

key, src = sys.argv[1], sys.argv[2]
p = pathlib.Path(__file__).resolve().parents[1] / 'topics' / key / 'explain.json'
doc = json.loads(p.read_text(encoding='utf-8'))
reasons = json.loads(pathlib.Path(src).read_text(encoding='utf-8'))
for prob in doc['explain']['problemSet']:
    r = reasons.get(prob['id'])
    if not r:
        continue
    lines = prob['java'].split('\n')
    for m in r.get('map', []):
        hit = []
        for f in m.pop('find'):
            n = next((i + 1 for i, l in enumerate(lines) if f in l), None)
            if n is None:
                sys.exit(f'{prob["id"]}: 풀이에 {f!r} 가 없다')
            hit.append(n)
        m['lines'] = [min(hit), max(hit)]
    prob['reason'] = r
    print(prob['id'], 'ok', [m['lines'] for m in r.get('map', [])])
p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding='utf-8')
