#!/usr/bin/env bash
# 컴파일된 아티팩트가 «도는지» 확인한다. 빌드 성공은 검증이 아니다.
set -euo pipefail

BIN="${1:-dist/main.dist/ardp-engine}"
CONFIG_DIR="${ARDP_CONFIG_DIR:-config}"
export ARDP_CONFIG_DIR="$CONFIG_DIR"
export ARDP_PROFILE="${ARDP_PROFILE:-local}"

echo "── 1. 조립 상태 — AOT 레지스트리가 실렸는가"
OUT="$("$BIN" doctor)"
echo "$OUT"

EXPECTED=$(grep -c 'binding:' "$CONFIG_DIR/application.yaml" || true)
ACTUAL=$(echo "$OUT" | grep -cE '^\s+(comp|stor)' || true)
if [ "$ACTUAL" -lt "$EXPECTED" ]; then
  echo "조립된 컴포넌트가 부족하다 ($ACTUAL < $EXPECTED) — AOT 레지스트리를 확인한다" >&2
  exit 1
fi

echo "── 2. 파이프라인 완주 — 데이터 파일이 실렸는가"
"$BIN" run

echo "── 3. 링크 의존성"
ldd "$BIN" | grep -vE 'linux-vdso|ld-linux|libc\.so|libm\.so|libpthread|libdl' || true

echo "ok"
