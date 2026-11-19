from ardp_handler.stages.timing import chunk_run_for_run, points_for_run


def test_semantic_chunk_pieces_keep_step_models() -> None:
    run = {
        "stage": "semantic",
        "job_id": 7,
        "run_id": "semantic-run",
        "attempt_seq": 1,
        "doc_id": "doc",
        "info": {
            "steps": [
                {
                    "name": "chunks",
                    "chunks": [
                        {
                            "chunk": 1,
                            "sec_id": "sec-1",
                            "steps": [
                                {"name": "analyze", "duration_ms": 1200, "models": ["model-a"]},
                            ],
                        },
                        {
                            "chunk": 2,
                            "sec_id": "sec-1",
                            "steps": [
                                {"name": "analyze", "duration_ms": 2400, "models": ["model-b"]},
                            ],
                        },
                    ],
                }
            ],
        },
    }

    points = points_for_run(run)

    assert [
        (point["section_piece"], point["models"], point["duration_ms"]) for point in points
    ] == [(1, "model-a", 1200), (2, "model-b", 2400)]

    run["info"].update(duration_ms=3500)
    summary = chunk_run_for_run(run)
    assert summary is not None
    assert summary["chunk_count"] == 2
    assert summary["duration_ms"] == 3500
    assert summary["models"] == ["model-a", "model-b"]
