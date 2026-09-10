# Job 목록·상세 조회

> **상태: 설계.** 구현 계획은 [`docs/superpowers/plans/2026-09-07-job-list-api.md`](../superpowers/plans/2026-09-07-job-list-api.md)
> 이고 브랜치는 `feat/job-list-api` 다. 작성 2026-09-07. 대상은 `ardp-app-orchestrator` 다.
>
> 계약의 정본은 [`contracts/interface.md`](../../contracts/interface.md) 이고,
> 이 문서와 어긋나면 그쪽이 옳다. 화면은
> `frontend/apps/portal/app/(ui)/(sidebar)/jobs` 다.

---

## 1. 무엇을 만드나

화면의 「Job 목록」이 지금 부르는 곳은 `frontend/apps/portal/app/api/mock/orchestrator/jobs/`
다. 그 mock 을 실제 API 로 바꿀 수 있게 오케스트레이터에 **조회 두 개**를 연다.

| 경로 | 하는 일 |
|---|---|
| `GET /jobs?q=&state=&page=1&size=10` | 목록 — 검색 · 상태 필터 · 페이지 · 상태별 건수. 행마다 단계 다섯 칸 |
| `GET /jobs/{job_id}/details` | 한 건의 단계 다섯 칸. 목록과 같은 모양 |

**경로와 쿼리 이름은 지금 mock 그대로다.** 화면(`lib/api/jobs.ts` `toJobListQuery`)이
이미 그 이름으로 부르고 있어, 이름을 바꾸면 mock 교체가 화면 수정까지 끌고 간다.

**조회만 만든다.** 스키마를 안 바꾸고 `contracts/interface.md` §2.2 도 안 건드린다.
`ardp-app-api` 중계와 프론트 교체는 뒤에 한다.

---

## 2. 화면 다섯 칸과 파이프라인 여섯 단계

파이프라인은 여섯 단계인데(`src/stages/table.py`) 화면은 다섯 칸이다.

| 화면 칸 `id` | 라벨 | 파이프라인 단계 |
|---|---|---|
| `ingest` | 수집 | `ardp-connector` / `main` |
| `extract` | 추출 | `ardp-extractor` / `main` |
| `semantic` | 의미분석 | `ardp-domain-agent` / `semantic_analysis` |
| `relation` | 관계분석 | `ardp-domain-agent` / `relation_extraction` |
| `package` | 패키지 | `ardp-packager` / `bundling` **+** `ardp-packager` / `publishing` |

`package` 한 칸이 두 단계를 맡는다. 봉인과 발행을 따로 그리지 않기로 했다.

**이 짝은 `Stage` 에 적는다.** `stage_id` 필드를 더해 `PIPELINE` 표에 나란히 둔다.
API 파일에 매핑표를 따로 두면 단계가 느는 날 고칠 자리가 둘이 되고, 한쪽만 고치면
칸이 조용히 사라진다.

```python
Stage(3, "ardp-domain-agent", "semantic_analysis",   "domain_agent", N_FILE, stage_id="semantic")
Stage(4, "ardp-domain-agent", "relation_extraction", "domain_agent", N_FILE, stage_id="relation")
Stage(5, "ardp-packager",     "bundling",            "packager",     N_FILE, stage_id="package")
Stage(6, "ardp-packager",     "publishing",          "packager",     N_FILE, stage_id="package",
      to_destination=True)
```

`stage_id` 가 겹치는 것이 `package` 를 만드는 방법이다. 값이 같은 단계의 집계를 합친다.

---

## 3. `GET /jobs`

### 요청

```
GET /jobs?q=&state=&page=1&size=10
```

| 이름 | 뜻 | 없으면 |
|---|---|---|
| `q` | `title` 부분 일치 | 전체 |
| `state` | `DRAFT` · `RUNNING` · `DONE` · `FAILED` · `CANCELED` | 전체 |
| `page` | 1부터 | 1 |
| `size` | 한 쪽의 건수 | 10 |

이름이 `state` 인데 값이 `JobStatus` 인 것은 **일부러 그렇게 둔 것이다.** 화면이 이미
`state` 로 부르고 있고(`lib/api/jobs.ts`), 지금 바꾸면 이번 범위가 프론트까지 번진다.
어휘를 `status` 로 맞추는 것은 mock 을 걷어낼 때 같이 한다.

정렬은 `created_at` 내림차순이다. `ardp.orc_job` 에 `(status, created_at)` 인덱스가 이미 있다.

### 응답

파일 150건 Job 이 추출에서 3건을 놓치고 의미분석 중인 순간이다.

```json
{
  "total": 18,
  "counts": { "total": 18, "DRAFT": 1, "RUNNING": 3, "DONE": 8, "FAILED": 2, "CANCELED": 4 },
  "items": [
    {
      "job_id": 12,
      "title": "계약서 조항 의미분석",
      "status": "RUNNING",
      "created_at": "2026-08-31T08:10:00Z",
      "file_count": 150,
      "progress": { "percent": 40, "at": "2026-08-31T09:38:12Z" },
      "stages": [
        { "id": "ingest",   "status": "DONE",   "failed": 0 },
        { "id": "extract",  "status": "FAILED", "failed": 3 },
        { "id": "semantic", "status": "DRAFT",  "failed": 0 },
        { "id": "relation", "status": "DRAFT",  "failed": 0 },
        { "id": "package",  "status": "DRAFT",  "failed": 0 }
      ]
    }
  ]
}
```

`counts` 는 **필터와 무관한 전체 집계**다. 화면 상단 칩에 붙는 건수이고, 필터를 걸어도
안 변해야 사람이 다른 상태로 옮겨 갈 수 있다. `total` 은 필터를 적용한 건수다.

목록 행이 내보내는 필드는 일곱이다 — `job_id` · `title` · `status` · `created_at` ·
`file_count` · `progress` · `stages`. 상태별 run 수 전부는 상세가 낸다 (4장).

`Job 집계 counts` 의 키는 소문자다. 항목의 `counts` 와 어휘를 맞춘 것이고,
`status` 필드의 «값»만 대문자 그대로다 — `state` 필터가 그 값으로 조회한다.

---

## 4. `GET /jobs/{job_id}/details`

```json
{
  "job_id": 12,
  "stages": [
    { "id": "ingest", "status": "DONE", "percent": 100,
      "counts": { "total": 150, "registered": 0, "requested": 0, "running": 0, "completed": 150, "failed": 0, "aborted": 0 } },
    { "id": "extract", "status": "FAILED", "percent": 100,
      "counts": { "total": 150, "registered": 0, "requested": 0, "running": 0, "completed": 147, "failed": 3, "aborted": 0 } },
    { "id": "semantic", "status": "DRAFT", "percent": 0,
      "counts": { "total": 147, "registered": 0, "requested": 0, "running": 1, "completed": 0, "failed": 0, "aborted": 0 } },
    { "id": "relation", "status": "DRAFT", "percent": 0,
      "counts": { "total": null, "registered": 0, "requested": 0, "running": 0, "completed": 0, "failed": 0, "aborted": 0 } },
    { "id": "package", "status": "DRAFT", "percent": 0,
      "counts": { "total": null, "registered": 0, "requested": 0, "running": 0, "completed": 0, "failed": 0, "aborted": 0 } }
  ]
}
```

**목록보다 두 필드가 많다** — `percent` 와 `counts`. 목록 행이 그것까지 실으면 한 쪽이
20건일 때 안 쓰는 수가 700개 나간다. 겹치는 `id` · `status` · 실패 수는 언제나 같다.

없는 `job_id` 면 404 다.

`{job_id}` 는 **정수**다. mock 의 `job-2026-0030` 은 문자열이지만 `ardp.orc_job.job_id`
는 `bigserial` 이고, 문자열 형식을 새로 만들면 그 규칙을 아는 곳이 또 하나 생긴다.
`GET /jobs/12/details` 다. 화면은 mock 을 걷어낼 때 정수를 쓴다.

---

## 5. 계산 규칙

재료는 `ardp.orc_run` 의 **최신 시도**뿐이다. 재시도는 새 행이므로(`attempt_seq`)
옛 시도를 같이 세면 재시도 한 건이 run 두 개로 보인다.

### 5.1 항목 하나

| 필드 | 값 |
|---|---|
| `id` | 화면 칸 이름 — `ingest` · `extract` · `semantic` · `relation` · `package`. 여러 단계가 한 항목이면 그 값이 같아서 자연히 합쳐진다 (`bundling` · `publishing` → `package`) |
| `status` | 5.7. 목록·상세 둘 다 |
| `percent` | 5.3. **상세에만** |
| `counts.total` | 5.2 의 모수. **상세에만** |
| `counts.registered` … `counts.aborted` | `orc_run.status` 여섯 값의 최신 시도 행 수. **상세에만** |
| `failed` | `counts.failed` 와 같은 수. **목록에만** — 카드가 실패 배지를 그린다 |

**세는 것은 전부 run 행이다.** 파일 수로 환산하지 않는다. 의미분석은 Job 당 run 이
한 행이므로 그 항목의 `completed` 는 1 이고, 모수만 파일 수다.

```
의미분석  completed 1 / total 147
```

`1 / 147` 이 「147건 중 run 한 행이 끝났다」로 읽히는 것은 사실과 같다 — 그 단계에서
실제로 움직인 것이 한 행이고, 도는 «동안»의 중간값을 받을 통로가 없다 (7장).
`147 / 147` 로 부풀리면 측정한 적 없는 수가 화면에 나간다.

**`counts.total` 은 아래 여섯의 합이 아니다.** 「그 항목이 최종적으로 가질 수」이고
지금 있는 행 수도 아니다 (5.2).

패키저는 봉인과 발행 두 단계가 한 항목이다. 모수도 상태 수도 «더한다».

```
봉인 COMPLETED · 발행 RUNNING  →  completed 1 · running 1 · total 2  →  50%
```

전에는 발행 단계의 값만 가져와 봉인이 끝나도 0% 였다. 더하면 절반이 차고
「발행이 끝나야 끝난다」도 그대로 지켜진다.

`unit` 은 없다. 항목마다 자가 다르지만(`파일`·`페어`·`run`) 항목 이름이 이미 그것을
가르고, 자를 필드로 내보내면 화면이 그 값에 따라 분기하는 코드를 갖게 된다.

**2026-09-08** — `id` 값이 `component_nm_module_nm` 에서 화면 칸 이름으로 바뀌었고,
`cell_id_of()` 는 삭제됐다. 이유는 다섯 중 `ardp-packager_package` 가 카탈로그에
«없는» 짝이어서 DB 짝처럼 보이는데 조인하면 0행이 나왔기 때문이다. 실행 단계의
신원 `(component_nm, module_nm)` 은 `GET /jobs/{job_id}` 의 `pipeline`(6행)이 그대로 낸다.

### 5.2 모수

```
total(항목)     = 그 단계까지 살아온 파일 수
                = file_count − (앞 단계들의 FAILED · ABORTED 누적)

total(relation) = n(n-1)/2,   n = relation 까지 살아온 파일 수
total(package)  = 2           봉인 한 행 + 발행 한 행
```

`package` 만 파일 수와 무관하다. 팩은 Job 당 하나이고 그것을 만드는 단계가 둘이라,
수집이 10건이든 15만 건이든 모수가 2 다.

`file_count` 는 1단계(`ardp-connector` / `main`)의 최신 시도 행 수다. 등록할 때 대상
하나에 run 하나를 만들었으므로(`api.py` `register_targets`) 그 수가 곧 대상 파일 수다.
컬럼이 아니다.

**그 항목의 run 수를 모수로 쓰지 않는 이유** — 뒤 단계의 run 은 앞 단계가 끝난
건에만 생긴다. 모수가 도중에 늘어서 퍼센트가 «내려간다».

```
10:00  extract  18 / 21  = 86%
10:01  extract  18 / 40  = 45%      ← 내려간다
```

**`file_count` 로 고정하지 않는 이유** — 앞 단계에서 죽은 파일은 다음 단계에 run 이
아예 안 생긴다. 모수를 고정하면 다 끝나도 100% 에 못 간다.

```
수집   147 완료 + 3 실패          → 150/150 = 100%
추출   147 완료 (3건은 안 온다)    → 147/150 =  98%      ← 영원히 98%
```

모수는 실패가 늘 때만 줄고, 줄면 퍼센트는 올라간다. `1-file` 두 항목은 **단조
증가하고 100% 에 반드시 도달한다.**

`relation` 의 `n(n-1)/2` 는 우리가 계산한다. domain-agent 가 실제로 무엇을 쌍으로
묶는지는 그쪽 구현이므로, 공식이 어긋나는 날 이 값은 조용히 틀린다. **그 위험을 알고
쓴다.** 어긋나면 모수를 `null` 로 내리고 컴포넌트가 알려 준 값을 쓰는 쪽으로 옮긴다.

### 5.3 `progress`

`progress.percent` 는 **다섯 항목 퍼센트의 평균**을 반올림한 정수다.
항목의 `percent` 도 정수다.

```
항목 퍼센트 = run 이 하나도 없거나 total 이 0 이면 0
             아니면 min(100, floor(settled / total * 100))

settled = COMPLETED + FAILED + ABORTED 행 수
```

**버림이다.** 두 가지가 여기서 나온다.

- 「이 수만큼은 끝났다」가 읽는 그대로다. 반올림이면 `21 / 96 = 21.875` 가 22 가 되어
  실제보다 높게 나간다.
- **`100` 이 `settled = total` 과 같은 뜻이 된다.** `floor(x) = 100` 은 `x >= 100` 과
  같으므로 산술이 그것을 보장하고, 규칙을 따로 적을 자리가 없다. 반올림이면 60455 건
  중 60452 건에서 이미 100 이 나와 세 건이 남았는데 다 됐다고 쓴다.

대가 하나 — 1 에 닿는 지점이 늦다. 60455 건이면 반올림은 303 건, 버림은 605 건이다.
그동안 `percent` 는 0 이지만 `status` 는 행에서 뽑으므로(5.6) `RUNNING` 이다.

분자가 `completed` 가 아니라 **끝난 행 전부**인 이유는 5.2 와 같다. 실패한 행도 그
단계에서 더 안 움직이므로 처리로 친다. `counts.completed` 는 성공만 세고, 퍼센트만
이렇게 센다.

`settled` 는 **응답에 안 나간다.** 퍼센트를 만드는 재료일 뿐이고, 화면은 `counts` 로
같은 수를 만들 수 있다.

**의미분석·관계분석은 100% 에 못 간다.** run 이 한 행인데 모수가 파일 수·페어 수라
`1 / 147` 이 그 항목의 최대다. Job 이 전부 끝나도 `progress.percent` 가 100 이 아니다.
그것을 100 으로 올리려면 `1 / 147` 을 보여주면서 100% 라고 쓰게 되어 화면이 스스로
모순된다. **중간 진행을 받을 통로가 생기면(7장) 그때 분자가 실제 값으로 바뀐다.**

run 수로 가중하지 않는다. 가중하면 수집 15만 건짜리 Job 의 퍼센트가 수집 하나로
결정되고 뒤 네 항목이 화면에서 사라진다.

`at` 은 그 Job 의 run 중 가장 최근에 움직인 시각이다
(`max(coalesce(completed_at, requested_at, created_at))`). run 이 없으면 `job.created_at` 이다.

### 5.4 `current_stage` — **응답에 안 나간다**

계산은 남아 있지만 목록도 상세도 이 값을 안 싣는다. 화면이 실패한 항목을 아이콘으로
바로 보여주므로 「어디를 봐야 하나」를 서버가 따로 말할 이유가 없어졌다.
규칙은 남겨 둔다 — 되살릴 때 다시 정하지 않기 위해서다.

값은 항목의 `id` 다.

```
① running · requested · registered 중 하나라도 있는 첫 항목
② 없으면 failed > 0 인 첫 항목
③ 없으면 run 이 있는 마지막 항목
④ 그것도 없으면 null
```

돌고 있는 항목이 실패한 항목보다 앞선다. 추출에서 3건이 실패했어도 Job 이 의미분석에서
돌고 있으면 사람이 봐야 할 곳은 의미분석이다. 실패는 `issues.failed_files` 가 따로 말한다.

**시각을 안 본다.** 끝난 Job 의 앞 단계에서 뒤늦게 재시도가 실패하면 ② 에 걸려
`current_stage` 가 뒤로 돌아간다. 개발서버 Job 25 가 그 모양이다 — 알고 남긴다.

### 5.5 `file_count`

1단계(`ardp-connector` / `main`)의 최신 시도 행 수다. 등록할 때 대상 하나에 run 하나를
만들었으므로(`api.py` `register_targets`) 그 수가 곧 대상 파일 수다. **컬럼이 아니라
집계다.**

실패한 파일은 여기서 안 빠진다 — 대상이 몇이었나를 말하는 수다. 어느 단계에서 몇이
죽었는지는 항목의 `failed` 가 말한다.

`orc_job.status_msg`(우리가 Job 을 닫은 사유)는 목록 행에 안 나간다. 필요해지면
`GET /jobs/{job_id}` 가 이미 내고 있다.

### 5.6 단계 `status`

**행에서 뽑는다.** 퍼센트를 보지 않는다. 실패가 나머지 셋을 제치고 앞선다.

```
FAILED    failed > 0
DONE      settled = total
RUNNING   requested + running > 0  또는  settled > 0
DRAFT     그 밖 — 행이 없거나 REGISTERED 뿐이다
```

**퍼센트에서 뽑지 않는 이유는 둘이다** (2026-09-10, 개발서버 Job 80 에서 드러났다).

- 대상이 60455 건이면 `round(302 × 100 / 60455) = 0` 이라 **302 건을 수집할 때까지
  퍼센트가 0** 이고, 그 0 이 `DRAFT` 로 떨어져 화면이 「작성 중」을 쓴다. 모수가
  클수록 이 구간이 길어진다 — 모수의 0.5% 다.
- 대기열에만 올라간 단계는 끝난 행이 없어 퍼센트가 애초에 0 이다. Job 80 의 추출은
  1550 건이 `REQUESTED` 인데 `DRAFT` 였다.

둘 다 「아직 안 왔다」가 아니라 「왔는데 아직 안 끝났다」이고, `counts.total` 이
`null` 로 가르는 그 구분을 `status` 도 져야 한다.

`REGISTERED` 를 `RUNNING` 으로 세지 않는다. 그것은 대기열이 아니라 등록만 된 상태이고,
그때 Job 은 아직 `DRAFT` 다 (`ddl/001`).

`DONE` 을 `settled = total` 로 재는 이유는 5.3 과 같다. 퍼센트로 재면 반올림이 99.5 를
100 으로 올려 한 건이 남았는데 끝났다고 쓴다.

**«임시»다.** 상태를 갖는 축이 `orc_run.status` 하나뿐이라 단계에는 적을 자리가 없다.
`ardp.orc_job_stage` 를 만들어 전이를 기록하기로 했고, 그때 이 규칙이 그 표를 읽는
것으로 바뀐다.

알고 지는 대가 — `n-file` 항목은 run 이 한 행인데 모수가 파일 수라, run 이 끝나도
`settled = 1 < total` 이라 `DONE` 에 못 간다. 파일이 적으면 반대로도 나온다 (파일 2건이면
관계분석 모수가 `2×1/2 = 1` 이라 `1 = 1` 로 `DONE`).

### 5.7 Job `status` 어휘

화면 칩을 `JobStatus` 에 맞춘다. mock 의 `scanning` · `inactive` 는 버린다.

`status` 필드의 **값은 대문자**다 (`"RUNNING"`). `state` 필터가 그 값으로 조회하므로
소문자로 내보내면 화면이 받은 값을 그대로 되돌려 줄 수 없다. 집계 `counts` 의
**키만 소문자**다 — 항목의 `counts` 와 어휘를 맞춘 것이다.

`state` 는 **콤마로 여럿**을 받는다.

```
GET /jobs?state=DRAFT,RUNNING      둘 중 하나인 Job
GET /jobs?state=NOPE               0건 — 모르는 값은 조용히 거른다
GET /jobs?state=draft              0건 — 값은 대문자 그대로다
```

조각은 `status = ANY(...)` 로 바인딩된다. SQL 에 이어 붙지 않는다. 모르는 값에
422 를 내지 않는 이유 — 상태가 늘 때 서버를 안 고쳐도 되고, 오타는 빈 목록으로 드러난다.

| `JobStatus` | 화면 |
|---|---|
| `DRAFT` | 초안 |
| `RUNNING` | 실행 중 |
| `DONE` | 완료 |
| `FAILED` | 실패 |
| `CANCELED` | 취소 |

`scanning` 을 버리는 이유 — 스캔은 Job 이 생기기 «전»이고 커넥터가 소유한다
(`ardp.con_scans`). `POST /jobs` 는 스캔이 `done` 이 아니면 400 으로 거절하므로
(`api.py` `_check_scans`) 스캔 중인 Job 은 만들어질 수 없다.

`job_id` 는 정수다. mock 의 `"job-2026-0030"` 문자열은 버린다.

---

## 6. 질의

Job 여럿의 단계를 한 번에 만든다. `stage_counts()` 를 `job_id` 여럿으로 넓힌 모양이다.

```sql
SELECT job_id, component_nm, module_nm, run_type, status, count(*) AS n
  FROM (SELECT DISTINCT ON (r.run_id)
               r.job_id, r.run_type, r.status, c.component_nm, m.module_nm
          FROM ardp.orc_run r
          JOIN ardp.orc_component_module m ON m.module_id = r.module_id
          JOIN ardp.orc_component c        ON c.component_id = m.component_id
         WHERE r.job_id = ANY(%(job_ids)s)
         ORDER BY r.run_id, r.attempt_seq DESC) t
 GROUP BY job_id, component_nm, module_nm, run_type, status
```

한 쪽이 20건이든 1건이든 질의는 하나다. Job 마다 따로 세면 그 자리가 N+1 이 된다.
`progress.at` 의 재료도 같은 요령으로 `job_id` 별 `max()` 를 한 번에 받는다.

**단계 신원은 `(component_nm, module_nm)` 짝이다.** `module_id` 로 묶지 않는 이유 —
카탈로그의 옛 모듈이 `is_enabled = false` 로 남아 있고(`ddl/008`), 그 시절에 만들어진
run 이 아직 그것을 가리킨다. 이름 짝으로 `PIPELINE` 을 찾으면 표에 없는 단계는 자연히
빠지고, 그 Job 은 해당 항목이 미착수로 보인다.

응답 항목의 이름(`id`)은 그 단계의 «화면 칸 이름»이다 — `stages/table.py` 의
`Stage.stage_id` 값이 그대로 나간다. 여러 단계가 한 칸을 이루면 그 값이 같아서
질의의 `GROUP BY` 가 한 항목으로 접는다 (`bundling` · `publishing` → `package`).

---

## 7. 안 하는 것

적어 두지 않으면 「왜 없나」를 나중에 다시 판다.

- **`n-file` 네 단계의 중간 진행률.** `semantic` · `relation` · `bundling` · `publishing`
  은 Job 당 run 이 한 행이고 `orc_run` 에 진행을 적을 칸이 없다. 그래서 분자가
  **0 아니면 1** 이다. 모수는 5.2 로 들어차므로 의미분석·관계분석 항목은
  `1 / 147` · `1 / 10731` 이 최대이고 **100% 에 못 간다.**

  채우려면 컴포넌트가 도는 «동안» 진행을 보내는 자리가 있어야 한다. 지금
  `contracts/interface.md` §2.2 는 「보낸다(`execute`)」와 「끝났다(`callback`)」 둘뿐이라
  그 사이에 말이 오갈 통로가 없다. 계약을 늘리고 `orc_run` 에 칸을 더하고 외주 둘이
  실제로 보내 줘야 하는 일이라 **이번 범위 밖이다. 미정.**

  통로가 생기면 이 API 와 화면은 안 고친다 — 그 칸의 분자만 채워진다.

- **`issues.governance_reviews`.** 후보는 `gov_term` · `gov_rule` ·
  `gov_term_expression` 의 `status = 'CANDIDATE'` 인데 셋 다 `job_id` 컬럼이 없다.
  Job 별로 셀 방법이 지금 없다.
- **`publishing` 을 별도 항목으로.** 화면을 여섯으로 늘리지 않기로 했다. 봉인과
  발행은 `package` 한 칸이고 모수 2 로 절반씩 찬다 (5.1).
- **`target`(원본데이터) 칸.** 대상 파일 수는 목록 행의 `file_count` 가 말한다.
- **스캔 중 Job.** 5.6 참고.
- **단계 사이 계류(`queues`).** 각 항목의 `counts.requested` 가 그 자리를 대신한다.
- **스키마 변경.** `ddl/009` 를 만들지 않는다. 조회만 만든다.

---

## 8. 검사

- `GET /jobs` 가 상태 · 이름 · 페이지로 거르는가. `state` 가 콤마 목록을 받는가
- `counts` 가 필터와 무관한가. 키가 소문자이고 없는 상태도 0 으로 있는가
- 앞 단계에서 3건이 실패한 Job 의 다음 항목이 **100% 에 도달하는가** (모수)
- 퍼센트가 시간이 흘러 **내려가지 않는가** (증분 생성)
- `relation` 의 `total` 이 `n(n-1)/2` 이고 `completed` 는 run 행 수인가
- 단계 `status` 넷이 행에서 나오는가. 실패가 나머지를 제치는가
- 목록 행에 `counts` 가 «안» 실리고 상세에는 실리는가
- `file_count` 가 1단계 run 수인가
- `package` 가 `bundling` 과 `publishing` 을 합치는가.
  봉인만 끝난 Job 이 `total: 2` · `completed: 1` · `percent: 50` 인가
- 행이 없는 항목의 `total` 이 `0` 이 아니라 `null` 인가
- `counts` 의 여섯 상태가 각각 세이는가
- 재시도한 run 이 두 번 세이지 않는가
- 추출에서 실패했지만 의미분석이 도는 Job 의 `current_stage` 가
  `semantic` 인가
- `details` 와 목록 행의 `id` · `status` · 실패 수가 같은가
- Job 20건 목록이 질의 몇 번인가 — 단계 집계가 한 번인가
- `is_enabled = false` 인 옛 모듈의 run 만 있는 Job 이 500 없이 조회되는가
