# infra/ — 상태 있는 것

**PostgreSQL 1개 · SeaweedFS 1개 · FTP(수집 소스) 1개.** `infra/compose/docker-compose.yml`
하나가 **로컬과 개발서버 둘 다의 정본**이다. 예전에는 개발서버 쪽 스택이 리포 밖
(`~/ardp/infra`, 개발 PC 의 `D:\infra`)에 따로 있었고 init 스크립트 이름 · 데이터 경로
기본값 · FTP 유무가 조금씩 갈렸다. 2026-09-14 에 여기로 흡수했다.

```bash
make infra-up        # 올린다 (루트 .env 를 읽는다)
make infra-down      # 내린다 — 데이터는 남는다
make infra-reset     # 데이터까지 지운다 — 콜드스타트용. 되돌릴 수 없다
make infra-up COMPOSE_PROFILES=otel   # 로컬에서 otel-collector 까지
```

| 서비스 | 호스트 포트 (`.env` 의 `ARDP_PORT_*`) | 내용 |
|---|---|---|
| `postgres` | 5432 (개발서버 5500) | 데이터베이스 2개 — `ardp`(앱) · `dagster`(런 이력) |
| `seaweedfs` | **8333** (S3) · 8888 (filer UI) · 9333 (master) | 오브젝트 스토리지 — master · volume · filer · S3 게이트웨이 한 프로세스 |
| `ftp` | 2121 · PASV 30000-30009 | 커넥터 ftp 드라이버의 수집 소스 |
| `otel-collector` | 4317 · 4318 · 55679 | 트레이스 수집 — **프로파일 `otel`, 로컬 전용** |

설정은 **루트 `.env` 하나**다 (CLAUDE.md 5장). 키의 목차는 루트 `.env.example` 의
「인프라 스택」 절이고, `make infra-up` 이 `--env-file .env` 로 넘긴다. 이 폴더에 `.env` 를
두지 않는다.

## 앱과의 관계

프로젝트 이름이 루트 `docker-compose.yml`(앱 컨테이너)과 **같은 `ardp-dev`** 다. 같은
이름이라 같은 네트워크에 뜨고, 앱은 `postgres:5432` · `seaweedfs:8333` 이라는 서비스 이름으로
붙는다. 어느 쪽에서 `docker compose up` 을 해도 다른 쪽 컨테이너를 「orphan」이라 경고한다 —
정상이다. **`--remove-orphans` 를 주지 말 것.** DB · 스토리지가 내려간다.

앱은 인프라를 모른다. `depends_on` 을 걸지 않고, DB 가 없으면 각 컴포넌트의 migrate 가
«그 사실을 말하며» 실패한다 (0장). 컴포넌트 표(DDL)도 여기서 만들지 않는다 — 정본은
`backend/<이름>/schema` 이고 적용은 migrate 가 한다.

## 왜 이 구성인가

**인스턴스 하나에 데이터베이스 둘.** Dagster 는 자기 테이블을 접속 DB 의 기본 스키마에
만들고 스키마를 지정하는 설정이 없다. 그래서 앱 DB 와 **데이터베이스로** 나눠 담는다.
엔진을 바꾸기로 하면 DB 를 통째로 버리면 된다. 나중에 떼어낼 때는 `.env` 의
`ARDP_DAGSTER_PG_DSN` 만 바꾼다 — `deploy/dagster/*.yaml` 이 그 키를 `env:` 로 읽는다.

**SeaweedFS.** 우리가 쓰는 것은 S3 API 이지 특정 제품이 아니다 — 갈아끼울 수 있는 종류다.
그럼에도 고른 이유는 산출물의 모양이다. 청크·임베딩·매니페스트처럼 «작은 파일이 아주 많이»
쌓이고, SeaweedFS 는 작은 파일을 볼륨으로 묶어 파일당 오버헤드가 작다. 산출물을 눈으로
보려면 filer UI(`:8888`)를 연다. S3 자격증명은 `compose/seaweedfs/s3.json` 에 있고 JSON 은
환경변수 치환이 안 되므로 `.env` 의 `ARDP_S3_ACCESS_KEY` · `ARDP_S3_SECRET_KEY` 와 손으로 맞춘다.

**운영에서는 고객 인스턴스**를 쓴다. 그때 이 폴더는 쓰이지 않는다 — 정상이다.

## 데이터 위치 — `ARDP_DATA_DIR`

데이터는 named volume 이 아니라 **호스트 bind mount** 다. `down -v` 도 `volume prune` 도
건드리지 않는다. 상대경로는 `infra/compose/` 기준이고 기본값은 리포의 `.ardp/infra/` 다.

| 환경 | 값 |
|---|---|
| 리눅스 로컬 | 비워 둔다 (기본값) |
| Windows + WSL | `/home/<계정>/.ardp/infra` — `/mnt/d/…` 는 9p 마운트라 postgres(uid 999)가 chmod 를 못 해 initdb 가 죽는다 |
| 개발서버 | **`/home/<계정>/ardp/data`** — 흡수 전 스택이 쓰던 자리. 안 주면 빈 디렉터리에 새 DB 가 뜬다 |

서버라면 옮기기 전에 디스크를 본다 — 홈은 보통 루트 파티션이라 DB 가 채우면 서버가 멈춘다.
`df -hT` 로 `ext4` · `xfs` 면 되고 `nfs` · `cifs` · `fuse` 는 안 된다 (fsync 보장이 없다).
별도 디스크면 `/etc/fstab` 에 넣는다 — 마운트 전에 컨테이너가 뜨면 루트 디스크에 조용히
쓰기 시작하고 마운트하는 순간 그 데이터가 가려진다.

## 개발서버 배치

서버에는 리포가 통째로 있다 (앱 컨테이너도 거기서 뜬다). 그래서 별도 복사가 없다:

```bash
ssh <계정>@10.240.1.10
cd <리포>
git pull
make infra-up
docker compose -p ardp-dev ps      # postgres healthy · seaweedfs · ftp running
```

`postgres` 의 healthcheck 는 `dagster` DB 에 실제로 접속해 본다. healthy 면 DB 둘이 다
만들어진 것이다. 눈으로 보려면 `docker compose -p ardp-dev exec postgres psql -U ardp -l`.

흡수 전 스택(`~/ardp/infra`)이 떠 있는 서버에서 처음 전환할 때 — 컨테이너 이름이 같으므로
**먼저 옛 스택을 내린다.** 데이터는 그대로 두고 `.env` 의 `ARDP_DATA_DIR` 로 그 자리를 가리킨다:

```bash
cd ~/ardp/infra && docker compose down     # 데이터(~/ardp/data)는 남는다
cd <리포> && make infra-up                 # ARDP_DATA_DIR=/home/<계정>/ardp/data
```

## 백업 · 초기화

**백업은 파일 복사가 아니라 `pg_dumpall`.** 돌고 있는 PostgreSQL 의 데이터 디렉터리를 tar 로
뜨면 복구되지 않는 경우가 많다. DB 둘이 한 번에 나온다:

```bash
docker compose -p ardp-dev exec -T postgres pg_dumpall -U ardp > backup-$(date +%F).sql
```

**`.env` 의 DB 계정을 바꿔도 재기동만으로는 반영되지 않는다.** `00-databases.sh` 도
`POSTGRES_*` 도 데이터 디렉터리가 비어 있을 때만 동작한다. `make infra-reset` 을 거쳐야 한다.
Dagster 런 이력만 밀고 싶으면 데이터를 지울 필요 없다:

```bash
docker compose -p ardp-dev exec postgres dropdb -U ardp dagster
docker compose -p ardp-dev exec postgres createdb -U ardp -O dagster dagster
```

> **여러 명이 같이 쓴다** — DB 도 S3 도 공유다. 초기화 전에는 말을 맞춘다.

## 트레이스가 실제로 들어오는지 (로컬 · otel 프로파일)

`http://localhost:55679/debug/tracez` — Collector 의 zPages. 비어 있으면 앱이 안 보내는 것이고,
차 있으면 Collector 뒤쪽(exporter) 문제다. 백엔드 교체는 `compose/otel/config.yaml` 의
exporters 만 바꾼다 — 앱 코드는 그대로다.

## 자주 막히는 곳

| 증상 | 원인 · 해결 |
|---|---|
| `port is already allocated` | 서버에 다른 PostgreSQL 이 떠 있다. `.env` 의 `ARDP_PORT_*` 로 옮긴다 (개발서버는 5500) |
| `postgres` 가 계속 `starting` | healthcheck 가 `dagster` DB 접속을 못 한다. `logs postgres` 에서 init 오류를 본다 |
| init 로그가 아예 안 보임 | 데이터 디렉터리가 이미 차 있어서 건너뛰었다. `make infra-reset` |
| 옛 데이터가 안 보인다 | `ARDP_DATA_DIR` 이 옛 자리를 안 가리킨다. 빈 디렉터리에 새 DB 가 떴다 |
| 데이터가 엉뚱한 곳에 쌓임 | 데이터 디스크가 마운트되기 전에 컨테이너가 떴다. `fstab` |
| 개발 PC 에서 `connection refused` | 서버 방화벽. `sudo ufw allow 5500,8333/tcp` (사내망 전용일 때만) |
| S3 `SignatureDoesNotMatch` | `.env` 의 `ARDP_S3_*` 와 `seaweedfs/s3.json` 이 어긋났다 |
| FTP 목록은 되는데 다운로드가 막힘 | PASV 포트 범위(30000-30009)가 안 열렸거나 `ARDP_FTP_HOST` 가 컨테이너 이름이다 |
| 인증 · TLS | 없다. 사내망 전용이다 — 계정이 개발 기본값이라 외부에 열면 안 된다 |
