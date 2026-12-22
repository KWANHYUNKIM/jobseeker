"""지원서 폼 채우기 — 사이트마다 다른 폼을 '라벨'로 읽는다(Greenhouse·Lever·Ashby·자체 포털 공통).

칸의 이름표(label[for] · 감싼 label · aria-label · placeholder · name)를 정규화해 프로필 칸(이름·이메일·전화·링크)·
이력서 파일·저장한 답(서버의 app_auto_apply_answer, 열쇠 = service.q_key 와 같은 규칙)에 맞춘다.
법적 진술(근로 자격·비자·EEO·개인정보 동의)은 저장한 답이 있을 때만 채운다 — 대신 판단하지 않는다.
못 채운 필수 칸은 '물음'으로 모아 돌려준다 → 서버가 회원에게 묻고, 답하면 다시 대기열로.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_KEY = re.compile(r"[^0-9a-z가-힣]+")

# (프로필 칸, 라벨에 이 말이 있으면) — 위에서부터 먼저 맞는 것
PROFILE_RULES: list[tuple[str, re.Pattern]] = [
    ("first_name", re.compile(r"first\s*name|given\s*name|^이름\(?名\)?$|名", re.I)),
    ("last_name", re.compile(r"last\s*name|family\s*name|surname|^성$", re.I)),
    ("email", re.compile(r"e-?mail|이메일|메일", re.I)),
    ("phone", re.compile(r"phone|mobile|tel|연락처|전화|휴대", re.I)),
    ("github", re.compile(r"github|깃허브", re.I)),
    ("linkedin", re.compile(r"linkedin|링크드인", re.I)),
    ("portfolio", re.compile(r"portfolio|website|personal\s*site|포트폴리오|블로그|blog", re.I)),
    ("full_name", re.compile(r"^(full\s*)?name$|^성명$|^이름$|^name\s*\*?$", re.I)),
]
RESUME = re.compile(r"resume|cv|이력서|curriculum", re.I)
COVER = re.compile(r"cover\s*letter|자기\s*소개서|커버", re.I)
LEGAL = re.compile(r"authori[sz]ed\s*to\s*work|work\s*authori|sponsor|visa|비자|gender|성별|race|ethnic|veteran|disabilit|"
                   r"hispanic|pronoun|개인\s*정보|privacy|consent|동의|병역|장애|보훈|criminal|background\s*check", re.I)


def q_key(label: str) -> str:
    """backend auto_apply.service.q_key 와 같은 규칙 — 저장한 답의 열쇠."""
    return _KEY.sub("", unicodedata.normalize("NFKC", label or "").lower())[:120]


def clean_label(text: str) -> str:
    t = " ".join((text or "").split())
    return re.sub(r"\s*[*✱]\s*$", "", t).strip()


def profile_field(label: str) -> str | None:
    for name, rx in PROFILE_RULES:
        if rx.search(label):
            return name
    return None


@dataclass
class Field:
    label: str
    kind: str                    # text | textarea | select | combobox | radio | checkbox | file | email | tel | url
    required: bool
    handle: object = None        # playwright Locator(테스트는 None)
    options: list[str] = field(default_factory=list)
    hint: str = ""                # id·name — 이름표가 'Attach' 처럼 빈약할 때(새 Greenhouse 의 #resume · #cover_letter)


@dataclass
class Plan:
    fills: list[tuple[Field, str]] = field(default_factory=list)
    files: list[tuple[Field, str]] = field(default_factory=list)
    questions: list[dict] = field(default_factory=list)


def decide(fields: list[Field], profile: dict, answers: dict[str, str], resume_pdf: str | None,
           cover: str | None = None) -> Plan:
    """칸마다 무엇을 넣을지 정한다(브라우저 없이 시험할 수 있게 순수 함수). 못 채운 필수 칸 → questions."""
    plan = Plan()
    for f in fields:
        label = clean_label(f.label)
        saved = answers.get(q_key(label))
        if f.kind == "file":
            if COVER.search(label) or COVER.search(f.hint.replace("_", " ")):
                continue
            if RESUME.search(label) or RESUME.search(f.hint) or f.required:
                if resume_pdf:
                    plan.files.append((f, resume_pdf))
                elif f.required:
                    plan.questions.append({"key": q_key(label), "label": label, "kind": "file", "options": []})
            continue
        if saved is not None:
            plan.fills.append((f, saved))
            continue
        if LEGAL.search(label):
            if f.required:
                plan.questions.append({"key": q_key(label), "label": label, "kind": f.kind, "options": f.options})
            continue
        if COVER.search(label) and cover:
            plan.fills.append((f, cover))
            continue
        name = profile_field(label) if f.kind not in ("select", "combobox", "radio", "checkbox") else None
        value = profile.get(name) if name else None
        if name == "full_name" and not value:
            value = " ".join(x for x in (profile.get("first_name"), profile.get("last_name")) if x)
        if value:
            plan.fills.append((f, str(value)))
        elif f.required:
            plan.questions.append({"key": q_key(label), "label": label, "kind": f.kind, "options": f.options})
    return plan


# ── 브라우저(Playwright) ─────────────────────────────────────

_COLLECT = """
() => {
  const out = [];
  const seen = new Set();
  const labelOf = (el) => {
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) return l.innerText; }
    const wrap = el.closest('label'); if (wrap) return wrap.innerText;
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
    const lb = el.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(/\\s+/).map(i => document.getElementById(i)?.innerText || '').join(' '); if (t.trim()) return t; }
    const field = el.closest('.field, .application-question, .form-group, fieldset, [class*="Field"], [class*="question"]');
    const lab = field && field.querySelector('label, legend, .application-label, .text');
    if (lab && lab.innerText.trim()) return lab.innerText;
    return el.placeholder || el.name || '';
  };
  const visible = (el) => el.type === 'file' || !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length);
  document.querySelectorAll('input, textarea, select').forEach((el, i) => {
    const t = (el.type || el.tagName).toLowerCase();
    if (['hidden', 'submit', 'button', 'image', 'reset', 'search'].includes(t) || el.disabled || !visible(el)) return;
    // 드롭다운(react-select) 옆의 검증용 더미 칸 — 이름·아이디·이름표가 없다. 진짜 칸은 같은 묶음의 role=combobox 다.
    if (!el.id && !el.name && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby') && el.closest('[class*="select"]')) return;
    const group = (t === 'radio' || t === 'checkbox') && el.name ? `${t}:${el.name}` : null;
    if (group && seen.has(group)) return;
    if (group) seen.add(group);
    const kind = el.tagName === 'TEXTAREA' ? 'textarea' : el.tagName === 'SELECT' ? 'select' : el.getAttribute('role') === 'combobox' ? 'combobox' : t;
    let options = [];
    if (kind === 'select') options = [...el.options].map(o => o.text.trim()).filter(Boolean);
    if (group) options = [...document.querySelectorAll(`input[name="${CSS.escape(el.name)}"]`)].map(x => labelOf(x).trim());
    const req = el.required || el.getAttribute('aria-required') === 'true' || /[*✱]\\s*$/.test(labelOf(el).trim());
    el.setAttribute('data-jsa', String(i));
    out.push({ i, label: group ? ((el.closest('fieldset')?.querySelector('legend')?.innerText) || labelOf(el)) : labelOf(el),
               kind, required: !!req, options, hint: `${el.id || ''} ${el.name || ''}`.trim() });
  });
  return out;
}
"""


def collect(page) -> list[Field]:                                     # noqa: ANN001
    return [Field(label=x["label"], kind=x["kind"], required=x["required"], options=x["options"], hint=x["hint"],
                  handle=page.locator(f'[data-jsa="{x["i"]}"]')) for x in page.evaluate(_COLLECT)]


def _choose(options: list[str], value: str) -> str | None:
    v = value.strip().lower()
    for o in options:
        if o.strip().lower() == v:
            return o
    for o in options:
        if v and (v in o.lower() or o.lower() in v):
            return o
    return None


def apply(page, plan: Plan) -> list[str]:                             # noqa: ANN001
    """정한 값을 넣는다. 넣은 칸의 라벨 목록(기록용 — 값은 남기지 않는다)."""
    done = []
    for f, path in plan.files:
        f.handle.set_input_files(path)
        done.append(clean_label(f.label))
    for f, value in plan.fills:
        h = f.handle
        if f.kind == "select":
            opt = _choose(f.options, value)
            if not opt:
                continue
            h.select_option(label=opt)
        elif f.kind == "combobox":
            try:
                h.click(timeout=5000)
            except Exception:                                         # noqa: BLE001 — 다른 목록(전화 국가 등)이 가리면 포커스로
                page.keyboard.press("Escape")
                h.focus()
            h.fill(value)
            page.wait_for_timeout(400)
            h.press("Enter")
        elif f.kind in ("radio", "checkbox"):
            name = h.get_attribute("name")
            boxes = page.locator(f'input[name="{name}"]') if name else h
            pick = None
            for k in range(boxes.count()):
                b = boxes.nth(k)
                lab = b.evaluate("e => (e.closest('label')?.innerText || (e.id && document.querySelector(`label[for=\"${e.id}\"]`)?.innerText) || e.value || '')")
                if _choose([lab], value):
                    pick = b
                    break
            if pick is None and f.kind == "checkbox" and value.strip().lower() in ("yes", "true", "동의", "예", "네", "y"):
                pick = boxes.first
            if pick is None:
                continue
            pick.check()
        else:
            h.fill(value)
        done.append(clean_label(f.label))
    return done
