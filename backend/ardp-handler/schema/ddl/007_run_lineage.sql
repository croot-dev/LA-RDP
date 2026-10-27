-- ══════════════════════════════════════════════════════════════════════
-- 실행 계보 — 「이 run 은 어느 run 의 산출물을 먹었나」를 «행»으로 남긴다
-- ══════════════════════════════════════════════════════════════════════
--
-- 지금까지 계보는 `orc_run` 의 시도 행뿐이었다. 「몇 번째 시도가 무엇을 했나」는
-- 그것으로 충분하지만, **「이 run 다음은 어느 run 인가」는 아무 데도 없었다.**
-- `input_uri = 앞 run 의 output_uri` 라는 규칙으로 «추정»할 수는 있어도,
-- 배리어(`n-file`) 단계는 입력이 Job 프리픽스라 부모 n 개가 값만 보고는 안 보인다.
--
-- ── `next_run_id` 컬럼 하나로 안 되는 이유 ────────────────────────
-- 배리어에서는 부모 n 개가 자식 하나를 가리키고, 분할 단계가 생기면 그 반대다.
-- 관계 하나가 행 하나여야 n:m 이 그대로 남는다. 그래서 별도 표다.
--
-- ── 언제 쓰나 ──────────────────────────────────────────────────────
-- **다음 run 을 INSERT 하는 «그 트랜잭션»에서** 같이 쓴다 (`external.open_next`).
-- 나뉘면 자식은 있는데 부모가 없는 자리가 생기고, 그것은 계보가 아니라 추정이다.
-- 재시도는 새 행이므로(`orc_run` PK), 자식이 재시도되면 입력 간선을 새 시도로
-- 복사한다 (`Transitions.fail` · `copy_input_edges`). 부모가 여러 번 시도됐어도
-- 실제로 먹은 «성공한 시도 번호»가 여기 고정된다.
--
-- ── 같은 Job 안에서만 ──────────────────────────────────────────────
-- 양쪽 FK 가 `(run_id, attempt_seq, job_id)` 를 가리키므로 다른 Job 의 run 을
-- 잇는 행은 DB 가 거절한다. 그래서 `orc_run` 에 그 셋의 유니크가 필요하다 —
-- PK `(run_id, attempt_seq)` 의 상위 집합이라 내용은 같고 FK 의 대상이 될 뿐이다.
-- 앞→뒤 방향(순환 없음)은 코드가 지킨다 — 부모는 언제나 표(`PIPELINE`)의 앞 단계다.

ALTER TABLE ardp.orc_run
    -- 성공 콜백이 알려 준 «그 시도를 처리한» 컴포넌트 버전. 카탈로그(`orc_component.version`)
    -- 는 «지금» 버전 하나만 갖고 있어 과거 산출물이 어느 코드로 나왔는지 말하지 못했다.
    -- NULL 은 「콜백이 안 실었다」이지 「모른다고 추정했다」가 아니다.
    ADD COLUMN IF NOT EXISTS component_version text,

    -- 백필이 부여한 «이 run 의» 재시도 한계. NULL 이면 설정(`ARDP_MAX_ATTEMPT_COUNT`).
    -- 3회 실패로 격리된 run 을 사람이 다시 살리면 시도 4 부터 새 예산을 받는다 —
    -- 값은 「몇 번째 시도까지 허용하나」다 (`attempt_seq >= retry_limit` 로 격리).
    ADD COLUMN IF NOT EXISTS retry_limit integer CHECK (retry_limit > 0),

    -- 이 시도를 «누가» 열었나 — 워크플로우 엔진의 실행 ID. 지금은 Dagster run id 다.
    -- 콜백·스윕이 연 시도는 NULL 이다. 백필(사람이 UI 에서 재개)이 연 시도만 값을 갖는다.
    -- 이름에 엔진을 넣지 않는다 — 엔진을 아는 곳은 `definitions.py` 하나다 (규칙 3).
    ADD COLUMN IF NOT EXISTS engine_run_id text;

ALTER TABLE ardp.orc_run
    ADD CONSTRAINT orc_run_attempt_job_key UNIQUE (run_id, attempt_seq, job_id);

CREATE TABLE ardp.orc_run_edge (
    job_id              bigint      NOT NULL REFERENCES ardp.orc_job(job_id) ON DELETE CASCADE,
    parent_run_id       uuid        NOT NULL,
    parent_attempt_seq  integer     NOT NULL,
    child_run_id        uuid        NOT NULL,
    child_attempt_seq   integer     NOT NULL,
    -- 자식에게 «실제로 준» 객체 — 부모 시도의 output_uri. 배리어 단계는 자식의
    -- input_uri 가 Job 프리픽스라, 어느 파일이 들어갔는지는 이 컬럼이 말한다.
    input_uri           text        NOT NULL CHECK (input_uri <> ''),
    created_at          timestamptz NOT NULL DEFAULT now(),

    PRIMARY KEY (parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq),
    CONSTRAINT orc_run_edge_parent_fkey
        FOREIGN KEY (parent_run_id, parent_attempt_seq, job_id)
        REFERENCES ardp.orc_run(run_id, attempt_seq, job_id) ON DELETE CASCADE,
    CONSTRAINT orc_run_edge_child_fkey
        FOREIGN KEY (child_run_id, child_attempt_seq, job_id)
        REFERENCES ardp.orc_run(run_id, attempt_seq, job_id) ON DELETE CASCADE,
    CONSTRAINT orc_run_edge_no_self CHECK (parent_run_id <> child_run_id)
);

-- 「이 run 의 다음은?」 — 부모 쪽은 PK 가 앞자리라 인덱스가 이미 있다.
CREATE INDEX orc_run_edge_child_idx ON ardp.orc_run_edge (child_run_id, child_attempt_seq);
-- Job 전체 그래프 조회 (`GET /jobs/{job_id}/lineage`).
CREATE INDEX orc_run_edge_job_idx ON ardp.orc_run_edge (job_id);

-- 「단계가 언제 다 끝났나」 — 에셋 층의 센서가 마지막 커서 이후에 끝난 시도만 본다.
CREATE INDEX orc_run_completed_idx ON ardp.orc_run (completed_at)
    WHERE status = 'COMPLETED';

COMMENT ON TABLE ardp.orc_run_edge IS
    '실행 간 데이터 계보 — 부모 시도의 산출물을 자식 시도가 입력으로 받았다. 관계 하나가 행 하나(n:m). 시도 이력(orc_run)과 별개이고, 자식이 재시도되면 새 시도로 복사된다';
COMMENT ON COLUMN ardp.orc_run_edge.input_uri IS
    '자식에게 실제로 준 객체 — 부모 시도의 output_uri. 배리어 단계의 자식은 input_uri 가 Job 프리픽스라 여기가 「어느 파일이 들어갔나」의 답이다';
COMMENT ON COLUMN ardp.orc_run.component_version IS
    '이 시도를 처리한 컴포넌트 버전 — 성공 콜백이 실어 온 값. NULL 은 「안 실었다」';
COMMENT ON COLUMN ardp.orc_run.retry_limit IS
    '백필이 부여한 이 run 의 재시도 한계(몇 번째 시도까지). NULL 이면 ARDP_MAX_ATTEMPT_COUNT';
COMMENT ON COLUMN ardp.orc_run.engine_run_id IS
    '이 시도를 연 워크플로우 엔진 실행 ID (백필). 콜백·스윕이 연 시도는 NULL';
