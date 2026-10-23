# 서비스 구동 가이드 — 로컬 · 개발서버

코드는 하나, 구성은 루트 `docker-compose.yml` 하나, 설정은 루트 `.env` 하나다.
로컬(개발 PC)과 개발서버(10.240.1.10)의 차이는 **`.env` 한 줄**(`ARDP_API_HOST`)뿐이다 (§5).
2026-09-15 로컬에서 Job 하나를 끝까지 돌려 본 순서를 그대로 적었다.

## 0. 다른 PC 에서 처음 받을 때

준비물: Docker Desktop(WSL2 백엔드) · git · WSL 안의 `python3`(tools/*.py 는 표준 라이브러리만 쓴다 — pip 불필요).
리포는 `/mnt/d/…` 같은 Windows 드라이브에 둬도 된다 — 데이터가 named volume 이라 9p 문제가 없다.

```bash
git clone http://10.240.1.10:3030/sslee/AIRDP.git lardp && cd lardp
git checkout main
cp .env.example .env                 # 비밀번호는 예시에 이미 채워져 있다
sed -i 's/^ARDP_API_HOST=.*/ARDP_API_HOST=localhost/' .env     # 로컬은 이 한 줄만 다르다 (§5)
docker compose --env-file .env up -d --build                    # 첫 빌드 + frontend pnpm install — 몇 분
docker compose ps                                               # 전부 Up (healthy). *-migrate 는 Exited 0
```

이 포트들이 비어 있어야 한다: 3000 · 8000 · 5500 · 3070 · 3071 · 8103 · 8104 · 8110 · 8333 · 8888 · 9333 · 2121 · 30000-30009.
소스로 개발서버 FTP(`10.240.1.10:2121`)를 쓰려면 그 PC 가 사내망/VPN 으로 서버에 닿아야 한다.
안 닿으면 로컬 `ftp` 컨테이너를 쓴다 — `.env` 의 `ARDP_FTP_HOST=host.docker.internal` 로 바꾸고
`docker compose up -d --force-recreate ftp`, 파일은 `ftp://ardp:ardp@localhost:2121` 로 올린다.

그다음은 §3 (포털 로그인 → 커넥션 → Job → 센서 → 계보).

## 1. 무엇이 뜨나

| 서비스                   | 포트(호스트)                      | 역할                                                       | 비고                                                             |
| ------------------------ | --------------------------------- | ---------------------------------------------------------- | ---------------------------------------------------------------- |
| postgres                 | 5500 → 5432                      | DB `ardp`(앱) · `dagster`(런 이력)                    | 컨테이너 안에서는 `postgres:5432`                              |
| seaweedfs                | 8333 (S3) · 8888 (filer) · 9333 | 산출물 `s3://ardp/job/{job}/{component}/{run}/`          |                                                                  |
| ftp                      | 2121 → 21 · 30000-30009         | 수집 소스 흉내                                             | PASV 는 `ARDP_FTP_HOST` 가 «클라이언트가 보는 IP»            |
| connector(-migrate)      | 8110                              | 커넥션 · 스캔 · 수집                                     | 자기 Dockerfile                                                  |
| orchestrator-api         | 3071                              | 콜백 수신 · Job/run/계보 REST                             |                                                                  |
| orchestrator-ui          | 3070                              | Dagster — 센서가 보낸다                                   | **센서는 기본 STOPPED** (§3)                              |
| governance(-migrate)     | 8103                              | 판정                                                       |                                                                  |
| **extractor**      | 8101                              | 문서 추출 — 외주 이미지 (`ARDP_EXTRACTOR_IMAGE`)        | 산출물 6종. 명세 `contracts/extractor-interface.md`            |
| **domain-context** | 8102                              | 의미 분석 · 관계 분석 — 외주 이미지 (`ARDP_DCE_IMAGE`) | SeaweedFS 가 healthy 가 된 뒤 뜬다. 버킷 `ardp` 가 있어야 한다 |
| packager                 | 8104                              | bundling(팩 봉인) · publishing(포인터)                    | 계보 API 를 되짚어 봉인                                          |
| app-api                  | 8000                              | 유일한 문 — 중계 · CORS · Swagger 취합                  |                                                                  |
| frontend                 | 3000                              | 포털                                                       | `next dev`, 첫 기동은 pnpm install 로 느리다                   |

## 2. 처음 한 번

```bash
cp .env.example .env            # 또는 make env — 비밀번호 자리를 채운다
docker compose --env-file .env up -d --build
docker compose ps               # 전부 Up (healthy) 인지. *-migrate 는 Exited 0 이 정상
```

`.env` 를 로컬용으로 고칠 한 줄은 §5. 고친 뒤에는 **읽는 서비스만 다시 만든다**:

```bash
docker compose --env-file .env up -d --force-recreate frontend app-api
```

`NEXT_PUBLIC_*` 은 기동 시점에 번들에 박히므로 frontend 는 재기동 없이는 안 바뀐다.

## 2.1 무엇을 고쳤을 때 무엇을 다시 띄우나 — 서비스별 명령

전부 `cd /mnt/d/lardp` 에서. `.env` 는 `--env-file .env` 로 매번 준다.
셋으로 갈린다: **소스가 bind 마운트라 그냥 재시작**이면 되는 것, **이미지에 구워져 `--build`** 가
필요한 것, **`.env` 를 기동 때 읽어 `--force-recreate`** 가 필요한 것.

| 서비스                                   | 소스                                                                   | 코드를 고쳤을 때                                               | `.env` 를 고쳤을 때                                                       |
| ---------------------------------------- | ---------------------------------------------------------------------- | -------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `connector` (+`connector-migrate`)   | bind (`backend/ardp-connector/src`)                                  | `docker compose --env-file .env restart connector`           | `… up -d --force-recreate connector`                                     |
| `orchestrator-api`                     | bind (`backend/`)                                                    | `… restart orchestrator-api`                                | `… up -d --force-recreate orchestrator-api`                              |
| `orchestrator-ui` (Dagster)            | bind (`backend/`)                                                    | `… restart orchestrator-ui` (센서 상태는 DB 에 남는다)      | `… up -d --force-recreate orchestrator-ui`                               |
| `orchestrator-migrate`                 | bind                                                                   | DDL 을 더했으면 `… up orchestrator-migrate` (한 번 돌고 끝) | —                                                                          |
| `app-api`                              | bind (`backend/`, `--reload`)                                      | 저절로 리로드. 안 먹으면 `… restart app-api`                | `… up -d --force-recreate app-api`                                       |
| `frontend`                             | bind (`frontend/`, `next dev`)                                     | 저절로 리로드                                                  | `… up -d --force-recreate frontend` (`NEXT_PUBLIC_*` 가 번들에 박힌다) |
| `governance` (+`-migrate`)           | **이미지** (`build/Dockerfile.governance`)                     | `… up -d --build governance`                                | `… up -d --force-recreate governance`                                    |
| `packager`                             | **이미지** (`build/Dockerfile.packager`)                       | `… up -d --build packager`                                  | `… up -d --force-recreate packager`                                      |
| `extractor` · `domain-context`      | **외주 이미지** (`ARDP_EXTRACTOR_IMAGE` · `ARDP_DCE_IMAGE`) | —                                                             | 태그를 바꾸고 `… pull extractor && … up -d extractor`                   |
| `postgres` · `seaweedfs` · `ftp` | 이미지(외부) + named volume                                            | —                                                             | `… up -d --force-recreate postgres` (데이터는 남는다)                    |

자주 쓰는 묶음:

```bash
# 1. 백엔드(bind) 코드만 고쳤다 — 오케스트레이터 · 커넥터
docker compose --env-file .env restart orchestrator-api orchestrator-ui connector

# 2. 이미지에 들어가는 것을 고쳤다 — packager · governance · uv.lock
docker compose --env-file .env up -d --build packager governance

# 3. .env 를 고쳤다 — 읽는 서비스만 다시 만든다 (ARDP_API_HOST 면 frontend, URL·PREFIX 면 app-api …)
docker compose --env-file .env up -d --force-recreate frontend app-api orchestrator-api orchestrator-ui connector governance packager extractor domain-context

# 4. 전부 — 처음이거나 무엇을 고쳤는지 모를 때 (이미지 재빌드 + 재생성)
docker compose --env-file .env up -d --build --force-recreate

# 확인
docker compose ps                       # 전부 Up (healthy). *-migrate 는 Exited (0)
docker compose logs -f --tail 50 <서비스>
```

`restart` 는 컨테이너를 그대로 두고 프로세스만 다시 올려 `.env` 변경을 «못» 본다.
`up -d --force-recreate` 는 컨테이너를 새로 만들어 `.env` 를 다시 읽지만 이미지는 그대로다.
`up -d --build` 는 이미지를 다시 굽고, 바뀌었으면 컨테이너도 새로 만든다.

## 3. Job 하나 끝까지 돌리기

1. 포털 `http://localhost:3000` 로그인 — 계정은 로그인 화면에 힌트로 적혀 있다.
2. **커넥션 관리**에서 소스(개발서버 FTP `10.240.1.10:2121` 또는 PostgreSQL)와 목적지를 등록한다.

   - 목적지 PostgreSQL 은 Host **`postgres`** · Port **`5432`** (compose 안 주소. `localhost:5500` 은 호스트에서 보는 주소라 커넥터 컨테이너에서는 안 붙는다).
   - **SSL 을 끈다.** Job 마법사의 Destination 폼에는 SSL 토글이 없어 기본값 `is_ssl=true` 로 붙고, 로컬 postgres 는 SSL 이 없어 "rejected SSL upgrade" 가 난다. 커넥션 관리에서 SSL 끄고 저장 → 마법사에서 「Connection 불러오기」.
3. Job 등록 → 시작. 1단계 run 이 `REQUESTED` 로 생긴다.
4. **센서를 켠다** (안 켜면 `REQUESTED` 에서 영영 멈춘다):

   ```bash
   for s in activate_jobs_sensor connector_main_sensor extractor_main_sensor \
            governance_policy_snapshot_sensor \
            domain_context_semantic_analysis_sensor domain_context_relation_analysis_sensor \
            packager_bundling_sensor packager_publishing_sensor asset_events_sensor; do
     python3 tools/dagsterctl.py sensor on $s
   done
   ```

   (`localhost:3070` → Automation 에서 토글해도 같다.) `governance_policy_snapshot_sensor` 가 꺼져 있으면
   판 스냅샷이 안 끝나 의미 분석이 `REQUESTED` 에서 기다린다.
5. 계보를 본다:

   ```bash
   python3 tools/lineage_check.py <job_id>          # 문서별 사슬 · 단계별 run 수 · pack_uri
   docker compose logs --tail 40 domain-context packager     # 의미 분석 · 봉인 결과
   ```

   끝까지 가면 `pack_uri` 밑에 `manifest.json · index.json · provenance.json · lineage.json · execution.json · governance.json · modules/<component>/<module>/<run_id>.json` 이 있다.

## 4. 자주 걸리는 것

| 증상                                                                          | 원인                                                                     | 조치                                                                                                             |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------- |
| Job 목록이 안 나오고 app-api 로그에 `orchestrator-api:3071 … ConnectError` | orchestrator-api 컨테이너가 없다 (up 도중 다른 서비스 실패로 안 뜬 경우) | `docker compose up -d orchestrator-api orchestrator-ui`                                                        |
| domain-context 가 `NoSuchBucket` 으로 죽는다                                | SeaweedFS 에 버킷 `ardp` 가 없다                                       | `docker compose exec seaweedfs sh -c "echo 's3.bucket.create -name ardp' \| weed shell -master=localhost:9333"` |
| 목적지 테스트 `Connection refused` (localhost:5500)                         | 컨테이너 안의 localhost 는 자기 자신                                     | Host `postgres` · Port `5432`                                                                               |
| `rejected SSL upgrade`                                                      | `is_ssl=true` 기본값                                                   | 커넥션 관리에서 SSL 끄고 불러오기                                                                                |
| 1단계가 `REQUESTED` 에서 안 움직임                                          | 센서 STOPPED                                                             | §3-4                                                                                                            |
| extractor 단계가 안 잡히고 «health 에 안 닿음»                              | `ARDP_EXTRACTOR_URL` 이 안 뜬 주소를 가리킴                            | `.env` 가 `http://extractor:8101` 인지, extractor 가 healthy 인지                                            |
| 포털이 서버 데이터를 보여 준다                                                | `ARDP_API_HOST=10.240.1.10`                                            | §5 — `localhost` 로 바꾸고 frontend 재기동                                                                   |
| postgres unhealthy (WSL `/mnt/d`)                                           | bind mount 위 postgres                                                   | 이미 named volume — `make infra-reset` 은 데이터를 지운다                                                     |

## 5. 내리기

```bash
docker compose down            # 컨테이너만. 데이터(named volume)는 남는다
make infra-reset               # 데이터까지. 되돌릴 수 없다
```
