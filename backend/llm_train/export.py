"""학습한 어댑터 → Ollama 모델. 학습용 환경에서 돈다(앱 코드를 불러오지 않는다).

    <학습용 python> backend/llm_train/export.py --adapter <어댑터 폴더> --base <Qwen3 폴더> --llama <llama.cpp 소스> --bin <llama.cpp 실행 파일 폴더> --name jobseeker-review:v1

합치기(train.py --merge) → GGUF f16(convert_hf_to_gguf.py) → Q4_K_M(llama-quantize, 운영 qwen3:14b 와 같은 양자화) → ollama create.
윤도우 Ollama 는 들여올 때 양자화를 못 한다(GGUF 는 안 되고, safetensors int4 는 MLX 가 있어야 한다) — 그래서 줄이기는 llama.cpp 가 한다.
대화 틀은 운영 모델(qwen3:14b)의 TEMPLATE 을 그대로 쓴다 — 같은 Qwen3 틀이라야 학습한 입력과 서비스가 보내는 입력이 같다.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> str:
    print("[export] " + " ".join(cmd), flush=True)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise SystemExit(f"[export] 실패({p.returncode}): {p.stderr.strip()[-800:]}")
    return p.stdout


def main(a: argparse.Namespace) -> None:
    adapter = Path(a.adapter)
    merged = adapter / "merged"
    if not merged.exists():
        run([sys.executable, str(Path(__file__).with_name("train.py")), "--merge", "--base", a.base, "--out", str(adapter)])
    f16 = adapter / "model-f16.gguf"
    if not f16.exists():
        run([sys.executable, str(Path(a.llama) / "convert_hf_to_gguf.py"), str(merged), "--outtype", "f16", "--outfile", str(f16)])
    quant = adapter / f"model-{a.quant}.gguf"
    if not quant.exists():
        run([str(Path(a.bin) / "llama-quantize.exe"), str(f16), str(quant), a.quant])
    base_file = run(["ollama", "show", a.template_from, "--modelfile"])
    keep = [ln for ln in base_file.splitlines() if not ln.startswith(("FROM ", "#"))]
    modelfile = adapter / "Modelfile"
    modelfile.write_text(f"FROM {quant.resolve()}\n" + "\n".join(keep) + "\n", "utf-8")
    run(["ollama", "create", a.name, "-f", str(modelfile)])
    print(f"[export] {a.name} ready", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--llama", required=True)
    ap.add_argument("--bin", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--quant", default="Q4_K_M")
    ap.add_argument("--template-from", dest="template_from", default="qwen3:14b")
    main(ap.parse_args())
