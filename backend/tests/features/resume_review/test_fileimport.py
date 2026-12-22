"""이력서 파일 읽기(fileimport) — 형식마다 작은 표본을 코드로 만들어 읽는다. 파일을 저장하지 않으니 DB 도 필요 없다."""
import io
import zipfile
import zlib

import pytest

from app.features.resume_review import fileimport as F

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, body in files.items():
            z.writestr(name, body)
    return buf.getvalue()


def _docx(body: str) -> bytes:
    return _zip({"word/document.xml": f'<?xml version="1.0"?><w:document {W_NS}><w:body>{body}</w:body></w:document>'})


def _p(text: str, listed: bool = False) -> str:
    num = "<w:pPr><w:numPr><w:numId w:val=\"1\"/></w:numPr></w:pPr>" if listed else ""
    return f"<w:p>{num}<w:r><w:t>{text}</w:t></w:r></w:p>"


def test_docx_paragraphs_lists_and_table_rows():
    table = ("<w:tbl><w:tr><w:tc>" + _p("2025.07 ~ 재직 중") + "</w:tc><w:tc>" + _p("팜인") + "</w:tc><w:tc>" + _p("백엔드 개발") + "</w:tc></w:tr></w:tbl>")
    got = F.extract(_docx(_p("경력사항") + table + _p("Redis 캐시 도입", listed=True)), "a.docx")
    assert got.kind == "docx"
    assert got.text.splitlines() == ["경력사항", "2025.07 ~ 재직 중 · 팜인 · 백엔드 개발", "- Redis 캐시 도입"]


def test_docx_text_box_is_read_once():
    box = ('<w:p><w:r><mc:AlternateContent><mc:Choice><w:txbxContent>' + _p("김관현 이력서") + '</w:txbxContent></mc:Choice>'
           '<mc:Fallback><w:txbxContent>' + _p("김관현 이력서") + '</w:txbxContent></mc:Fallback></mc:AlternateContent></w:r></w:p>')
    assert F.extract(_docx(box + _p("소개")), "a.docx").text.splitlines() == ["김관현 이력서", "소개"]


def test_hwpx_sections_in_order_and_table_rows():
    hp = 'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph"'
    cell = lambda t: f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{t}</hp:t></hp:run></hp:p></hp:subList></hp:tc>'  # noqa: E731
    s0 = (f'<hs:sec xmlns:hs="x" {hp}><hp:p><hp:run><hp:t>학력</hp:t></hp:run></hp:p>'
          f'<hp:p><hp:run><hp:tbl><hp:tr>{cell("QUT")}{cell("컴퓨터공학")}</hp:tr></hp:tbl></hp:run></hp:p></hs:sec>')
    s1 = f'<hs:sec xmlns:hs="x" {hp}><hp:p><hp:run><hp:t>자격증: 정보처리기사</hp:t></hp:run></hp:p></hs:sec>'
    got = F.extract(_zip({"mimetype": "application/hwp+zip", "Contents/section10.xml": s1, "Contents/section2.xml": s0}), "a.hwpx")
    assert got.kind == "hwpx"
    assert got.text.splitlines() == ["학력", "QUT · 컴퓨터공학", "자격증: 정보처리기사"]


def _rec(tag: int, body: bytes) -> bytes:
    return (tag | (len(body) << 20)).to_bytes(4, "little") + body


def test_hwp_records_keep_text_skip_controls_and_join_surrogates():
    para = ("경력 🚀".encode("utf-16-le") + (9).to_bytes(2, "little") + b"\x00" * 14     # 탭: 8글자짜리 인라인 컨트롤 → 빈칸
            + "Redis".encode("utf-16-le") + (11).to_bytes(2, "little") + b"\x00" * 14      # 표·그림 같은 확장 컨트롤은 건너뛴다
            + (13).to_bytes(2, "little"))
    raw = _rec(F.HWPTAG_PARA_TEXT, para) + _rec(0x10 + 50, b"\x00" * 12) + _rec(F.HWPTAG_PARA_TEXT, "학력".encode("utf-16-le"))
    assert F.hwp_records_text(raw) == ["경력 🚀 Redis", "학력"]


def test_hwp_records_long_size_header():
    text = ("가" * 3000).encode("utf-16-le")
    raw = (F.HWPTAG_PARA_TEXT | (0xFFF << 20)).to_bytes(4, "little") + len(text).to_bytes(4, "little") + text
    assert F.hwp_records_text(raw) == ["가" * 3000]
    assert zlib.decompress(zlib.compress(raw)[2:-4], -15) == raw     # 본문 스트림이 쓰는 raw deflate 와 같은 모양


def _pdf(pages: list[list[str]]) -> bytes:
    objs = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    kids = []
    for lines in pages:
        content = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
        objs.append(f"<< /Length {len(content)} >>\nstream\n{content}\nendstream")
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {len(objs)} 0 R "
                    "/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>")
        kids.append(f"{len(objs)} 0 R")
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def test_pdf_drops_page_numbers_and_repeated_header():
    data = _pdf([["Kim Resume", "Backend developer at Farmin", "1 / 2"], ["Kim Resume", "Redis cache, Spring Boot", "2 / 2"]])
    got = F.extract(data, "r.pdf")
    assert got.kind == "pdf" and got.pages == 2 and not got.ocr
    assert got.text.splitlines() == ["Kim Resume", "Backend developer at Farmin", "Redis cache, Spring Boot"]
    assert got.notes[0] == "쪽 번호·되풀이되는 머리글 3줄은 뺐어요."


def test_unwrap_joins_lines_cut_at_page_width_only():
    wide = ["축사 냉방장비(AQD) 원격 모니터링·제어 플랫폼 monitor.farm-in.kr (Java 21, Spring",
            "1분 폴링을 SSE 적재 알림으로 바꿔 새 값 반영 최대 60초 → 약 3초, 창 하나당 전송량",
            "축산물품질평가원 ICT 장비 데이터 전송: OUTBOX → FTP 2단계 파이프라인, 원격 목"]
    lines = ["경력사항", "팜인 · 개발자 · 2025.07 ~ 재직 중", wide[0], "Boot 3, MySQL, Redis) · 서버 커밋 282건",
             wide[1], "시간당 516MB → 2.7MB", wide[2], "록 대조로 적재 검증", "2024.03 ~ 2024.12 푸투라소프트"]
    assert F.unwrap(lines) == ["경력사항", "팜인 · 개발자 · 2025.07 ~ 재직 중", f"{wide[0]} Boot 3, MySQL, Redis) · 서버 커밋 282건",
                               f"{wide[1]} 시간당 516MB → 2.7MB", f"{wide[2]} 록 대조로 적재 검증", "2024.03 ~ 2024.12 푸투라소프트"]


def test_number_only_lines_stay_outside_pdf():
    assert F.extract("경력\n3\n년".encode(), "a.txt").text == "경력\n3\n년"


def test_text_file_cp949():
    got = F.extract("자기소개\n백엔드 개발자입니다".encode("cp949"), "a.txt")
    assert got.kind == "text" and got.text == "자기소개\n백엔드 개발자입니다"


@pytest.mark.parametrize("data,name,code", [
    (b"", "a.pdf", "empty"),
    (b"\x00" * (F.FILE_MAX + 1), "a.pdf", "too_big"),
    (b"\x00\x01\x02binary", "a.doc", "unsupported"),
    (_zip({"other.xml": "<a/>"}), "a.zip", "unsupported"),
    (_docx("<w:p/>"), "a.docx", "no_text"),
    (b"%PDF-1.4 broken", "a.pdf", "broken"),
])
def test_rejects_with_fixed_codes(data, name, code):
    with pytest.raises(F.ImportFailed) as e:
        F.extract(data, name)
    assert e.value.code == code


def test_doc_hint_names_the_fix():
    with pytest.raises(F.ImportFailed) as e:
        F.extract(b"\x00\x01binary", "old.doc")
    assert "docx" in e.value.message


def test_xml_with_entities_is_refused():
    bomb = _zip({"word/document.xml": '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]><d>&a;</d>'})
    with pytest.raises(F.ImportFailed) as e:
        F.extract(bomb, "a.docx")
    assert e.value.code == "broken"


def test_ocr_lines_space_by_box_gap_not_engine_spaces():
    def boxes(rows):
        d = {k: [] for k in ("text", "block_num", "par_num", "line_num", "left", "width", "height")}
        for line, items in enumerate(rows):
            for left, width, text in items:
                for k, v in zip(d, (text, 1, 1, line, left, width, 40)):
                    d[k].append(v)
        return d
    # 한글 음절 사이 6px(0.15h)는 붙이고 24px(0.6h)는 띄운다. 영문 낱말 사이 12px(0.3h)는 띄운다.
    d = boxes([[(0, 34, "백"), (40, 34, "엔"), (80, 34, "드"), (138, 34, "개"), (178, 34, "발")],
               [(0, 90, "Backend"), (102, 120, "Developer"), (234, 40, "2025.07"), (278, 34, "부")]])
    assert F.ocr_lines(d) == ["백엔드 개발", "Backend Developer 2025.07부"]


@pytest.mark.skipif(not F.ocr_ready(), reason="tesseract(kor·eng) 가 없으면 OCR 시험은 건너뛴다")
def test_image_ocr_reads_printed_text():
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (1400, 260), "white")
    ImageDraw.Draw(img).text((40, 80), "Backend Developer Resume", fill="black", font=ImageFont.load_default(size=72))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    got = F.extract(buf.getvalue(), "scan.png")
    assert got.kind == "image" and got.ocr
    assert "Backend Developer" in got.text
