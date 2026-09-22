# ardp-connector Jira 수집 설계

**작성일** 2026-09-21
**범위** 커넥터가 이슈 하나를 스토리지에 옮기는 것까지다. 스캔과 커넥션 등록은 이미 있다.
**전제** [2026-09-21-connector-jira-type-design.md](2026-09-21-connector-jira-type-design.md) 가 만든 `jira` 유형 위에 얹는다.

---

## 1. 무엇을 만드는가

`POST /main/execute` 가 `input_uri: "XM-1452"` 를 받으면 그 이슈를 가져와 `output_uri`
프리픽스 밑에 파일 여러 개를 놓는다. 지금은 `open_session` 이 `CollectFailure` 로
거절한다.

일이 세 덩어리다.

1. 커넥터 내부를 다중 산출물로 바꾼다. run 하나가 객체 하나라는 전제를 깬다.
2. 콜백을 계약의 LINEAGE_INFO 규격으로 맞춘다. FTP 와 PostgreSQL 도 함께 바꾼다.
3. Jira 드라이버의 수집 로직을 만든다.

## 2. 산출물 배치

```
s3://ardp/job/{job_id}/ardp-connector/{run_id}/issue.md          ← primary
s3://ardp/job/{job_id}/ardp-connector/{run_id}/files/screenshot-1.png
s3://ardp/job/{job_id}/ardp-connector/{run_id}/raw/issue.json
```

`run_id` 폴더 자체가 이슈 폴더다. run 하나가 이슈 하나이므로 경로에 이슈 키를 다시
넣지 않는다. 사용자 결정이다.

**스캔 항목은 이슈 단위 그대로다.** `walk` 를 고치지 않는다. 한 run 이 파일 여러 개를
낼 수 있게 되었으므로 항목을 파일 단위로 쪼갤 이유가 없어졌다.

`issue.md` 가 `primary` 인 이유는 extractor 가 파싱할 것이 그것이기 때문이다. 첨부와
`raw/issue.json` 은 `artifact` 다.

## 3. 계약은 이미 이 경우를 담고 있다

`contracts/interface.md` §2.2 와 `contracts/component-surface.md` §4 가 정한 것이다.

- `output_uri` 는 슬래시로 끝나는 프리픽스이고 그 안의 파일 이름은 컴포넌트가 정한다.
- 콜백의 `output_uri` 는 대표 산출물 하나의 주소다. 나머지는 프리픽스 밑에 있으면 된다.
- `status_msg` 는 성공이면 LINEAGE_INFO JSON 이다. `outputs[]`(uri · name · bytes ·
  sha256 · role) · `inputs[]` · `steps[]` 가 필수이고, 1단계인 커넥터만 `source_hash` 를
  최상위에 둔다.
- 최상위 `output_uri` 는 `outputs` 중 `role: primary` 의 `uri` 와 같다.

**즉 계약을 바꾸지 않는다.** 커넥터가 그 규격을 안 지키고 있었을 뿐이다. 지금은
`{"size_bytes": …, "source_hash": …}` 만 보낸다.

## 4. 다중 산출물 — 드라이버가 sink 를 연다

`Session.copy_to(source_path, sink)` 를 `copy_all(source_path, open_sink)` 로 바꾼다.

```python
class SinkFactory(Protocol):
    """이름을 주면 그 이름으로 쓸 자리를 연다. 드라이버는 그 자리가 어디인지 모른다."""

    def __call__(self, name: str, *, role: str = "artifact") -> AbstractContextManager[Sink]: ...


class Session(Protocol):
    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None:
        """항목 하나를 파일 여럿으로 내보낸다. 스토리지를 모른다.

        `name` 은 `output_uri` 프리픽스 밑의 상대 경로다. 슬래시를 포함할 수 있다.
        """
```

부르는 쪽이 팩토리를 만든다. 팩토리가 임시 파일을 열고, 쓰는 동안 해시와 크기를 세고,
닫힐 때 업로드하고, `outputs[]` 한 줄을 쌓는다.

### 왜 이 모양인가

**드라이버가 스토리지를 모른다는 규율을 지킨다.** 지금 `Sink` 가 `write` 하나만
요구하는 것과 같은 이유다. 드라이버가 직접 올리면 유형이 늘 때마다 업로드 코드가
복제되고, 오류 분류도 두 벌이 된다.

**진행 갱신이 살아 있다.** `_Hashing.write` 가 `_note_progress` 를 부르고 그것이
`claimed_at` 을 민다. 드라이버가 파일시스템이나 스토리지에 직접 쓰면 그 호출이
사라지고, `requeue_stale` 이 진행 중인 run 을 죽은 것으로 보고 회수한다. 그러면 같은
이슈를 두 워커가 동시에 수집한다.

**기존 두 드라이버의 변경이 작다.** `FtpSession` 과 `PostgresSession` 은 팩토리를
한 번만 부른다.

```python
async def copy_all(self, source_path, open_sink):
    with open_sink(output_name_of(source_path), role="primary") as sink:
        await self._copy_one(source_path, sink)
```

### 기각한 두 가지

**이름 목록을 먼저 받는 방식**(`outputs_of` → 파일마다 `copy_to`)은 Jira 가 이슈를
받아 보기 전에 첨부 목록을 모르기 때문에 이슈당 왕복이 두 배가 된다.

**드라이버가 임시 디렉터리에 쓰는 방식**(`copy_to_dir(target: Path)`)은 `jira-collector`
코드의 이식이 가장 쉽지만, 드라이버가 파일시스템을 알게 되고 진행 갱신이 죽는다.

## 5. 저장과 콜백

### 5.1 `con_collect_runs` 에 `outputs` 를 더한다 (마이그레이션 008)

```sql
ALTER TABLE ardp.con_collect_runs
    ADD COLUMN IF NOT EXISTS outputs jsonb;
```

보고 루프(`report_once`)가 전송이 끝난 뒤에 따로 돌기 때문에, 파일 목록을 메모리에
들고 있을 수 없고 저장해야 한다.

기존 세 컬럼의 뜻을 좁힌다. 지우지 않는다.

| 컬럼 | 뜻 |
|---|---|
| `output_uri` | `role: primary` 인 산출물의 주소. 계약이 정한 대표 하나다 |
| `size_bytes` | `outputs` 의 `bytes` 합계 |
| `source_hash` | 옮긴 원본 바이트의 해시. 계약의 최상위 `source_hash` 다 |
| `outputs` | 파일마다 `{uri, name, bytes, sha256, role}` |

### 5.2 콜백 본문

```json
{
  "status": "COMPLETED",
  "status_msg": "{\"outputs\":[…],\"inputs\":[…],\"steps\":[…],\"source_hash\":\"sha256:…\",\"size_bytes\":226304}",
  "output_uri": "s3://ardp/job/7/ardp-connector/{run_id}/issue.md",
  "component_version": "0.1.0"
}
```

`inputs[]` 는 커넥터가 1단계라 원천 주소 하나다. `{"uri": "XM-1452"}` 이고 `bytes` 와
`sha256` 은 없다. 원천의 바이트 수를 미리 알 수 없고, 모르는 것을 채우지 않는다.

`steps[]` 는 한 줄이다. `{"name": "collect", "tool": "ardp-connector/<버전>",
"started_at": …, "ended_at": …, "inputs": ["XM-1452"], "outputs": [파일 이름들]}`.

### 5.3 최상위 `size_bytes` 를 남기는 이유

규격에 없는 키다. 그럼에도 넣는다.

오케스트레이터의 `api.size_of()` 가 `status_msg` 를 JSON 으로 풀어 **최상위
`size_bytes`** 를 읽는다. 그 값이 산출물 목록 화면(OR-IF-013)의 크기 칸이 된다. 이 키를
빼면 FTP 와 PostgreSQL 의 기존 run 까지 그 칸이 빈다.

오케스트레이터가 `outputs[].bytes` 의 합을 읽도록 고치는 것이 옳지만, 그러면 두
컴포넌트의 배포 순서가 묶인다. 이 키를 남기면 커넥터만 먼저 올려도 화면이 안 깨진다.
오케스트레이터를 고치는 것은 별건으로 남긴다.

## 6. Jira 수집 로직

### 6.1 이식하는 것

`D:\workspace_py\jira-collector` 에서 가져온다. 사내 JIRA 로 검증된 코드다.

| 모듈 | 줄수 | 어떻게 |
|---|---|---|
| `render.py` | 331 | 거의 그대로. HTML 을 Markdown 으로 바꾸고 표를 만든다 |
| `files.py` | 105 | 거의 그대로. 첨부를 본문 이미지 · 댓글 파일 · 순수 첨부로 나눈다 |
| `storage.py` | 196 | `safe_filename` 과 `place_filename` 만. 폴더 생성과 manifest 는 버린다 |
| `collector.py` | 351 | 재작성. 로컬 폴더가 아니라 `open_sink` 에 쓴다 |

버리는 것은 `config.py`(`.env` 를 직접 읽어 규칙 1 위반), `issues.py` 의 동기
페이지네이션(이미 `walk` 에 있다), `_manifest.json` 이어받기(`con_collect_runs` 가
그 일을 한다)다.

### 6.2 새 의존성

`render.py` 가 `markdownify` 를 쓴다. `backend/ardp-connector/pyproject.toml` 과
`uv.lock` 이 바뀐다.

**개발서버 배포가 재시작이 아니라 재빌드다.** 지금까지의 두 PR 은 소스 bind 마운트라
재시작만으로 됐다. 이번은 다르다.

```bash
docker compose build connector
docker compose up -d connector-migrate
docker compose up -d --force-recreate connector
```

### 6.3 파일 구조

`src/drivers/jira.py` 가 지금 551줄이고 여기에 600줄이 더 붙는다. 형제가 FTP 518줄 ·
PostgreSQL 572줄이므로 한 파일에 1100줄은 이 저장소에서 가장 큰 파일이 된다.

하위 패키지로 나눈다. 컴포넌트 이름으로 겹을 더하는 것이 아니라 기능으로 나누는
것이라 규칙 9 에 걸리지 않는다.

```
src/drivers/jira/
├── __init__.py      JiraDriver · JiraConfig 를 내보낸다. 레지스트리가 보는 이름
├── config.py        JiraConnectConfig · JiraConfig · base_url_of · jql_of · PROJECT_KEY
├── driver.py        JiraDriver — probe · verify_direction · options · walk · open_session
├── render.py        HTML 을 Markdown 으로
├── files.py         첨부 분류와 파일 이름 안전화
└── session.py       JiraSession — copy_all
```

`registry.py` 의 `from src.drivers.jira import JiraDriver` 는 그대로 동작한다.

### 6.4 이슈 하나를 옮기는 순서

```
GET /rest/api/2/issue/XM-1452?fields=*all&expand=renderedFields
  │
  ├─ raw/issue.json        받은 응답 그대로. 무손실 보존
  ├─ files/*               첨부를 하나씩 받아 그대로 흘려보낸다
  └─ issue.md              본문·댓글·첨부 표를 Markdown 으로. 링크는 files/ 를 가리킨다
```

`issue.md` 를 마지막에 쓴다. 첨부의 최종 파일 이름이 정해져야 링크를 적을 수 있다.

첨부는 메모리에 모으지 않는다. `client.stream` 으로 받아 `sink.write` 에 그대로
흘린다. 실측에서 가장 큰 첨부가 35MB 였다.

### 6.5 건너뛰는 첨부

`jira-collector` 가 10MB 초과와 `exe · msi · zip · 7z · rar · iso` 를 받지 않고 링크만
남긴다. 그 판단을 가져온다. 다만 **설정으로 두지 않고 상수로 둔다.** 값이 하나뿐인
설정을 만들지 않는 것이 이 저장소 규칙이고, 필요해지면 그때 `.env` 로 올린다.

건너뛴 첨부는 `issue.md` 의 표에 원본 다운로드 주소로 남는다. `outputs[]` 에는 없다.
놓지 않은 파일을 놓았다고 적지 않는다.

## 7. 오류 처리

`CollectFailure` 에 분류를 붙여 낸다. 기존 `collect_error_of` 와 같은 자리다.

| 상황 | `CollectErrorCode` | 재시도 |
|---|---|---|
| 401 · 403 | `AUTH_FAILED` | ✗ |
| 404 (이슈가 없다. MOVE 되었을 수 있다) | `SOURCE_NOT_FOUND` | ✗ |
| 429 · 5xx | `SOURCE_BUSY` | ✓ |
| 타임아웃 | `TIMEOUT` | ✓ |
| 연결 실패 | `UNREACHABLE` | ✓ |
| 본문이 JSON 이 아니다 | `UNKNOWN` | ✗ |

**첨부 하나가 실패하면 그 이슈 전체가 실패다.** 일부만 올리고 성공이라고 하면 팩에
빠진 파일이 생기고 아무도 그 사실을 모른다. 이미 올라간 객체는 남는데, 재시도가 같은
`run_id` 프리픽스에 덮어쓰므로 결과는 같아진다.

## 8. 테스트

단위 테스트는 `httpx.MockTransport` 로 돈다. 사내 JIRA 는 CI 에서 닿지 않는다.

덮을 것이다.

- `copy_all` 이 파일 셋을 순서대로 내고 `issue.md` 가 `primary` 다
- 첨부 이름이 충돌하면 서로 다른 이름이 된다
- 건너뛴 첨부가 `outputs[]` 에 없고 `issue.md` 에 링크로 남는다
- 첨부 하나가 실패하면 이슈 전체가 `CollectFailure` 다
- 상태 코드가 위 표대로 분류된다
- `issue.md` 의 이미지 링크가 실제로 놓은 `files/` 이름을 가리킨다

통합 테스트는 기존 FTP 픽스처로 `copy_all` 전환이 깨지지 않았는지 본다.
`transfer_one` 과 `report_once` 가 `outputs[]` 를 만들어 콜백에 싣는지도 본다.

## 9. 이 설계가 하지 않는 것

- **오케스트레이터를 고치지 않는다.** 5.3 의 이유로 최상위 `size_bytes` 를 남겨
  호환을 유지한다. `outputs[].bytes` 를 읽도록 고치는 것은 별건이다.
- **표시 이름을 여기서 다루지 않는다.** 스캔 항목의 이름을 `orc_run.input_name` 으로
  옮기는 것은 [2026-09-21-orchestrator-run-input-name-design.md](2026-09-21-orchestrator-run-input-name-design.md)
  다. Jira 가 그 변경을 부른 이유이지만 바뀌는 곳은 오케스트레이터다.
- **댓글 페이지네이션을 넣지 않는다.** `jira-collector` 가 300건을 조사해 잘린 이슈가
  0건이었고, 잘림 감지만 넣어 `partial` 로 표시한다. 그 판단을 그대로 가져온다.
- **프론트엔드를 건드리지 않는다.** 등록 폼 문제는 이전 설계서의 미해결 항목이다.
- **`walk` 를 고치지 않는다.** 스캔 항목은 이슈 단위 그대로다.

## 10. 미해결 — 구현 뒤에 드러난 것

구현과 리뷰가 끝난 뒤 구조를 다시 보면서 나온 것이다. **셋 다 이 범위에서 고치지 않는다.**
수집 쪽만 하기로 했고, 아래는 전부 컴포넌트 경계 밖의 결정을 요구한다.

### 10.1 첨부가 extractor 의 `input_uri` 안에 없다

콜백의 `output_uri` 는 `issue.md` 하나이고, `contracts/component-surface.md` 150행에
따라 그것이 다음 단계(extractor) run 의 `input_uri` 가 된다. 같은 문서 177행이
「`input_uri` 밖을 읽지 않는다」를 명시하므로, extractor 는 같은 run 프리픽스의
`files/*`(첨부)·`raw/issue.json`(원본 응답)을 읽지 않는다 — **읽을 방법이 계약상 없다.**
받는 것은 `issue.md` 텍스트 하나뿐이다.

이건 수집 쪽의 버그가 아니라 계약이 정한 경계다. FTP·PostgreSQL 도 같다 — 대표
산출물 하나만 다음 단계로 넘어간다. Jira 가 특별한 점은 그 「하나」가 여러 소스
파일을 요약·조립한 결과(`issue.md`)라, 원본 정보(스크린샷 내용 등)가 조립 과정에서
자연히 텍스트화되지 않은 채 남는다는 것뿐이다.

**남는 질문은 「스크린샷 안의 텍스트를 extractor 가 분석 대상에 넣을지」다.** 이건
`output_uri` 의 모양을 바꾸는 문제가 아니라 **extractor 가 이미지도 파싱하게 할지**의
별개 질문이고, extractor 는 외주 컨테이너라 이 설계(수집)의 범위 밖이다. **지금 구현을
바꿀 이유가 없다** — `output_uri = issue.md` 는 계약대로다.

### 10.2 `source_hash` 가 원천 바이트의 해시가 아니다

`transfer_one` 이 `primary.sha256` 을 `source_hash` 로 돌려준다. Jira 의 primary 는
`issue.md` 이고 그것은 우리가 조립한 것이다.

| 유형 | primary | `source_hash` 의 정체 |
|---|---|---|
| FTP | 원본 파일 | 원천 바이트의 해시 |
| PostgreSQL | CSV | 우리가 만든 CSV 의 해시 |
| Jira | `issue.md` | 우리 렌더러 출력의 해시 |

`render.py` 를 한 줄 고치면 원천이 하나도 안 바뀌어도 모든 이슈의 `source_hash` 가 바뀐다.
「원천이 바뀌었나」를 해시로 판정하는 코드가 생기면 거짓 양성이 쏟아진다.

`raw/issue.json` 의 해시를 쓰면 원천에 훨씬 가깝다. 그것은 Jira 응답 그대로다.
다만 `source_hash` 의 정의를 계약에서 먼저 확인해야 하고, PostgreSQL 도 같은 성격이라
Jira 만 바꾸면 유형마다 뜻이 달라진다.

### 10.3 `size_bytes` 에 우리 산출물이 섞인다

`size_bytes = sum(o.bytes for o in outputs)` 라 `raw/issue.json` 이 포함된다. 그것은
원천 크기가 아니라 우리가 더 쓴 사본이다. 스캔이 보여준 크기(첨부 합)와 수집 후 크기가
맞지 않는다. 화면의 크기 칸이 「이 문서가 얼마나 큰가」를 답한다면 뜻이 흐려진다.

### 10.4 이어받기가 없다

첨부 9개를 받고 10번째에서 실패하면 처음부터 다시 받는다. 재시도 한계가 2라 최악이 3회다.
지금은 받아들일 만하다. 대용량 첨부가 많은 프로젝트를 만나면 여기가 먼저 아프다.
