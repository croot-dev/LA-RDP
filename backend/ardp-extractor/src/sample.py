"""손으로 만든 작은 PDF — `demo` 와 테스트가 쓴다. 외부 파일 · 저작물에 기대지 않는다."""

from __future__ import annotations

#: with_chart=True 일 때 차트(Form XObject)가 놓이는 자리 — PDF point, 원점 왼쪽 위.
#: 폼 BBox 200×120 을 (72, 400) 에 놓는다 → 위쪽 y = 792 - 520 = 272.
CHART_BBOX = (72.0, 272.0, 272.0, 392.0)


def sample_pdf(with_chart: bool = False) -> bytes:
    """제목 한 줄(큰 글자) + 본문 세 줄짜리 1쪽 PDF. 텍스트 레이어가 있다.

    `with_chart` 면 벡터 선 차트 하나를 Form XObject 로 넣는다 — 축 선 · 꺾은선 · 축 라벨 글자.
    엑셀 · 파워포인트 차트를 PDF 로 내보낸 모양을 흉내 낸 것이다.
    """
    lines = [
        (18, 72, 720, "Quarterly Report"),
        (10, 72, 690, "Revenue grew 12 percent year over year."),
        (10, 72, 676, "Operating margin improved to 23.3 percent."),
        (10, 72, 662, "Guidance was raised for the full year."),
    ]
    stream = "".join(f"BT /F1 {s} Tf {x} {y} Td ({t}) Tj ET\n" for s, x, y, t in lines)
    xobjects = b""
    if with_chart:
        stream += "q 1 0 0 1 72 400 cm /Fm1 Do Q\n"
        xobjects = b" /XObject << /Fm1 6 0 R >>"
    stream_bytes = stream.encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >>" + xobjects + b" >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream_bytes) + stream_bytes + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    if with_chart:
        form = (
            b"0 0 0 RG 1 w 20 20 m 20 110 l S 20 20 m 190 20 l S\n"  # 축
            b"1 0 0 RG 2 w 20 30 m 70 60 l 120 50 l 180 100 l S\n"  # 꺾은선
            b"BT /F1 7 Tf 14 8 Td (2024) Tj ET BT /F1 7 Tf 170 8 Td (2026) Tj ET\n"  # 축 라벨
        )
        objects.append(
            b"<< /Type /XObject /Subtype /Form /BBox [0 0 200 120] "
            b"/Resources << /Font << /F1 5 0 R >> >> /Length %d >>\nstream\n"
            % len(form)
            + form
            + b"endstream"
        )
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    return bytes(out)


__all__ = ["CHART_BBOX", "sample_pdf"]
