"""이력서 파일 → 글(시안 v9 '파일 올리기'). 파일은 저장하지 않는다 — 메모리에서 글자만 꺼내고 버린다.

형식은 확장자가 아니라 파일 앞머리로 가른다:
  PDF(글자 층, 없으면 쪽 그림 OCR) · 워드 docx · 한글 hwpx(zip+XML) · 한글 hwp(5.0, OLE 안의 본문 레코드) ·
  그림(png·jpg·webp → OCR) · 글 파일(txt·md, UTF-8/CP949).
읽은 글은 줄 단위로 다듬고(빈 줄·쪽 번호·여러 쪽에 되풀이되는 머리글 빼기) 뷰어의 '나누기 확인'(pasteSplit.tagLines)으로 간다.
표는 한 행을 ' · ' 로 이은 한 줄로 낸다(한국어 이력서 양식은 거의 표다).
"""
from __future__ import annotations

import io
import os
import re
import shutil
import unicodedata
import zipfile
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

FILE_MAX = 10 * 1024 * 1024
TEXT_MAX = 40_000                   # 뷰어 붙여넣기 칸의 최대 길이(PasteSplit PASTE_MAX)와 같다
PAGES_MAX = 20
OCR_PAGES_MAX = 6
OCR_TIMEOUT_S = 40
UNZIP_MAX = 30 * 1024 * 1024        # zip 한 항목을 풀었을 때의 최대 크기(압축 폭탄 막기)
SECTIONS_MAX = 60

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
HP = "{http://www.hancom.co.kr/hwpml/2011/paragraph}"


class ImportFailed(Exception):
    """화면에 그대로 보일 고정 문구와 코드 — 파일 글을 되받아 적지 않는다."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Extracted:
    kind: str
    text: str
    pages: int | None = None
    ocr: bool = False
    dropped: int = 0
    truncated: bool = False
    notes: list[str] = field(default_factory=list)


# ── 형식 가르기 ──────────────────────────────────────────────

def extract(data: bytes, name: str = "") -> Extracted:
    if not data:
        raise ImportFailed("empty", "빈 파일이에요.")
    if len(data) > FILE_MAX:
        raise ImportFailed("too_big", "10MB보다 큰 파일은 올릴 수 없어요.")
    head = data[:8]
    if head.startswith(b"%PDF"):
        kind, lines, pages, ocr = "pdf", *_pdf(data)
    elif head.startswith(b"PK\x03\x04"):
        kind, lines, pages, ocr = *_zip_doc(data), None, False
    elif head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        kind, lines, pages, ocr = "hwp", _hwp(data), None, False
    elif head.startswith((b"\x89PNG", b"\xff\xd8\xff")) or (head[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        kind, lines, pages, ocr = "image", _ocr_image(data), 1, True
    elif _looks_text(data):
        kind, lines, pages, ocr = "text", _text_file(data).splitlines(), None, False
    else:
        ext = Path(name).suffix.lower()
        hint = {".doc": "옛 워드(doc)는 워드에서 docx 나 PDF로 저장해 올려 주세요.",
                ".pages": "Pages 는 PDF로 내보내 올려 주세요.", ".rtf": "RTF 는 워드에서 docx 나 PDF로 저장해 올려 주세요."}
        raise ImportFailed("unsupported", hint.get(ext, "PDF·워드(docx)·한글(hwp·hwpx)·그림·글 파일만 읽을 수 있어요."))
    out = _tidy(lines, kind, pages)
    out.ocr = ocr
    if not out.text.strip():
        raise ImportFailed("no_text", "파일에서 글자를 찾지 못했어요. 그림으로만 된 파일이면 '글 붙여넣기'를 써 주세요.")
    return out


def _looks_text(data: bytes) -> bool:
    sample = data[:4096]
    return b"\x00" not in sample and (_decodes(sample, "utf-8") or _decodes(sample, "cp949"))


def _decodes(b: bytes, enc: str) -> bool:
    try:
        b.decode(enc)
        return True
    except UnicodeDecodeError as e:
        return e.start >= len(b) - 3          # 잘린 끝 글자는 괜찮다


def _text_file(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp949"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


# ── PDF ─────────────────────────────────────────────────────

def _pdf(data: bytes) -> tuple[list[str], int, bool]:
    from pypdf import PdfReader
    from pypdf.errors import FileNotDecryptedError, PdfReadError
    try:
        r = PdfReader(io.BytesIO(data))
        if r.is_encrypted and r.decrypt("") == 0:
            raise ImportFailed("locked", "암호가 걸린 PDF예요. 암호를 풀고 다시 저장해 올려 주세요.")
        pages = r.pages[:PAGES_MAX]
        texts = [p.extract_text() or "" for p in pages]
    except ImportFailed:
        raise
    except FileNotDecryptedError as e:
        raise ImportFailed("locked", "암호가 걸린 PDF예요. 암호를 풀고 다시 저장해 올려 주세요.") from e
    except (PdfReadError, ValueError, KeyError) as e:
        raise ImportFailed("broken", "PDF를 열 수 없어요. 다시 저장해 올려 주세요.") from e
    if sum(len(t.strip()) for t in texts) >= 30:
        return [ln for t in texts for ln in (t.splitlines() + [PAGE_BREAK])], len(r.pages), False
    # 글자 층이 없다 — 스캔한 쪽 그림을 읽는다
    lines: list[str] = []
    for p in pages[:OCR_PAGES_MAX]:
        for img in p.images:
            lines += _ocr_image(img.data)
        lines.append(PAGE_BREAK)
    return lines, len(r.pages), True


PAGE_BREAK = "\f"


# ── zip 문서: docx · hwpx ─────────────────────────────────────

def _zip_doc(data: bytes) -> tuple[str, list[str]]:
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        names = z.namelist()
        if "word/document.xml" in names:
            return "docx", _docx(_xml(z, "word/document.xml"))
        sections = sorted((n for n in names if re.fullmatch(r"Contents/section\d+\.xml", n)), key=lambda n: int(re.sub(r"\D", "", n)))
        if sections:
            return "hwpx", [ln for n in sections[:SECTIONS_MAX] for ln in _hwpx(_xml(z, n))]
    except zipfile.BadZipFile as e:
        raise ImportFailed("broken", "파일을 열 수 없어요. 다시 저장해 올려 주세요.") from e
    raise ImportFailed("unsupported", "PDF·워드(docx)·한글(hwp·hwpx)·그림·글 파일만 읽을 수 있어요.")


def _xml(z: zipfile.ZipFile, name: str) -> ET.Element:
    info = z.getinfo(name)
    if info.file_size > UNZIP_MAX:
        raise ImportFailed("too_big", "파일 안의 글이 너무 커요.")
    with z.open(info) as f:
        raw = f.read(UNZIP_MAX + 1)
    if len(raw) > UNZIP_MAX:
        raise ImportFailed("too_big", "파일 안의 글이 너무 커요.")
    if b"<!DOCTYPE" in raw[:4096] or b"<!ENTITY" in raw:
        raise ImportFailed("broken", "파일을 열 수 없어요. 다시 저장해 올려 주세요.")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as e:
        raise ImportFailed("broken", "파일을 열 수 없어요. 다시 저장해 올려 주세요.") from e


def _docx(root: ET.Element) -> list[str]:
    body = root.find(f"{W}body")
    out: list[str] = []

    def gather(el: ET.Element, bits: list[str]) -> None:
        for ch in el:
            if ch.tag == MC_FALLBACK:                   # 글상자는 새 판(Choice)과 옛 판(Fallback)에 두 번 든다
                continue
            if ch.tag == f"{W}p":                      # 글상자 안 문단은 따로 줄로
                bits.append("\n")
                gather(ch, bits)
                bits.append("\n")
            elif ch.tag == f"{W}t":
                bits.append(ch.text or "")
            elif ch.tag == f"{W}tab":
                bits.append(" ")
            elif ch.tag in (f"{W}br", f"{W}cr"):
                bits.append("\n")
            else:
                gather(ch, bits)

    def para(p: ET.Element) -> str:
        bits: list[str] = []
        gather(p, bits)
        text = "".join(bits)
        listed = p.find(f"{W}pPr/{W}numPr") is not None
        return f"- {text}" if listed and text.strip() else text

    def walk(el: ET.Element) -> None:
        for ch in el:
            if ch.tag == f"{W}p":
                out.extend(para(ch).split("\n"))
            elif ch.tag == f"{W}tbl":
                for tr in ch.iter(f"{W}tr"):
                    cells = [" ".join(para(p) for p in tc.iter(f"{W}p")).strip() for tc in tr.findall(f"{W}tc")]
                    out.append(" · ".join(c for c in cells if c))
            elif ch.tag == f"{W}sdt":
                content = ch.find(f"{W}sdtContent")
                walk(content if content is not None else ch)

    if body is not None:
        walk(body)
    return out


def _hwpx(root: ET.Element) -> list[str]:
    out: list[str] = []

    def own_text(p: ET.Element) -> str:
        bits: list[str] = []
        for run in p.findall(f"{HP}run"):
            for t in run.findall(f"{HP}t"):
                bits.append("".join(t.itertext()))
        return "".join(bits)

    def cell_text(tc: ET.Element) -> str:
        return " ".join(own_text(p).strip() for p in tc.iter(f"{HP}p") if own_text(p).strip())

    def walk(el: ET.Element) -> None:
        for ch in el:
            if ch.tag == f"{HP}p":
                text = own_text(ch)
                if text.strip():
                    out.append(text)
                for tbl in ch.iter(f"{HP}tbl"):
                    if tbl in seen:
                        continue
                    seen.add(tbl)
                    for tr in tbl.findall(f"{HP}tr"):
                        cells = [cell_text(tc) for tc in tr.findall(f"{HP}tc")]
                        out.append(" · ".join(c for c in cells if c))
            else:
                walk(ch)

    seen: set[ET.Element] = set()
    walk(root)
    return out


# ── 한글 hwp(5.0) ───────────────────────────────────────────

HWPTAG_PARA_TEXT = 0x10 + 51
_ONE_WCHAR = {0, 10, 13, *range(24, 32)}       # 글자 컨트롤(1글자) — 나머지 32 밑 컨트롤은 8글자(16바이트)를 차지한다


def _hwp(data: bytes) -> list[str]:
    import olefile
    try:
        ole = olefile.OleFileIO(io.BytesIO(data))
    except OSError as e:
        raise ImportFailed("broken", "한글 파일을 열 수 없어요. 다시 저장해 올려 주세요.") from e
    with ole:
        if not ole.exists("FileHeader"):
            raise ImportFailed("unsupported", "옛 워드(doc)는 워드에서 docx 나 PDF로 저장해 올려 주세요."
                               if ole.exists("WordDocument") else "PDF·워드(docx)·한글(hwp·hwpx)·그림·글 파일만 읽을 수 있어요.")
        header = ole.openstream("FileHeader").read(256)
        if not header.startswith(b"HWP Document File"):
            raise ImportFailed("broken", "한글 파일을 열 수 없어요. 다시 저장해 올려 주세요.")
        flags = int.from_bytes(header[36:40], "little")
        if flags & 0x02:
            raise ImportFailed("locked", "암호가 걸린 한글 파일이에요. 암호를 풀고 다시 저장해 올려 주세요.")
        if flags & 0x04:
            raise ImportFailed("locked", "배포용 한글 문서는 읽을 수 없어요. 한글에서 PDF로 저장해 올려 주세요.")
        compressed = bool(flags & 0x01)
        sections = sorted((e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText" and e[1].startswith("Section")),
                          key=lambda e: int(e[1][7:] or 0))
        lines: list[str] = []
        for entry in sections[:SECTIONS_MAX]:
            raw = ole.openstream(entry).read()
            if compressed:
                d = zlib.decompressobj(-15)
                try:
                    raw = d.decompress(raw, UNZIP_MAX)
                except zlib.error as e:
                    raise ImportFailed("broken", "한글 파일을 열 수 없어요. 다시 저장해 올려 주세요.") from e
            lines += hwp_records_text(raw)
        return lines


def hwp_records_text(raw: bytes) -> list[str]:
    """본문 레코드 줄에서 문단 글(PARA_TEXT)만 꺼낸다. 표 칸의 문단도 같은 줄에 차례로 나온다."""
    out: list[str] = []
    i, n = 0, len(raw)
    while i + 4 <= n:
        h = int.from_bytes(raw[i:i + 4], "little")
        i += 4
        tag, size = h & 0x3FF, (h >> 20) & 0xFFF
        if size == 0xFFF:
            if i + 4 > n:
                break
            size = int.from_bytes(raw[i:i + 4], "little")
            i += 4
        body = raw[i:i + size]
        i += size
        if tag == HWPTAG_PARA_TEXT:
            out.extend(_hwp_para(body).split("\n"))
    return out


def _hwp_para(body: bytes) -> str:
    """UTF-16 단위를 모아 한 번에 푼다 — 이모지·드문 한자는 두 단위(대리 쌍)라 따로 chr() 하면 깨진다."""
    units = bytearray()
    k, n = 0, len(body) - 1
    while k < n:
        c = body[k] | body[k + 1] << 8
        if c >= 32:
            units += body[k:k + 2]
            k += 2
        elif c in _ONE_WCHAR:
            if c == 10:
                units += b"\n\x00"
            elif c in (24, 30, 31):
                units += b" \x00"               # 하이픈·묶음 빈칸·고정폭 빈칸
            k += 2
        else:
            if c == 9:
                units += b" \x00"               # 탭
            k += 16
    return units.decode("utf-16-le", errors="replace")


# ── OCR ─────────────────────────────────────────────────────

_OCR: bool | None = None


def ocr_ready() -> bool:
    """tesseract 실행 파일과 kor·eng 데이터가 다 있어야 켠다(catch_capture.crawlers.jobs_common 과 같은 순서로 찾는다)."""
    global _OCR
    if _OCR is not None:
        return _OCR
    _OCR = False
    try:
        import pytesseract
        from PIL import Image  # noqa: F401
    except ImportError:
        return False
    cmd = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if not cmd and os.name == "nt":
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")):
            p = Path(base) / "Tesseract-OCR" / "tesseract.exe"
            if base and p.exists():
                cmd = str(p)
                break
    if not cmd:
        return False
    pytesseract.pytesseract.tesseract_cmd = cmd
    if not os.environ.get("TESSDATA_PREFIX"):
        for d in (Path(cmd).parent / "tessdata", Path(os.environ.get("LOCALAPPDATA", "~")).expanduser() / "tessdata"):
            if (d / "kor.traineddata").exists() and (d / "eng.traineddata").exists():
                os.environ["TESSDATA_PREFIX"] = str(d)
                break
    try:
        _OCR = {"kor", "eng"} <= set(pytesseract.get_languages(config=""))
    except Exception:                                                   # noqa: BLE001 — 못 쓰면 끈다
        _OCR = False
    return _OCR


def _ocr_image(data: bytes) -> list[str]:
    if not ocr_ready():
        raise ImportFailed("no_ocr", "그림 속 글자를 읽는 기능이 지금 꺼져 있어요. '글 붙여넣기'를 써 주세요.")
    import pytesseract
    from PIL import Image, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ImportFailed("broken", "그림 파일을 열 수 없어요.") from e
    if img.width * img.height > 40_000_000:
        raise ImportFailed("too_big", "그림이 너무 커요.")
    img = img.convert("L")
    if img.width < 1600:                                                 # 작은 글자는 키워서 읽어야 덜 틀린다
        scale = 1600 / img.width
        img = img.resize((1600, int(img.height * scale)))
    try:
        data = pytesseract.image_to_data(img, lang="kor+eng", config="--psm 6", timeout=OCR_TIMEOUT_S, output_type=pytesseract.Output.DICT)
    except RuntimeError as e:
        raise ImportFailed("ocr_timeout", "그림 속 글자를 읽는 데 너무 오래 걸렸어요. 글이 든 PDF로 올려 주세요.") from e
    return ocr_lines(data)


HANGUL_GAP = 0.5      # 한글–한글 사이: 글자 높이의 이만큼 뜨어야 띄어쓰기(스캔 이력서로 잰 값 — 원문 낱말 일치 9/23 → 238/288)
OTHER_GAP = 0.2       # 영문·숫자가 맞닿는 자리: 영문 낱말 사이는 글자 높이의 0.3 안팎이라 0.5 로는 붙어 버린다


def ocr_lines(d: dict) -> list[str]:
    """tesseract 한글은 음절마다 빈칸을 넣는다('백 엔 드') — 엔진의 빈칸을 버리고 그림 속 글자 상자 사이 간격으로 띄어쓰기를 정한다."""
    lines: dict[tuple[int, int, int], list[tuple[int, int, int, str]]] = {}
    for i, t in enumerate(d["text"]):
        if not str(t).strip():
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lines.setdefault(key, []).append((d["left"][i], d["width"][i], d["height"][i], str(t)))
    out: list[str] = []
    for key in sorted(lines):
        boxes = sorted(lines[key])
        h = sorted(b[2] for b in boxes)[len(boxes) // 2] or 1
        s = boxes[0][3]
        for prev, cur in zip(boxes, boxes[1:]):
            gap = cur[0] - (prev[0] + prev[1])
            hangul = _is_hangul(prev[3][-1]) and _is_hangul(cur[3][0])
            s += (" " if gap >= (HANGUL_GAP if hangul else OTHER_GAP) * h else "") + cur[3]
        out.append(s)
    return out


def _is_hangul(c: str) -> bool:
    return "\uac00" <= c <= "\ud7a3"


# ── 다듬기 ───────────────────────────────────────────────────

_NEW_LINE = re.compile(r"^(?:[-•·*▪◦–—>‣○●■□※]|\d{1,2}[.)]\s|\d{4}\s*[.\-/년]|\(?\d{4}\.)")
_ENDS = re.compile(r"[.!?。:：;)\]]$")


def unwrap(lines: list[str]) -> list[str]:
    """PDF·사진은 쪽 폭에서 줄이 꺾여 온다('…축사 냉방' | '장비 원격…'). 긴 줄이 문장 끝 문장부호 없이 끝나고 다음 줄이
    글머리표·날짜로 시작하지 않으면 폭에서 꺾인 줄로 보고 잇는다. 빈칸을 넣어 잇는다 — 글자 사이에 빈칸이 있었는지는
    PDF 글 층에 남지 않아, '냉방 장비'처럼 한 칸 더 띄는 쪽이 '받아최신값'처럼 붙는 쪽보다 읽기 낫다."""
    widths = sorted(w for w in map(_width, lines) if w >= 30)
    if len(widths) < 3:
        return lines
    full = widths[int(len(widths) * 0.9) - 1] * 0.85    # 쪽 폭을 거의 다 채운 줄
    out: list[str] = []
    last = ""                                            # 이어 붙이기 전의 마지막 물리 줄 — 이어 붙인 긴 줄로 다음을 또 끌어오지 않게
    for ln in lines:
        if out and _width(last) >= full and not _ENDS.search(last) and not _NEW_LINE.match(ln):
            out[-1] = f"{out[-1]} {ln}"
        else:
            out.append(ln)
        last = ln
    return out


def _width(s: str) -> int:
    """보이는 폭 — 한글·한자는 영문·숫자의 두 배다(글자 수로 재면 영문이 많은 줄이 짧게 재진다)."""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


_PAGE_NO = re.compile(r"^(?:[-–—]\s*)?(?:page\s*)?\d{1,3}(?:\s*(?:/|of|\|)\s*\d{1,3})?(?:\s*[-–—])?(?:\s*쪽|\s*페이지)?$", re.I)


def _tidy(lines: list[str], kind: str, pages: int | None) -> Extracted:
    """빈 줄·쪽 번호를 빼고, 여러 쪽에 똑같이 되풀이되는 줄(머리글·바닥글)은 한 번만 남긴다."""
    junk = r"[\ud800-\udfff\x00-\x08\x0b-\x1f\ue000-\uf8ff\U000f0000-\U0010ffff]"   # 깨진 대리·컨트롤·한글의 사용자 영역 기호
    clean = [re.sub(r"[ \t\u00a0\u3000]+", " ", re.sub(junk, "", ln)).strip() for ln in lines]
    paged = kind in ("pdf", "image")                 # 쪽 번호는 쪽으로 나뉜 글에만 있다(hwp·docx 본문에는 없다)
    page_count = lines.count(PAGE_BREAK) if kind == "pdf" else 0
    seen_per_page: Counter[str] = Counter()
    if kind == "pdf" and page_count >= 2:
        page: set[str] = set()
        for ln in lines:
            if ln == PAGE_BREAK:
                seen_per_page.update(page)
                page = set()
            elif ln.strip():
                page.add(re.sub(r"\s+", " ", ln).strip())
    repeated = {ln for ln, c in seen_per_page.items() if c >= 2 and len(ln) <= 60}
    out: list[str] = []
    kept_repeat: set[str] = set()
    dropped = 0
    for ln in clean:
        if not ln:
            continue
        if paged and _PAGE_NO.match(ln):
            dropped += 1
            continue
        if ln in repeated:
            if ln in kept_repeat:
                dropped += 1
                continue
            kept_repeat.add(ln)
        out.append(ln)
    if paged:
        out = unwrap(out)
    text = "\n".join(out)
    truncated = len(text) > TEXT_MAX
    if truncated:
        text = text[:TEXT_MAX].rsplit("\n", 1)[0]
    res = Extracted(kind=kind, text=text, pages=pages, dropped=dropped, truncated=truncated)
    if dropped:
        res.notes.append(f"쪽 번호·되풀이되는 머리글 {dropped}줄은 뺐어요.")
    if truncated:
        res.notes.append(f"글이 길어 앞쪽 {TEXT_MAX:,}자까지만 가져왔어요.")
    if kind == "pdf":
        res.notes.append("두 단으로 된 이력서는 줄 순서가 섞일 수 있어요 — 문서에서 확인해 주세요.")
    return res
