# 추출 블록 사람 수정 — 결정 사항

**목표:** extractor 가 잘못 읽은 블록의 `text` 를 사람이 고치고, 고친 `blocks.jsonl` 로 domain-context 를 돌린다.

**전제:** extractor 가 끝나도 domain-context 로 바로 보내지 않는다. 사람이 검토하고 «재개»해야 다음 단계로 간다.

**기준 산출물:** `s3://ardp/job/230/4/324e7490-0261-53d1-b62c-1a88a438115d/` (`extractor/0.1.0`)

---

## 정한 것

| 항목                       | 결정                                                                             | 이유                                                                                                                                                                              |
| -------------------------- | -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 수정 위치                  | extractor run 폴더의 `blocks.jsonl` 을 **제자리에서** 고친다             | 패키저가 semantic run 을 extractor run 의 직계 자식으로만 찾는다 (`backend/ardp-packager/src/contents.py` `select_documents`). 사이에 교정 run 을 끼우면 문서가 팩에서 빠진다 |
| 바꾸는 필드                | `text` 만 바꾸고 `origin_text` 를 추가한다                                   | 원문(extractor 가 낸 text)을 블록 안에 남긴다                                                                                                                                     |
| 그대로 두는 필드           | `epistemic_status` · `source` · `confidence` · `scores` · `review` | 사람이 원문대로 바로잡은 text 는 여전히 `extracted` 다. 나머지는 `origin_text` 를 두고 extractor 가 잰 기록이다                                                               |
| 계보 해시                  | 지우지 않고 새 값으로 바꾼다                                                     | 기록된 해시와 실제 파일이 다르면 패키저 QA(`qa.mismatch`)에 걸린다                                                                                                              |
| `validation_report.json` | 그대로 둔다                                                                      | extractor 판정의 기록이다                                                                                                                                                         |
| 수정 전달 방식             | 파일 전체가 아니라 **블록 단위 수정분**을 API 로 보낸다                    | presigned PUT 이 필요 없다. 충돌 범위가 블록 하나로 좁아진다                                                                                                                      |

### 수정된 블록

`blocks.jsonl` 의 한 줄. `origin_text` 는 `text` 바로 뒤에 둔다.

```json
{"block_id": "block-0001", "type": "header", "text": "Innowireless", "origin_text": "J Innowireless", "epistemic_status": "extracted", "source": {"parser": "pp-ocr", "model": "korean_PP-OCRv5_mobile_rec"}, "confidence": 0.8307, "review": {"status": "yellow", "reason": "신뢰도가 green 경계(0.85) 미만이다"}, "page": 1, "bbox": [807.7, 19.9, 937.9, 37.8], "source_page": 1, "scores": {"detection": 0.8307, "recognition": 0.8857, "layout": 0.884}}
```

### `origin_text` 규칙

1. 필드가 있으면 «사람이 고친 블록»이다. 별도 플래그를 두지 않는다.
2. 처음 고칠 때만 채운다. 다시 고쳐도 `text` 만 바꾸고 `origin_text` 는 유지한다.
3. 되돌려서 `text == origin_text` 가 되면 필드를 지운다.

### `blocks.jsonl` 다시 쓰기

- 고친 줄만 다시 직렬화한다. 고치지 않은 줄은 바이트 그대로 둔다.
- 다시 쓰는 줄은 기존 형식을 따른다 — `json.dumps(block, ensure_ascii=False)` 기본 구분자(`", "` · `": "`), 한글은 이스케이프하지 않는다.
- 파일은 UTF-8(BOM 없음), 줄바꿈 LF, 마지막 줄에도 개행.

### 해시 갱신

해시는 **SHA-256, 파일 바이트 전체**다. 아래 순서대로 고친다 — 앞 파일이 바뀌면 뒤 파일에 적힌 값이 바뀐다.

| 순서 | 파일 | 고치는 값 | 해시 형식 |
|---|---|---|---|
| 1 | `blocks.jsonl` | 파일 자체 | — |
| 2 | `lineage.json` | `outputs[name=blocks.jsonl]` 의 `sha256` · `bytes`, `document_management.lineage.total_size` | `sha256:` 접두사 |
| 3 | `extractor_manifest.json` | `files[name=blocks.jsonl]` · `files[name=lineage.json]` 의 `sha256` · `bytes` | 접두사 없는 hex |

- `total_size` 는 `lineage.json` `outputs[].bytes` 의 합이다. `file_count` 는 바뀌지 않는다.
- `extractor_manifest.json` 은 자기 항목이 `null` 이고, `lineage.json` 과 `extractor_manifest.json` 은 `outputs[]` 에 없다. 그래서 3번에서 끝난다.
- 해시는 S3 에 올릴 바로 그 버퍼에서 계산한다.
