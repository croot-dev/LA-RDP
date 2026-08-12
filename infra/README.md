# infra/ — 상태 있는 것

**DB · 스토리지 · 수집기는 docker compose 가 관리한다.** Helm 차트는 이것들을 배포하지 않는다.

```bash
make infra-up      # 올린다
make infra-down    # 내린다 (볼륨은 남는다)
make infra-reset   # 볼륨까지 지운다 — 콜드스타트 측정용
```

| 서비스 | 포트 | |
|---|---|---|
| postgres (pgvector) | 5432 | 관계형 + 벡터 |
| **seaweedfs** | **8333** (S3) · 8888 (filer UI) · 9333 (master) | 오브젝트 스토리지 |
| otel-collector | 4317 (gRPC) · 4318 (HTTP) · 55679 (zPages) | 트레이스 수집 |

## 왜 SeaweedFS 인가

우리가 쓰는 것은 **S3 API 이지 특정 제품이 아니다.** `ObjectStorePort` 가 요구하는 것은
키-값 저장이고, 그 위의 S3 호환 계층만 있으면 된다. 그래서 이 선택은 «갈아끼울 수 있는»
종류이며, 바뀌는 것은 이 compose 파일과 `endpoint_url` 한 줄뿐이다.

그럼에도 SeaweedFS 를 고른 이유는 **산출물의 모양** 때문이다. ARDP 는 청크·임베딩·
매니페스트처럼 «작은 파일이 아주 많이» 쌓인다. SeaweedFS 는 작은 파일을 볼륨으로 묶어
관리하도록 설계돼 있어 이 형태에서 파일당 오버헤드가 작다. 그리고 `server -s3` 하나로
master·volume·filer·S3 게이트웨이가 한 프로세스에 떠서, 개발에 컨테이너 넷이 필요 없다.

산출물을 눈으로 보려면 filer UI(`http://localhost:8888`)를 연다.
`runs/<run_id>/<partition>/<step>/` 배치가 사람이 읽을 수 있게 되어 있는 이유가 이것이다.

## 트레이스가 실제로 들어오는지

`http://localhost:55679/debug/tracez` — Collector 의 zPages 다. 여기가 비어 있으면
앱이 안 보내는 것이고, 차 있으면 Collector 뒤쪽(exporter) 문제다. 둘을 구분해 준다.

**백엔드 교체는 `otel/config.yaml` 의 exporters 만 바꾼다.** Jaeger·Tempo·Datadog
어느 쪽으로 가든 애플리케이션 코드는 그대로다 — `registry.yaml` 이 TelemetryPort 를
«포트가 아니다»라고 한 근거가 이것이다.

| | |
|---|---|
| 상태 있는 것은 수명이 앱보다 길다 | 앱은 하루에 열 번 뜨고 지지만 DB는 그대로다 |
| 로컬·개발서버가 같은 것을 쓴다 | 한 파일로 두 환경을 덮는다 |
| 운영에서는 **고객 인스턴스** | 그래서 차트가 이걸 몰라야 한다 |

운영에서 `config/application-prod.yaml` 이 `pg.customer.internal` 을 가리키는 순간
이 폴더는 쓰이지 않는다. **그것이 정상이다.**

스키마는 셋으로 나뉘고 **롤도 나뉜다** — `ardp`(플랫폼) · `ardp_ui`(BFF) · `ardp_meta`(엔진).
BFF 롤은 `ardp` 스키마를 읽을 수 없다. 경계를 DB 권한으로도 못박는다.
