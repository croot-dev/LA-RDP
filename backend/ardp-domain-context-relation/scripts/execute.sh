#!/usr/bin/env bash
# 요청 한 번 보내 보기 — 관계 분석.
#   scripts/execute.sh <input_uri> <output_uri> [callback_url] [documents_json] [url]
# input_uri 는 의미 분석 컴포넌트 프리픽스(s3://ardp/job/{job}/5/), documents_json 은 [{document_id, uri}].
set -euo pipefail
input=${1:?input_uri (s3://ardp/job/{job}/5/)}
output=${2:?output_uri (s3://…/ — 슬래시로 끝난다)}
callback=${3:-}
documents=${4:-[]}
url=${5:-http://localhost:8106}
curl -sS -w '  [HTTP %{http_code}]\n' -X POST "$url/v1/relation_analysis/execute" \
  -H 'content-type: application/json' \
  -d "{\"input_uri\":\"$input\",\"output_uri\":\"$output\",\"callback_url\":\"$callback\",\"parameters\":{\"documents\":$documents}}"
