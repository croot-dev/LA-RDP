"""처리 본체 — 산출물 6종의 이름 · role · 계보가 계약(extractor-interface.md §4 · §5)과 같은가."""

from __future__ import annotations

import hashlib
import json

import pytest
from src.extract import SPEC_FILE, ExtractFailure, Job, failure_status_msg, process
from src.storage import Storage
from src.version import COMPONENT_VERSION, DESIGN_DOC_ID, DESIGN_DOC_VERSION

FILES = {
    "document.json",
    "blocks.jsonl",
    "extracted.md",
    "plan.json",
    "validation_report.json",
    SPEC_FILE,
}


def run(pdf, tmp_path, settings, **parameters):
    out = f"{tmp_path}/out/"
    job = Job("main", str(pdf), out, "", parameters)
    return process(job, Storage(settings), settings), tmp_path / "out"


def test_writes_the_six_files_and_reports_lineage(pdf, tmp_path, settings):
    body, out = run(pdf, tmp_path, settings)

    assert body["status"] == "COMPLETED"
    assert body["component_version"] == COMPONENT_VERSION
    assert {p.name for p in out.iterdir()} == FILES

    info = json.loads(body["status_msg"])
    assert {o["name"] for o in info["outputs"]} == FILES
    primary = [o for o in info["outputs"] if o["role"] == "primary"]
    assert [o["name"] for o in primary] == ["document.json"]
    assert body["output_uri"] == primary[0]["uri"]
    for o in info["outputs"]:
        data = (out / o["name"]).read_bytes()
        assert o["bytes"] == len(data)
        assert o["sha256"] == "sha256:" + hashlib.sha256(data).hexdigest()
    assert [s["name"] for s in info["steps"]] == ["fetch", "parse", "export", "validate"]
    assert info["stub"] is True


def test_input_hash_links_the_document_to_the_previous_run(pdf, tmp_path, settings):
    body, out = run(pdf, tmp_path, settings)
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()

    info = json.loads(body["status_msg"])
    document = json.loads((out / "document.json").read_text(encoding="utf-8"))
    assert info["inputs"][0]["sha256"] == "sha256:" + digest
    assert document["source"]["sha256"] == digest


def test_reads_the_text_layer_into_blocks_and_sections(pdf, tmp_path, settings):
    _, out = run(pdf, tmp_path, settings)
    blocks = [json.loads(line) for line in (out / "blocks.jsonl").read_text().splitlines()]
    document = json.loads((out / "document.json").read_text(encoding="utf-8"))

    assert blocks[0]["type"] == "heading" and blocks[0]["text"] == "Quarterly Report"
    assert any("Revenue grew" in b["text"] for b in blocks if b["type"] == "paragraph")
    assert document["sections"][0]["title"] == "Quarterly Report"
    assert all(b["epistemic_status"] == "extracted" for b in blocks)


def test_status_msg_carries_document_management(pdf, tmp_path, settings):
    """문서관리 정보 — 설계 문서 판 · 형식 · url · 크기 · 계보가 대표 산출물과 맞는다."""
    body, out = run(pdf, tmp_path, settings)
    info = json.loads(body["status_msg"])
    dm = info["document_management"]
    primary = next(o for o in info["outputs"] if o["role"] == "primary")

    assert dm["design_doc_id"] == DESIGN_DOC_ID and dm["design_doc_version"] == DESIGN_DOC_VERSION
    assert dm["format"] == "application/json" and dm["record_version"] == "2.2"
    assert dm["url"] == body["output_uri"] == primary["uri"]
    assert dm["file_size"] == primary["bytes"] == (out / "document.json").stat().st_size
    lineage = dm["lineage"]
    assert lineage["source_uri"] == str(pdf)
    assert lineage["source_format"] == "application/pdf"
    assert lineage["source_size"] == pdf.stat().st_size
    assert lineage["source_sha256"] == info["inputs"][0]["sha256"]
    assert lineage["steps"] == [s["name"] for s in info["steps"]]
    assert lineage["file_count"] == 6
    assert lineage["total_size"] == sum(o["bytes"] for o in info["outputs"])
    assert lineage["job_id"] is None  # 로컬 경로 — s3 run 주소가 아니면 ID 를 지어내지 않는다
    assert {o["format"] for o in info["outputs"]} == {
        "application/json",
        "application/x-ndjson",
        "text/markdown",
    }


def test_run_identity_is_read_from_the_output_prefix():
    from src.extract import run_identity

    assert run_identity("s3://ardp/job/88/4/a011b155-d51d/") == {
        "job_id": 88,
        "component_id": 4,
        "run_id": "a011b155-d51d",
    }
    assert run_identity("s3://ardp/other/x/")["run_id"] is None


def test_a_non_pdf_is_unsupported_format(tmp_path, settings):
    doc = tmp_path / "a.docx"
    doc.write_bytes(b"PK")
    with pytest.raises(ExtractFailure) as caught:
        run(doc, tmp_path, settings)
    assert caught.value.code == "unsupported_format"


def test_a_pdf_without_text_is_a_failure(tmp_path, settings):
    """블록 0개를 COMPLETED 로 넘기지 않는다 — 2026-09-17 깨진 입력이 그렇게 지나갔다."""
    from src.sample import sample_pdf

    blank = tmp_path / "blank.pdf"
    blank.write_bytes(sample_pdf().replace(b"Tj", b"Tz"))
    with pytest.raises(ExtractFailure) as caught:
        run(blank, tmp_path, settings)
    assert caught.value.code == "no_text_layer"


def test_broken_and_missing_inputs_are_classified(tmp_path, settings):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"%PDF-1.4 not really")
    with pytest.raises(ExtractFailure) as caught:
        run(broken, tmp_path, settings)
    assert caught.value.code == "corrupt_input"

    with pytest.raises(ExtractFailure) as caught:
        run(tmp_path / "없다.pdf", tmp_path, settings)
    assert caught.value.code == "input_not_found"


def test_failure_status_msg_keeps_the_design_doc_version():
    job = Job("main", "s3://ardp/job/1/3/r/a.pdf", "s3://ardp/job/1/4/r2/", "", {})
    msg = json.loads(failure_status_msg(job, ExtractFailure("no_text_layer", "스캔본")))
    assert msg["error_code"] == "no_text_layer" and msg["error"] == "스캔본"
    dm = msg["document_management"]
    assert dm["design_doc_version"] == DESIGN_DOC_VERSION and dm["url"] is None
    assert dm["lineage"] == {
        "job_id": 1,
        "component_id": 4,
        "run_id": "r2",
        "source_uri": "s3://ardp/job/1/3/r/a.pdf",
    }


def test_a_vector_chart_is_found_and_keeps_its_axis_labels(tmp_path):
    """벡터 차트(Form XObject)를 차트로 잡는다 — 2026-09-17 까지는 이미지 객체만 봐서 못 잡았다."""
    from src.extract import parse_pdf
    from src.sample import CHART_BBOX, sample_pdf

    path = tmp_path / "chart.pdf"
    path.write_bytes(sample_pdf(with_chart=True))
    blocks, figures, _ = parse_pdf(path, {})

    charts = [b for b in blocks if b["type"] == "chart"]
    assert len(charts) == 1 and [f["block"] for f in figures] == charts
    # pdfium 은 폼의 «선언된 BBox» 가 아니라 «실제로 그린 것의 경계»를 준다 — 놓인 자리 안쪽이다.
    x0, y0, x1, y1 = charts[0]["bbox"]
    assert CHART_BBOX[0] <= x0 < x1 <= CHART_BBOX[2] and CHART_BBOX[1] <= y0 < y1 <= CHART_BBOX[3]
    assert (x1 - x0) > 150 and (y1 - y0) > 90
    assert "2024" in charts[0]["text"] and "2026" in charts[0]["text"]
    # 축 라벨은 문단으로 흩어지지 않는다
    assert not any("2024" in b["text"] for b in blocks if b["type"] != "chart")


def test_caption_asks_the_llm_about_the_chart(tmp_path, settings):
    """ollama 대역에 차트 이미지를 보내고, 답을 generated 캡션 블록으로 붙인다."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from src.extract import caption, parse_pdf
    from src.sample import sample_pdf

    seen: list[dict] = []

    class Ollama(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            body = json.dumps(
                {"message": {"content": "2024년부터 2026년까지 상승하는 선 그래프다."}}
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Ollama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        path = tmp_path / "chart.pdf"
        path.write_bytes(sample_pdf(with_chart=True))
        blocks, figures, _ = parse_pdf(path, {})
        llm = settings.model_copy(update={"ollama_url": f"http://127.0.0.1:{server.server_port}"})
        models = caption(path, figures, blocks, 2, llm)
    finally:
        server.shutdown()

    assert models == [llm.ollama_model_caption]
    assert len(seen) == 1 and "차트" in seen[0]["messages"][0]["content"]
    assert seen[0]["messages"][0]["images"]  # 잘라낸 차트 이미지가 실렸다
    cap = [b for b in blocks if b["type"] == "caption"]
    assert len(cap) == 1 and cap[0]["parent_id"] == figures[0]["block"]["block_id"]
    assert cap[0]["epistemic_status"] == "generated"
