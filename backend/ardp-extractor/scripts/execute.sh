#!/usr/bin/env bash
# 요청 한 번 보내 보기 — EX-IF-002.
#   scripts/execute.sh <input_uri> <output_uri> [callback_url] [extractor_url]
set -euo pipefail
input=${1:?input_uri (s3://…/a.pdf)}
output=${2:?output_uri (s3://…/ — 슬래시로 끝난다)}
callback=${3:-}
url=${4:-http://localhost:8101}
curl -sS -w '  [HTTP %{http_code}]\n' -X POST "$url/main/execute" \
  -H 'content-type: application/json' \
  -d "{\"input_uri\":\"$input\",\"output_uri\":\"$output\",\"callback_url\":\"$callback\",\"parameters\":{}}"
