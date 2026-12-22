"""사이트별 지원 흐름(어댑터). 모두 같은 꼴: 지원서 열기 → 막힘 확인(로그인·CAPTCHA) → 칸 채우기(form) →
제출(또는 회원이 누를 때까지 기다림) → 성공 문구 확인 → 결과.

결과 status: submitted · needs_answer(처음 보는 필수 문항) · needs_human(로그인·CAPTCHA·확인 필요 — 창은 열어 둔다) ·
failed · dry_run(--dry-run: 채우기만 하고 제출하지 않음, 시험용).
사람인·잡코리아·원티드·포털은 로그인한 회원 계정의 화면이 회사마다 달라 '찾아 누르기' 방식이다 — 못 찾으면 needs_human 으로 멈춘다.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from urllib.parse import quote

from apply_agent import form

SUCCESS = re.compile(
    r"thank(s| you) for (applying|your (application|interest))|application (has been |was )?(submitted|received)|"
    r"we('|’)ve received your application|successfully (applied|submitted)|"
    r"지원(이|을)?\s*완료|지원해\s*주셔서\s*감사|접수(가|를)?\s*완료|입사\s*지원(이|을)?\s*완료|제출(이|을)?\s*완료|"
    r"메일을 보냈습니다|message sent", re.I)
FORM_ERROR = re.compile(r"this field is required|is required|필수\s*(입력|항목)|입력해\s*주세요|선택해\s*주세요", re.I)


@dataclass
class Ctx:
    profile: dict
    answers: dict[str, str]
    resume_pdf: str | None
    submit: bool = True
    dry_run: bool = False
    wait_human_s: int = 600
    receipts_dir: str = "receipts"
    steps: list[str] = field(default_factory=list)


@dataclass
class Result:
    status: str
    error: str | None = None
    question: list[dict] | None = None
    receipt: dict | None = None
    steps: list[str] = field(default_factory=list)


# ── 공통 감지 ────────────────────────────────────────────

def body_text(page) -> str:                                           # noqa: ANN001
    try:
        return page.inner_text("body", timeout=3000)
    except Exception:                                                 # noqa: BLE001 — 화면이 바뀌는 중
        return ""


def succeeded(page) -> str | None:                                    # noqa: ANN001
    if re.search(r"confirmation|thank|complete|success", page.url, re.I):
        return page.url
    m = SUCCESS.search(body_text(page))
    return m.group(0) if m else None


def captcha(page) -> bool:                                            # noqa: ANN001
    """사람이 풀어야 하는 CAPTCHA 가 떠 있나 — 보이지 않는 reCAPTCHA 배지는 세지 않는다(문제 창·체크박스만)."""
    for sel in ('iframe[src*="recaptcha/api2/bframe"]', 'iframe[src*="recaptcha/api2/anchor"]', 'iframe[src*="hcaptcha"]',
                'iframe[title*="challenge" i]'):
        loc = page.locator(sel)
        for k in range(loc.count()):
            box = loc.nth(k).bounding_box()
            if box and box["width"] > 60 and box["height"] > 60:
                return True
    return False


_LOGIN_URL = re.compile(r"login|signin|sign_in|accounts\.google", re.I)


def login_wall(page) -> bool:                                         # noqa: ANN001
    """로그인을 요구하나 — 주소·비밀번호 칸, 또는 화면에 보이는 로그인 iframe(잡코리아는 '즉시 지원'을 누르면
    /Login/M_Login_Layer3 를 대화상자 안 iframe 으로 띄운다)."""
    if _LOGIN_URL.search(page.url):
        return True
    try:
        if page.locator('input[type="password"]:visible').count() > 0:
            return True
    except Exception:                                                 # noqa: BLE001 — 페이지가 넘어가는 중
        page.wait_for_load_state("domcontentloaded")
        return _LOGIN_URL.search(page.url) is not None
    for f in page.frames[1:]:
        if not _LOGIN_URL.search(f.url) or "accounts.google.com/gsi" in f.url:
            continue
        try:
            box = f.frame_element().bounding_box()
        except Exception:                                             # noqa: BLE001 — 사라진 프레임
            continue
        if box and box["width"] > 100 and box["height"] > 100:
            return True
    return False


def wait_for(page, check, seconds: int) -> str | None:                # noqa: ANN001
    """check(page) 가 값을 낼 때까지(사람이 CAPTCHA 를 풀거나 제출을 누를 때까지) 기다린다. 화면 신호를 2초마다 본다."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = check(page)
        if got:
            return got
        page.wait_for_timeout(2000)
    return None


def receipt(page, ctx: Ctx, job: dict, hit: str) -> dict:             # noqa: ANN001
    import os
    os.makedirs(ctx.receipts_dir, exist_ok=True)
    path = os.path.join(ctx.receipts_dir, f"{job['id']}-{int(time.time())}.png")
    try:
        page.screenshot(path=path, full_page=True)
    except Exception:                                                 # noqa: BLE001 — 사진이 없어도 제출은 됐다
        path = None
    return {"url": page.url, "title": page.title()[:200], "confirm": hit[:200], "screenshot_local": path}


def click_first(page, selectors: list[str], timeout: int = 4000) -> bool:  # noqa: ANN001
    for _ in range(2):
        try:
            for sel in selectors:
                loc = page.locator(sel)
                if loc.count() and loc.first.is_visible():
                    loc.first.click(timeout=timeout)
                    return True
            return False
        except Exception as e:                                        # noqa: BLE001 — 세는 중에 페이지가 넘어갔으면 한 번 더
            if "context was destroyed" not in str(e):
                raise
            page.wait_for_load_state("domcontentloaded")
    return False


# ── 폼형(ATS·포털) ───────────────────────────────────────

def fill_and_submit(page, job: dict, ctx: Ctx, submit_selectors: list[str], *, auto_submit: bool = True) -> Result:  # noqa: ANN001
    if captcha(page):
        return _human(page, job, ctx, "CAPTCHA 가 떠서 멈췄어요 — 도우미 창에서 풀어 주세요")
    fields = form.collect(page)
    if not fields:
        return Result("failed", error="지원서 칸을 찾지 못했어요", steps=ctx.steps)
    plan = form.decide(fields, ctx.profile, ctx.answers, ctx.resume_pdf)
    if plan.questions:
        return Result("needs_answer", question=plan.questions, steps=ctx.steps + ["문항 확인 필요"])
    done = form.apply(page, plan)
    ctx.steps.append(f"칸 {len(done)}개 채움")
    if ctx.dry_run:
        return Result("dry_run", receipt=receipt(page, ctx, job, "dry-run"), steps=ctx.steps)
    if not (ctx.submit and auto_submit):
        return _human(page, job, ctx, "채워 두었어요 — 확인하고 제출 버튼을 눌러 주세요")
    if not click_first(page, submit_selectors):
        return _human(page, job, ctx, "제출 버튼을 찾지 못했어요 — 도우미 창에서 직접 눌러 주세요")
    ctx.steps.append("제출 누름")
    hit = wait_for(page, lambda p: succeeded(p) or ("captcha" if captcha(p) else None) or
                   ("error" if FORM_ERROR.search(body_text(p)) else None), 30)
    if hit == "captcha":
        return _human(page, job, ctx, "제출 뒤 CAPTCHA 가 떴어요 — 풀면 이어서 기록해요")
    if hit == "error":
        return Result("failed", error="사이트가 빠진 칸이 있다고 했어요(필수 문항)", steps=ctx.steps)
    if hit:
        return Result("submitted", receipt=receipt(page, ctx, job, hit), steps=ctx.steps)
    return _human(page, job, ctx, "제출했지만 완료 문구를 못 봤어요 — 창에서 확인해 주세요")


def _human(page, job: dict, ctx: Ctx, why: str, *, wait: bool = True) -> Result:  # noqa: ANN001
    """사람이 할 일(CAPTCHA·제출 확인)을 창에 남기고 wait_human_s 동안 성공 문구를 기다린다. 끝나면 submitted.
    로그인은 기다리지 않는다(wait=False) — 로그인 전에는 같은 사이트 일감마다 도우미가 10분씩 묶인다."""
    ctx.steps.append(why)
    hit = wait_for(page, succeeded, ctx.wait_human_s) if wait and ctx.wait_human_s > 0 else None
    if hit:
        return Result("submitted", receipt=receipt(page, ctx, job, hit), steps=ctx.steps + ["회원이 마무리"])
    return Result("needs_human", error=why, steps=ctx.steps)


def greenhouse(page, job: dict, ctx: Ctx) -> Result:                  # noqa: ANN001
    page.goto(job["url"], wait_until="domcontentloaded")
    if not page.locator("form#application-form, form#application_form, #application").count():
        click_first(page, ['a:has-text("Apply")', 'button:has-text("Apply")'])
        page.wait_for_load_state("domcontentloaded")
    return fill_and_submit(page, job, ctx, ["#submit_app", 'button[type="submit"]:has-text("Submit")',
                                            'input[type="submit"]', 'button:has-text("Submit Application")'])


def lever(page, job: dict, ctx: Ctx) -> Result:                       # noqa: ANN001
    url = job["url"].rstrip("/")
    page.goto(url if url.endswith("/apply") else url + "/apply", wait_until="domcontentloaded")
    return fill_and_submit(page, job, ctx, ["#btn-submit", 'button:has-text("Submit application")', 'button[type="submit"]'])


def ashby(page, job: dict, ctx: Ctx) -> Result:                       # noqa: ANN001
    url = job["url"].rstrip("/")
    page.goto(url if url.endswith("/application") else url + "/application", wait_until="networkidle")
    return fill_and_submit(page, job, ctx, ['button:has-text("Submit Application")', 'button[type="submit"]'])


def portal(page, job: dict, ctx: Ctx) -> Result:                      # noqa: ANN001
    """폼이 회사마다 다르다 — 채우기까지만 하고 제출은 회원이 확인해 누른다."""
    page.goto(job["url"], wait_until="domcontentloaded")
    if login_wall(page):
        return _human(page, job, ctx, "이 채용 페이지는 로그인이 필요해요 — 도우미 창에서 로그인해 주세요", wait=False)
    click_first(page, ['a:has-text("지원하기")', 'button:has-text("지원하기")', 'a:has-text("Apply")', 'button:has-text("Apply")'])
    page.wait_for_load_state("domcontentloaded")
    return fill_and_submit(page, job, ctx, [], auto_submit=False)


# ── 계정형(사람인·잡코리아·원티드) — 사이트에 저장한 이력서로 낸다 ──────────────

def _account_site(page, job: dict, ctx: Ctx, open_btn: list[str], final_btn: list[str]) -> Result:  # noqa: ANN001
    page.goto(job["url"], wait_until="domcontentloaded")
    if login_wall(page):
        return _human(page, job, ctx, "도우미 브라우저가 로그인되어 있지 않아요 — python -m apply_agent login 으로 한 번 로그인해 주세요", wait=False)
    pages_before = len(page.context.pages)
    try:
        page.wait_for_selector(", ".join(open_btn), state="visible", timeout=10000)  # 버튼은 JS 가 나중에 그린다
    except Exception:                                                 # noqa: BLE001 — 없으면 아래에서 '못 찾음'
        pass
    if not click_first(page, open_btn):
        return Result("failed", error="지원 버튼을 찾지 못했어요(홈페이지 지원 공고일 수 있어요)", steps=ctx.steps)
    page.wait_for_timeout(2500)
    target = page.context.pages[-1] if len(page.context.pages) > pages_before else page
    if login_wall(target):
        return _human(target, job, ctx, "지원하려면 로그인이 필요해요 — python -m apply_agent login 으로 한 번 로그인해 주세요", wait=False)
    radios = target.locator('input[type="radio"]:visible')
    if radios.count():
        radios.first.check()
        ctx.steps.append("사이트 이력서 첫 번째 선택")
    if ctx.dry_run:
        return Result("dry_run", receipt=receipt(target, ctx, job, "dry-run"), steps=ctx.steps)
    if not ctx.submit:
        return _human(target, job, ctx, "지원 창을 열어 두었어요 — 확인하고 제출해 주세요")
    if not click_first(target, final_btn):
        return _human(target, job, ctx, "제출 버튼을 찾지 못했어요 — 창에서 직접 눌러 주세요")
    ctx.steps.append("제출 누름")
    hit = wait_for(target, lambda p: succeeded(p) or ("captcha" if captcha(p) else None), 20)
    if hit and hit != "captcha":
        return Result("submitted", receipt=receipt(target, ctx, job, hit), steps=ctx.steps)
    return _human(target, job, ctx, "제출 뒤 확인이 필요해요 — 창을 봐 주세요")


# 버튼 글자는 띄어쓰기가 사이트마다·개편마다 다르다(잡코리아 2026-12 화면은 '즉시 지원'). :text-matches 는 버튼 안의 span 에만
# 맞아 button 으로는 못 찾는다 — 붙여 쓴 꼴·띄어 쓴 꼴을 모두 :has-text 로 찾는다.
def _btn(*words: str) -> list[str]:
    forms = []
    for w in words:
        for f in (w, f"{w[:2]} {w[2:]}") if len(w) == 4 else (w,):
            if f not in forms:
                forms.append(f)
    return [f'{tag}:has-text("{f}")' for f in forms for tag in ("button", "a")]


FINAL = _btn("제출하기", "지원하기", "제출")


def saramin(page, job: dict, ctx: Ctx) -> Result:                     # noqa: ANN001
    return _account_site(page, job, ctx, _btn("입사지원", "즉시지원"), FINAL)


def jobkorea(page, job: dict, ctx: Ctx) -> Result:                    # noqa: ANN001
    return _account_site(page, job, ctx, _btn("즉시지원", "입사지원"), FINAL)


def wanted(page, job: dict, ctx: Ctx) -> Result:                      # noqa: ANN001
    return _account_site(page, job, ctx, _btn("지원하기"), FINAL)


# ── 이메일 지원 — 로그인된 Gmail 작성 창 ───────────────────────────

def email(page, job: dict, ctx: Ctx) -> Result:                       # noqa: ANN001
    to = job.get("email_to")
    if not to:
        return Result("failed", error="공고에서 지원 이메일 주소를 찾지 못했어요", steps=ctx.steps)
    name = ctx.profile.get("full_name") or " ".join(x for x in (ctx.profile.get("first_name"), ctx.profile.get("last_name")) if x)
    subject = f"[지원] {job['title']} - {name}".strip()
    body = ctx.answers.get(form.q_key("email_body")) or (
        f"안녕하세요.\n{job.get('company') or ''} {job['title']} 포지션에 지원합니다.\n이력서를 첨부드립니다.\n\n{name} 드림")
    page.goto(f"https://mail.google.com/mail/?view=cm&fs=1&to={quote(to)}&su={quote(subject)}&body={quote(body)}",
              wait_until="domcontentloaded")
    if login_wall(page):
        return _human(page, job, ctx, "도우미 브라우저에 Gmail 로그인이 필요해요 — python -m apply_agent login gmail", wait=False)
    page.wait_for_selector('input[type="file"]', state="attached", timeout=30000)
    if ctx.resume_pdf:
        page.locator('input[type="file"]').first.set_input_files(ctx.resume_pdf)
        page.wait_for_timeout(4000)
        ctx.steps.append("이력서 첨부")
    if ctx.dry_run:
        return Result("dry_run", receipt=receipt(page, ctx, job, "dry-run"), steps=ctx.steps)
    if not ctx.submit:
        return _human(page, job, ctx, "메일을 써 두었어요 — 확인하고 보내기를 눌러 주세요")
    if not click_first(page, ['div[role="button"][data-tooltip^="Send"]', 'div[role="button"][data-tooltip^="보내기"]',
                              'div[role="button"]:has-text("보내기")', 'div[role="button"]:has-text("Send")']):
        return _human(page, job, ctx, "보내기 버튼을 찾지 못했어요 — 직접 눌러 주세요")
    hit = wait_for(page, succeeded, 20)
    return Result("submitted", receipt=receipt(page, ctx, job, hit or "sent"), steps=ctx.steps + ["메일 보냄"])


ADAPTERS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "portal": portal, "saramin": saramin,
            "jobkorea": jobkorea, "wanted": wanted, "email": email}
