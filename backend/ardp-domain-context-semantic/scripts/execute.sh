#!/usr/bin/env bash
# 요청 한 번 보내 보기 — 의미 분석.
#   scripts/execute.sh <input_uri> <output_uri> [callback_url] [document_id] [url]
# input_uri 는 extractor 가 보고한 document.json, output_uri 는 슬래시로 끝나는 run 폴더.
set -euo pipefail
input=${1:?input_uri (s3://…/data/extract/document.json)}
output=${2:?output_uri (s3://…/ — 슬래시로 끝난다)}
callback=${3:-}
document_id=${4:-00000000-0000-0000-0000-000000000000}
url=${5:-http://localhost:8102}
curl -sS -w '  [HTTP %{http_code}]\n' -X POST "$url/v1/semantic_analysis/execute" \
  -H 'content-type: application/json' \
  -d "{\"input_uri\":\"$input\",\"output_uri\":\"$output\",\"callback_url\":\"$callback\",\"parameters\":{\"documents\":[{\"document_id\":\"$document_id\",\"uri\":\"$input\"}]}}"
