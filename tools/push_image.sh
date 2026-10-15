#!/usr/bin/env bash
# 외주 이미지를 우리 Gitea 레지스트리에 올린다.
#
#   tools/push_image.sh <원본> <이름> <태그>
#
#   원본  docker save 로 만든 tar(.tar · .tar.gz) 파일, 또는 이미 받아 둔 이미지(이름:태그 · ID)
#   이름  레지스트리 안의 이미지 이름 — 예: ardp-data-extractor · ardp-data-domainagent
#   태그  날짜 태그 — 예: prod-20261015 (외주 이미지는 날짜 태그로 둔다, .env.example)
#
# 예)
#   tools/push_image.sh ~/Downloads/extractor-prod-20261015.tar ardp-data-extractor prod-20261015
#   tools/push_image.sh lauren/data-extractor:1.4.0             ardp-data-extractor prod-20261015
#
# 레지스트리 주소는 루트 .env 의 ARDP_IMAGE_REGISTRY 다 (코드에 박지 않는다).
# 처음 한 번 `docker login <레지스트리 호스트>` 가 필요하다. 이미 있는 태그는 덮어쓰지 않는다 —
# 같은 태그가 다른 내용을 가리키면 어느 서버가 무엇을 띄웠는지 알 수 없게 된다. 덮어쓰려면 --force.
set -euo pipefail

usage() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

force=false
args=()
for a in "$@"; do
  case "$a" in
    --force) force=true ;;
    -h|--help) usage ;;
    *) args+=("$a") ;;
  esac
done
[ "${#args[@]}" -eq 3 ] || usage
source_ref=${args[0]}
name=${args[1]}
tag=${args[2]}

# ── 레지스트리 주소 — 루트 .env 하나에서 읽는다 ───────────────────────
root=$(cd "$(dirname "$0")/.." && pwd)
registry=${ARDP_IMAGE_REGISTRY:-}
if [ -z "$registry" ] && [ -f "$root/.env" ]; then
  registry=$(grep -E '^ARDP_IMAGE_REGISTRY=' "$root/.env" | tail -1 | cut -d= -f2- | tr -d '\r"' || true)
fi
[ -n "$registry" ] || { echo "ARDP_IMAGE_REGISTRY 가 없다 — 루트 .env 에 적는다 (예: 10.240.1.10:3030/ardp)" >&2; exit 1; }
target="$registry/$name:$tag"

# ── ① 원본을 로컬 이미지로 ────────────────────────────────────────────
if [ -f "$source_ref" ]; then
  echo "① tar 를 읽는다: $source_ref"
  loaded=$(docker load -i "$source_ref")
  echo "$loaded"
  # `Loaded image: repo:tag` 또는 `Loaded image ID: sha256:…` — 여럿이면 멈춘다 (무엇을 올릴지 모른다).
  refs=$(sed -n -e 's/^Loaded image: //p' -e 's/^Loaded image ID: //p' <<< "$loaded")
  if [ "$(grep -c . <<< "$refs")" -ne 1 ]; then
    echo "tar 안에 이미지가 하나가 아니다 — 올릴 이미지를 이름으로 지정해 다시 부른다:" >&2
    echo "$refs" >&2
    exit 1
  fi
  local_ref=$refs
else
  local_ref=$source_ref
  if ! docker image inspect "$local_ref" >/dev/null 2>&1; then
    echo "① 로컬에 없다 — 받아 온다: $local_ref"
    docker pull "$local_ref"
  fi
fi

# ── ② 무엇을 올리는지 보여 준다 — 외주 이미지는 포트 · 실행 명령이 계약과 다를 수 있다 ──
echo "② 올릴 이미지: $local_ref"
docker image inspect "$local_ref" --format '   ID       {{.Id}}
   생성     {{.Created}}
   CMD      {{json (index .Config "Cmd")}}
   ENTRY    {{json (index .Config "Entrypoint")}}
   포트     {{json (index .Config "ExposedPorts")}}'

# ── ③ 같은 태그가 이미 있으면 멈춘다 ────────────────────────────────
if docker manifest inspect --insecure "$target" >/dev/null 2>&1; then
  if [ "$force" != true ]; then
    echo "③ 이미 있는 태그다: $target — 다른 태그를 쓰거나 --force" >&2
    exit 1
  fi
  echo "③ 이미 있는 태그를 덮어쓴다 (--force): $target"
fi

# ── ④ 태그를 붙여 올린다 ─────────────────────────────────────────────
docker tag "$local_ref" "$target"
echo "④ 올린다: $target"
if ! docker push "$target"; then
  echo "올리지 못했다 — 처음이면 \`docker login ${registry%%/*}\` 를 먼저 한다" >&2
  exit 1
fi

digest=$(docker image inspect "$target" --format '{{range .RepoDigests}}{{println .}}{{end}}' | grep "^$registry/$name@" | head -1 || true)
echo
echo "끝 — ${digest:-$target}"
echo "띄우려면 .env 의 이미지 키를 바꾼다. 예:"
echo "  ARDP_EXTRACTOR_IMAGE=$target"
