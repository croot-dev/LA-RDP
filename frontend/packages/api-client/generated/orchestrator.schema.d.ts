export interface paths {
    "/api/v1/jobs/definitions/callback/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 작업 완료 콜백 (컴포넌트 → 오케스트레이터)
         * @description 컴포넌트가 «작업을 끝냈을 때» 부르는 자리입니다 (§2.2 · `OR-IF-001`).
         *
         *     오케스트레이터는 `/execute` 를 보내고 기다리지 않습니다. 끝났다는 사실은
         *     이 콜백으로만 들어옵니다.
         *
         *     **응답 코드가 컨테이너에게 주는 지시입니다.**
         *
         *     | 코드 | 뜻 | 컨테이너가 할 일 |
         *     |---|---|---|
         *     | 200 | 받았다 (이미 끝난 run 도 200) | 끝. 다시 안 보낸다 |
         *     | 404 | 모르는 run · 토큰 불일치 | **재시도 금지** |
         *     | 422 | 본문이 계약과 다르다 | 고쳐서 보낸다. 그대로면 결과가 같다 |
         *     | 5xx | 우리 쪽이 문제다 | 잠시 뒤 재시도 |
         *
         *     **이미 끝난 run 에 4xx 를 주면 컨테이너가 무한히 두드립니다** — 그래서
         *     중복 콜백도 200(`outcome="already"`)입니다.
         *
         *     성공(`COMPLETED`)이면 같은 트랜잭션에서 다음 단계 run 까지 엽니다. 나뉘면
         *     앞 run 은 끝났는데 다음 run 이 없는 대상이 조용히 멈춥니다.
         */
        post: operations["callback_callback__run_id__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 헬스 체크
         * @description 이 컨테이너가 떠 있는지 확인합니다. 언제나 200 입니다.
         *
         *     - **자기 자신만 말합니다.** 뒤쪽 컴포넌트나 DB 를 대신 확인해 주지 않습니다 —
         *       모아서 보여주면 우리 건강이 남의 건강에 묶입니다.
         *     - 그래서 200 은 「프로세스가 살아 있다」까지입니다. DB 가 죽었는지는
         *       실제 조회가 503 으로 답합니다.
         */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 목록
         * @description 등록된 Job 목록을 페이지 단위로 조회합니다. 행마다 단계 다섯의 상태가 함께 옵니다.
         *
         *     - `q` 로 제목을 검색합니다. 대소문자를 가리지 않습니다.
         *     - `state` 로 상태를 좁힙니다. 콤마로 여럿을 줍니다.
         *     - `counts` 는 필터와 무관한 상태별 Job 수이고 `total` 은 필터를 적용한 건수입니다.
         */
        get: operations["list_jobs_jobs_get"];
        put?: never;
        /**
         * Job 등록
         * @description Job 을 `DRAFT` 로 만들고 1단계 run 을 `REGISTERED` 로 등록합니다.
         *
         *     **그 run 들이 곧 대상 목록이다** — 별도 원장 테이블이 없다 (schema 참고).
         *     `REGISTERED` 는 대기열이 아니라서 저장만 하고 닫은 Job 이 밤사이 돌지 않는다.
         *
         *     접속 정보는 이때 `ardp.orc_job_connection` 에 **사본으로 굳는다.** 사용자가
         *     나중에 커넥션을 고치거나 지워도 이 Job 은 등록할 때 고른 그 정보로 끝까지 돈다.
         */
        post: operations["create_job_jobs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 1건
         * @description Job 한 건과 실행 단계별 진행을 조회합니다.
         *
         *     - `pipeline` 은 `PIPELINE` 표 그대로의 **실행 단계**입니다. 화면 칸 다섯 개를
         *       내는 `GET /jobs/{job_id}/details` 의 `stages` 와 **다른 목록입니다.**
         *     - 진행은 저장하지 않고 조회 때 셉니다. 그래서 컬럼과 어긋날 수 없습니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        get: operations["read_job_jobs__job_id__get"];
        put?: never;
        post?: never;
        /**
         * Job 삭제
         * @description Job 한 건을 삭제합니다.
         *
         *     - `DRAFT` · `DONE` · `FAILED` · `CANCELED` 만 지울 수 있습니다. `RUNNING` 이면
         *       409 를 반환합니다.
         *     - 딸린 run · 커넥션 · 실행 계보가 함께 사라집니다. **되돌릴 수 없습니다.**
         *     - 이 Job 을 잇던 다음 판(`supersedes_job_id`)은 남고 버전 사슬만 끊깁니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        delete: operations["delete_job_jobs__job_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/connections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 커넥션별 수집 결과
         * @description Job 이 어느 원천에서 얼마나 가져왔는지 조회합니다.
         *
         *     - 커넥션마다 대상 · 완료 · 실패 · 중단 수가 들어 있습니다.
         *     - 가져온 곳만 냅니다. 보낼 목적지와 비밀번호는 나가지 않습니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        get: operations["read_job_connections_jobs__job_id__connections_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/details": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 단계 진행
         * @description Job 한 건의 단계별 진행을 조회합니다. 다섯 단계가 모두 옵니다.
         *
         *     - 단계마다 진행률과 상태별 처리 건수(`counts`)가 들어 있습니다.
         *     - 목록에는 없는 수치입니다. 카드를 펼쳤을 때 받습니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        get: operations["read_job_details_jobs__job_id__details_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/lineage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 계보 (간선 전부)
         * @description Job 안의 간선을 모두 조회합니다 — run 들이 어떻게 이어졌는지의 전부입니다.
         *
         *     - 상한을 넘으면 **`truncated=true` 로 알립니다.** 조용히 자르지 않습니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        get: operations["read_job_lineage_jobs__job_id__lineage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/lineage/components/{component_nm}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 계보 — 컴포넌트 하나가 한 일
         * @description 그 컴포넌트가 이 Job 에서 맡은 run 마다 「무엇을 먹고 무엇을 낳았나」를 답합니다.
         *
         *     - 1-file 컴포넌트(connector · extractor)는 run 이 문서 수만큼이라 페이지로 넘깁니다.
         *       배리어 컴포넌트(domain-agent · packager)는 모듈당 run 하나라 한 쪽에 다 들어옵니다.
         *     - `upstream_runs` · `downstream_runs` 는 간선(`orc_run_edge`) 기준입니다 —
         *       추정하지 않습니다.
         */
        get: operations["read_job_lineage_component_jobs__job_id__lineage_components__component_nm__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/lineage/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 계보 — 원천 문서 단위
         * @description 원천 문서마다 「어느 run 을 거쳐 어디까지 갔나」를 run 객체의 사슬로 답합니다.
         *
         *     - 뿌리는 1단계(`ardp-connector/main`) run 입니다. 거기서 간선(`orc_run_edge`)을
         *       따라 내려간 run 이 `chain` 입니다 — 경로를 보고 «추정»하지 않습니다.
         *     - 배리어 단계(`n-file`)의 run 은 문서 여럿이 공유합니다. 각 문서의 `chain` 에
         *       같은 `run_id` 가 나타나는 것이 정상입니다.
         *     - `source_hash` 는 커넥터 콜백이 실어 온 값입니다. 추출 산출물 `document.json` 의
         *       `source.sha256` 과 같아야 두 계보(잡 단위 · 컴포넌트 안)가 이어집니다.
         *     - 페이지는 `run_id` 순 키셋입니다. `next_cursor` 를 그대로 돌려주면 다음 쪽입니다.
         */
        get: operations["read_job_lineage_documents_jobs__job_id__lineage_documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/lineage/documents/{document_nm}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 계보 — 원천 문서 하나 (이름으로)
         * @description 문서 하나의 흐름만 답합니다 — `lineage/documents` 한 줄과 같은 모양입니다.
         *
         *     - 문서의 이름은 1단계(connector/main) run 의 `input_uri` = 스캔 항목의 `source_path` 입니다.
         *     - 정확히 같은 것이 있으면 그것, 없으면 `…/이름` 으로 끝나는 것을 찾습니다.
         *       끝부분이 같은 문서가 여럿이면 409 로 후보를 돌려줍니다 — 여기서 하나를 «고르지» 않습니다.
         *     - 앞의 `/` 는 경로에서 접힐 수 있습니다(`documents//upload/a.docx`).
         *       그래서 끝부분 일치가 있습니다.
         */
        get: operations["read_job_lineage_document_jobs__job_id__lineage_documents__document_nm__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/lineage/graph": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 계보 — 단계 단위로 접은 그래프
         * @description 파이프라인 표의 단계를 마디로, 단계 사이의 간선 수를 선으로 답합니다.
         *
         *     - 마디의 `counts` 는 최신 시도 기준 상태별 run 수입니다.
         *     - 배리어 단계(`n-file`)는 run 이 몇 건 안 되므로 run 객체를 `runs` 에 싣습니다 —
         *       팩이 어디 있는지(`pack_uri`)가 여기서 바로 보입니다.
         *     - 1-file 단계의 run 은 문서 수만큼이라 싣지 않습니다. `lineage/documents` 로 넘기세요.
         */
        get: operations["read_job_lineage_graph_jobs__job_id__lineage_graph_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/publish": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Job 재발행 (옛 버전으로 되돌리기)
         * @description 이 Job 의 팩을 목적지로 다시 보냅니다 — 옛 버전으로 되돌리기입니다.
         *
         *     **팩을 다시 만들지 않습니다.** 발행 run 에 새 «시도»를 열어 두기만 하고,
         *     실제로 보내는 것은 dispatch 센서, 정산은 콜백입니다 (3장 「보내고 기다리지
         *     않는다」). 그래서 202 이고, 이 응답이 「보냈다」는 뜻이 아닙니다.
         *
         *     Job 은 `RUNNING` 으로 돌아갔다가 콜백이 오면 `settle_job` 이 다시 닫습니다.
         *
         *     팩은 다시 만들지 않는다. 열어 두기만 하고 보내는 것은 dispatch 센서, 정산은 콜백이다
         *     (3장 「보내고 기다리지 않는다」). Job 은 `RUNNING` 으로 돌아갔다가 끝나면 `settle_job`
         *     이 다시 닫는다.
         */
        post: operations["publish_job_jobs__job_id__publish_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 run 목록
         * @description Job 이 가진 run 을 모두 조회합니다. **한 줄이 run 의 «최신 시도»입니다.**
         *
         *     - 시도 이력은 여기 없습니다. `GET /runs/{run_id}` 가 냅니다.
         *     - 필터 없이 부르면 전 단계의 run 이 통째로 옵니다. 대상이 10만 건이면
         *       10만 줄이니 화면은 `component_nm` · `status` 로 좁혀 씁니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        get: operations["read_job_runs_jobs__job_id__runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Job 시작
         * @description `DRAFT` → `RUNNING`. `REGISTERED → REQUESTED` 는 `activate_jobs` 센서가 함.
         *
         *     여기서 옮기지 않는 이유 — 화면 요청 1건이 10만 행 UPDATE 를
         *     기다리게 됨. 상태만 옮기고 나머지는 센서가 집어감.
         */
        post: operations["start_job_jobs__job_id__start_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/outputs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 단계 산출물 목록
         * @description 단계 한 개가 만들어 낸 파일 목록을 페이지 단위로 조회합니다.
         *
         *     - `q` 로 파일 이름을 검색합니다. `total` 은 검색으로 거른 뒤의 건수입니다.
         *     - `status` 로 상태를 좁힙니다. 콤마로 여럿을 줍니다. 없으면 전체 상태입니다.
         *     - 한 줄이 파일 하나입니다.
         *     - 모르는 `job_id` 나 `stage_id` 면 404 를 반환합니다.
         */
        get: operations["read_stage_outputs_jobs__job_id__steps__stage_id__outputs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/pipeline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 단계 상태별 run 수
         * @description 단계 한 개의 진행을 조회합니다. 상태별 처리 건수를 냅니다.
         *
         *     - `counts` 는 그 단계가 처리한 건을 상태별로 센 수입니다.
         *     - `counts.total` 은 처리해야 할 전체 수입니다. `null` 이면 아직 시작 전입니다.
         *     - 모르는 `job_id` 나 `stage_id` 면 404 를 반환합니다.
         */
        get: operations["read_stage_pipeline_jobs__job_id__steps__stage_id__pipeline_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 버전 사슬
         * @description 이 Job 이 속한 버전 계열을 뿌리부터 자손까지, 생성 순으로 조회합니다.
         *
         *     버전 단위는 **Job** 입니다 — 완료된 산출물은 덮어써지지 않고 재계산은 새 Job 입니다.
         *
         *     `is_current` 는 **계산한다** — 같은 목적지로 나간 것 중 `published_at` 이 가장 늦은 것.
         *     포인터 표가 없으므로 실제 발행 기록과 어긋날 수 없다.
         */
        get: operations["read_job_versions_jobs__job_id__versions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * run 1건과 시도 이력
         * @description run 한 건과 그 run 의 시도 이력을 조회합니다.
         *
         *     - **재시도는 새 행입니다.** 바깥 필드는 «최신 시도»이고, `attempts` 에
         *       시도 1부터 전부 들어 있습니다.
         *     - 실행 «사이»의 관계(무엇을 먹고 무엇을 낳았나)는 여기 없습니다.
         *       `GET /runs/{run_id}/lineage` 가 답합니다.
         *     - 모르는 `run_id` 면 404 를 반환합니다.
         */
        get: operations["read_run_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/runs/{run_id}/lineage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * run 의 계보 (앞·뒤)
         * @description 이 run 의 앞(부모)과 뒤(자식)를 조회합니다.
         *
         *     **간선은 행입니다** — 경로와 시각을 보고 «추정»한 것이 아니라, 다음 run 을
         *     연 그 트랜잭션이 남긴 기록입니다.
         *
         *     - `upstream_run_ids` · `downstream_run_ids` — run 단위로 접은 것
         *     - `edges` — 시도 단위 그대로. 부모의 «어느 성공 시도»를 먹었는지가 여기 있다
         *     - `next_stage` — 표가 말하는 다음 단계. 마지막이면 `None`
         *     - `next_runs_state` — `CREATED`(자식이 간선으로 있다) · `NOT_CREATED`(다음 단계에
         *       이 Job 의 run 이 아직 없다 — 배리어는 형제가 남아 있는 동안 이 값이다) ·
         *       `UNRECORDED`(다음 단계에 run 은 있는데 이 run 에서 나가는 간선이 없다 — 007 이전에
         *       만들어진 자식이다) · `TERMINAL`(다음 단계가 없다)
         *     - `lineage_coverage` — `EXPLICIT`(이 run 의 관계가 전부 기록돼 있다) ·
         *       `UNRECORDED`(기록되지 않은 관계가 있다). 같은 경로·시각을 보고 관계를 «확정»하지
         *       않는다 — 그것은 추정이다. 어느 run 이 자식인지는 답하지 않고 «모른다»고 답한다
         */
        get: operations["read_run_lineage_runs__run_id__lineage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * CallbackAckOut
         * @description `POST /callback/{run_id}` 의 응답.
         */
        CallbackAckOut: {
            /** Ok */
            ok: boolean;
            /**
             * Outcome
             * @description `completed`(전진) · `failed`(실패 기록) · `already`(이미 끝난 run 이라 아무것도 안 옮겼다)
             */
            outcome: string;
        };
        /**
         * CallbackBody
         * @description §2.2 의 콜백 본문.
         *
         *         { "status": COMPLETED | FAILED, "status_msg": …,
         *           "output_uri": …, "component_version": … }
         *
         *     - **모르는 필드는 통과** (`extra="allow"`). 필드를 더하는 일이 곧 다운타임이면 안 됨
         *     - `status_msg` 의 타입을 강제하지 않음 — 계약이 모양을 안 정했다
         * @example {
         *       "component_version": "0.4.1",
         *       "output_uri": "s3://ardp/job/7/2/1f3c…/result_2146252.pdf",
         *       "status": "COMPLETED",
         *       "status_msg": {
         *         "pages": 12,
         *         "size_bytes": 20480
         *       }
         *     }
         * @example {
         *       "component_version": "0.4.1",
         *       "status": "FAILED",
         *       "status_msg": "timeout while parsing page 3"
         *     }
         */
        CallbackBody: {
            /**
             * Component Version
             * @description 일한 컨테이너의 버전. 시도 행에 그대로 남는다
             */
            component_version?: string | null;
            /**
             * Output Uri
             * @description 컴포넌트가 산출물을 실제로 쓴 자리. **우리가 준 `output_uri` «밑»이어야 한다** — 벗어나면 422. `COMPLETED` 인데 비면 422
             */
            output_uri?: string | null;
            /**
             * Status
             * @description `COMPLETED` 또는 `FAILED`. **이 둘뿐이다** — 다른 값은 422 로 거절한다
             */
            status: string;
            /**
             * Status Msg
             * @description 자유 형식. 성공이면 산출물 메타(`{"size_bytes": 20480}` 등), 실패면 사유 문자열. **타입을 강제하지 않는다** — 계약이 모양을 안 정했고 오케스트레이터는 해석하지 않고 `orc_run.status_msg` 에 그대로 넣는다
             */
            status_msg?: unknown;
        } & {
            [key: string]: unknown;
        };
        /**
         * ComponentLineageOut
         * @description `GET /jobs/{job_id}/lineage/components/{component_nm}` 의 응답.
         */
        ComponentLineageOut: {
            /** Component Nm */
            component_nm: string;
            /** Edges Truncated */
            edges_truncated: boolean;
            /** Job Id */
            job_id: number;
            /**
             * Modules
             * @description 표에서 이 컴포넌트가 맡은 모듈들
             */
            modules: string[];
            /**
             * Next Cursor
             * @description 다음 쪽의 `cursor`. 마지막 쪽이면 `null`
             */
            next_cursor: string | null;
            /** Runs */
            runs: components["schemas"]["ComponentLineageRunOut"][];
        };
        /**
         * ComponentLineageRunOut
         * @description 컴포넌트가 맡은 run 하나와 그 앞뒤 — 「무엇을 먹고 무엇을 낳았나」.
         */
        ComponentLineageRunOut: {
            /**
             * Downstream Runs
             * @description 이 run 의 산출물을 먹은 run 들
             */
            downstream_runs: components["schemas"]["LineageRunOut"][];
            /**
             * Lineage Coverage
             * @description `EXPLICIT` · `UNRECORDED` — `/runs/{run_id}/lineage` 와 같은 뜻
             */
            lineage_coverage: string;
            run: components["schemas"]["LineageRunOut"];
            /**
             * Upstream Runs
             * @description 이 run 에 산출물을 준 run 들 (간선 기준)
             */
            upstream_runs: components["schemas"]["LineageRunOut"][];
        };
        /**
         * DestinationIn
         * @description 팩을 보낼 곳. **등록 요청 본문이 곧 원본이다.**
         *
         *     목적지는 미리 등록해 두는 것이 아니라 Job 마다 정해진다. 그래서 커넥터의
         *     `connections` 에 없고, 여기 온 값을 `ardp.orc_job_connection` 에 그대로 굳힌다.
         *
         *     `config` 의 모양은 유형이 정한다 — **우리는 검증하지 않는다.** 유형별 스키마를
         *     아는 곳은 커넥터의 드라이버뿐이고, 여기서 흉내 내면 두 곳이 갈린다.
         */
        DestinationIn: {
            /**
             * Config
             * @description 유형이 정하는 접속 정보. **오케스트레이터는 해석도 검증도 하지 않고** `ardp.orc_job_connection` 에 사본으로 굳힌다. 키의 목록을 아는 곳은 커넥터의 드라이버뿐이다
             * @example {
             *       "host": "10.240.1.20",
             *       "path": "/upload",
             *       "port": 21,
             *       "user": "ardp"
             *     }
             */
            config?: {
                [key: string]: unknown;
            };
            /**
             * Connection Type
             * @description 목적지 유형. 커넥터의 드라이버 이름이다 — `ftp` · `postgresql` 등
             * @example ftp
             */
            connection_type: string;
            /**
             * Secret
             * @description 비밀번호. **응답에는 절대 나오지 않는다** — `ardp.orc_job_connection` 에만 들어간다
             */
            secret?: string | null;
        };
        /**
         * DocumentLineageOut
         * @description 원천 문서 하나의 흐름 — 1단계 run(뿌리)에서 간선을 따라 내려간 run 전부.
         */
        DocumentLineageOut: {
            /** Byte Size */
            byte_size: number | null;
            /**
             * Chain
             * @description 파이프라인 순서. 배리어 단계(n-file)는 여러 문서가 같은 run 을 공유한다
             */
            chain: components["schemas"]["LineageRunOut"][];
            /** Job Connection Id */
            job_connection_id: number | null;
            /**
             * Last Stage Id
             * @description 가장 멀리 간 run 의 화면 칸
             */
            last_stage_id: string;
            /**
             * Lineage Coverage
             * @description `EXPLICIT` · `UNRECORDED` — `/runs/{run_id}/lineage` 와 같은 뜻
             */
            lineage_coverage: string;
            /**
             * Source Hash
             * @description 커넥터 콜백의 `source_hash`. 추출 산출물 `document.source.sha256` 과 맞아야 한다
             */
            source_hash: string | null;
            /**
             * Source Id
             * @description 뿌리 run 의 `run_id`. 문서의 신원은 이것이다
             */
            source_id: string;
            /**
             * Source Path
             * @description 원천 안의 경로 — 뿌리 run 의 `input_uri`
             */
            source_path: string;
            /** @description 흐름에서 «가장 멀리 간» run 의 상태 */
            status: components["schemas"]["RunStatus"];
        };
        /**
         * ErrorOut
         * @description **2xx 가 아닌 답은 전부 이 모양이다** (`_refuse`).
         *
         *     FastAPI 기본값인 `{"detail": …}` 이 **아니다.** 화면이 `detail` 을 읽으면
         *     언제나 `undefined` 다. 예외는 요청 본문이 스키마에 안 맞을 때(422)뿐이고,
         *     그것은 FastAPI 가 직접 낸다.
         */
        ErrorOut: {
            /**
             * Error
             * @description 사유. 사람이 읽는 한국어 문장이고 화면에 그대로 띄워도 된다
             * @example 모르는 job
             */
            error: string;
            /**
             * Ok
             * @description 거절이라 언제나 `false`
             * @default false
             */
            ok: boolean;
        };
        /**
         * HealthOut
         * @description `GET /health` 의 응답.
         */
        HealthOut: {
            /** Component */
            component: string;
            /** Component Version */
            component_version: string;
            /** Status */
            status: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * JobConnectionRow
         * @description Job 의 원천 커넥션 한 줄과 1단계 결과.
         *
         *     `config` 는 해석하지 않고 그대로 낸다 — 모양은 유형이 정한다 (`ddl/003`).
         *     `secret` 은 여기 없다. 평문이라 나가면 그대로 샌다.
         */
        JobConnectionRow: {
            /** Aborted */
            aborted: number;
            /** Completed */
            completed: number;
            /**
             * Config
             * @description 등록 때 굳힌 접속 정보 사본. 유형이 모양을 정한다. `secret` 은 여기 없다 — 평문이라 나가면 그대로 샌다
             */
            config: {
                [key: string]: unknown;
            };
            /**
             * Connection Nm
             * @description 표시용 이름. `host:port` 이거나 유형 이름이다
             */
            connection_nm: string;
            /** Connection Type */
            connection_type: string;
            /** Failed */
            failed: number;
            /** Job Connection Id */
            job_connection_id: number;
            /**
             * Total
             * @description 이 커넥션에서 온 1단계 run 수
             */
            total: number;
        };
        /**
         * JobConnectionsOut
         * @description `GET /jobs/{job_id}/connections` 의 응답.
         */
        JobConnectionsOut: {
            /** Items */
            items: components["schemas"]["JobConnectionRow"][];
            /** Job Id */
            job_id: number;
        };
        /** JobCountsOut */
        JobCountsOut: {
            /** Done */
            done: number;
            /** Draft */
            draft: number;
            /** Failed */
            failed: number;
            /** Running */
            running: number;
            /**
             * Total
             * @description 아래 네 상태의 합. 취소된 Job 은 세지 않는다
             */
            total: number;
        };
        /**
         * JobCreatedOut
         * @description `POST /jobs` 의 응답.
         */
        JobCreatedOut: {
            /**
             * File Count
             * @description 방금 등록한 대상 수. 컬럼을 읽은 값이 아니다
             */
            file_count: number;
            /** Job Id */
            job_id: number;
            status: components["schemas"]["JobStatus"];
        };
        /** JobDetailsOut */
        JobDetailsOut: {
            /** Job Id */
            job_id: number;
            /** Stages */
            stages: components["schemas"]["JobStageDetailOut"][];
        };
        /**
         * JobDocumentsLineageOut
         * @description `GET /jobs/{job_id}/lineage/documents` 의 응답.
         */
        JobDocumentsLineageOut: {
            /** Documents */
            documents: components["schemas"]["DocumentLineageOut"][];
            /**
             * Edges Truncated
             * @description Job 의 간선이 상한(10000)을 넘어 일부 흐름이 짧게 보일 수 있으면 `true`
             */
            edges_truncated: boolean;
            /** Job Id */
            job_id: number;
            /**
             * Next Cursor
             * @description 다음 쪽의 `cursor`. 마지막 쪽이면 `null`
             */
            next_cursor: string | null;
        };
        /**
         * JobIn
         * @description `POST /jobs` 본문 (`OR-IF-003`).
         *
         *     - 대상은 **`scan_ids` 로 받는다.** 선택의 정본이 커넥터의
         *       `scan_items.is_selected` 라, 화면이 그것을 내려받아 되올릴 이유가 없다.
         *       수만 줄짜리 요청 본문도 사라진다
         *     - `parameters` 는 컴포넌트의 `parameters` 로 **그대로** 넘어감 (§2.2).
         *       `domain_code` 같은 «남의» 어휘가 여기 담긴다
         */
        JobIn: {
            destination: components["schemas"]["DestinationIn"];
            /**
             * Job Name
             * @description 화면에 보이는 Job 이름
             * @example 2026-09 VOC 적재
             */
            job_name: string;
            /**
             * Parameters
             * @description 컴포넌트의 `parameters` 로 **그대로** 넘어가는 실행 옵션 (§2.2). `domain_code` 처럼 뒤쪽 컴포넌트만 아는 키가 담긴다 — 오케스트레이터는 읽지 않는다
             * @example {
             *       "domain_code": "VOC",
             *       "ocr": true
             *     }
             */
            parameters?: {
                [key: string]: unknown;
            };
            /**
             * Scan Ids
             * @description 커넥터 `ardp.con_scans.scan_id` 목록. 훑기가 «끝난»(`done`) 스캔만 받는다 — 진행 중이면 400. 선택 항목이 0건이어도 400
             * @example [
             *       12,
             *       13
             *     ]
             */
            scan_ids: number[];
            /**
             * Supersedes Job Id
             * @description 이 Job 이 대체하는 이전 Job. 버전 사슬의 부모다. 새 계열이면 `null`
             */
            supersedes_job_id?: number | null;
        };
        /**
         * JobLineageEdgeOut
         * @description `GET /jobs/{job_id}/lineage` 의 간선 한 행.
         */
        JobLineageEdgeOut: {
            /** Child Attempt Seq */
            child_attempt_seq: number;
            /** Child Run Id */
            child_run_id: string;
            /** Input Uri */
            input_uri: string;
            /** Job Id */
            job_id: number;
            /** Parent Attempt Seq */
            parent_attempt_seq: number;
            /** Parent Run Id */
            parent_run_id: string;
        };
        /**
         * JobLineageGraphOut
         * @description `GET /jobs/{job_id}/lineage/graph` 의 응답 — 단계 단위로 접은 그래프.
         */
        JobLineageGraphOut: {
            /** Edges */
            edges: components["schemas"]["LineageStageEdgeOut"][];
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /** Nodes */
            nodes: components["schemas"]["LineageStageNodeOut"][];
            /**
             * Pack Uri
             * @description bundling 이 성공했으면 그 `output_uri`. 팩의 자리
             */
            pack_uri: string | null;
            /**
             * Published Uri
             * @description publishing 이 성공했으면 그 `output_uri`
             */
            published_uri: string | null;
        };
        /**
         * JobLineageOut
         * @description `GET /jobs/{job_id}/lineage` 의 응답.
         */
        JobLineageOut: {
            /** Edges */
            edges: components["schemas"]["JobLineageEdgeOut"][];
            /** Job Id */
            job_id: number;
            /**
             * Truncated
             * @description `limit` 을 넘어 잘렸으면 `true`. 조용히 자르지 않는다
             */
            truncated: boolean;
        };
        /** JobListRowOut */
        JobListRowOut: {
            /** Created At */
            created_at: string | null;
            /** File Count */
            file_count: number;
            /** Job Id */
            job_id: number;
            progress: components["schemas"]["JobProgressOut"];
            /** Stages */
            stages: components["schemas"]["JobStageSummaryOut"][];
            status: components["schemas"]["JobStatus"];
            /** Title */
            title: string;
        };
        /**
         * JobOut
         * @description `GET /jobs/{job_id}` 의 응답.
         */
        JobOut: {
            /**
             * Delivered Uri
             * @description 발행 run 이 실제로 쓴 산출물 주소. 발행 전이면 `null`
             */
            delivered_uri: string | null;
            /**
             * File Count
             * @description 1단계 run 의 수. 세면 나오는 값이라 저장하지 않는다
             */
            file_count: number;
            /** Job Id */
            job_id: number;
            /**
             * Parameters
             * @description 등록 때 받은 실행 옵션 그대로. 오케스트레이터는 해석하지 않고 컴포넌트에 그대로 넘긴다 — 키의 목록을 아는 곳은 받는 컴포넌트뿐이다
             * @example {
             *       "domain_code": "VOC",
             *       "ocr": true
             *     }
             */
            parameters: {
                [key: string]: unknown;
            };
            /**
             * Pipeline
             * @description `PIPELINE` 표 그대로 6줄. 화면 칸 5개를 내는 `GET /jobs/{job_id}/details` 의 `stages` 와 다른 목록이다
             */
            pipeline: components["schemas"]["JobPipelineRowOut"][];
            status: components["schemas"]["JobStatus"];
            /**
             * Status Msg
             * @description Job 을 닫은 사유. 대상 0건 · 목적지 없음
             */
            status_msg: string | null;
            /**
             * Supersedes Job Id
             * @description 이 Job 이 대체하는 이전 Job. 뿌리면 `null`
             */
            supersedes_job_id: number | null;
            /** Title */
            title: string;
        };
        /** JobPageOut */
        JobPageOut: {
            counts: components["schemas"]["JobCountsOut"];
            /** Items */
            items: components["schemas"]["JobListRowOut"][];
            /** Total */
            total: number;
        };
        /**
         * JobPipelineRowOut
         * @description `GET /jobs/{job_id}` 의 `pipeline` 한 줄 — `PIPELINE` 표의 단계 하나.
         *
         *     화면 칸이 아니라 실행 단계라 `bundling` 과 `publishing` 이 각각 한 줄이다.
         */
        JobPipelineRowOut: {
            /** Completed */
            completed: number;
            /** Component Nm */
            component_nm: string;
            /** Failed */
            failed: number;
            /** Module Nm */
            module_nm: string;
            /** Run Type */
            run_type: string;
            /**
             * Sequence No
             * @description 표시·정렬용 번호. 식별자가 아니다
             */
            sequence_no: number;
            /**
             * Status
             * @description `ardp.orc_run.status` 값 또는 `PENDING`. run 이 하나도 없으면 `PENDING` 이고, 그것이 「아직 안 왔다」와 「없다」를 가른다
             */
            status: string;
            /** Total */
            total: number;
        };
        /** JobProgressOut */
        JobProgressOut: {
            /** At */
            at: string | null;
            /** Percent */
            percent: number;
        };
        /**
         * JobPublishedOut
         * @description `POST /jobs/{job_id}/publish` 의 응답 — 새로 연 발행 시도.
         */
        JobPublishedOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Job Id */
            job_id: number;
            /** Run Id */
            run_id: string;
            /** Status */
            status: string;
        };
        /**
         * JobRunRowOut
         * @description `GET /jobs/{job_id}/runs` 의 한 줄 — run 의 최신 시도.
         */
        JobRunRowOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Component Id */
            component_id: number;
            /** Component Nm */
            component_nm: string;
            /**
             * Component Version
             * @description 콜백이 안 실어 왔으면 `null`
             */
            component_version: string | null;
            /**
             * Dispatch Engine Run Id
             * @description 최신 시도를 «보낸» 엔진 실행 ID. 아직 안 집혔으면 `null`
             */
            dispatch_engine_run_id?: string | null;
            /**
             * Input Uri
             * @description 뜻이 단계마다 다르다. 커넥터 단계는 원천 안의 경로이고, 그 밖은 우리 스토리지의 `s3://` URI 다
             */
            input_uri: string;
            /** Job Id */
            job_id: number;
            /** Module Id */
            module_id: number;
            /** Module Nm */
            module_nm: string;
            /** Output Uri */
            output_uri: string | null;
            /** Run Id */
            run_id: string;
            /** Run Type */
            run_type: string;
            status: components["schemas"]["RunStatus"];
            /** Status Msg */
            status_msg: string | null;
        };
        /**
         * JobRunsOut
         * @description `GET /jobs/{job_id}/runs` 의 응답.
         */
        JobRunsOut: {
            /** Job Id */
            job_id: number;
            /** Runs */
            runs: components["schemas"]["JobRunRowOut"][];
        };
        /** JobStageDetailOut */
        JobStageDetailOut: {
            counts: components["schemas"]["StageCounts"];
            /** Id */
            id: string;
            /** Percent */
            percent: number;
            status: components["schemas"]["JobStatus"];
        };
        /** JobStageSummaryOut */
        JobStageSummaryOut: {
            /** Failed */
            failed: number;
            /** Id */
            id: string;
            status: components["schemas"]["JobStatus"];
        };
        /**
         * JobStartedOut
         * @description `POST /jobs/{job_id}/start` 의 응답.
         */
        JobStartedOut: {
            /** Job Id */
            job_id: number;
            status: components["schemas"]["JobStatus"];
        };
        /**
         * JobStatus
         * @description 지시서 생애
         *
         *     - `DRAFT → RUNNING` 은 사용자가 「시작」을 누를 때. 자동 승격 없음
         *     - `RUNNING → DONE` 은 `settle_job()`. Job 의 run 이 전부 terminal 인 순간
         *     - `RUNNING → FAILED` 는 `abort_job()`. 대상 0건 · 목적지 없음
         * @enum {string}
         */
        JobStatus: "DRAFT" | "RUNNING" | "DONE" | "FAILED" | "CANCELED";
        /**
         * JobVersionRowOut
         * @description 버전 사슬의 한 칸.
         */
        JobVersionRowOut: {
            /** Created At */
            created_at: string | null;
            /**
             * Destination
             * @description 목적지 사본의 표시 이름. 「같은 목적지」의 기준
             */
            destination: string | null;
            /**
             * Is Current
             * @description 같은 목적지로 나간 것 중 `published_at` 이 가장 늦은 Job 인가
             */
            is_current: boolean;
            /** Job Id */
            job_id: number;
            /**
             * Published At
             * @description 발행된 적 없으면 `null`
             */
            published_at: string | null;
            status: components["schemas"]["JobStatus"];
            /** Supersedes Job Id */
            supersedes_job_id: number | null;
            /** Title */
            title: string;
        };
        /**
         * JobVersionsOut
         * @description `GET /jobs/{job_id}/versions` 의 응답.
         */
        JobVersionsOut: {
            /**
             * Current Job Id
             * @description 발행된 버전이 하나도 없으면 `null`
             */
            current_job_id: number | null;
            /** Job Id */
            job_id: number;
            /** Root Job Id */
            root_job_id: number;
            /** Versions */
            versions: components["schemas"]["JobVersionRowOut"][];
        };
        /**
         * LineageRunOut
         * @description 계보 안의 run 하나 — «최신 시도» 한 줄. 화면이 상자 하나를 그리는 데 필요한 전부.
         */
        LineageRunOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Completed At */
            completed_at: string | null;
            /** Component Nm */
            component_nm: string;
            /**
             * Component Version
             * @description 콜백이 실어 온 값. `stub+…` 면 대역이 처리한 것
             */
            component_version: string | null;
            /**
             * Dispatch Engine Run Id
             * @description 이 시도를 보낸 엔진 실행 ID. 엔진 UI 로 가는 열쇠
             */
            dispatch_engine_run_id: string | null;
            /** Input Uri */
            input_uri: string;
            /**
             * Lineage Info
             * @description `status_msg` 가 JSON 객체면 그것을 푼 것. 커넥터는 `source_hash` · `size_bytes`, 대역은 놓은 파일과 sha256 을 싣는다. JSON 이 아니면 `null`
             */
            lineage_info?: {
                [key: string]: unknown;
            } | null;
            /** Module Nm */
            module_nm: string;
            /** Output Uri */
            output_uri: string | null;
            /** Requested At */
            requested_at: string | null;
            /** Run Id */
            run_id: string;
            /** Run Type */
            run_type: string;
            /**
             * Sequence No
             * @description 파이프라인 표의 순번. 표에 없으면 0
             */
            sequence_no: number;
            /**
             * Stage Id
             * @description 화면 칸 이름 (`ingest` · `extract` · …). 표에 없는 짝이면 빈 문자열
             */
            stage_id: string;
            status: components["schemas"]["RunStatus"];
            /**
             * Status Msg
             * @description 콜백의 LINEAGE_INFO 또는 실패 사유. 원문 그대로
             */
            status_msg: string | null;
        };
        /** LineageStageEdgeOut */
        LineageStageEdgeOut: {
            /** Child Sequence No */
            child_sequence_no: number;
            /**
             * Count
             * @description run 짝의 수 — 시도가 아니라 run 으로 센다
             */
            count: number;
            /** Parent Sequence No */
            parent_sequence_no: number;
        };
        /**
         * LineageStageNodeOut
         * @description 계보 그래프의 단계 하나 — 파이프라인 표의 한 줄 + 이 Job 의 run 상태 집계.
         */
        LineageStageNodeOut: {
            /** Component Nm */
            component_nm: string;
            /**
             * Counts
             * @description `orc_run.status` → run 수 (최신 시도 기준)
             */
            counts: {
                [key: string]: number;
            };
            /** Module Nm */
            module_nm: string;
            /** Run Type */
            run_type: string;
            /**
             * Runs
             * @description 배리어 단계(n-file)는 run 이 몇 안 되므로 실어 준다. 1-file 단계는 비어 있다 — `lineage/documents` 로
             */
            runs: components["schemas"]["LineageRunOut"][];
            /** Sequence No */
            sequence_no: number;
            /** Stage Id */
            stage_id: string;
        };
        /**
         * RunAttemptRowOut
         * @description 시도 한 행 — `ardp.orc_run` 의 같은 `run_id` 를 갖는 줄 하나.
         */
        RunAttemptRowOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /**
             * Backfill Engine Run Id
             * @description 사람이 UI 백필로 이 시도를 «열었을 때» 그 엔진 실행 ID. 콜백·스윕이 연 시도는 `null`
             */
            backfill_engine_run_id: string | null;
            /** Completed At */
            completed_at: string | null;
            /** Component Version */
            component_version: string | null;
            /**
             * Dispatch Engine Run Id
             * @description 이 시도를 컨테이너로 «보낸» 엔진 실행 ID — 엔진 UI 의 run 로그로 가는 열쇠. 아직 안 집혔으면 `null`
             */
            dispatch_engine_run_id?: string | null;
            /** Output Uri */
            output_uri: string | null;
            /** Requested At */
            requested_at: string | null;
            status: components["schemas"]["RunStatus"];
            /** Status Msg */
            status_msg: string | null;
        };
        /**
         * RunDetailOut
         * @description `GET /runs/{run_id}` 의 응답 — run 1건과 시도 이력.
         */
        RunDetailOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /**
             * Attempts
             * @description 재시도는 새 행이다. 시도 번호 순
             */
            attempts: components["schemas"]["RunAttemptRowOut"][];
            /** Component Id */
            component_id: number;
            /** Component Nm */
            component_nm: string;
            /** Component Version */
            component_version: string | null;
            /**
             * Dispatch Engine Run Id
             * @description 최신 시도를 «보낸» 엔진 실행 ID. 아직 안 집혔으면 `null`
             */
            dispatch_engine_run_id?: string | null;
            /** Input Uri */
            input_uri: string;
            /** Job Id */
            job_id: number;
            /** Module Id */
            module_id: number;
            /** Module Nm */
            module_nm: string;
            /** Output Uri */
            output_uri: string | null;
            /** Run Id */
            run_id: string;
            /** Run Type */
            run_type: string;
            status: components["schemas"]["RunStatus"];
            /** Status Msg */
            status_msg: string | null;
        };
        /**
         * RunLineageEdgeOut
         * @description `GET /runs/{run_id}/lineage` 의 간선 한 행.
         */
        RunLineageEdgeOut: {
            /** Child Attempt Seq */
            child_attempt_seq: number;
            /** Child Run Id */
            child_run_id: string;
            /**
             * Input Uri
             * @description 자식에게 실제로 준 객체 — 부모 시도의 `output_uri`
             */
            input_uri: string;
            /** Job Id */
            job_id: number;
            /** Parent Attempt Seq */
            parent_attempt_seq: number;
            /** Parent Run Id */
            parent_run_id: string;
        };
        /**
         * RunLineageOut
         * @description `GET /runs/{run_id}/lineage` 의 응답.
         */
        RunLineageOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /**
             * Downstream Run Ids
             * @description 간선을 run 단위로 접은 것
             */
            downstream_run_ids: string[];
            /**
             * Downstream Runs
             * @description `downstream_run_ids` 의 run 객체
             */
            downstream_runs?: components["schemas"]["LineageRunOut"][];
            /**
             * Edges
             * @description 시도 단위 그대로
             */
            edges: components["schemas"]["RunLineageEdgeOut"][];
            /**
             * Lineage Coverage
             * @description `EXPLICIT`(관계가 전부 기록돼 있다) · `UNRECORDED`(기록되지 않은 관계가 있다)
             */
            lineage_coverage: string;
            /**
             * Next Runs State
             * @description `CREATED` · `NOT_CREATED` · `UNRECORDED` · `TERMINAL`
             */
            next_runs_state: string;
            /** @description 마지막 단계면 `null` */
            next_stage: components["schemas"]["RunNextStageOut"] | null;
            /** @description 이 run 자신 — 최신 시도 */
            run?: components["schemas"]["LineageRunOut"] | null;
            /** Run Id */
            run_id: string;
            status: components["schemas"]["RunStatus"];
            /**
             * Upstream Run Ids
             * @description 간선을 run 단위로 접은 것
             */
            upstream_run_ids: string[];
            /**
             * Upstream Runs
             * @description `upstream_run_ids` 의 run 객체. 화면이 다시 부르지 않게
             */
            upstream_runs?: components["schemas"]["LineageRunOut"][];
        };
        /**
         * RunNextStageOut
         * @description 표가 말하는 다음 단계.
         */
        RunNextStageOut: {
            /** Component Nm */
            component_nm: string;
            /** Module Nm */
            module_nm: string;
        };
        /**
         * RunStatus
         * @description `run.status` — 상태를 갖는 유일한 축
         *
         *     | interface.md 용어 | 값 | 전이 주체 |
         *     |---|---|---|
         *     | 등록 | `REGISTERED` | Job 생성 — 아직 보낼 때가 아니다 |
         *     | 작업등록 | `REQUESTED` | Job 시작 · 앞 run 의 콜백(`open_next`) |
         *     | 작업요청 | `RUNNING` | `run_submit()` — 202 수신 후 |
         *     | 작업완료 | `COMPLETED` · `FAILED` · `ABORTED` | 콜백 · 타임아웃 스윕 |
         * @enum {string}
         */
        RunStatus: "REGISTERED" | "REQUESTED" | "RUNNING" | "COMPLETED" | "FAILED" | "ABORTED";
        /**
         * StageCounts
         * @description 단계 한 칸의 상태별 run 수. 키는 `ardp.orc_run.status` 를 소문자로 한 것이다.
         *
         *     `total` 은 상태의 합이 아니라 «분모»다 — 그 단계까지 살아온 대상 수. 그 단계에
         *     run 이 하나도 없으면 `None` 이고, 그것이 「없다」와 「0건이다」를 가른다.
         */
        StageCounts: {
            /** Aborted */
            aborted: number;
            /** Completed */
            completed: number;
            /** Failed */
            failed: number;
            /** Registered */
            registered: number;
            /** Requested */
            requested: number;
            /** Running */
            running: number;
            /**
             * Total
             * @description 상태의 합이 아니라 «분모»다. 그 단계에 run 이 하나도 없으면 `null` 이고, 그것이 「없다」와 「0건이다」를 가른다
             */
            total: number | null;
        };
        /**
         * StageOutputRow
         * @description 산출물 한 줄 = run 한 건의 «최신 시도».
         *
         *     `input_uri` 는 URI 가 아니라 원천 «안»의 경로다. FTP 는 `/archive/…`,
         *     PostgreSQL 은 `voc.consult_log` 처럼 유형마다 모양이 다르다. 어느 서버인지는
         *     `orc_run.job_connection_id` 가 안다.
         */
        StageOutputRow: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Completed At */
            completed_at: string | null;
            /**
             * Input Uri
             * @description 원천 «안»의 경로다. URI 가 아니고 유형마다 모양이 다르다 — FTP 는 `/download/manual_en.pdf`, PostgreSQL 은 `voc.consult_log`
             */
            input_uri: string;
            /**
             * Name
             * @description `input_uri` 의 마지막 세그먼트
             */
            name: string;
            /** Output Uri */
            output_uri: string | null;
            /** Run Id */
            run_id: string;
            /**
             * Size Text
             * @description 산출물 크기입니다. 컴포넌트가 알려 준 값이 없거나 읽을 수 없으면 `null` 입니다
             */
            size_text: string | null;
            /**
             * Status
             * @description `ardp.orc_run.status` 그대로. 단계 칸의 표시 상태와 낱말이 겹치지만 가리키는 것이 다르다 — 이쪽은 run 한 건이다
             */
            status: string;
        };
        /**
         * StageOutputsOut
         * @description `GET /jobs/{job_id}/steps/{stage_id}/outputs` 의 응답.
         *
         *     `total` 은 «거른 뒤»의 건수다. 실패·중단 행도 들어 있고 그 행의 `output_uri` 는
         *     `None` 이다.
         */
        StageOutputsOut: {
            /** Items */
            items: components["schemas"]["StageOutputRow"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
        };
        /**
         * StagePipelineOut
         * @description `GET /jobs/{job_id}/steps/{stage_id}/pipeline` 의 응답.
         *
         *     `/details` 의 `stages[]` 한 칸에 `job_id` 와 `stage_id` 를 앞에 붙인 것이다.
         */
        StagePipelineOut: {
            counts: components["schemas"]["StageCounts"];
            /** Job Id */
            job_id: number;
            /** Percent */
            percent: number;
            /** Stage Id */
            stage_id: string;
            /**
             * Status
             * @description `DRAFT` · `RUNNING` · `DONE` · `FAILED`. 퍼센트에서 파생시킨 «칸»의 표시 상태이고 `orc_run.status` 어휘가 아니다
             */
            status: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Context */
            ctx?: Record<string, never>;
            /** Input */
            input?: unknown;
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    callback_callback__run_id__post: {
        parameters: {
            query?: {
                /** @description 시도 번호. `callback_url` 에 있으면 그대로 되돌려 준다. 이 값이 있으면 **그 시도만** 정산한다 — 늦게 도착한 옛 시도의 콜백이 새 시도를 덮지 않는다 */
                a?: number | null;
                /** @description `callback_url` 에 함께 온 토큰. 그대로 되돌려 준다. 틀리면 404 다 — 「없다」와 「틀렸다」를 구분해 주지 않는다 */
                t?: string;
            };
            header?: never;
            path: {
                /** @description `POST /…/execute` 때 `callback_url` 에 박아 준 run 번호 */
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CallbackBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CallbackAckOut"];
                };
            };
            /** @description 모르는 run 이거나 토큰이 틀렸다 — **재시도하지 마라** */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 요청이 틀렸다(status 어휘 · output_uri 자리) — 그대로 다시 보내도 같다 */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
        };
    };
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HealthOut"];
                };
            };
        };
    };
    list_jobs_jobs_get: {
        parameters: {
            query?: {
                /** @description 1부터 센다 */
                page?: number;
                /** @description 제목 부분일치. 대소문자를 안 가린다 */
                q?: string;
                /** @description 한 쪽에 담을 건수 */
                size?: number;
                /** @description `orc_job.status` 값. 콤마로 여럿을 준다. 대문자 그대로이고 모르는 값은 0건이다 */
                state?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobPageOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_job_jobs_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobCreatedOut"];
                };
            };
            /** @description 아직 끝나지 않은 스캔이거나 선택 항목이 0건 */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 모르는 `scan_ids` 또는 모르는 `supersedes_job_id` */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description 모듈 카탈로그가 비었다 — `migrate` 가 안 돌았다 */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
        };
    };
    read_job_jobs__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_job_jobs__job_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_connections_jobs__job_id__connections_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobConnectionsOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_details_jobs__job_id__details_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobDetailsOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_lineage_jobs__job_id__lineage_get: {
        parameters: {
            query?: {
                /** @description 가져올 간선 수의 상한. 1 ~ 10000 */
                limit?: number;
            };
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobLineageOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_lineage_component_jobs__job_id__lineage_components__component_nm__get: {
        parameters: {
            query?: {
                /** @description 앞 응답의 `next_cursor` */
                cursor?: string;
                limit?: number;
                /** @description 모듈로 좁힌다 (`semantic_analysis` 등). 없으면 전부 */
                module?: string;
                /** @description `orc_run.status` 로 좁힌다. 없으면 전부 */
                status?: string;
            };
            header?: never;
            path: {
                /** @description `ardp-connector` · `ardp-extractor` · … (표의 이름) */
                component_nm: string;
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComponentLineageOut"];
                };
            };
            /** @description 모르는 job 이거나 표에 없는 컴포넌트 */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_lineage_documents_jobs__job_id__lineage_documents_get: {
        parameters: {
            query?: {
                /** @description 앞 응답의 `next_cursor`. 첫 쪽은 비운다 */
                cursor?: string;
                /** @description 한 쪽의 문서 수 */
                limit?: number;
                /** @description 문서 흐름의 상태(`status`)로 좁힌다. 콤마로 여럿. 없으면 전체 */
                status?: string;
            };
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobDocumentsLineageOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_lineage_document_jobs__job_id__lineage_documents__document_nm__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description 스캔에서 사용자가 고른 문서 이름 — 원천 안의 경로 그대로(`/upload/a.docx` · `public.tbl_card`) 또는 파일 이름만(`a.docx`). `/` 가 들어가도 된다. 이름만 주면 `…/이름` 으로 끝나는 것을 찾는다 */
                document_nm: string;
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DocumentLineageOut"];
                };
            };
            /** @description 모르는 job 이거나 그 이름의 문서가 없다 */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 그 이름으로 끝나는 문서가 여럿이다 — 전체 경로로 다시 */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_lineage_graph_jobs__job_id__lineage_graph_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobLineageGraphOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publish_job_jobs__job_id__publish_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description 되돌릴 «옛» Job 번호. 그 Job 의 팩이 다시 나간다 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobPublishedOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 끝나지 않은 Job · 발행된 적 없는 Job · 이미 열린 발행 시도가 있다 */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
            /** @description 모듈 카탈로그가 비었다 */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
        };
    };
    read_job_runs_jobs__job_id__runs_get: {
        parameters: {
            query?: {
                /** @description 컴포넌트 이름으로 좁힌다. `ardp-connector` 처럼 «컴포넌트» 이름이고 화면 칸 이름(`ingest` 등)이 아니다 */
                component_nm?: string | null;
                /** @description `ardp.orc_run.status` 값으로 좁힌다. 대문자 그대로다 — `REGISTERED` · `REQUESTED` · `RUNNING` · `COMPLETED` · `FAILED` · `ABORTED` */
                status?: string | null;
            };
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobRunsOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    start_job_jobs__job_id__start_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobStartedOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description `DRAFT` 가 아니다 — 이미 돌고 있거나 끝났다 */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_stage_outputs_jobs__job_id__steps__stage_id__outputs_get: {
        parameters: {
            query?: {
                /** @description 1부터 센다 */
                page?: number;
                /** @description 이름 부분일치 */
                q?: string;
                /** @description 한 쪽에 담을 건수 */
                size?: number;
                /** @description `orc_run.status` 값. 콤마로 여럿을 준다. 없으면 전체 상태 */
                status?: string;
            };
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름. `ingest` · `extract` · `semantic` · `relation` · `package` 중 하나 */
                stage_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StageOutputsOut"];
                };
            };
            /** @description 모르는 job 이거나 모르는 stage_id */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_stage_pipeline_jobs__job_id__steps__stage_id__pipeline_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름. `ingest` · `extract` · `semantic` · `relation` · `package` 중 하나 */
                stage_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StagePipelineOut"];
                };
            };
            /** @description 모르는 job 이거나 모르는 stage_id */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_job_versions_jobs__job_id__versions_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호. 사슬의 «어느» 칸을 줘도 계열 전체가 온다 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobVersionsOut"];
                };
            };
            /** @description 모르는 job */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_run_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description run 번호(UUID). 재료가 같으면 언제 계산해도 같은 값이다 */
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunDetailOut"];
                };
            };
            /** @description 모르는 run */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_run_lineage_runs__run_id__lineage_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description run 번호(UUID) */
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunLineageOut"];
                };
            };
            /** @description 모르는 run */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
