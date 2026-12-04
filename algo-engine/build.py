"""움직이는 코테 풀이 — 주제 하나(또는 전부)를 굽는다.

    python algo-engine/build.py <key>        # topics/<key> → jd-viewer/public/lectures/algo/<key>.json + index.json
    python algo-engine/build.py --all
    python algo-engine/build.py --check      # 굽지 않고, 지금 JSON 의 Java 출력이 다시 실행한 출력과 같은지만

topics/<key>/
  meta.json      제목·kicker·갈래(index)·그림(scene)·meta·options/inputs·variants 목록(어느 .java 가 어느 칸인지)
  java/*.java    자료구조·입력별 Java — 여기서 컴파일·실행한 stdout 을 그대로 싣는다(손으로 적지 않는다)
  explain.json   {explain, complexity} — 쉬운 설명·키워드·유형·조합·대표 문제(problemSet)·시간복잡도 표
  solutions/     대표 문제 풀이(<id>/Main.java 또는 Solution.java + examples.json) — validate.py 가 예제로 돌린다
장면(frames)은 뷰어가 utils/reels.ts 에 등록된 생성기로 만든다(frames.test.ts 가 장면 결과 = stdout 대조).
"""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent
TOPICS = ROOT / 'topics'
PUB = ROOT.parent / 'jd-viewer' / 'public' / 'lectures' / 'algo'


def jdk() -> str:
    r = subprocess.run(['java', '-version'], capture_output=True, text=True)
    return (r.stderr or r.stdout).splitlines()[0].strip()


def run_java(path: pathlib.Path) -> str:
    """한 파일을 빈 임시 폴더에서 컴파일·실행해 stdout(앞뒤 공백 제거)을 돌려준다."""
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(path, tmp)
        c = subprocess.run(['javac', '-nowarn', '-Xlint:none', path.name], cwd=tmp, capture_output=True, text=True)
        if c.returncode:
            raise SystemExit(f'컴파일 실패 {path}:\n{c.stderr}')
        r = subprocess.run(['java', path.stem], cwd=tmp, capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise SystemExit(f'실행 실패 {path}:\n{r.stderr}')
        return r.stdout.strip()


def build(key: str, check_only: bool = False) -> bool:
    t = TOPICS / key
    meta = json.loads((t / 'meta.json').read_text(encoding='utf-8'))
    out_path = PUB / f'{key}.json'
    variants = []
    for v in meta['variants']:
        src = (t / 'java' / v['file']).read_text(encoding='utf-8').rstrip('\n')
        stdout = run_java(t / 'java' / v['file'])
        variants.append({'struct': v['struct'], 'sorted': v.get('sorted'), 'file': v['file'], 'src': src, 'stdout': stdout,
                         **({'label': v['label']} if v.get('label') else {})})
    if check_only:
        cur = json.loads(out_path.read_text(encoding='utf-8'))
        ok = [(x['file'], x['stdout']) for x in cur.get('variants', [])] == [(x['file'], x['stdout']) for x in variants]
        print(f'{key:12s} {"ok" if ok else "MISMATCH — python algo-engine/build.py " + key}')
        return ok
    spec = {k: v for k, v in meta.items() if k not in ('variants', 'index', 'legacySolutions')}
    ex = t / 'explain.json'
    if ex.exists():
        spec.update(json.loads(ex.read_text(encoding='utf-8')))
    first = variants[0]
    spec['id'] = key
    spec['variants'] = variants
    spec.setdefault('java', {})
    spec['java'] = {**spec['java'], 'file': spec['java'].get('file', first['file']), 'src': spec['java'].get('src', first['src']),
                    'stdout': spec['java'].get('stdout', first['stdout']), 'jdk': jdk()}
    out_path.write_text(json.dumps(spec, ensure_ascii=False), encoding='utf-8')
    # 목록(index.json)에 한 줄 — 있으면 고치고 없으면 더한다
    idx_path = PUB / 'index.json'
    idx = json.loads(idx_path.read_text(encoding='utf-8'))
    entry = {'key': key, **meta['index']}
    items = [x for x in idx['items'] if x['key'] != key]
    pos = next((i for i, x in enumerate(idx['items']) if x['key'] == key), len(items))
    items.insert(pos, entry)
    idx['items'] = items
    idx_path.write_text(json.dumps(idx, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{key:12s} built · variants {len(variants)} · {", ".join(x["stdout"][:24] for x in variants)}')
    return True


if __name__ == '__main__':
    args = sys.argv[1:]
    keys = sorted(p.name for p in TOPICS.iterdir() if (p / 'meta.json').exists())
    if not args:
        raise SystemExit(__doc__)
    if args[0] == '--check':
        sys.exit(0 if all([build(k, True) for k in keys]) else 1)
    for k in (keys if args[0] == '--all' else args):
        build(k)
