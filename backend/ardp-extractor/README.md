# ardp-extractor — 문서 추출 (:8101)

원본 문서 1건(`input_uri`)을 읽어 `output_uri` 밑에 산출물 6종을 놓고 `callback_url` 로 알린다.
**인터페이스의 정본은 [`contracts/extractor-interface.md`](../../contracts/extractor-interface.md)** 다.

> **샘플 구현(stub)이다.** PDF 텍스트 레이어만 읽고(OCR · 레이아웃 모델 없음) 그림 캡션만 ollama 로 만든다.
> 콜백의 `component_version` 은 `stub+extract-sample-…` 이고 계보에 `stub: true` 가 실린다.
> 외주(로렌) 이미지가 오면 이 폴더 또는 compose 의 `extractor` 서비스 이미지를 교체한다 —
> 오케스트레이터 쪽은 `.env` 의 `ARDP_EXTRACTOR_URL` 한 줄만 안다.

## 구조

```
src/
  service.py   HTTP 표면 — /health · /{module}/execute · 워커 · 콜백
  extract.py   처리 본체 — fetch → parse → caption → export → validate (HTTP 모름)
  storage.py   s3:// 읽기·쓰기 (로컬 경로는 ARDP_EXTRACTOR_ALLOW_LOCAL_PATHS=true 일 때만)
  settings.py  루트 .env (ARDP_EXTRACTOR_* · ARDP_S3_* · ARDP_OLLAMA_*)
  sample.py    demo · 테스트용 손으로 만든 PDF
  __main__.py  doctor · demo · serve
```

## 명령

```bash
docker compose up -d --build extractor               # 루트 compose (ollama 는 make llm-up)
docker compose exec extractor python -m src doctor   # 설정 · S3 · ollama 에 닿는가
docker compose exec extractor python -m src demo     # 동봉 PDF → 산출물 6종 요약 (S3 · LLM 없이)

cd backend/ardp-extractor && uv run --extra dev pytest -q   # 자기 환경에서 테스트
scripts/execute.sh s3://ardp/…/a.pdf s3://ardp/…/out/        # 요청 한 번 보내 보기
```

워크스페이스 «밖»이다 — 자기 `uv.lock` · 자기 `Dockerfile` (빌드 컨텍스트가 이 폴더).
