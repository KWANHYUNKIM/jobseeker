"""화면 검사(무인 루프용) — node 를 직접 못 부르는 루프가 python 으로 부른다.

    python algo-engine/check_screen.py <key>     # 뷰어(5173)가 떠 있어야 한다. 스크린샷: algo-engine/state/shots/<key>_w*.png
"""
import pathlib, socket, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent
key = sys.argv[1]
def up() -> bool:  # 개발 서버가 IPv6(::1)에만 떠 있을 수 있어 localhost 로 둘 다 본다
    try:
        socket.create_connection(('localhost', 5173), timeout=1).close(); return True
    except OSError:
        return False
if not up():
    print('뷰어(5173)가 꺼져 있다 — 화면 검사를 건너뛴다(LOG.md 에 적는다).'); sys.exit(0)
shots = ROOT / 'state' / 'shots'; shots.mkdir(parents=True, exist_ok=True)
r = subprocess.run(['node', str(ROOT / 'tools' / 'screen.mjs'), key, str(shots)], capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout.strip() or r.stderr[-800:])
print('스크린샷:', *sorted(str(p) for p in shots.glob(f'{key}_w*.png')), sep='\n  ')
sys.exit(r.returncode)
