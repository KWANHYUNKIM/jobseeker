"""4비트 LoRA 후학습 — 학습용 환경(torch · peft · trl)에서 돈다. 앱 코드를 불러오지 않는다.

    <학습용 python> backend/llm_train/train.py --base <Qwen3 폴더> --data backend/var/llm_train/sft.jsonl --out <어댑터 폴더>
    <학습용 python> backend/llm_train/train.py --merge --base <Qwen3 폴더> --out <어댑터 폴더>   # → <어댑터 폴더>/merged

입력 글은 Ollama 의 qwen3 틀이 think=False 일 때 만드는 글과 글자까지 같게 직접 만든다(ollama_prompt) —
HF 틀의 enable_thinking=False 는 사용자 글 끝의 ' /no_think' 를 넣지 않아 서비스 입력과 어긋난다.
손실은 답(assistant) 부분에서만 센다(prompt-completion 형식).
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def ollama_prompt(system: str, user: str) -> str:
    return (f"<|im_start|>system\n\n{system}<|im_end|>\n<|im_start|>user\n{user} /no_think<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


def keep_clean_share(rows: list[dict], share: float, seed: int) -> list[dict]:
    planted = [r for r in rows if r["meta"].get("planted")]
    clean = [r for r in rows if not r["meta"].get("planted")]
    room = int(len(planted) * share / (1 - share)) if share < 1 else len(clean)
    random.Random(seed).shuffle(clean)
    return planted + clean[:room]


def load_rows(path: Path, tok, holdout: float, seed: int, clean_share: float = 1.0):  # noqa: ANN001
    rows = keep_clean_share([json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()], clean_share, seed)
    data = []
    for r in rows:
        prompt = ollama_prompt(r["messages"][0]["content"], r["messages"][1]["content"])
        data.append({"prompt": prompt, "completion": r["messages"][2]["content"] + "<|im_end|>",
                     "resume": r["meta"]["resume"]})
    resumes = sorted({d["resume"] for d in data})
    random.Random(seed).shuffle(resumes)
    val_ids = set(resumes[: max(1, int(len(resumes) * holdout))])
    train = [{"prompt": d["prompt"], "completion": d["completion"]} for d in data if d["resume"] not in val_ids]
    val = [{"prompt": d["prompt"], "completion": d["completion"]} for d in data if d["resume"] in val_ids]
    return train, val


def train(a: argparse.Namespace) -> None:
    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    tok = AutoTokenizer.from_pretrained(a.base)
    tr, va = load_rows(Path(a.data), tok, a.holdout, a.seed, a.clean_share)
    print(f"[train] train={len(tr)} val={len(va)}", flush=True)
    model = AutoModelForCausalLM.from_pretrained(
        a.base, dtype=torch.bfloat16, use_kernels=False,
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                               bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True))
    cfg = SFTConfig(output_dir=a.out, num_train_epochs=a.epochs, per_device_train_batch_size=1,
                    gradient_accumulation_steps=a.accum, learning_rate=a.lr, lr_scheduler_type="cosine",
                    warmup_steps=0.05, logging_steps=5, eval_strategy="epoch", save_strategy="epoch",
                    save_total_limit=2, bf16=True, gradient_checkpointing=True, max_length=a.max_len,
                    completion_only_loss=True, report_to=[], seed=a.seed)
    lora = LoraConfig(r=a.rank, lora_alpha=a.rank * 2, lora_dropout=0.05, task_type="CAUSAL_LM",
                      target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])
    trainer = SFTTrainer(model=model, args=cfg, train_dataset=Dataset.from_list(tr),
                         eval_dataset=Dataset.from_list(va) if va else None, processing_class=tok, peft_config=lora)
    trainer.train()
    trainer.save_model(a.out)
    tok.save_pretrained(a.out)
    Path(a.out, "train_report.json").write_text(json.dumps({"train": len(tr), "val": len(va), "log": trainer.state.log_history},
                                                           ensure_ascii=False, indent=1), "utf-8")


def merge(a: argparse.Namespace) -> None:
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    base = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, use_kernels=False)
    merged = PeftModel.from_pretrained(base, a.out).merge_and_unload()
    dst = Path(a.out, "merged")
    merged.save_pretrained(dst, safe_serialization=True)
    AutoTokenizer.from_pretrained(a.base).save_pretrained(dst)
    print(f"[merge] {dst}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--data", default="backend/var/llm_train/sft.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--max-len", dest="max_len", type=int, default=4096)
    ap.add_argument("--holdout", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--clean-share", dest="clean_share", type=float, default=0.3)
    args = ap.parse_args()
    merge(args) if args.merge else train(args)
