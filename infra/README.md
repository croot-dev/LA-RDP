# 개발서버 인프라 스택

우분투 서버 한 대에 **PostgreSQL 1개 + SeaweedFS 1개**만 띄운다.
앱(컴포넌트 4개 · Dagster · 화면)은 각자 개발 PC 에서 돌리고 이 서버를 바라본다.

서비스 정의는 루트 `docker-compose.yml` 에 앱과 같이 있다 — `make infra-up` 이 인프라
서비스(postgres · seaweedfs · ftp)만 골라 띄운다. 이 폴더에는 그 서비스들이 마운트하는
자산(init 스크립트 · S3 자격증명)만 있다.

| 컨테이너 | 내용 |
|---|---|
| `postgres` | 데이터베이스 2개 — `ardp`(앱) · `dagster`(런 이력) |
| `seaweedfs` | master · volume · filer · S3 게이트웨이 한 프로세스 |
| `ollama` | LLM 서빙 — extractor 가 부르는 모델 둘. **프로파일 `llm`** 이라 기본으로는 안 뜬다 (8절) |

**왜 인스턴스 하나인가.** Dagster 는 자기 테이블을 접속 DB 의 기본 스키마에 만들고
스키마를 지정하는 설정이 없다. 그래서 앱 DB 와 **데이터베이스로** 나눠 담는다.
개발 규모에서 인스턴스를 둘 띄울 이유가 없고, 나중에 떼어낼 때는 앱 쪽 `.env` 의
`DAGSTER_PG_HOST` 만 바꾸면 된다 — `deploy/dagster/dagster.yaml` 이 접속 정보를
전부 `env:` 로 읽기 때문에 코드도 설정 파일도 그대로다.

---

## 1. 서버 준비

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
sudo systemctl enable --now docker
```

그룹 변경을 반영하려면 로그아웃 후 다시 접속한다.

```bash
docker compose version   # v2 여야 한다 (docker-compose 가 아니라 docker compose)
```

---

## 2. 서버 배치

서버에는 리포가 통째로 있다 — 앱 컨테이너도 같은 compose 로 뜨므로 이 폴더만 따로
복사하지 않는다. `git pull` 이 갱신이다.

**데이터는 named volume 이다** (루트 `docker-compose.yml` 의 `volumes:` — `pg-data` ·
`seaweed-data` · `ftp-data`, 실제 이름은 `ardp-dev_pg-data` 처럼 프로젝트 이름이 붙는다).
호스트 경로를 `.env` 에 적지 않으므로 서버 · WSL · Docker Desktop 어디서나 같은 파일로
뜬다. 옛 bind mount(`~/ardp/data`)에서 옮기는 법은 6절.

named volume 은 Docker 의 저장소(`/var/lib/docker/volumes`, 보통 루트 파티션)에 앉는다.
홈이 루트 파티션인 것과 같은 조건이니 디스크를 본다 — DB 가 채우면 서버 전체가 멈춘다:

```bash
df -hT /var/lib/docker
```

큰 디스크로 빼려면 볼륨 경로가 아니라 **Docker 의 데이터 루트**를 옮긴다
(`/etc/docker/daemon.json` 의 `data-root`, 서버 한 번 설정). `nfs` · `cifs` · `fuse` 위는
안 된다 — PostgreSQL 이 fsync 보장을 못 받아 깨진다.

---

## 3. 기동

```bash
cd <리포>
cp .env.example .env      # 계정 · 포트를 루트 .env 에서 정한다 (「인프라 스택」 절)
make infra-up             # postgres · seaweedfs · ftp 만
docker compose up -d      # 앱까지 전부
```

볼륨은 없으면 도커가 만든다. 안을 들여다보려면 컨테이너를 거친다 —
`docker run --rm -v ardp-dev_pg-data:/d alpine ls -la /d`. 정상이다.

---

## 4. 확인

```bash
docker compose ps         # postgres 가 healthy, seaweedfs 가 running
```

`postgres` 의 healthcheck 는 `dagster` 데이터베이스에 실제로 접속해 본다.
healthy 가 됐다면 데이터베이스 2개가 다 만들어졌다는 뜻이다. 눈으로 보려면:

```bash
docker compose exec postgres psql -U ardp -l    # ardp · dagster 두 줄이 보인다
curl -s localhost:9333/cluster/status           # SeaweedFS master 응답
```

---

## 5. 개발 PC 에서 붙기

앱 쪽 `.env`(레포 루트) 의 접속 정보에서 호스트를 **서버 주소**로 바꾼다. 서버에서 compose 로
같이 뜨는 앱은 서비스 이름(`postgres` · `seaweedfs`)과 컨테이너 안 포트(5432)를 쓰고, 개발 PC 는
서버 IP 와 **호스트에 노출된 포트**(`.env` 의 `ARDP_PORT_POSTGRES` — 개발서버는 5500)를 쓴다.
키 이름은 컴포넌트가 아니라 «접속 정보»다 (루트 `.env.example` 「인프라 스택」 절).

```bash
ARDP_PG_DSN=postgresql://ardp:<비밀번호>@10.240.1.10:5500/ardp
ARDP_DAGSTER_PG_DSN=postgresql://ardp:<비밀번호>@10.240.1.10:5500/dagster
ARDP_S3_ENDPOINT=http://10.240.1.10:8333
ARDP_S3_ACCESS_KEY=ardp            # seaweedfs/s3.json 과 같은 값
ARDP_S3_SECRET_KEY=ardp-secret
```

`ARDP_DAGSTER_PG_DSN` 하나가 Dagster 의 접속 정보 전부다 — `deploy/dagster/*.yaml` 이
`postgres_url` 을 통째로 이 키에서 읽는다. 인스턴스가 하나라 포트는 같다.

그다음 표를 만든다. 컴포넌트마다 자기 표(DDL)를 소유하고 각자의 `migrate` 가 적용한다
(개발 PC 한 대에서 한 번만 하면 된다 — 서버 DB 에 만들어진다). 서버에서 compose 로 띄웠다면
`*-migrate` 컨테이너가 이미 했으므로 이 단계는 없다:

```bash
make install-modules                                        # 모듈별 런타임 venv
(cd backend/ardp-connector        && .venv/bin/python -m src migrate)
(cd backend/ardp-app-orchestrator && .venv/bin/python -m src migrate)
(cd backend/ardp-governance       && .venv/bin/python -m src migrate)
```

S3 버킷 `ardp` 는 `make infra-up` 뒤 한 번 있어야 한다 — 커넥터의 `doctor` 가 버킷이 있는지
확인하고 없으면 이름을 대며 알려 준다 (`python -m src doctor`).

> **여러 명이 같이 쓴다면** — DB 도 S3 도 공유다. 한 사람이 초기화하면 전부 날아가고,
> 같은 파일을 동시에 처리하면 서로의 런과 부딪친다. 초기화 전에는 말을 맞춘다.

---

## 6. 백업 · 초기화 · 내리기

**백업은 파일 복사가 아니라 `pg_dumpall` 로 한다.** 돌고 있는 PostgreSQL 의 데이터
디렉터리를 `tar` 로 뜨면 복구되지 않는 경우가 많다. 데이터베이스 2개가 한 번에 나온다:

```bash
docker compose exec -T postgres pg_dumpall -U ardp > backup-$(date +%F).sql
```

내리기 — 데이터는 named volume 에 그대로 남는다. **⚠️ `docker compose down -v` 와
`docker volume prune` 은 이 데이터를 지운다** — `make infra-reset` 밖에서 `-v` 를 붙이지 않는다:

```bash
docker compose down
```

초기화 — 볼륨째 지운다:

```bash
make infra-reset                        # postgres · seaweedfs · ftp 컨테이너와 볼륨 셋
docker volume rm ardp-dev_pg-data       # DB 만 지우려면 이것만
docker compose up -d
```

옛 bind mount(`~/ardp/data`)에서 named volume 으로 «한 번» 옮기기 — 옛 스택을 내린 뒤
컨테이너로 복사한다. 소유자(uid 999)와 권한이 `cp -a` 로 따라온다:

```bash
docker compose down
docker run --rm -v /home/<계정>/ardp/data/postgres:/from -v ardp-dev_pg-data:/to      alpine cp -a /from/. /to/
docker run --rm -v /home/<계정>/ardp/data/seaweed:/from  -v ardp-dev_seaweed-data:/to alpine cp -a /from/. /to/
docker run --rm -v /home/<계정>/ardp/data/ftp:/from      -v ardp-dev_ftp-data:/to     alpine cp -a /from/. /to/
docker compose up -d
docker compose exec postgres psql -U ardp -l   # ardp · dagster 가 보이면 옮겨진 것
```

**`.env` 의 DB 계정을 바꿔도 그냥 재기동해서는 반영되지 않는다.**
`postgres/init/10-dagster.sh` 도 `POSTGRES_*` 도 데이터 디렉터리가 비어 있을 때만
동작한다. 위 초기화(`make infra-reset`)를 거쳐야 한다.

Dagster 런 이력만 밀고 싶으면 데이터를 지울 필요 없다:

```bash
docker compose exec postgres dropdb -U ardp dagster
docker compose exec postgres createdb -U ardp -O dagster dagster
```

---

## 7. 자주 막히는 곳

| 증상 | 원인 · 해결 |
|---|---|
| `port is already allocated` | 서버에 다른 PostgreSQL 이나 루트 compose 스택이 떠 있다. `.env` 의 `ARDP_PORT_*` 로 옮긴다 |
| `postgres` 가 계속 `starting` | healthcheck 가 `dagster` DB 접속을 못 한다. `docker compose logs postgres` 에서 init 스크립트 오류를 본다 |
| init 로그가 아예 안 보임 | 데이터 디렉터리가 이미 차 있어서 건너뛰었다. 6절의 초기화 |
| 데이터가 엉뚱한 곳에 쌓임 | 데이터 디스크가 마운트되기 전에 컨테이너가 떴다. 2절의 `fstab` |
| 개발 PC 에서 `connection refused` | 서버 방화벽. `sudo ufw allow 5432,8333/tcp` (사내망 전용일 때만) |
| S3 `SignatureDoesNotMatch` | 앱 `.env` 의 `ARDP_S3_*` 와 `seaweedfs/s3.json` 이 어긋났다. JSON 은 치환이 안 돼 손으로 맞춰야 한다 |
| Dagster 기동 시 DB 연결 실패 | Dagster 는 **cwd 의 `.env` 만** 읽는다. 레포 루트에서 `uv run --project backend` 로 띄운다 |

---

## 8. LLM 서빙 — Ollama (프로파일 `llm`)

extractor(외주)가 이미지 처리에 부르는 모델을 같은 compose 의 `ollama` 가 서빙한다. **CPU 전용**이고
`make infra-up` · `docker compose up -d` 로는 **안 뜬다**.

| 역할 | 태그 (`.env` [llm] 절) | 크기 |
|---|---|---|
| VLM — 이미지 안의 값 파싱 | `qwen3-vl:4b-instruct-q4_K_M` | 3.3GB |
| 캡션 — 이미지 요약 · 설명 (internlm/CapRL-3B) | `hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M` | 1.9GB + mmproj 약 1GB |

```bash
make llm-up       # ollama 기동 → healthy 뒤 ollama-pull 이 두 모델을 받고 끝난다
make llm-logs     # pull 진행. 두 번째부터는 매니페스트만 확인하고 몇 초에 끝난다
make llm-ps       # 받은 모델 · 지금 메모리에 올라온 모델
make llm-down     # 컨테이너만 내린다 — 모델(ardp-dev_ollama-data)은 남는다
```

**부르는 주소.** compose 안에서는 `http://ollama:11434`, 호스트 · 다른 PC 에서는
`http://<서버 IP>:11434` (`ARDP_PORT_OLLAMA`). OpenAI 호환 API 는 같은 주소의 `/v1` 이다.
요청의 `"model"` 은 `.env` 의 태그와 **같은 문자열**이어야 한다 — 다르면 404 다.

**⚠️ 받은 뒤 이미지로 한 번 불러 본다.** CapRL 은 Ollama 라이브러리 모델이 아니라 Hugging Face 의
GGUF(가중치 + 비전 프로젝터 mmproj 가 따로인 llama.cpp 형식)다. pull 이 성공해도 Ollama 가 mmproj 를
못 붙이면 **이미지를 무시하고 글만 보고 답한다** — 에러가 아니라서 눈으로 봐야 안다:

```bash
for m in qwen3-vl:4b-instruct-q4_K_M hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M; do
  curl -s localhost:11434/api/chat -d "{\"model\": \"$m\", \"stream\": false,
    \"messages\": [{\"role\": \"user\", \"content\": \"이 이미지를 설명해줘\",
                   \"images\": [\"$(base64 -w0 page.png)\"]}]}" | head -c 600; echo
done
docker compose exec ollama ollama show hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M   # Capabilities 에 vision 이 있어야 한다
```

vision 이 안 붙으면 GGUF 와 mmproj 를 받아 `Modelfile`(`FROM` 두 줄)로 `ollama create` 하거나,
CapRL 만 llama.cpp `llama-server --mmproj` 로 따로 서빙한다.

**알아 둘 것**

- **컨텍스트.** Ollama 기본 4096 토큰은 넘치면 «말없이 앞을 자른다». `ARDP_OLLAMA_CONTEXT_LENGTH=16384`
  로 올려 뒀고, 요청의 `options.num_ctx` 가 있으면 그것이 이긴다.
- **CPU 속도 — 개발서버 실측 (2026-09-17, 640×300 표 이미지 ≈ 프롬프트 1,060 토큰).**

  | | qwen3-vl 4B | CapRL-3B |
  |---|---|---|
  | 모델 적재 (첫 호출만) | 8.9s | 5.6s |
  | 프롬프트 처리 (이미지 + 글) | 24.9s (43 t/s) | 29.5s (36 t/s) |
  | 생성 | 10~11 t/s | 14 t/s |
  | 새 이미지 한 장 | 약 31s | 약 36s |

  둘을 다 올린 컨테이너 RAM 은 약 10GB. 같은 이미지를 다시 보내면 처리해 둔 것을 재사용해 6s 에 끝나지만,
  «새» 이미지는 매번 프롬프트 처리를 통째로 낸다. **걸리는 시간은 이미지 토큰 수에 비례한다** — 약 40 t/s 라
  A4 한 장(수천 토큰)은 1~2분이다. 그래서 VLM 에 보내기 전에 줄이고(긴 변 상한), 페이지 전체가 아니라
  그림 · 표 영역만 잘라 보낸다. `NUM_PARALLEL=1` 이라 요청은 직렬이다 — 한 장이 도는 동안 다음은 기다린다.
  WSL2(노트북)에서는 같은 구성이 생성 1~3 t/s 로 훨씬 느렸다 — 속도는 서버에서 잰다.
- **타임아웃.** 파이프라인은 `/execute` → 202 → 콜백이라 VLM 호출 시간이 HTTP 타임아웃에 걸리지 않는다.
  걸리는 것은 콜백 대기 `ARDP_EXECUTE_TIMEOUT_MINUTES`(문서 단위 run)와 **extractor 가 Ollama 를 부르는
  HTTP 클라이언트의 타임아웃**(5분 이상, 설정으로 뺀다)이다. `ARDP_OUTSOURCED_TIMEOUT_S`(60s)는 app-api 의
  중계에만 쓰인다. 진짜 extractor 가 VLM 을 쓰면 `ARDP_IN_FLIGHT_LIMIT_EXTRACTOR` 도 같이 낮춘다 —
  맡겨 둔 건수가 Ollama 앞에 줄을 서다 콜백 한도를 넘는다.
- **역할.** 값 파싱은 qwen3-vl 만 쓴다. CapRL 은 요약용이다 — 실측에서 이미지에 없는 `$` 를 덧붙였다.
- **GPU 로 옮길 때.** NVIDIA Container Toolkit 을 깔고 `ollama` 서비스에
  `deploy.resources.reservations.devices`(driver: nvidia, capabilities: [gpu])를 넣는다.
- **모델을 지우려면** `make llm-down && docker volume rm ardp-dev_ollama-data`. `make infra-reset` 은 안 건드린다.
- **인증이 없다.** 포트를 아는 누구나 모델을 돌리고 지울 수 있다 — 9절.

---

## 9. 여기 없는 것

- **개발용 FTP 소스.** 수집 경로를 실제로 돌려보려면 루트 `docker-compose.yml` 의
  `--profile dev` FTP 컨테이너가 필요하다 (`docs/runbook.md` 7절).
- **앱 컨테이너.** 개발 PC 에서 소스로 돌리는 전제다. 서버에 앱까지 올리려면
  루트 `docker-compose.yml` 의 `--profile app` 을 쓴다 (`docs/runbook.md` 8절).
- **인증·TLS.** 사내망 전용이다. PostgreSQL 도 S3 도 계정이 개발 기본값이고 Ollama(:11434)는
  인증이 아예 없다 — 외부에 열면 안 된다.
