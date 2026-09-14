# 개발서버 인프라 스택

우분투 서버 한 대에 **PostgreSQL 1개 + SeaweedFS 1개**만 띄운다.
앱(컴포넌트 4개 · Dagster · 화면)은 각자 개발 PC 에서 돌리고 이 서버를 바라본다.

루트의 `docker-compose.yml` 과는 별개다. 그쪽은 앱까지 한 장비에 다 올리는 구성이고,
이건 인프라만 공유하는 구성이다. 프로젝트 이름이 `ardp-dev` 라 같은 장비에서 둘이
동시에 떠도 컨테이너·볼륨이 섞이지 않는다(포트는 겹치니 6절 참고).

| 컨테이너 | 내용 |
|---|---|
| `postgres` | 데이터베이스 2개 — `ardp`(앱) · `dagster`(런 이력) |
| `seaweedfs` | master · volume · filer · S3 게이트웨이 한 프로세스 |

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

이 폴더만 서버로 옮기면 된다. 레포 전체를 둘 필요는 없다.

```
/home/<계정>/ardp/
├── infra/            이 폴더를 복사한 것 — 갱신하는 쪽
│   ├── docker-compose.yml
│   ├── .env
│   ├── postgres/init/
│   └── seaweedfs/
└── data/             컨테이너가 만든다 — 절대 안 지우는 쪽
    ├── postgres/
    └── seaweed/
```

**소스와 데이터를 한 칸 나누는 이유는 하나다.** 갱신 대상을 `~/ardp/` 로 잡으면
`rsync --delete` 가 개발 PC 에 없는 `data/` 를 지워야 할 것으로 보고 DB 를 날린다.
대상을 `~/ardp/infra/` 로 고정해두면 그 사고가 구조적으로 불가능해진다.

개발 PC 에서 (WSL 안):

```bash
rsync -av --delete --exclude=.env \
  /mnt/d/workspace_py/ardp/deploy/dev/ <계정>@<서버IP>:~/ardp/infra/
```

`--exclude=.env` 를 빼면 서버 설정이 개발 PC 것으로 덮인다.

**데이터 위치는 `.env` 의 `ARDP_DATA_DIR` 하나로 정해진다.** 기본값 `../data` 가 위
배치를 만든다. 다른 디스크로 뺄 거면 절대경로로 바꾼다 — `~` 는 확장되지 않으므로
`/home/<계정>/...` 처럼 전부 적어야 한다.

옮기기 전에 디스크를 본다. 홈은 보통 루트 파티션이라 DB 가 채우면 서버 전체가 멈춘다:

```bash
df -hT /home
```

- **`ext4` · `xfs` 면 된다.** 로컬 디스크면 `/mnt/data` 같은 경로도 상관없다.
- **`nfs` · `cifs` · `fuse` 는 안 된다.** PostgreSQL 이 fsync 보장을 못 받아 깨진다.
- **⚠️ 별도 디스크라면 `/etc/fstab` 에 넣어 부팅 시 자동 마운트되게 한다.**
  마운트 안 된 상태로 컨테이너가 뜨면 루트 디스크에 조용히 데이터를 쓰기 시작하고,
  나중에 디스크를 마운트하는 순간 그 데이터가 가려진다.

---

## 3. 기동

```bash
cd ~/ardp/infra
cp .env.example .env      # ARDP_DATA_DIR · 계정 · 포트를 여기서 정한다
docker compose up -d
```

`data/` 는 없으면 도커가 만든다. PostgreSQL 데이터 디렉터리의 소유권도 이미지가
알아서 잡는다 — 컨테이너 안 uid 999 소유가 되므로 호스트에서 들여다볼 때는 `sudo` 가
필요하다. 정상이다.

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

앱 쪽 `.env`(레포 루트) 에서 `localhost` 를 **서버 주소**로 바꾼다.
포트는 이 스택이 그대로 공개하므로 기본값이면 숫자는 안 바뀐다.

```bash
ARDP_DATABASE_URL=postgresql+psycopg://ardp:ardp@<서버IP>:5432/ardp
ARDP_S3_ENDPOINT_URL=http://<서버IP>:8333

DAGSTER_PG_HOST=<서버IP>
DAGSTER_PG_PORT=5432        # 인스턴스가 하나라 5433 이 아니다
DAGSTER_PG_USER=dagster
DAGSTER_PG_PASSWORD=dagster
DAGSTER_PG_DB=dagster
```

그다음 스키마를 만든다. 컴포넌트마다 자기 스키마를 소유하므로 3번 돌린다
(개발 PC 한 대에서 한 번만 하면 된다 — 서버 DB 에 만들어진다):

```bash
cd backend
uv run python -c "from ardp_pipeline_orchestrator.db import bootstrap_schema; bootstrap_schema()"
uv run python -c "from ardp_data_connector.db import bootstrap_schema; bootstrap_schema()"
uv run python -c "from ardp_governance_manager.db import bootstrap_schema; bootstrap_schema()"
```

S3 버킷은 만들 필요 없다. 수집·번들 asset 이 실행 시 `ensure_bucket` 으로 만든다.

> **여러 명이 같이 쓴다면** — DB 도 S3 도 공유다. 한 사람이 초기화하면 전부 날아가고,
> 같은 파일을 동시에 처리하면 서로의 런과 부딪친다. 초기화 전에는 말을 맞춘다.

---

## 6. 백업 · 초기화 · 내리기

**백업은 파일 복사가 아니라 `pg_dumpall` 로 한다.** 돌고 있는 PostgreSQL 의 데이터
디렉터리를 `tar` 로 뜨면 복구되지 않는 경우가 많다. 데이터베이스 2개가 한 번에 나온다:

```bash
docker compose exec -T postgres pg_dumpall -U ardp > backup-$(date +%F).sql
```

내리기 — 데이터는 `ARDP_DATA_DIR` 에 그대로 남는다. `docker compose down -v` 도,
`docker volume prune` 도 이 데이터를 건드리지 않는다:

```bash
docker compose down
```

초기화 — 지우는 건 손으로 한다:

```bash
docker compose down
sudo rm -rf ~/ardp/data/postgres        # DB 만. S3 까지면 ~/ardp/data 통째로
docker compose up -d
```

**`.env` 의 DB 계정을 바꿔도 그냥 재기동해서는 반영되지 않는다.**
`postgres/init/10-dagster.sh` 도 `POSTGRES_*` 도 데이터 디렉터리가 비어 있을 때만
동작한다. 위 초기화를 거쳐야 한다.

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

## 8. 여기 없는 것

- **개발용 FTP 소스.** 수집 경로를 실제로 돌려보려면 루트 `docker-compose.yml` 의
  `--profile dev` FTP 컨테이너가 필요하다 (`docs/runbook.md` 7절).
- **앱 컨테이너.** 개발 PC 에서 소스로 돌리는 전제다. 서버에 앱까지 올리려면
  루트 `docker-compose.yml` 의 `--profile app` 을 쓴다 (`docs/runbook.md` 8절).
- **인증·TLS.** 사내망 전용이다. PostgreSQL 도 S3 도 계정이 개발 기본값이라
  외부에 열면 안 된다.
