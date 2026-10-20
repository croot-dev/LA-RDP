#!/usr/bin/env bash
# 요청 한 번 보내 보기 — 의미 분석 · 관계 분석.
#   scripts/execute.sh semantic <bundle_uri> <output_uri> [callback_url] [document_id] [url]
#   scripts/execute.sh relation <input_uri> <output_uri> [callback_url] [documents_json] [url]
# 기본 주소는 외주 이미지(:8102)다 — 어댑터를 거치지 않으므로 이미지가 받는 모양(폴더)으로 적는다.
#   semantic: bundle_uri 는 document.json · blocks.jsonl 이 있는 폴더, output_uri 는 run UUID 로 끝나는 폴더
#   relation: documents_json 의 uri 는 의미 분석의 items.jsonl 이 있는 폴더
set -euo pipefail
run=${1:?semantic | relation}
shift
case "$run" in
  semantic)
    bundle=${1:?bundle_uri (s3://…/data/extract/ — 슬래시로 끝난다)}
    output=${2:?output_uri (s3://…/{run_id}/ — 슬래시로 끝난다)}
    callback=${3:-}
    document_id=${4:-00000000-0000-0000-0000-000000000000}
    url=${5:-http://localhost:8102}
    body="{\"input_uri\":\"$output\",\"output_uri\":\"$output\",\"callback_url\":\"$callback\",\"parameters\":{\"documents\":[{\"document_id\":\"$document_id\",\"uri\":\"$bundle\"}]}}"
    path=/v1/semantic_analysis/execute
    ;;
  relation)
    input=${1:?input_uri (s3://ardp/job/{job}/5/)}
    output=${2:?output_uri (s3://…/{run_id}/ — 슬래시로 끝난다)}
    callback=${3:-}
    documents=${4:-[]}
    url=${5:-http://localhost:8102}
    body="{\"input_uri\":\"$input\",\"output_uri\":\"$output\",\"callback_url\":\"$callback\",\"parameters\":{\"documents\":$documents}}"
    path=/v1/relation_analysis/execute
    ;;
  *)
    echo "모듈은 semantic | relation 이다: $run" >&2
    exit 2
    ;;
esac
curl -sS -w '  [HTTP %{http_code}]\n' -X POST "$url$path" -H 'content-type: application/json' -d "$body"
