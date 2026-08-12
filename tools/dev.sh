#!/usr/bin/env bash
# 개발 서버 기동 도우미 — **포트를 «조용히» 옮기지 않는다.**
#
# ── 왜 스크립트가 필요한가 ────────────────────────────────────────────
# Next 는 3000 이 막혀 있으면 3001 로 옮겨서 «뜬다». 그런데 BFF 는 여전히
# ARDP_WEB_ORIGIN(기본 3000)을 부르므로, 화면은 정상으로 보이는데 데이터가
# 전부 비어 있게 된다. 예외도 안 난다 — 화면 로더가 fallback 으로 삼키기 때문이다.
# 「떴는데 틀린 것」은 「안 뜬 것」보다 나쁘다. 그래서 여기서 먼저 막는다.
#
# ── 왜 기본이 «자동 종료»가 아닌가 ────────────────────────────────────
# 8000·3000 은 흔한 포트다. 거기 떠 있는 것이 이 프로젝트의 것이라는 보장이 없다.
# 남의 프로세스를 말없이 죽이는 도구는 언젠가 한 번 크게 사고를 낸다.
# 기본은 «멈추고 알려주기», 죽이는 것은 FORCE=1 로 «명시적으로» 요청할 때만.
#
#   tools/dev.sh check  8000 3000     포트가 비었는지 본다
#   tools/dev.sh free   8000 3000     리스너를 종료한다 (make dev-down)
#   FORCE=1 tools/dev.sh check ...    막혀 있으면 죽이고 진행한다
set -euo pipefail

#: 리스닝 중인 PID 목록. 플랫폼마다 도구가 달라 여기서 한 번만 흡수한다.
listeners() {
    local port="$1"
    if command -v lsof >/dev/null 2>&1; then
        lsof -ti "tcp:${port}" -sTCP:LISTEN 2>/dev/null || true
    elif command -v ss >/dev/null 2>&1; then
        ss -ltnp "sport = :${port}" 2>/dev/null |
            grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u || true
    elif command -v netstat >/dev/null 2>&1; then
        # Git Bash / Windows. LISTENING 상태만 고르고 마지막 열이 PID 다.
        netstat -ano 2>/dev/null |
            tr -d '\r' |
            awk -v p=":${port}" '$1 ~ /^TCP/ && $2 ~ p"$" && $4 == "LISTENING" {print $5}' |
            sort -u || true
    fi
}

kill_pid() {
    local pid="$1"
    if command -v taskkill >/dev/null 2>&1; then
        taskkill //F //PID "$pid" >/dev/null 2>&1 || true   # Windows
    else
        kill -9 "$pid" >/dev/null 2>&1 || true
    fi
}

free_port() {
    local port="$1" found=0
    for pid in $(listeners "$port"); do
        found=1
        echo "  :${port} 사용 중인 PID ${pid} 종료"
        kill_pid "$pid"
    done
    [ "$found" = 0 ] && echo "  :${port} 비어 있음"
    return 0
}

check_port() {
    local port="$1"
    local pids
    pids="$(listeners "$port" | tr '\n' ' ' | sed 's/ *$//')"
    [ -z "$pids" ] && return 0

    if [ "${FORCE:-0}" = "1" ]; then
        free_port "$port"
        sleep 1
        return 0
    fi

    cat >&2 <<MSG
포트 ${port} 이 이미 사용 중이다 (PID: ${pids}).

  이 프로젝트의 잔여 프로세스라면   make dev-down
  그대로 죽이고 띄우려면            make dev FORCE=1

자동으로 죽이지 않는 이유: 거기 떠 있는 것이 이 프로젝트의 것이라는 보장이 없다.
MSG
    return 1
}

command="${1:-check}"
shift || true
status=0
for port in "$@"; do
    case "$command" in
        check) check_port "$port" || status=1 ;;
        free) free_port "$port" ;;
        *) echo "알 수 없는 명령: ${command}" >&2; exit 2 ;;
    esac
done
exit "$status"
