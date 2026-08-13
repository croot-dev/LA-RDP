# Gitea Actions 러너 — 우분투 서버에 «실행자»만 둔다

> **상황** — `.gitea/workflows/ci.yml` 이 「레이블과 일치하는 온라인 러너가 없습니다」로 멈춰 있다.
> **전제** — 개발은 로컬 윈도우에서 한다. 우분투 서버는 **push 된 결과를 실행할 뿐**이고,
> 그 서버에 개발 도구를 설치하지 않는다.
>
> 기준 버전: Gitea Runner **3.1.0** (2026-08-06). 예전 이름 `act_runner` 는 `gitea-runner` 로,
> 이미지는 `gitea/act_runner` 에서 **`gitea/runner`** 로 바뀌었다. 옛 이미지는 deprecated 다.
> 인터넷의 오래된 글을 그대로 따라 하면 여기서부터 어긋난다.

---

## 0. 이 에러가 뜻하는 것

Gitea 는 워크플로우를 등록만 해 두고, 실행은 **별도 프로세스인 러너** 에 맡긴다.
`ci.yml` 의 모든 잡은 `runs-on: ubuntu-latest` 라고 선언했고, Gitea 는 그 문자열과
«같은 레이블» 을 가진 온라인 러너를 찾는다. 못 찾으면 잡은 영원히 대기한다.

원인은 언제나 둘 중 하나다.

| | 확인하는 곳 |
|---|---|
| 러너가 **한 대도 없다** (가장 흔함) | 리포 → Settings → Actions → Runners 가 비어 있다 |
| 러너는 있는데 레이블에 `ubuntu-latest` 가 **없다** | 같은 화면 Labels 열 |

Gitea Actions 에는 GitHub 같은 «클라우드 러너 풀» 이 없다. **`ubuntu-latest` 는 우리가
직접 정의해서 등록하는 이름표**이지, 어디선가 제공되는 머신 종류가 아니다.
이 문서는 그 이름표를 우분투 서버에 붙이는 절차다.

## 1. 경계 — 무엇이 어디서 도는가

```
윈도우 로컬                    우분투 서버
─────────────                 ────────────────────────────────
편집 · uv run pytest    push   Gitea (리포 · 잡 큐)
git commit / push       ────▶      │  「누가 ubuntu-latest 인가」
                                   ▼
                               gitea-runner   ← 이 문서가 세우는 것
                                   │  잡 하나당 컨테이너 하나
                                   ▼
                               docker build / pytest / pnpm
```

**윈도우에는 아무것도 설치하지 않는다.** 러너는 우분투 서버에서만 돈다.
개발 머신이 CI 에 참여하지 않는다는 것이 이 구성의 요점이고, 그래서 노트북을 닫아도
파이프라인은 계속 돈다.

그리고 **우분투 서버에도 uv · node · pnpm 을 설치하지 않는다.** 잡은 컨테이너 안에서 돌고
런타임은 그 이미지가 갖고 있다. 서버에 필요한 것은 Docker 하나다.

---

## 2. 사전 확인 — 그리고 우리 서버의 실제 값

### 2.1 확정된 값 (2026-08-12 확인)

| | |
|---|---|
| Gitea | `docker.gitea.com/gitea:1.27.1` — docker compose, `~/app/gitea/docker-compose.yml` |
| 컨테이너 · 서비스명 | 둘 다 `gitea` |
| 포트 매핑 | `3030 → 3000` (SSH 는 `2223 → 22`) |
| ROOT_URL | `http://10.240.1.10:3030/` |
| **러너가 쓸 인스턴스 URL** | **`http://10.240.1.10:3030`** |
| 데이터 | 네임드 볼륨 `gitea-data` → 컨테이너의 `/data` |
| `app.ini` | 호스트에 없다. **`/data/gitea/conf/app.ini`** (컨테이너 안) |

Gitea 1.27 은 Actions 가 **기본 on** 이므로 `[actions]` 섹션을 손댈 일이 없다.
확인하고 싶으면 컨테이너 안을 본다.

```bash
cd ~/app/gitea
docker compose exec -T gitea cat /data/gitea/conf/app.ini | grep -A5 '^\[actions\]'
docker compose exec -T gitea gitea --version
```

### 2.2 나머지 확인

```bash
docker version                       # 클라이언트·서버 둘 다 나와야 한다
systemctl is-active docker           # active

# 러너와 «잡 컨테이너» 가 Gitea 에 닿는 주소인가 — localhost 는 답이 아니다
curl -fsS http://10.240.1.10:3030/api/v1/version
```

> `ufw` 를 켜 두었다면 docker 브리지 대역(`172.16.0.0/12`)에서 `3030` 으로 들어오는 것을
> 막고 있지 않은지 본다. 잡 컨테이너는 호스트의 LAN IP 를 거쳐 Gitea 에 붙는다.

### localhost 를 쓰면 안 되는 이유

잡은 별도 컨테이너에서 돌고, `actions/checkout` 은 그 컨테이너 안에서 Gitea 를 clone 한다.
컨테이너 안의 `localhost` 는 그 컨테이너 자신이다. **인스턴스 URL 은 서버의 LAN IP 나
도메인이어야 한다.** 이걸 틀리면 러너는 online 으로 보이는데 checkout 에서
connection refused 로 죽는다 — 원인 찾기 가장 나쁜 종류의 실패다.

자체 서명 인증서로 HTTPS 를 쓰고 있다면 `config.yaml` 에 `runner.insecure: true` 를 켜거나,
CA 를 서버 트러스트 스토어에 넣는다.

---

## 3. 등록 토큰 — 어느 레벨에 붙일 것인가

러너는 **자기가 어느 범위의 잡을 받을지** 를 등록 시점에 정한다. 그 범위가 토큰에 박혀 있다.

| 레벨 | 우리 서버에서의 URL | 쓸 때 |
|---|---|---|
| **리포** | `http://10.240.1.10:3030/<owner>/ardp/settings/actions/runners` | 이 리포만. **처음이면 이걸로 시작한다** |
| 조직 | `http://10.240.1.10:3030/<org>/settings/actions/runners` | 같은 조직 리포들이 공유 |
| 인스턴스 | `http://10.240.1.10:3030/-/admin/actions/runners` | 전체 공유. 서버가 한 대면 결국 여기로 온다 |

### 3.1 UI 에서 받는다 (권장)

1. 위 URL 을 연다 (`<owner>` 는 리포 소유 계정·조직명).
2. 오른쪽 **「Create new runner」** 를 누른다.
3. 뜨는 안내 중 **`REGISTRATION TOKEN`** 값만 복사한다.
   같은 화면에 `docker run ...` 예시가 함께 나오는데, **그건 무시한다** — 옛 `act_runner`
   기준이라 4장의 구성과 다르다. 우리에게 필요한 것은 토큰 문자열 하나뿐이다.
4. 4장의 `.env` 에 넣는다.

```bash
cd ~/app/gitea-runner
echo 'GITEA_RUNNER_REGISTRATION_TOKEN=<복사한 토큰>' > .env
chmod 600 .env
```

> Runners 탭이 안 보이면 리포에서 Actions 가 꺼진 것이다 —
> Settings → Repository → Advanced Settings → **Enable Repository Actions** 를 켠다.

### 3.2 CLI 로 받는다

docker compose 로 띄운 Gitea 이므로 컨테이너 안에서 실행한다.

```bash
cd ~/app/gitea
docker compose exec -T -u git gitea gitea actions generate-runner-token
```

조직·리포 단위 토큰이 필요하면 `--scope <owner>` 또는 `--scope <owner>/<repo>` 를 붙인다.
플래그를 생략하면 **인스턴스 레벨** 토큰이 나온다. 붙일 범위를 착각하기 쉬운 지점이라,
처음에는 UI 쪽(3.1)이 안전하다.

> 바이너리 설치였다면 `sudo -u git gitea --config /etc/gitea/app.ini actions generate-runner-token`
> 이지만, 우리 환경에는 호스트에 `gitea` 바이너리도 `app.ini` 도 없다.

### 3.3 이 토큰의 수명

**첫 등록에서 한 번 쓰이고 끝난다.** 등록이 성공하면 `~/app/gitea-runner/data/.runner` 에
영구 토큰이 저장되고, 그 뒤로는 `.env` 의 값을 바꾸든 지우든 아무 영향이 없다.
러너를 새로 만들려면 `data/` 를 지우고 **새 토큰**을 받아야 한다 (8장).

---

## 4. 설치 — A안: docker compose (권장)

호스트를 더럽히지 않는다. 러너 자체도 컨테이너다.

Gitea 와 나란히 둔다. **같은 compose 파일에 넣지 않는다** — 러너는 Gitea 보다 자주
갈아끼우게 되고, 수명이 다른 것을 한 파일에 묶으면 하나를 만질 때 다른 하나가 흔들린다.

```bash
mkdir -p ~/app/gitea-runner && cd ~/app/gitea-runner
```

### `~/app/gitea-runner/.env`

```bash
GITEA_RUNNER_REGISTRATION_TOKEN=<3장에서 받은 등록 토큰>
```

```bash
chmod 600 .env
```

### `~/app/gitea-runner/docker-compose.yml`

```yaml
services:
  runner:
    image: docker.io/gitea/runner:3.1.0
    container_name: gitea-runner
    restart: always
    environment:
      CONFIG_FILE: /config.yaml
      GITEA_INSTANCE_URL: "http://10.240.1.10:3030"
      GITEA_RUNNER_REGISTRATION_TOKEN: "${GITEA_RUNNER_REGISTRATION_TOKEN}"
      GITEA_RUNNER_NAME: "ardp-ubuntu-01"
    volumes:
      - ./config.yaml:/config.yaml:ro
      - ./data:/data
      - /var/run/docker.sock:/var/run/docker.sock
```

레이블은 `config.yaml` 에만 적는다. 두 군데에 적으면 나중에 한쪽만 고치고 왜 안 바뀌는지
찾게 된다.

**태그는 고정한다.** `latest` 로 두면 어느 날 메이저가 올라가서 안 되던 것이 되고
되던 것이 안 된다. CI 인프라에서 그건 가장 비싼 종류의 놀라움이다.

> **dind 변형** — `gitea/runner:3.1.0-dind` 또는 `-dind-rootless` 를 쓰면 러너가 자기 안에
> 격리된 Docker 데몬을 띄운다. `privileged: true` 가 필요하고 호스트 소켓 마운트는 뺀다.
> 호스트 데몬을 잡에 노출하지 않아 안전하지만, 빌드 캐시가 호스트와 분리돼 첫 빌드가 느리고
> QEMU binfmt 등록(5.3절)이 안 된다. **먼저 위 구성으로 돌려 보고, 신뢰 경계가 필요해지면 옮긴다.**

### `~/app/gitea-runner/config.yaml`

골격은 러너가 직접 뽑아 준다.

```bash
cd ~/app/gitea-runner
docker run --rm --entrypoint="" docker.io/gitea/runner:3.1.0 \
  gitea-runner generate-config > config.yaml
```

기본값이 대부분 맞다. 이 리포에서 손댈 것은 이 정도다.

```yaml
runner:
  capacity: 3                  # 동시에 돌릴 잡 수. ci.yml 은 병렬 갈래가 4개다
  timeout: 3h
  workdir_cleanup_age: 24h
  labels:
    - "ubuntu-latest:docker://docker.gitea.com/runner-images:ubuntu-latest"
    - "ubuntu-24.04:docker://docker.gitea.com/runner-images:ubuntu-24.04"
    - "ubuntu-22.04:docker://docker.gitea.com/runner-images:ubuntu-22.04"

cache:
  enabled: true                # 3.x 는 host 를 비워 두면 알아서 잡는다

container:
  network: ""                  # 비우면 잡마다 네트워크를 따로 만든다
  privileged: false
  valid_volumes: []
  docker_host: ""              # 비우면 자동 탐지 + 잡 컨테이너에 소켓을 물린다
  force_pull: false            # 매 잡마다 이미지를 다시 당기지 않는다

health_check:
  enabled: true
  min_free_disk_space_mb: 8192 # 여유가 없으면 잡을 가져오지 않는다
```

`ci.yml` 은 `ubuntu-latest` 만 쓰지만 셋을 다 등록해 둔다. 나중에 특정 잡을 22.04 로
고정하고 싶어질 때 러너를 다시 만지지 않아도 된다.

### 레이블 문법

```
<이름>[:<스키마>[:<인자>]]          스키마 기본값은 host
ubuntu-latest:docker://docker.gitea.com/runner-images:ubuntu-latest
└─ runs-on 과 대조되는 이름       └─ 그 이름으로 잡이 오면 띄울 이미지
```

**왼쪽은 계약이고 오른쪽은 구현이다.** 둘 사이에 강제되는 관계는 없다 —
`ubuntu-latest` 라는 이름에 알파인을 붙여도 Gitea 는 막지 않는다.

`<이름>:host` 로 쓰면 컨테이너 없이 호스트에서 직접 돈다. 그러면 서버에 uv·node·pnpm 을
다 깔아야 하고 잡이 호스트를 오염시킨다. **이 리포에서는 쓰지 않는다.**
(쓰더라도 이름을 `linux_amd64:host` 처럼 구분되게 지어, `ubuntu-latest` 잡이 실수로
샌드박스 밖에서 도는 일을 막는다.)

### 띄운다

```bash
cd ~/app/gitea-runner
docker compose up -d
docker compose logs -f
```

`runner registered successfully` 가 보이면 끝이다. Gitea 의 Runners 화면을 새로고침하면
초록색 online 과 함께 레이블 세 개가 보인다.

**등록 토큰은 첫 기동에서만 쓰인다.** `./data/.runner` 가 생긴 뒤로는 무시된다.

---

## 4-B. 설치 — B안: systemd 바이너리

컨테이너 안의 컨테이너가 부담스러울 때. 동작은 A안과 같다.

```bash
VER=3.1.0
curl -fsSL -o /tmp/gitea-runner \
  "https://dl.gitea.com/gitea-runner/${VER}/gitea-runner-${VER}-linux-amd64"
sudo install -m755 /tmp/gitea-runner /usr/local/bin/gitea-runner

sudo useradd -r -m -d /var/lib/gitea-runner gitea-runner
sudo usermod -aG docker gitea-runner       # 호스트 Docker 접근 — 사실상 root 권한이다
sudo mkdir -p /etc/gitea-runner
gitea-runner generate-config | sudo tee /etc/gitea-runner/config.yaml
# 4장과 같은 방식으로 labels 를 고친다

cd /var/lib/gitea-runner
sudo -u gitea-runner env GITEA_RUNNER_REGISTRATION_TOKEN='<등록 토큰>' \
  gitea-runner -c /etc/gitea-runner/config.yaml register --no-interactive \
    --instance http://10.240.1.10:3030 \
    --name ardp-ubuntu-01
```

> 토큰은 `--token` 대신 환경변수나 `--token-file` 로 넘긴다. `--token` 은 `ps` 목록과
> 셸 히스토리에 남는다.

`/etc/systemd/system/gitea-runner.service`:

```ini
[Unit]
Description=Gitea Actions runner
Documentation=https://docs.gitea.com/runner/
After=docker.service
Requires=docker.service

[Service]
Type=simple
ExecStart=/usr/local/bin/gitea-runner daemon --config /etc/gitea-runner/config.yaml
ExecReload=/bin/kill -s HUP $MAINPID
WorkingDirectory=/var/lib/gitea-runner
User=gitea-runner
Group=gitea-runner
TimeoutSec=0
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gitea-runner
sudo journalctl -u gitea-runner -f
```

### 대가를 명시해 둔다

`docker_host` 가 비어 있으면 러너는 **호스트의 docker.sock 을 모든 잡 컨테이너에 물린다.**
잡 안에서 `docker run -v /:/host` 한 줄이면 호스트 root 다. 즉 **리포에 push 할 수 있는
사람 = 서버 root** 다. 사내 신뢰 경계가 그걸 허용하지 않으면 `-dind-rootless` 로 간다.

---

## 5. 이 리포의 `ci.yml` 이 러너에 «실제로» 요구하는 것

러너가 online 이 된 다음 깨지는 것들은 대부분 여기 있다.

### 5.1 잡 안에서 `docker build` 가 돌아야 한다 — 확인 완료

`web` · `engine` · `orchestrator` 세 잡이 `docker build` 를 직접 부른다.
따라서 **잡 이미지에 docker CLI 가 있어야 하고, 도달 가능한 데몬이 있어야 한다.**
데몬 쪽은 4장 구성이 해결한다(호스트 소켓이 잡 컨테이너에 마운트된다).

CLI 쪽은 이미지마다 다르므로 짐작하면 안 되지만, **우리가 고른 이미지는 확인했다.**
`docker.gitea.com/runner-images:ubuntu-latest` (= 24.04, amd64) 레이어를 열어 본 결과:

| | |
|---|---|
| `/usr/bin/docker` · `/usr/bin/dockerd` | 있다 |
| `/usr/libexec/docker/cli-plugins/docker-buildx` | 있다 |
| `/opt/acttoolcache/node/` — 20.20.2 · 24.18.0 | 있다 (`actions/setup-node@v4` 가 툴 캐시에서 바로 집는다) |
| `git` · `jq` · `curl` | 있다 |

**따라서 이 리포의 `ci.yml` 은 이미지 교체 없이 그대로 돈다.** 아래 5.1-a 는 나중에
다른 이미지로 바꿀 때를 위해 남겨 둔다.

<details>
<summary>5.1-a 이미지를 바꿨을 때 — 확인용 프로브 워크플로우</summary>

임시 브랜치에 push 해서 확인하고 지운다.

```yaml
# .gitea/workflows/_probe.yml  — 확인용, 끝나면 삭제
name: probe
on: [push]
jobs:
  probe:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: |
          echo "--- 러너가 가진 것 ---"
          git --version
          node --version   || echo "NO node"
          docker version   || echo "NO docker"
          docker buildx version || echo "NO buildx"
```

`NO docker` 가 나오면 이미지를 바꾼다.

| 선택지 | |
|---|---|
| `docker.gitea.com/runner-images:ubuntu-22.04-full` | GitHub 러너 환경에 맞춘 것. 확실하지만 **십수 GB** 다 (amd64 전용) |
| 직접 만든 최소 이미지 | 아래 Dockerfile. 400MB 안쪽 |

```dockerfile
# ~/app/gitea-runner/runner-image/Dockerfile
FROM docker.gitea.com/runner-images:ubuntu-22.04
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
      docker.io docker-buildx \
 && rm -rf /var/lib/apt/lists/*
```

```bash
docker build -t ardp-ci-runner:22.04 ~/app/gitea-runner/runner-image
# config.yaml 의 레이블을 ubuntu-latest:docker://ardp-ci-runner:22.04 로 바꾸고
docker compose restart
```

> 로컬에서 만든 이미지를 쓰려면 `container.force_pull: false` 여야 한다.
> `true` 면 러너가 레지스트리에서 당기려 하다 실패한다.

</details>

### 5.2 액션은 **github.com 에서** 내려온다

`actions/checkout@v4` · `astral-sh/setup-uv@v4` · `actions/setup-node@v4` 는 Gitea 안에 없다.
Gitea 의 `[actions] DEFAULT_ACTIONS_URL` 기본값이 `github` 이라 러너가
`https://github.com/actions/checkout.git` 을 clone 한다.

- **서버와 잡 컨테이너에 github.com 아웃바운드가 열려 있어야 한다.**
- 프록시 뒤라면 러너의 `http_proxy`/`https_proxy`/`no_proxy` 를 설정한다.
  3.x 는 이 값을 잡·서비스·`docker build` 까지 자동 전파한다.
- `setup-uv` · `setup-node` 는 github.com **API** 로 릴리스를 조회한다. 인증 없는 IP 는
  시간당 60회 제한이라, 잡이 몰리면 `API rate limit exceeded` 로 흔들릴 수 있다.
  잦아지면 `runner.github_mirror` 로 미러를 지정하거나 액션을 Gitea 에 올리고
  `DEFAULT_ACTIONS_URL=self` 로 돌린다.
- 오프라인 환경이면 `cache.offline_mode: true` 로 받아 둔 액션을 재사용한다.

### 5.3 `engine` 잡의 arm64 매트릭스는 지금 실패한다

```yaml
strategy:
  matrix:
    arch: [amd64, arm64]
```

amd64 서버에서 `--platform linux/arm64` 를 빌드하려면 QEMU binfmt 등록이 필요하고,
Nuitka 컴파일을 에뮬레이션으로 돌리면 **수십 분 단위**로 늘어진다. 셋 중 하나를 고른다.

1. **arm64 를 매트릭스에서 뺀다** — arm64 배포 대상이 아직 없다면 이게 맞다.
   `ci.yml` 주석이 이미 「Nuitka 는 크로스 컴파일러가 아니다」라고 적어 두었다. 그 말대로
   arm64 산출물은 arm64 머신에서 만드는 것이 정답이지 QEMU 가 정답이 아니다.
2. **arm64 러너를 한 대 더 등록한다** — 레이블을 `ubuntu-latest-arm64` 로 주고
   `runs-on: ${{ matrix.arch == 'arm64' && 'ubuntu-latest-arm64' || 'ubuntu-latest' }}` 로 가른다.
3. **QEMU 로 버틴다** — 호스트에 한 번만 등록하면 된다.
   ```bash
   docker run --privileged --rm tonistiigi/binfmt --install arm64
   ```
   재부팅하면 사라지므로 systemd 유닛이나 `@reboot` 로 고정한다.
   dind-rootless 안에서는 이 등록이 안 된다.

**권장은 1번이다.** 지금 필요하지 않은 아키텍처 때문에 CI 한 바퀴가 40분이 되면,
사람들은 CI 를 보지 않기 시작한다. 그게 실패한 CI 보다 나쁘다.

### 5.4 `capacity` 와 병렬도

`architecture` 뒤에 `engine-tests` · `orchestrator` 가, 그 뒤에 `engine` 이 arch 두 개로
갈라진다. `web` 은 처음부터 독립이다. `capacity: 1` 이면 전부 직렬로 돌아 한 바퀴가 길어진다.
서버 코어 수를 보고 2~4 로 준다.

### 5.5 디스크

`engine` 잡은 Nuitka 빌드다. 이미지·레이어·워크스페이스가 빠르게 쌓인다.

```yaml
runner:
  workdir_cleanup_age: 24h
health_check:
  enabled: true
  min_free_disk_space_mb: 8192    # 여유가 없으면 잡을 가져오지 않는다
```

여기에 주간 `docker system prune -af --volumes` 를 cron 으로 걸어 둔다.

---

## 6. 확인 순서

```bash
# 1) 러너가 살아 있는가
cd ~/app/gitea-runner && docker compose logs --tail=50 runner

# 2) Gitea 가 online 으로 보는가 + 레이블이 맞는가
#    http://10.240.1.10:3030/<owner>/ardp/settings/actions/runners
#    Labels 열에 ubuntu-latest 가 있어야 한다

# 3) 잡이 실제로 집히는가 — 윈도우 로컬에서
git commit --allow-empty -m "ci: 러너 확인" && git push
#    Actions 탭에서 대기 → 실행 으로 바뀌면 성공이다
```

첫 잡은 러너 이미지(약 590MB)를 당기느라 몇 분 걸린다. 두 번째부터는 즉시 시작한다.

---

## 7. 흔한 실패

| 증상 | 원인 | 조치 |
|---|---|---|
| 「레이블과 일치하는 온라인 러너가 없습니다」 그대로 | 레이블에 `ubuntu-latest` 없음 | 9장 |
| 러너는 online 인데 잡이 계속 대기 | 다른 레벨(리포 vs 조직)에 등록됨 | 이 리포가 보는 레벨에 등록 |
| `Cannot connect to the Docker daemon` | 잡 이미지에 docker CLI 없음 / 소켓 미마운트 | 5.1 프로브 |
| checkout 에서 `connection refused` | 인스턴스 URL 이 `localhost` | LAN IP·도메인으로 재등록 |
| `x509: certificate signed by unknown authority` | 자체 서명 HTTPS | `runner.insecure: true` 또는 CA 신뢰 |
| 액션 다운로드 실패 / DNS 오류 | github.com 아웃바운드 차단 | 5.2 |
| `no space left on device` | 이미지·빌드 캐시 누적 | 5.5 |
| 두 러너가 서로의 잡을 취소 | 같은 `.runner` 파일을 공유 | 3.x 는 프로세스마다 별도 파일이 필수다 |
| 재기동 후 러너가 중복 등록 | `./data` 볼륨이 날아감 | `./data` 를 유지하는지 확인 |

---

## 8. 러너 재설치·정리

```bash
cd ~/app/gitea-runner
docker compose down
rm -rf ./data          # .runner 가 사라지면 러너는 자기 신원을 잃는다
```

그다음 Gitea 의 Runners 화면에서 남은 항목을 **Delete** 하고, 새 등록 토큰으로 3~4장을
다시 밟는다. `./data` 를 지우지 않은 채 토큰만 바꿔 재기동하면 기존 등록이 그대로 쓰이므로
아무 일도 일어나지 않는다.

## 9. 레이블을 나중에 바꾸는 법

**재등록은 필요 없다.** 3.x 의 우선순위는 이렇다.

```
daemon --labels 플래그  >  config.yaml 의 runner.labels  >  .runner 파일의 labels
```

```bash
vi ~/app/gitea-runner/config.yaml     # runner.labels 수정
docker compose restart               # 또는 sudo systemctl restart gitea-runner
```

Gitea UI 의 러너 상세 화면에서도 직접 편집할 수 있다. 어느 쪽이든 **바꾼 뒤 Runners 화면의
Labels 열로 반영을 눈으로 확인한다** — 설정 파일을 고쳤다는 사실과 서버가 그렇게 안다는
사실은 다른 것이고, 이 에러는 정확히 그 틈에서 나온다.

---

## 10. 결과적으로 개발 루프는 이렇게 된다

| 어디서 | 무엇을 |
|---|---|
| 윈도우 | 편집 · `uv run pytest tests/unit` 같은 **빠른 검사만** · commit · push |
| 우분투 | `ci.yml` 전체 — 구조 검사 · 계약 드리프트 · Nuitka 빌드 · 이미지 빌드 |

윈도우에서 CI 전체를 재현하려 하지 않는다. `docker build -f build/Dockerfile.engine` 같은
것은 로컬에서 굳이 돌릴 이유가 없고, 돌리면 리눅스 전용 경로에서 어긋난다.
**로컬은 「빠르게 틀렸는지 아는 곳」이고 러너는 「맞다고 선언하는 곳」이다.**

워크플로우 자체를 고칠 때만 예외다. YAML 을 고칠 때마다 push 하며 확인하면 커밋 로그가
`ci: fix` 로 도배된다. 그럴 때는 우분투 서버에서 러너 바이너리의 로컬 실행을 쓴다 —
`gitea-runner exec --workflows .gitea/workflows/ci.yml --job architecture`.
**워크플로우를 고치는 일과 코드를 고치는 일은 다른 루프다.**

`make infra-up` 으로 뜨는 postgres·seaweedfs·otel 은 러너와 무관하다.
`ci.yml` 은 인프라 없이 끝까지 도는 것을 전제로 쓰여 있고(`--extra local`),
그 전제가 깨지면 CI 가 아니라 아키텍처가 샌 것이다.

---

## 참고

- [Gitea Runner 문서](https://docs.gitea.com/runner/) — [설치(Docker)](https://docs.gitea.com/runner/develop/installation/docker) · [설치(바이너리)](https://docs.gitea.com/runner/develop/installation/binary) · [등록](https://docs.gitea.com/runner/develop/registration) · [설정](https://docs.gitea.com/runner/develop/configuration) · [레이블](https://docs.gitea.com/runner/develop/labels)
- [Gitea Runner 3.0.0 릴리스 노트](https://blog.gitea.com/release-of-runner-3.0.0/) — 파괴적 변경 요약
- [Gitea Actions 와 GitHub Actions 의 차이](https://docs.gitea.com/usage/actions/comparison)
- [gitea/runner (Docker Hub)](https://hub.docker.com/r/gitea/runner/tags) · [gitea/runner-images](https://gitea.com/gitea/runner-images)
- [runner 이슈 #167 — docker.sock 바인딩과 dind-rootless](https://gitea.com/gitea/runner/issues/167)
