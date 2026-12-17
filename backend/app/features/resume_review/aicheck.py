"""AI 글 검사 — 따로 누르는 점검. 점검 횟수를 쓰지 않고 요청 길에서 모델을 부르지 않는다(규칙·숫자만, 순수 함수).

대표 요청(2026-12-09): "AI가 쓴 글인지 아닌지 체크하는 프로세스도 만들어줘야한다".

무엇을 돌려주나.
  1. 문서 지표(signals) — 값 · 논문의 사람/AI 값 · 문턱을 넘었나. 근거:
     KatFishNet(ACL 2025, arXiv 2503.00032 §3.3 Table 2 / App. G) — 한국어 LLM 글은 쉼표를 더 많이·연결 어미 뒤에 쓴다.
       에세이: 쉼표가 든 문장 사람 26.31% / LLM 61.03%, 연결 어미 뒤 쉼표(쉼표 가운데) 사람 4.10% / LLM 19.83%.
     LREAD(arXiv 2601.19913 §5.2) — 사람 판정자에게 가르친 단서: 문장 첫 접속어 뒤 쉼표, 추상 명사 나열, 틀에 박힌 첫·끝 문장.
     burstiness — 문장 길이가 고르면 AI 쪽(자체 가정).
  2. 수준(level) — 문턱을 넘은 지표 수로 low/mid/high. 문장이 MIN_SENTENCES 보다 적으면 수준 없이 'short'.
  3. 문장 단서(findings) — 걸린 문장마다 하나: 칸·자리·인용(본문 그대로의 부분 문자열)·규칙·이유.

문턱은 `aicheck_thresholds.json`(보정 스크립트 `aicheck_calibrate` 가 쓴다)을 읽고, 없거나 깨졌으면 논문 값의 가운데로
물러선다. **판정이 아니라 참고 지표다** — 점수·확률·합격 같은 말을 쓰지 않는다. 글은 저장하지도 기록하지도 않는다.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.features.resume_review import checks

VERSION = "a1"
SECTIONS_READ = ("intro", "career", "project")   # 기술·학력 칸은 목록이라 문체를 보지 않는다
MIN_SENTENCES = checks.STYLE_MIN_SENTENCES       # 8 — 이보다 적으면 '판단하기에 짧아요'
SENT_MIN_CHARS = 12                              # 지표에 세는 문장의 최소 길이(style_signals 와 같다)
FINDINGS_MAX = 40
THRESHOLDS_PATH = Path(__file__).with_name("aicheck_thresholds.json")

LEVEL_TEXT = {"low": "적음", "mid": "조금 있음", "high": "강함"}
NOTE = "참고 지표예요 · 판정이 아니에요. 사람도 이렇게 쓰고, AI 로 쓴 글도 고치면 안 걸려요."
SOURCES = (
    "KatFishNet (ACL 2025, arXiv 2503.00032) — 한국어 LLM 글의 쉼표 사용",
    "LREAD (arXiv 2601.19913) — 사람 판정자가 쓰는 단서(문장 첫 접속어 뒤 쉼표 등)",
)


# ── 지표 정의(문턱의 물러설 값 = 논문 값의 가운데 / 자체 가정) ─────────────────

@dataclass(frozen=True)
class Signal:
    id: str
    label: str
    unit: str           # "pct" | "ratio"
    direction: str      # "ge" = 클수록 AI 쪽, "le" = 작을수록 AI 쪽
    fallback: float
    human: float | None  # 논문의 사람 값(없으면 None)
    ai: float | None
    source: str


SIGNALS: tuple[Signal, ...] = (
    Signal("comma_sentence_pct", "쉼표가 든 문장", "pct", "ge", round((26.31 + 61.03) / 2, 2), 26.31, 61.03,
           "KatFishNet Table 2 (에세이)"),
    Signal("clause_comma_pct", "연결 어미(~며, ~고) 뒤 쉼표", "pct", "ge", round((4.10 + 19.83) / 2, 2), 4.10, 19.83,
           "KatFishNet App. G (쉼표 가운데)"),
    Signal("connective_comma_pct", "문장 첫 접속어 뒤 쉼표('또한,')", "pct", "ge", 10.0, None, None,
           "LREAD §5.2 (수치 없음, 문턱은 자체 가정)"),
    Signal("nominal_stack_pct", "추상 명사(~성·~화·~력)가 몰린 문장", "pct", "ge", 15.0, None, None,
           "LREAD §5.2 (수치 없음, 문턱은 자체 가정)"),
    Signal("phrase_pct", "AI 상투어가 든 문장", "pct", "ge", 20.0, None, None,
           "자체 규칙(T0-AITONE-01), 문턱은 자체 가정"),
    Signal("sentence_len_cv", "문장 길이 고르기(변동계수)", "ratio", "le", 0.25, None, None,
           "burstiness (자체 가정)"),
)
SIGNAL_IDS = tuple(s.id for s in SIGNALS)
LEVEL_FALLBACK = {"mid_at": 2, "high_at": 3}


# ── 문장 단서(규칙) ────────────────────────────────────────

_CONNECTIVES = (r"또한|특히|이를\s?통해|이를\s?바탕으로|따라서|그\s?결과|이에\s?따라|아울러|나아가|더불어|무엇보다|"
                r"결과적으로|이처럼|이러한\s?경험을\s?통해|그리고|하지만|그러나|이후|뿐만\s?아니라|즉")
CONNECTIVE_COMMA = re.compile(rf"^(?:{_CONNECTIVES}),")
_CLAUSE_END = ("으며", "면서", "하여", "는데", "지만", "며", "고", "여", "서", "해")
# 어미처럼 끝나지만 명사인 낱말(끝 두 글자) — '문서, 코드' '광고, 마케팅' 같은 나열은 어미 뒤 쉼표가 아니다.
_CLAUSE_STOP = frozenset({"문서", "부서", "순서", "명서", "약서", "고서", "계서", "최고", "재고", "창고", "광고", "참고",
                          "보고", "이해", "참여", "피해", "견해", "영어", "단어", "국어", "언어"})
_HANGUL_COMMA = re.compile(r"([가-힣]+),")


def clause_commas(sent: str) -> list[str]:
    """연결 어미 뒤 쉼표 — 한글 낱말 끝의 어미(~며, ~고, ~여, ~서, ~면서, ~하여, ~해, ~으며, ~는데, ~지만) 바로 뒤.
    형태소 분석 없이 끝 글자로 본다(논문은 Kkma·Bareun) — 명사 나열을 줄이려고 흔한 명사 끝을 뺀다."""
    out = []
    for m in _HANGUL_COMMA.finditer(_bare(sent)):
        w = m.group(1)
        if len(w) >= 2 and w.endswith(_CLAUSE_END) and w[-2:] not in _CLAUSE_STOP:
            out.append(w + ",")
    return out
# 추상 명사 — ~성·~화·~력 으로 끝나는 2~6자 한글 낱말이 조사·공백·문장부호 앞에 올 때.
_NOMINAL = re.compile(r"[가-힣]{1,5}(?:성|화|력)(?=[을를이가은는의도과와에로및,.\s]|$)")
_NOMINAL_STOP = frozenset({"작성", "구성", "완성", "달성", "결성", "대화", "문화", "전화", "영화", "동화",
                           "인력", "전력", "협력", "노력", "경력", "학력", "이력", "실력"})
NOMINAL_MIN = 3
OPENER = re.compile(r"^(?:안녕하세요|저는\s[^.!?\n]{0,40}(?:개발자|엔지니어|인재)(?:입니다|로서|로)|"
                    r"[^.!?\n]{0,30}(?:열정을\s?가진|가치를\s?(?:중요하게|중시)하는|끊임없이\s?고민하는)\s?(?:개발자|엔지니어))")
CLOSER = re.compile(r"(?:성장하는|기여하는|발전하는|함께하는|신뢰받는)\s?(?:개발자|엔지니어|인재)가\s?되(?:겠|고자|기\s?위해|도록)|"
                    r"(?:기여하고|성장하고|함께하고)\s?싶습니다|(?:보탬|도움)이\s?되(?:겠|고자)")

# (id, 이름표, 이유, 고칠 방향) — 같은 문장에 여럿이 걸리면 앞의 것이 그 문장의 대표 규칙이다.
RULE_TEXT: dict[str, tuple[str, str, str]] = {
    **{name: ("AI 상투어", why, fix) for name, _rx, why, fix in checks._AITONE},
    "fluff": ("꾸밈말 몰림", "꾸미는 말이 한 문장에 몰려 있어 AI 글처럼 읽혀요.", "꾸밈말을 덜고 한 일과 결과를 남겨 보세요."),
    "opener": ("틀에 박힌 첫 문장", "'저는 ~하는 개발자입니다' 같은 첫 문장은 AI 자기소개에 아주 흔해요.",
               "가장 자신 있는 일 하나로 바로 시작해 보세요."),
    "closer": ("틀에 박힌 끝 문장", "'~하는 개발자가 되겠습니다' 같은 다짐 마무리는 AI 글의 전형이에요.",
               "다짐 대신 다음에 할 일이나 실제 결과로 끝내 보세요."),
    "clause_comma": ("연결 어미 뒤 쉼표", "'~하며,' '~하고,'처럼 연결 어미 뒤에 쉼표를 찍는 것은 AI 글에서 사람 글보다 약 다섯 배 많아요"
                     "(KatFishNet).", "쉼표를 빼거나 두 문장으로 나눠 보세요."),
    "nominal_stack": ("추상 명사 몰림", "'안정성·효율화·역량' 같은 추상 명사가 한 문장에 몰리면 AI 글처럼 읽혀요(LREAD).",
                      "추상 명사 하나를 실제로 한 일이나 숫자로 바꿔 보세요."),
}
RULE_ORDER = (*[name for name, *_ in checks._AITONE], "fluff", "opener", "closer", "clause_comma", "nominal_stack")
PHRASE_RULES = frozenset(RULE_ORDER) - {"comma_connective", "clause_comma", "nominal_stack"}


# ── 문장 나누기(자리 포함) ─────────────────────────────────

def sentence_spans(text: str) -> list[tuple[int, int]]:
    """줄마다, 줄 안에서는 마침표·물음표·느낌표 뒤 공백에서 나눈다. 앞뒤 공백·글머리표는 뺀 (start, end)."""
    out: list[tuple[int, int]] = []
    for pos, line in checks._lines(text):
        cuts = [0] + [m.end() for m in re.finditer(r"[.!?](?=\s|$)", line)] + [len(line)]
        for a, b in zip(cuts, cuts[1:]):
            s, e = pos + a, pos + b
            while s < e and (text[s].isspace() or text[s] in "-·•*▪◦●○"
                             or (text[s] == "o" and s + 1 < e and text[s + 1] == " ")):
                s += 1
            while e > s and text[e - 1].isspace():
                e -= 1
            if e > s:
                out.append((s, e))
    return out


def _bare(s: str) -> str:
    """괄호 속('(Java 21, Spring Boot 3)')은 기술 나열이지 문체가 아니다 — 쉼표를 셀 때 뺀다."""
    return re.sub(r"\([^()]*\)", "", s)


def nominals(sent: str) -> list[str]:
    return [w for w in _NOMINAL.findall(sent) if w not in _NOMINAL_STOP]


def sentence_cues(sent: str) -> list[tuple[str, str]]:
    """한 문장에 걸린 규칙과 걸린 낱말 — [(규칙 id, 걸린 글)], RULE_ORDER 순서."""
    hits: dict[str, str] = {}
    for name, rx, _why, _fix in checks._AITONE:
        if name == "comma_connective":
            m = CONNECTIVE_COMMA.search(sent)
        else:
            m = rx.search(sent)
        if m:
            hits[name] = m.group(0).strip()
    words = checks._FLUFF.findall(sent)
    if len(words) >= 3:
        hits["fluff"] = ", ".join(dict.fromkeys(words))
    m = OPENER.search(sent)
    if m:
        hits["opener"] = m.group(0).strip()[:40]
    m = CLOSER.search(sent)
    if m:
        hits["closer"] = m.group(0).strip()
    cc = clause_commas(sent)
    if cc:
        hits["clause_comma"] = cc[0]
    ns = nominals(sent)
    if len(ns) >= NOMINAL_MIN:
        hits["nominal_stack"] = ", ".join(dict.fromkeys(ns))
    return [(r, hits[r]) for r in RULE_ORDER if r in hits]


# ── 문서 지표 ──────────────────────────────────────────────

def _collect(sections: dict[str, str]) -> list[tuple[str, int, int, str]]:
    out = []
    for sec in SECTIONS_READ:
        text = sections.get(sec) or ""
        for s, e in sentence_spans(text):
            out.append((sec, s, e, text[s:e]))
    return out


def signal_values(sections: dict[str, str]) -> dict:
    """문서 지표 값(문턱 없이). 보정 스크립트도 이 함수를 그대로 쓴다 — 화면과 보정이 같은 숫자를 본다."""
    sents = [t for *_x, t in _collect(sections) if len(t) >= SENT_MIN_CHARS]
    n = len(sents)
    if n == 0:
        return {"n_sentences": 0}
    bare = [_bare(s) for s in sents]
    commas = sum(s.count(",") for s in bare)
    clause = sum(len(clause_commas(s)) for s in sents)
    cues = [dict(sentence_cues(s)) for s in sents]
    lens = [len(s) for s in sents]
    mean = sum(lens) / n
    cv = math.sqrt(sum((x - mean) ** 2 for x in lens) / n) / mean if mean else 0.0
    return {
        "n_sentences": n,
        "comma_sentence_pct": round(100 * sum("," in s for s in bare) / n, 1),
        "clause_comma_pct": round(100 * clause / commas, 1) if commas else 0.0,
        "connective_comma_pct": round(100 * sum("comma_connective" in c for c in cues) / n, 1),
        "nominal_stack_pct": round(100 * sum("nominal_stack" in c for c in cues) / n, 1),
        "phrase_pct": round(100 * sum(bool(PHRASE_RULES & c.keys()) for c in cues) / n, 1),
        "sentence_len_cv": round(cv, 3),
        "n_commas": commas,
    }


# ── 문턱 읽기 ──────────────────────────────────────────────

def _num(v) -> float | None:                                       # noqa: ANN001
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def parse_thresholds(raw) -> dict:                                  # noqa: ANN001
    """보정 파일 → 쓸 문턱. 칸마다 따로 검사하고, 빠지거나 깨진 칸은 논문 값으로 물러선다."""
    out = {"source": "paper", "date": None, "n_docs": None, "model": None,
           "signals": {s.id: {"threshold": s.fallback, "direction": s.direction, "use": True, "auroc": None}
                       for s in SIGNALS},
           "level": dict(LEVEL_FALLBACK)}
    if not isinstance(raw, dict):
        return out
    sigs = raw.get("signals") if isinstance(raw.get("signals"), dict) else {}
    took = 0
    for s in SIGNALS:
        r = sigs.get(s.id)
        if not isinstance(r, dict) or _num(r.get("threshold")) is None:
            continue
        d = r.get("direction") if r.get("direction") in ("ge", "le") else s.direction
        out["signals"][s.id] = {"threshold": _num(r["threshold"]), "direction": d,
                                "use": r.get("use") is not False, "auroc": _num(r.get("auroc"))}
        took += 1
    lv = raw.get("level") if isinstance(raw.get("level"), dict) else {}
    mid, high = _num(lv.get("mid_at")), _num(lv.get("high_at"))
    if mid is not None and high is not None and 1 <= mid <= high:
        out["level"] = {"mid_at": int(mid), "high_at": int(high)}
    if took:
        ds = raw.get("dataset") if isinstance(raw.get("dataset"), dict) else {}
        out.update(source="calibrated", date=raw.get("created_at") if isinstance(raw.get("created_at"), str) else None,
                   n_docs=int(ds["n_docs"]) if _num(ds.get("n_docs")) is not None else None,
                   model=raw.get("model") if isinstance(raw.get("model"), str) else None)
    return out


@lru_cache(maxsize=1)
def _load(path: str, mtime: float) -> dict:                         # noqa: ARG001 — mtime 은 캐시 열쇠
    try:
        return parse_thresholds(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return parse_thresholds(None)


def thresholds(path: Path | None = None) -> dict:
    p = path or THRESHOLDS_PATH
    try:
        mtime = p.stat().st_mtime
    except OSError:
        return parse_thresholds(None)
    return _load(str(p), mtime)


def hit(value: float, threshold: float, direction: str) -> bool:
    return value >= threshold if direction == "ge" else value <= threshold


def level_of(n_hits: int, level: dict) -> str:
    return "high" if n_hits >= level["high_at"] else "mid" if n_hits >= level["mid_at"] else "low"


# ── 문장 단서 → findings ───────────────────────────────────

def findings(sections: dict[str, str], limit: int = FINDINGS_MAX) -> list[dict]:
    out: list[dict] = []
    for sec, s, e, sent in _collect(sections):
        cues = sentence_cues(sent)
        if not cues:
            continue
        rule, matched = cues[0]
        label, why, fix = RULE_TEXT[rule]
        out.append({"section": sec, "span_start": s, "span_end": e, "quote": sent, "rule": rule,
                    "cues": [c for c, _ in cues], "label": label, "matched": matched[:60],
                    "reason": why, "hint": fix})
        if len(out) >= limit:
            break
    return out


def check(sections: dict[str, str], th: dict | None = None) -> dict:
    """AI 글 검사 한 번. sections 는 다섯 칸(없는 칸은 빈 글). 글은 돌려주는 인용 말고는 담지 않는다."""
    secs = {k: checks.clean(sections.get(k)) for k in checks.SECTIONS}
    th = th or thresholds()
    vals = signal_values(secs)
    n = vals["n_sentences"]
    enough = n >= MIN_SENTENCES
    rows = []
    for s in SIGNALS:
        conf = th["signals"][s.id]
        v = vals.get(s.id)
        is_hit = enough and v is not None and conf["use"] and hit(v, conf["threshold"], conf["direction"])
        if s.id == "clause_comma_pct" and vals.get("n_commas", 0) < 3:   # 쉼표가 둘 이하면 비율이 의미 없다
            is_hit = False
        rows.append({"id": s.id, "label": s.label, "unit": s.unit, "value": v if enough else None,
                     "threshold": conf["threshold"], "direction": conf["direction"], "used": conf["use"],
                     "hit": bool(is_hit), "ref": {"human": s.human, "ai": s.ai, "source": s.source}})
    n_hits = sum(r["hit"] for r in rows)
    level = level_of(n_hits, th["level"]) if enough else None
    return {
        "ver": VERSION,
        "enough": enough, "n_sentences": n, "min_sentences": MIN_SENTENCES,
        "level": level, "level_text": LEVEL_TEXT[level] if level else "판단하기에 짧아요",
        "n_hits": n_hits, "signals": rows,
        "findings": findings(secs),
        "calibration": {k: th[k] for k in ("source", "date", "n_docs")},
        "note": NOTE, "sources": list(SOURCES),
    }
