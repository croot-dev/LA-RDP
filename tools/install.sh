#!/usr/bin/env bash
# 노트북 한 대에 LA-RDP 전체를 설치하고 올린다 — 인프라 3종 + 컴포넌트 9종.
#
#   bash tools/install.sh              전체 (점검 → 이미지 → 인프라 → 버킷 → 기동 → 헬스 → 센서)
#   bash tools/install.sh --check      점검만 한다. 아무것도 띄우지 않는다
#   bash tools/install.sh --skip-pull  외주 이미지를 다시 받지 않는다 (이미 받아 둔 경우)
#   bash tools/install.sh --no-sensors 센서를 켜지 않는다
#
# 다시 돌려도 된다. 이미 있는 .env · 버킷 · 컨테이너 · 데이터를 지우거나 덮어쓰지 않는다.
# 데이터를 지우는 명령(down -v · volume rm)은 이 스크립트에 없다.
#
# ── 전제 ─────────────────────────────────────────────────────────────
# · WSL(Ubuntu) 또는 리눅스 셸. docker · docker compose v2 · python3 · curl.
# · 사내망: Gitea 레지스트리(외주 이미지 3종)와 GPU 서버(LLM)에 닿아야 한다.
# · 레지스트리는 HTTP 다 — Docker 의 insecure-registries 에 등록하고 docker login 을 먼저 한다.
#
# 설정의 소스는 루트 .env 하나다. 주소 · 포트 · 이미지 태그를 여기 박지 않고 .env 에서 읽는다.
set -euo pipefail

check_only=false
skip_pull=false
sensors=true
for a in "$@"; do
  case "$a" in
    --check) check_only=true ;;
    --skip-pull) skip_pull=true ;;
    --no-sensors) sensors=false ;;
    -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "모르는 옵션: $a (--help)" >&2; exit 2 ;;
  esac
done

root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
COMPOSE=(docker compose --env-file .env)

step() { printf '\n\033[36m── %s\033[0m\n' "$*"; }
ok()   { printf '  \033[32m✓\033[0m %s\n' "$*"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$*"; }
die()  { printf '  \033[31m✗\033[0m %s\n' "$*" >&2; exit 1; }

# .env 에서 키 하나를 읽는다. 통째로 source 하지 않는다 — 값의 `$` · `#` 를 셸이 해석한다.
env_get() { sed -n "s/^$1=//p" .env 2>/dev/null | tail -n 1 | tr -d '\r'; }

# ── ① 도구 ───────────────────────────────────────────────────────────
step "① 도구 점검"
# Git Bash(MSYS)에는 docker 가 없다 — Docker 가 WSL 안에 있는 PC 에서는 WSL 셸에서 돌린다.
# 여기서 wsl.exe 로 넘겨 다시 실행하지 않는다: MSYS 가 인자의 경로를 바꿔 써서 «다른 곳»에서 돌 수 있다.
case "$(uname -s)" in
  MINGW*|MSYS*)
    if ! command -v docker >/dev/null 2>&1; then
      wsl_root=$(pwd -W 2>/dev/null | sed -E 's#^([A-Za-z]):#/mnt/\L\1#; s#\\#/#g')
      die "Git Bash 에는 docker 가 없다 — WSL(Ubuntu) 셸을 열어 돌린다:  cd ${wsl_root:-/mnt/d/lardp} && bash tools/install.sh $*"
    fi ;;
esac
for c in docker python3 curl; do
  command -v "$c" >/dev/null 2>&1 || die "$c 가 없다 — 설치한 뒤 다시 돌린다"
done
docker compose version >/dev/null 2>&1 || die "docker compose v2 가 없다 (docker-compose 가 아니라 docker compose)"
docker info >/dev/null 2>&1 || die "Docker 데몬에 닿지 않는다 — Docker 를 켠다 (WSL 은 Ubuntu 셸에서 sudo service docker start)"
ok "docker · compose · python3 · curl"

# ── ② .env ───────────────────────────────────────────────────────────
step "② .env 점검"
if [ ! -f .env ]; then
  cp .env.example .env
  warn ".env 가 없어 .env.example 에서 만들었다 — 모델 서버 주소 · 이미지 태그를 현행 값으로 맞춘다"
else
  ok ".env 있음 (덮어쓰지 않는다)"
fi

# compose 가 참조하는데 .env 에 없는 키 — compose 는 빈 문자열로 넣고 경고만 한다.
# 일부러 비운 키도 있으므로(예: 레이아웃 제공자가 docling 일 때의 LAYOUT_BASE_URL · MODEL) 멈추지 않고 알린다.
# 없으면 안 되는 키(이미지 · 포트)는 바로 아래 `config -q` 가 잡는다.
missing=$("${COMPOSE[@]}" config 2>&1 >/dev/null | grep -oE '[A-Z0-9_]+\\?" variable is not set' | grep -oE '^[A-Z0-9_]+' | sort -u || true)
for k in $missing; do warn ".env 에 없어 빈 값으로 들어간다: $k"; done
[ -z "$missing" ] || warn "일부러 비운 키가 아니면 .env 에 채운다"
"${COMPOSE[@]}" config -q || die "docker-compose.yml 또는 .env 가 올바르지 않다 — 위 메시지를 본다"
ok "compose 구성이 올바르다"

api_host=$(env_get ARDP_API_HOST)
[ "$api_host" = "localhost" ] || warn "ARDP_API_HOST=$api_host — 노트북 설치는 localhost 다. 그대로 두면 포털이 그 서버의 데이터를 보여 준다"
case "$(env_get ARDP_S3_PRESIGNED_URL_HOST)" in
  *localhost*|*127.0.0.1*) ;;
  *) warn "ARDP_S3_PRESIGNED_URL_HOST 가 localhost 가 아니다 — 포털의 산출물 내려받기가 실패한다" ;;
esac
s3json=infra/seaweedfs/s3.json
if [ -f "$s3json" ]; then
  grep -q "\"accessKey\": *\"$(env_get ARDP_S3_ACCESS_KEY)\"" "$s3json" \
    || warn "ARDP_S3_ACCESS_KEY 가 $s3json 과 다르다 — 모든 S3 요청이 403 으로 실패한다"
fi

# ── ③ 포트 ───────────────────────────────────────────────────────────
# 이미 이 프로젝트의 컨테이너가 떠 있으면 포트는 우리 것이다 — 그때는 보지 않는다.
step "③ 포트 점검"
if [ -n "$("${COMPOSE[@]}" ps -q 2>/dev/null)" ]; then
  ok "이 프로젝트의 컨테이너가 이미 떠 있다 — 건너뛴다"
else
  busy=""
  for k in ARDP_PORTAL_PORT ARDP_API_PORT ARDP_HANDLER_PORT ARDP_HANDLER_CALLBACK_PORT \
           ARDP_CONNECTOR_PORT ARDP_EXTRACTOR_PORT ARDP_DCE_PORT ARDP_GOVERNANCE_PORT \
           ARDP_PACKAGER_PORT ARDP_GD_PORT ARDP_PG_PORT ARDP_S3_PORT ARDP_S3_PORT_FILER \
           ARDP_S3_PORT_MASTER ARDP_FTP_PORT; do
    p=$(env_get "$k"); [ -n "$p" ] || continue
    if (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then busy="$busy $k=$p"; fi
  done
  if [ -n "$busy" ]; then
    for b in $busy; do warn "이미 쓰는 포트: $b"; done
    die "그 프로그램을 끄거나 .env 의 포트를 바꾼 뒤 다시 돌린다"
  fi
  ok "쓸 포트가 전부 비어 있다"
fi

if $check_only; then
  step "점검 끝 — 아무것도 띄우지 않았다"
  exit 0
fi

# ── ④ 외주 이미지 ────────────────────────────────────────────────────
step "④ 외주 이미지 받기 (extractor · domain-context · governance-builder)"
if $skip_pull; then
  ok "건너뛴다 (--skip-pull)"
else
  registry=$(env_get ARDP_EXTRACTOR_IMAGE); registry=${registry%%/*}
  if ! "${COMPOSE[@]}" pull extractor domain-context governance-builder; then
    echo >&2
    echo "  받지 못했다. 메시지에 따라:" >&2
    echo "    · server gave HTTP response to HTTPS client → /etc/docker/daemon.json 에" >&2
    echo "        { \"insecure-registries\": [\"$registry\"] } 를 넣고 Docker 를 다시 시작한다" >&2
    echo "    · unauthorized · denied → docker login $registry" >&2
    echo "    · timeout · no route   → 사내망/VPN 을 확인한다" >&2
    exit 1
  fi
  ok "외주 이미지 3종"
fi

# ── ⑤ 인프라 ─────────────────────────────────────────────────────────
step "⑤ 인프라 올리기 (postgres · seaweedfs · ftp)"
"${COMPOSE[@]}" up -d --wait postgres seaweedfs ftp || die "인프라가 healthy 가 되지 않았다 — docker compose logs postgres seaweedfs"
ok "postgres · seaweedfs healthy"

# ── ⑥ S3 버킷 ────────────────────────────────────────────────────────
# 버킷은 저절로 생기지 않는다. 없으면 domain-context 가 NoSuchBucket 으로 재시작을 반복한다.
bucket=$(env_get ARDP_S3_BUCKET); bucket=${bucket:-ardp}
step "⑥ S3 버킷 '$bucket'"
weed() { "${COMPOSE[@]}" exec -T seaweedfs sh -c "echo '$1' | weed shell" 2>/dev/null; }
if weed "s3.bucket.list" | grep -qE "(^|[[:space:]>])$bucket([[:space:]]|\$)"; then
  ok "이미 있다"
else
  weed "s3.bucket.create -name $bucket" >/dev/null || die "버킷을 만들지 못했다 — docker compose logs seaweedfs"
  weed "s3.bucket.list" | grep -qE "(^|[[:space:]>])$bucket([[:space:]]|\$)" || warn "버킷을 만들었지만 목록에서 확인하지 못했다 — domain-context 가 NoSuchBucket 으로 죽으면 여기를 본다"
  ok "만들었다"
fi

# ── ⑦ 전체 ───────────────────────────────────────────────────────────
step "⑦ 전체 서비스 올리기 (첫 실행은 이미지 빌드로 오래 걸린다)"
"${COMPOSE[@]}" up -d --build
for m in connector-migrate handler-migrate governance-migrate; do
  code=$(docker inspect -f '{{.State.ExitCode}}' "$("${COMPOSE[@]}" ps -aq "$m")" 2>/dev/null || echo "?")
  [ "$code" = "0" ] || die "$m 가 실패했다 (exit $code) — docker compose logs $m"
done
ok "migrate 3종 완료"

# ── ⑧ 헬스 ───────────────────────────────────────────────────────────
# frontend 는 첫 기동에 패키지 설치와 화면 빌드를 한다 — 그래서 넉넉히 기다린다.
step "⑧ 헬스 확인 (최대 20분)"
targets="
connector:$(env_get ARDP_CONNECTOR_PORT)/health
handler-api:$(env_get ARDP_HANDLER_CALLBACK_PORT)/health
governance:$(env_get ARDP_GOVERNANCE_PORT)/health
packager:$(env_get ARDP_PACKAGER_PORT)/health
extractor:$(env_get ARDP_EXTRACTOR_PORT)/health
domain-context:$(env_get ARDP_DCE_PORT)/health
governance-builder:$(env_get ARDP_GD_PORT)/health
app-api:$(env_get ARDP_API_PORT)/api/v1/health
handler-ui:$(env_get ARDP_HANDLER_PORT)/server_info
frontend:$(env_get ARDP_PORTAL_PORT)/
"
deadline=$((SECONDS + 1200))
pending="$targets"
while [ -n "$(echo $pending)" ]; do
  next=""
  for t in $pending; do
    name=${t%%:*}; url="http://localhost:${t#*:}"
    if [ "$(curl -s -o /dev/null -m 5 -w '%{http_code}' "$url" || true)" = "200" ]; then
      ok "$name  $url"
    else
      next="$next $t"
    fi
  done
  pending="$next"
  [ -z "$(echo $pending)" ] && break
  if [ "$SECONDS" -ge "$deadline" ]; then
    for t in $pending; do warn "응답 없음: ${t%%:*}  → docker compose logs --tail 50 ${t%%:*}"; done
    die "일부 서비스가 뜨지 않았다 — docker compose ps -a 로 상태를 본다"
  fi
  sleep 10
done

# ── ⑨ 센서 ───────────────────────────────────────────────────────────
# 센서는 기본이 STOPPED 다. 꺼져 있으면 Job 을 시작해도 run 이 REQUESTED 에서 움직이지 않는다.
if $sensors; then
  step "⑨ 센서 켜기"
  export ARDP_HANDLER_URL="http://localhost:$(env_get ARDP_HANDLER_PORT)"
  failed=""
  for s in activate_jobs_sensor connector_main_sensor extractor_main_sensor \
           governance_policy_snapshot_sensor governance_proposal_import_sensor \
           domain_context_semantic_analysis_sensor domain_context_relation_analysis_sensor \
           packager_bundling_sensor packager_publishing_sensor asset_events_sensor; do
    if python3 tools/dagsterctl.py sensor on "$s" >/dev/null 2>&1; then ok "$s"; else failed="$failed $s"; fi
  done
  for s in $failed; do warn "켜지 못했다: $s — $ARDP_HANDLER_URL 의 Automation 에서 켠다"; done
  warn "sweep_schedule 은 손으로 켠다 — $ARDP_HANDLER_URL → Automation (콜백이 안 온 run 의 만료 처리)"
fi

# ── 끝 ───────────────────────────────────────────────────────────────
step "끝"
cat <<MSG
  포털          http://localhost:$(env_get ARDP_PORTAL_PORT)
  API 문서      http://localhost:$(env_get ARDP_API_PORT)/docs
  Dagster       http://localhost:$(env_get ARDP_HANDLER_PORT)
  파일 보기     http://localhost:$(env_get ARDP_S3_PORT_FILER)

  남은 일 (스크립트가 하지 않는다)
    · 도메인 지식 넣기 — domain-context 의 지식 DB 가 비어 있다. 넣기 전에는 의미 분석이
      도메인 없이 돌고 제안 가져오기가 실패한다.
    · GPU 서버($(env_get ARDP_VESSL_IP)) 접근 — 닿지 않으면 추출 · 분석 작업이 실패한다.

  내리기        docker compose down        (데이터는 남는다. -v 를 붙이지 않는다)
MSG
