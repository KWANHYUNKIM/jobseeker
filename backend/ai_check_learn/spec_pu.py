"""독취사 스펙 → '서류를 붙었다고 글을 쓴 사람들과 얼마나 닮았나' 모형(PU 학습). 합격 가능성이 아니다.

자료(career_spec, 독취사에서 모은 자기 보고 글):
  P  서류·필기·합격 단계 글(붙었다고 쓴 사람)            — 학습의 양성
  U  스펙평가 게시판 '평가요청'(결과를 모르는 지원자들)    — 학습의 '모름'(지원자 모집단 표본)
  N  서류탈락 글                                            — 학습에 쓰지 않고 평가에만 쓴다(잠가 둔다)
  단계를 모르는 글은 어느 쪽에도 넣지 않는다.

방법(_meetings/dokchi-ml/research-brief.md): Elkan & Noto(2008)식 P 대 U 로지스틱 회귀 — 순위만 쓰고 확률로 보정하지 않는다.
  · 같은 사람이 여러 회사 글을 올리면(스펙이 똑같다) 학습·시험에 갈라 들어가 점수가 부푼다 → 스펙 지문으로 묶어 나눈다.
  · 학점은 만점 대비 비율(만점을 모르면 4.5 로 보고 '만점 모름' 표시), 빈 값은 0 + '모름' 표시.
  · 직군 × 채용 형태(같은 자리 싸움)와 회사 종류를 맥락 특징으로 넣고, 결과도 그 묶음별로 따로 잰다.
평가: 시험 쪽 P 대 N 의 AUC(부트스트랩 95% 구간) — 학점·토익·자격증 수 한 가지만 쓴 기준선과 견준다. 연도로도 한 번 나눈다.

실행: python -m ai_check_learn.spec_pu        → var/ai_check_learn/spec_pu/{model.json, report.md}
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[1] / "var" / "ai_check_learn" / "spec_pu"
P_STAGES = ("서류", "필기", "합격")
N_STAGE = "서류탈락"
U_STAGE = "평가요청"
FOLDS = 5
L2 = 1.0
TOP_CERTS = 15
BOOT = 1000
SEED = 20261222
SPEAKING = {"il": 1, "im1": 2, "im2": 3, "im3": 4, "ih": 5, "al": 6, "am": 5, "lv5": 2, "lv6": 4, "lv7": 5, "lv8": 6,
            "레벨5": 2, "레벨6": 4, "레벨7": 5, "레벨8": 6}


def label(stage: str | None) -> str | None:
    if stage in P_STAGES:
        return "P"
    if stage == N_STAGE:
        return "N"
    if stage == U_STAGE:
        return "U"
    return None


def fingerprint(r: dict) -> str:
    """같은 사람(같은 스펙)의 여러 글을 한 묶음으로 — 학습·시험에 갈라 넣지 않으려고."""
    key = (r.get("gpa"), r.get("toeic"), tuple(sorted(r.get("certs") or [])), r.get("school_type"), r.get("major"))
    return hashlib.sha1(repr(key).encode("utf-8")).hexdigest()[:12]


def speaking_level(s: str | None) -> float | None:
    if not s:
        return None
    k = re.sub(r"[\s.]", "", s).lower()
    v = SPEAKING.get(k)
    return v / 6 if v else None


def group_of(r: dict) -> str:
    return f"{r.get('job_family') or '직군 모름'}|{r.get('hire_type') or '형태 모름'}"


class Featurizer:
    """학습 자료에서 자격증·학교·회사 종류·묶음 목록을 정해 두고, 같은 순서로 수를 만든다."""

    def __init__(self, rows: list[dict], *, context: bool = False, flags: bool = True):
        self.context, self.flags = context, flags
        self.certs = [c for c, _ in Counter(c for r in rows for c in (r.get("certs") or [])).most_common(TOP_CERTS)]
        self.schools = sorted({r["school_type"] for r in rows if r.get("school_type")})
        self.ctypes = sorted({r["company_type"] for r in rows if r.get("company_type")})
        groups = Counter(group_of(r) for r in rows)
        self.groups = sorted(g for g, n in groups.items() if n >= 20)
        if not context:
            self.ctypes, self.groups = [], []
        # 빈 값 표시를 빼면 빈 값은 학습 자료의 평균으로 채운다 — '글 양식(칸을 다 채웠나)'이 아니라 스펙 값만 보게
        self.fill = {"gpa": _mean(r.get("gpa") for r in rows), "toeic": _mean(r.get("toeic") for r in rows),
                     "sp": _mean(speaking_level(r.get("speaking")) for r in rows)}
        self.names = (["학점비율"] + (["학점없음", "만점모름"] if flags else []) + ["토익"] + (["토익없음"] if flags else [])
                      + ["말하기"] + (["말하기없음"] if flags else []) + ["자격증수"]
                      + [f"자격:{c}" for c in self.certs] + [f"학교:{s}" for s in self.schools] + (["학교없음"] if flags else []) + ["국립"]
                      + [f"{k}:{v}" for k in ("인턴", "어학연수", "대외활동", "아르바이트") for v in (("예", "아니오") if flags else ("예",))]
                      + [f"회사:{c}" for c in self.ctypes] + [f"묶음:{g}" for g in self.groups])

    def row(self, r: dict) -> list[float]:
        gpa = float(r["gpa"]) if r.get("gpa") is not None else None
        gmax = float(r["gpa_max"]) if r.get("gpa_max") else None
        toeic = int(r["toeic"]) if r.get("toeic") is not None else None
        sp = speaking_level(r.get("speaking"))
        certs = set(r.get("certs") or [])
        f = self.flags
        g = gpa if gpa else (None if f else self.fill["gpa"])
        t = toeic if toeic else (None if f else self.fill["toeic"])
        s = sp if sp else (None if f else self.fill["sp"])
        x = [min(1.0, g / (gmax or 4.5)) if g else 0.0] + ([0.0 if gpa else 1.0, 0.0 if gmax else 1.0] if f else [])
        x += [t / 990 if t else 0.0] + ([0.0 if toeic else 1.0] if f else [])
        x += [s or 0.0] + ([0.0 if sp else 1.0] if f else []) + [math.log1p(len(certs)) / math.log1p(8)]
        x += [1.0 if c in certs else 0.0 for c in self.certs]
        x += [1.0 if r.get("school_type") == s_ else 0.0 for s_ in self.schools] + ([0.0 if r.get("school_type") else 1.0] if f else [])
        x += [1.0 if r.get("national") else 0.0]
        for k in ("intern", "abroad", "activities", "parttime"):
            x += [1.0 if r.get(k) is True else 0.0] + ([1.0 if r.get(k) is False else 0.0] if f else [])
        x += [1.0 if r.get("company_type") == c else 0.0 for c in self.ctypes]
        x += [1.0 if group_of(r) == g else 0.0 for g in self.groups]
        return x

    def matrix(self, rows: list[dict]) -> np.ndarray:
        return np.array([self.row(r) for r in rows], dtype=float)


def _mean(vals) -> float | None:
    xs = [float(v) for v in vals if v is not None]
    return sum(xs) / len(xs) if xs else None


def fit_logistic(X: np.ndarray, y: np.ndarray, l2: float = L2, iters: int = 50) -> np.ndarray:
    """L2 로지스틱 회귀(뉴턴법, 절편은 벌점 없음). 특징이 수십 개라 직접 푼다. 양성·음성 수를 같은 무게로 맞춘다."""
    Xb = np.hstack([np.ones((len(X), 1)), X])
    pos = y.sum()
    w_s = np.where(y == 1, len(y) / (2 * max(pos, 1)), len(y) / (2 * max(len(y) - pos, 1)))
    w = np.zeros(Xb.shape[1])
    reg = np.full(Xb.shape[1], l2)
    reg[0] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
        g = Xb.T @ (w_s * (p - y)) + reg * w
        H = (Xb * (w_s * p * (1 - p))[:, None]).T @ Xb + np.diag(reg) + 1e-9 * np.eye(len(w))
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def score(X: np.ndarray, w: np.ndarray) -> np.ndarray:
    return np.hstack([np.ones((len(X), 1)), X]) @ w


def auc(pos: np.ndarray, neg: np.ndarray) -> float | None:
    """양성 점수가 음성 점수보다 클 확률(같으면 절반) — 순위만 본다."""
    if len(pos) == 0 or len(neg) == 0:
        return None
    allv = np.concatenate([pos, neg])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    ranks[order] = np.arange(1, len(allv) + 1)
    for v in np.unique(allv):                       # 같은 점수는 평균 순위
        m = allv == v
        if m.sum() > 1:
            ranks[m] = ranks[m].mean()
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def auc_ci(pos: np.ndarray, neg: np.ndarray, n: int = BOOT, seed: int = SEED) -> tuple[float | None, float | None, float | None]:
    a = auc(pos, neg)
    if a is None:
        return None, None, None
    rng = np.random.default_rng(seed)
    boots = [auc(rng.choice(pos, len(pos)), rng.choice(neg, len(neg))) for _ in range(n)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return a, float(lo), float(hi)


def folds_by_group(keys: list[str], k: int = FOLDS, seed: int = SEED) -> np.ndarray:
    """같은 지문은 같은 접기에 — 지문마다 해시로 접기를 정한다(실행마다 같다)."""
    return np.array([int(hashlib.sha1(f"{seed}:{g}".encode()).hexdigest(), 16) % k for g in keys])


def evaluate(rows: list[dict], **fz_kw) -> dict:
    """접기마다: 학습 접기의 P·U 로 배우고, 시험 접기의 P 대 N 순위를 잰다(N 은 학습에 쓰지 않는다)."""
    labels = np.array([label(r.get("stage")) for r in rows])
    fold = folds_by_group([fingerprint(r) for r in rows])
    oof = np.full(len(rows), np.nan)
    c_est = []
    for f in range(FOLDS):
        train = [i for i in range(len(rows)) if fold[i] != f and labels[i] in ("P", "U")]
        test = [i for i in range(len(rows)) if fold[i] == f]
        fz = Featurizer([rows[i] for i in train], **fz_kw)
        w = fit_logistic(fz.matrix([rows[i] for i in train]), np.array([1.0 if labels[i] == "P" else 0.0 for i in train]))
        s = score(fz.matrix([rows[i] for i in test]), w)
        oof[test] = s
        held_p = [s[j] for j, i in enumerate(test) if labels[i] == "P"]
        if held_p:
            c_est.append(float(np.mean(1 / (1 + np.exp(-np.array(held_p))))))
    P = labels == "P"
    N = labels == "N"
    base = {
        "학점만": np.array([float(r["gpa"]) / 4.5 if r.get("gpa") is not None else -1 for r in rows]),
        "토익만": np.array([int(r["toeic"]) if r.get("toeic") is not None else -1 for r in rows], dtype=float),
        "자격증수만": np.array([len(r.get("certs") or []) for r in rows], dtype=float),
    }
    out = {"모형": dict(zip(("auc", "lo", "hi"), auc_ci(oof[P], oof[N]))),
           "기준선": {k: dict(zip(("auc", "lo", "hi"), auc_ci(v[P], v[N]))) for k, v in base.items()},
           "PU_c": float(np.mean(c_est)) if c_est else None}
    by = {}
    for key, getter in (("직군", lambda r: r.get("job_family") or "직군 모름"), ("회사 종류", lambda r: r.get("company_type") or "모름"),
                        ("채용 형태", lambda r: r.get("hire_type") or "형태 모름")):
        sub = {}
        for v in sorted({getter(r) for r in rows}):
            m = np.array([getter(r) == v for r in rows])
            n_n = int((m & N).sum())
            if n_n >= 15:
                a, lo, hi = auc_ci(oof[m & P], oof[m & N], n=300)
                sub[v] = {"auc": a, "lo": lo, "hi": hi, "P": int((m & P).sum()), "N": n_n}
            else:
                sub[v] = {"auc": None, "P": int((m & P).sum()), "N": n_n, "note": "탈락 글 15건 미만 — 판단 불가"}
        by[key] = sub
    out["묶음별"] = by
    return out


def time_split(rows: list[dict], cut: int = 2020) -> dict:
    """옛 글(cut 년 이하)로 배우고 그 뒤 글로 잰다 — 시간이 지나도 버티는지."""
    labels = [label(r.get("stage")) for r in rows]
    tr = [r for r, l in zip(rows, labels) if (r.get("year") or 0) <= cut and l in ("P", "U") and r.get("year")]
    te = [(r, l) for r, l in zip(rows, labels) if (r.get("year") or 0) > cut and l in ("P", "N")]
    if not tr or not te:
        return {"auc": None, "note": "연도가 있는 글이 모자라요"}
    fz = Featurizer(tr)
    w = fit_logistic(fz.matrix(tr), np.array([1.0 if label(r.get("stage")) == "P" else 0.0 for r in tr]))
    s = score(fz.matrix([r for r, _ in te]), w)
    pos = np.array([v for v, (_, l) in zip(s, te) if l == "P"])
    neg = np.array([v for v, (_, l) in zip(s, te) if l == "N"])
    a, lo, hi = auc_ci(pos, neg, n=300)
    return {"auc": a, "lo": lo, "hi": hi, "train": len(tr), "P": len(pos), "N": len(neg), "cut": cut}


def train_final(rows: list[dict]) -> dict:
    labels = [label(r.get("stage")) for r in rows]
    tr = [r for r, l in zip(rows, labels) if l in ("P", "U")]
    fz = Featurizer(tr)
    w = fit_logistic(fz.matrix(tr), np.array([1.0 if label(r.get("stage")) == "P" else 0.0 for r in tr]))
    return {"names": fz.names, "weights": [float(v) for v in w], "certs": fz.certs, "schools": fz.schools,
            "ctypes": fz.ctypes, "groups": fz.groups, "n_train": len(tr)}


def load_rows() -> list[dict]:
    from app.db.session import fetch_all
    return [dict(r) for r in fetch_all("SELECT article, stage, year, company_type, job_family, hire_type, school_type, national, "
                                       "major, gpa, gpa_max, toeic, speaking, certs, intern, abroad, activities, parttime "
                                       "FROM career_spec WHERE source = 'dokchi'")]   # 잡코리아는 합격 글뿐이라 출처를 배운다 — 따로 잔다


def _fmt(m: dict) -> str:
    return "—" if m.get("auc") is None else f"{m['auc']:.3f} ({m['lo']:.3f}~{m['hi']:.3f})"


def report(rows: list[dict], ev: dict, ts: dict, model: dict, ab: dict) -> str:
    lab = Counter(label(r.get("stage")) or "모름" for r in rows)
    top = sorted(zip(model["names"], model["weights"][1:]), key=lambda t: -abs(t[1]))[:12]
    lines = [f"# 독취사 스펙 모형 평가 ({dt.date.today().isoformat()})", "",
             "모형이 재는 것: **서류를 붙었다고 글을 쓴 사람들과 스펙이 얼마나 닮았나**(합격 가능성이 아니다).", "",
             f"- 자료 {len(rows):,}건 — 붙음 {lab['P']:,} · 평가요청(결과 모름) {lab['U']:,} · 서류탈락 {lab['N']:,} · 단계 모름 {lab['모름']:,}(안 씀)",
             f"- 학습은 붙음 대 평가요청, 평가는 시험 쪽 붙음 대 서류탈락(탈락 글은 학습에 안 씀). 같은 스펙 글은 같은 쪽에({FOLDS}접기).", "",
             "## 순위 맞히는 힘(AUC, 0.5 = 동전 던지기, 괄호는 95% 구간)", "",
             "| 방법 | AUC |", "|---|---|", f"| **모형** | **{_fmt(ev['모형'])}** |"]
    lines += [f"| {k} | {_fmt(v)} |" for k, v in ev["기준선"].items()]
    lines += ["", "빼 가며 재기 — 모형이 스펙을 보는지, 글의 분류·양식을 보는지:", "", "| 모형 | AUC |", "|---|---|"]
    lines += [f"| {k} | {_fmt(v)}{' · ' + str(v['n']) + '건(탈락 ' + str(v['N']) + ')' if 'n' in v else ''} |" for k, v in ab.items()]
    lines += ["", f"시간으로 나눠도: {ts.get('cut')}년까지로 배워 그 뒤 글을 재면 {_fmt(ts)} (붙음 {ts.get('P')}, 탈락 {ts.get('N')})", ""]
    for key, sub in ev["묶음별"].items():
        lines += [f"## {key}별", "", "| 묶음 | 붙음 | 탈락 | AUC |", "|---|---|---|---|"]
        lines += [f"| {k} | {v['P']} | {v['N']} | {_fmt(v) if v.get('auc') is not None else v.get('note')} |" for k, v in sub.items()]
        lines.append("")
    lines += ["## 가장 크게 작용한 특징(전체 자료로 다시 배운 모형)", "", "| 특징 | 무게 |", "|---|---|"]
    lines += [f"| {n} | {w:+.2f} |" for n, w in top]
    lines += ["", "## 한계", "",
              "- 붙은 사람이 글을 더 많이 쓴다(자기 보고·생존 편향). 평가요청 글도 실제 지원자 전체와 같지 않다.",
              f"- 서류탈락 글이 {lab['N']}건뿐이라 구간이 넓고, 탈락 글이 15건 안 되는 묶음은 판단하지 않았다.",
              "- 학점 만점이 적힌 글이 아직 없어 학점은 4.5 만점으로 봤다(수집기가 이제 만점을 함께 저장한다).",
              "- 사용자에게는 확률·%·합격/불합격 단정·전체 순위로 보여 주지 않는다."]
    return "\n".join(lines) + "\n"


# 맥락(회사 종류·직군 묶음)을 넣으면 오히려 떨어졌다(0.675 → 빼면 0.701, 2026-12-22) — 글이 어느 게시판·분류에 있나를 배웠다. 기본은 뺀다.
ABLATIONS = {"맥락 넣음": {"context": True}, "기본(맥락 뺀)": {}, "스펙 값만(맥락·빈 값 표시 뺀)": {"context": False, "flags": False}}


def ablations(rows: list[dict]) -> dict:
    """모형이 스펙을 보는지 '글 종류·양식'을 보는지 — 맥락과 빈 값 표시를 빼 가며 재고, 학점·토익이 다 있는 글만으로도 잰다."""
    out = {name: evaluate(rows, **kw)["모형"] for name, kw in ABLATIONS.items()}
    full = [r for r in rows if r.get("gpa") is not None and r.get("toeic") is not None]
    out["학점·토익 다 있는 글만, 스펙 값만"] = evaluate(full, context=False, flags=False)["모형"] | {
        "n": len(full), "N": sum(1 for r in full if label(r.get("stage")) == "N")}
    return out


DIFF_MIN_P, DIFF_MIN_N = 30, 10
DIFF_FEATURES = (
    ("학점(만점 대비)", lambda r: float(r["gpa"]) / float(r.get("gpa_max") or 4.5) if r.get("gpa") is not None else None, "avg"),
    ("토익", lambda r: int(r["toeic"]) if r.get("toeic") is not None else None, "avg"),
    ("자격증 수", lambda r: len(r.get("certs") or []), "avg"),
    ("말하기 점수 있음", lambda r: 1.0 if r.get("speaking") else 0.0, "share"),
    ("인턴 경험", lambda r: None if r.get("intern") is None else float(r["intern"]), "share"),
    ("대외활동", lambda r: None if r.get("activities") is None else float(r["activities"]), "share"),
    ("어학연수", lambda r: None if r.get("abroad") is None else float(r["abroad"]), "share"),
)


def differences(rows: list[dict]) -> list[dict]:
    """같은 자리 싸움(직군 × 채용 형태) 안에서만 붙은 글과 떨어진 글의 스펙을 견준다 — 다른 자리끼리 섞지 않는다.
    채용 형태만 같은 묶음(직군 전체)도 따로 낸다. 두 쪽 모두 값이 5건 이상인 특징만 적는다."""
    cells: dict[str, list[dict]] = {}
    for r in rows:
        lab = label(r.get("stage"))
        if lab not in ("P", "N"):
            continue
        cells.setdefault(group_of(r), []).append(r)
        cells.setdefault(f"직군 전체|{r.get('hire_type') or '형태 모름'}", []).append(r)
    out = []
    for cell, rs in sorted(cells.items()):
        P = [r for r in rs if label(r.get("stage")) == "P"]
        N = [r for r in rs if label(r.get("stage")) == "N"]
        if len(P) < DIFF_MIN_P or len(N) < DIFF_MIN_N or cell.startswith("직군 모름") or cell.endswith("형태 모름"):
            continue
        feats = []
        for name, get, kind in DIFF_FEATURES:
            pv = [v for v in map(get, P) if v is not None]
            nv = [v for v in map(get, N) if v is not None]
            if len(pv) >= 5 and len(nv) >= 5:
                feats.append({"특징": name, "kind": kind, "붙음": sum(pv) / len(pv), "탈락": sum(nv) / len(nv), "n": (len(pv), len(nv))})
        out.append({"묶음": cell, "P": len(P), "N": len(N), "특징": feats})
    return out


def _val(v: float, kind: str, name: str) -> str:
    if kind == "share":
        return f"10명 중 {v * 10:.1f}명"
    return f"{v:.0f}" if name == "토익" else f"{v:.2f}"


def history_line(rows: list[dict], ev: dict, ab: dict) -> dict:
    lab = Counter(label(r.get("stage")) for r in rows)
    return {"at": dt.datetime.now().isoformat(timespec="seconds"), "n": len(rows), "P": lab["P"], "U": lab["U"], "N": lab["N"],
            "auc": ev["모형"]["auc"], "lo": ev["모형"]["lo"], "hi": ev["모형"]["hi"],
            "spec_only": ab.get("스펙 값만(맥락·빈 값 표시 뺀)", {}).get("auc")}


def main() -> None:
    rows = load_rows()
    ab = ablations(rows)
    ev = evaluate(rows)
    ts = time_split(rows)
    model = train_final(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(history_line(rows, ev, ab), ensure_ascii=False) + "\n")
    (OUT / "model.json").write_text(json.dumps({"trained_at": dt.datetime.now().isoformat(timespec="seconds"), "eval": ev,
                                                "time_split": ts, "ablations": ab, **model}, ensure_ascii=False, indent=1), "utf-8")
    md = report(rows, ev, ts, model, ab)
    hist = [json.loads(ln) for ln in (OUT / "history.jsonl").read_text("utf-8").splitlines() if ln.strip()][-8:]
    md += "\n## 학습 기록(최근 8회)\n\n| 시각 | 자료 | 붙음 | 탈락 | AUC | 스펙 값만 |\n|---|---|---|---|---|---|\n"
    md += "".join(f"| {h['at']} | {h['n']:,} | {h['P']:,} | {h['N']} | {h['auc']:.3f} ({h['lo']:.3f}~{h['hi']:.3f}) | "
                  f"{h['spec_only']:.3f} |\n" for h in hist if h.get("auc") is not None)
    md += "\n## 같은 자리 싸움 안에서 붙은 글과 떨어진 글의 차이(직군 × 채용 형태, 붙음 30·탈락 10건 이상만)\n"
    for d in differences(rows):
        md += f"\n### {d['묶음'].replace('|', ' · ')} (붙음 {d['P']}, 탈락 {d['N']})\n\n| 특징 | 붙은 글 | 떨어진 글 | 값이 있는 글 |\n|---|---|---|---|\n"
        md += "".join(f"| {f['특징']} | {_val(f['붙음'], f['kind'], f['특징'])} | {_val(f['탈락'], f['kind'], f['특징'])} | {f['n'][0]}·{f['n'][1]} |\n"
                      for f in d["특징"])
    (OUT / "report.md").write_text(md, "utf-8")
    sys.stdout.write(md)


LOOP_EVERY_S = 6 * 3600


def changed_since_last(rows: list[dict]) -> bool:
    """마지막 학습 때와 자료 수·붙음·탈락·평가요청 수가 같으면 다시 배울 것이 없다."""
    path = OUT / "history.jsonl"
    lines = [ln for ln in path.read_text("utf-8").splitlines() if ln.strip()] if path.exists() else []
    if not lines:
        return True
    last = json.loads(lines[-1])
    lab = Counter(label(r.get("stage")) for r in rows)
    return (last.get("n"), last.get("P"), last.get("U"), last.get("N")) != (len(rows), lab["P"], lab["U"], lab["N"])


def loop() -> None:
    """예약 작업용 — 6시간마다 독취사 자료가 늘었는지 보고, 늘었을 때만 다시 배우고 기록한다."""
    import time
    while True:
        try:
            if changed_since_last(load_rows()):
                main()
            else:
                print(f"[spec_pu] {dt.datetime.now():%m-%d %H:%M} 새 자료 없음 — 건너뜀", flush=True)
        except Exception as e:  # noqa: BLE001 — DB 가 잠깐 내려가도 다음 회차는 돈다
            print(f"[spec_pu] 실패: {type(e).__name__}: {e}", flush=True)
        time.sleep(LOOP_EVERY_S)


if __name__ == "__main__":
    loop() if sys.argv[1:] == ["loop"] else main()
