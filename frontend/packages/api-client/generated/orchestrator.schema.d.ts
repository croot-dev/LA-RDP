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
    "/api/v1/jobs/definitions/gd_groups/{gdb_job_id}/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * GD 그룹을 쓰는 Job 목록
         * @description `parameters.gd_job_ids` 에 이 GD 그룹을 가진 Job 을 최근 순으로 조회합니다.
         *
         *     - governance 가 GD 그룹을 지우기 전에 부릅니다. 하나라도 있으면 삭제를 거절합니다.
         *     - 작업 상태와 무관합니다. `CANCELED` 도 포함합니다.
         *     - 없으면 빈 목록입니다. 모르는 그룹이라도 404 가 아닙니다.
         */
        get: operations["gd_group_jobs_gd_groups__gdb_job_id__jobs_get"];
        put?: never;
        post?: never;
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
         *     접속 정보는 이때 `ardp.orc_job_connection` 에 **사본으로 굳는다.** 원천과
         *     목적지 둘 다 등록된 Connection 을 참조하며, 사용자가 나중에 그 Connection 을
         *     고치거나 지워도 이 Job 은 등록할 때의 그 정보로 끝까지 돈다.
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
         *     - `DRAFT` · `DONE` · `FAILED` · `CANCELED` 를 지울 수 있습니다.
         *     - `RUNNING` 은 **Job 전체 보류**(`POST /jobs/{job_id}/holds`, `stage_id` 없음)가
         *       걸려 있을 때만 지웁니다. 단계 보류만 있거나 보류가 없으면 409 입니다.
         *       이미 컴포넌트에 보낸 run 은 끝까지 처리되고, 그 콜백은 404 로 받습니다.
         *     - `STANDBY` 는 409 입니다.
         *     - 딸린 run · 커넥션 · 보류 · 실행 계보가 함께 사라집니다. **되돌릴 수 없습니다.**
         *     - 이 Job 을 잇던 다음 판(`supersedes_job_id`)은 남고 버전 사슬만 끊깁니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        delete: operations["delete_job_jobs__job_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Job 취소
         * @description 진행 중인 Job 을 취소합니다 — 열린 run 을 전부 `ABORTED` 로 접습니다.
         *
         *     - 대기열 · 검수 대기의 run 은 바로 접힙니다.
         *     - 이미 보낸 run 은 컴포넌트가 끝까지 처리합니다(취소를 전달하지 않습니다). 그 결과는
         *       버립니다 — 콜백은 200 으로 받고 늦게 쓰인 파일은 지웁니다.
         *     - 열린 run 이 없어지므로 Job 은 `DONE` 입니다. 다시 돌리려면 범위 재수행을 씁니다.
         */
        post: operations["cancel_job_jobs__job_id__cancel_post"];
        delete?: never;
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
    "/api/v1/jobs/definitions/jobs/{job_id}/errors": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 실패 run 목록
         * @description 현재 실패 상태인 run 을 실패 사유와 함께 조회합니다.
         *
         *     - 재시도해서 성공한 run 은 제외합니다.
         *     - `file_name` 은 그 run 이 처리한 원본 파일명입니다.
         *       Jira 는 파일명 대신 이슈 제목이고, 제목이 비어 있으면 이슈 키입니다.
         *     - `run_id` 는 정확 일치이며 다른 필터와 AND 조건으로 적용합니다.
         *     - 일치하는 현재 실패 run 이 없으면 빈 목록을 반환합니다.
         *     - `completed_at` 오름차순으로 정렬합니다.
         *     - 모르는 `job_id` 면 404, 모르는 `stage_id` 면 422 를 반환합니다.
         */
        get: operations["read_job_errors_jobs__job_id__errors_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/holds": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 보류
         * @description Job 의 한 단계(또는 전체)를 보류합니다 — **더 보내지 않습니다.**
         *
         *     - 이미 컴포넌트에 보낸 것(`RUNNING`)은 세우지 않습니다. 끝나면 콜백이 오고 다음 단계
         *       run 이 열리는데, 그 단계가 보류 대상이면 거기서 멈춥니다.
         *     - Job `status` 는 `RUNNING` 그대로입니다. 보류는 상태가 아니라 표입니다.
         *     - 같은 보류를 두 번 걸어도 오류가 아닙니다.
         *     - `package` 는 봉인·발행 둘을 함께 보류합니다.
         */
        post: operations["hold_job_jobs__job_id__holds_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/holds/{stage_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * 보류 해제
         * @description 보류를 풉니다. 풀린 run 은 다음 센서 주기(약 30초)에 집힙니다.
         *
         *     여기서 바로 보내지 않습니다 — 보내는 자리는 하나입니다.
         */
        delete: operations["release_job_jobs__job_id__holds__stage_id__delete"];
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
         *     - `run_id` · `q` · `component` · `status` 는 **함께** 줄 수 있고, `total` 은 모두
         *       적용한 뒤의 문서 수입니다.
         *     - 이름으로 찾을 때는 `q` 로 «좁히기»만 합니다 — 여러 건이면 여러 건을 그대로 냅니다.
         *       하나로 정하는 것은 화면이 그중 하나의 `source_id` 를 `run_id` 로 다시 주는 일입니다.
         *     - 간선이 하나도 없는 run(배리어가 홀로 열린 경우 등)은 어느 문서의 사슬에도
         *       없어 여기 나오지 않습니다. 단계별 run 전부는 `lineage/graph` 가 냅니다.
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
    "/api/v1/jobs/definitions/jobs/{job_id}/outputs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 파일별 단계 진행
         * @description 수집 run 한 건을 한 줄로, 그 파일이 거친 다섯 단계의 상태와 시간을 조회합니다.
         *
         *     - 단계별 run 은 `orc_run_edge` 를 따라 찾습니다. 간선이 없는 단계는 `null` 입니다.
         *     - 상태와 시간은 각 run 의 최신 시도 기준입니다. 시도 이력은 `GET /runs/{run_id}` 가 냅니다.
         *     - 정렬은 수집 run 의 `run_id` 순입니다.
         *     - 모르는 `job_id` 면 404 를 반환합니다.
         */
        get: operations["read_job_outputs_jobs__job_id__outputs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/priority": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Job 우선순위
         * @description Job 의 선점 순서를 바꿉니다. 클수록 먼저입니다.
         *
         *     - 다음 선점부터 반영됩니다. 이미 컴포넌트에 보낸 것(`RUNNING`)에는 영향이 없습니다.
         *     - `DRAFT` 도 받습니다 — 시작 전에 정해 두는 것이 자연스럽습니다.
         *     - 끝난 Job(`DONE` · `FAILED` · `CANCELED`)은 409 입니다.
         */
        put: operations["set_priority_jobs__job_id__priority_put"];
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
    "/api/v1/jobs/definitions/jobs/{job_id}/rerun": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Job 재시작 (새 버전으로 다시 만들어 바로 시작)
         * @description 옛 Job 과 같은 대상으로 새 Job 을 만들고 바로 시작합니다 — 새 버전입니다.
         *
         *     - 새 Job 은 `RUNNING` 으로 응답합니다. 등록과 시작이 한 트랜잭션이라, 등록만 되고
         *       시작되지 않은 Job 이 남지 않습니다. 실제 전송은 다음 센서 주기부터입니다.
         *     - 새 Job 의 `supersedes_job_id` 가 옛 Job 입니다. `GET /jobs/{job_id}/versions`
         *       사슬에 이어집니다.
         *     - 대상은 스캔이 아니라 옛 Job 이 실제로 돌린 1단계 run 의 입력 목록입니다.
         *       접속 정보도 옛 Job 의 사본을 그대로 복사합니다. 그사이 스캔이나 Connection 이
         *       바뀌었어도 같은 원천을 다시 돌립니다. 원천이 바뀐 것을 반영하려면 스캔부터
         *       다시 하고 `POST /jobs` 로 등록합니다.
         *     - 성공한 산출물도 다시 계산합니다. 실패분만 다시 돌리려면 같은 Job 에서
         *       `POST /jobs/{job_id}/steps/{stage_id}/retry` 를 씁니다.
         *     - 바꿀 수 있는 것은 이름(`job_name`)뿐입니다. 실행 옵션 · 우선순위 · 검토 칸
         *       (`review_stages`)은 옛 Job 의 값을 그대로 씁니다. 본문을 비우면 이름도 옛 Job
         *       그대로입니다.
         *     - 옛 Job 과 산출물은 그대로 남습니다.
         *     - 끝난 Job(`DONE` · `FAILED` · `CANCELED`)만 받습니다. 진행 중인 Job 을 대체하면
         *       같은 데이터의 두 판이 동시에 돕니다.
         */
        post: operations["rerun_job_jobs__job_id__rerun_post"];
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
    "/api/v1/jobs/definitions/jobs/{job_id}/runs/{run_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * run 산출물 다운로드 URL
         * @description run 산출물 한 개의 다운로드용 Presigned URL 을 발급합니다.
         *
         *     - run 폴더를 벗어나는 `filename` 은 400, 없는 파일은 404 를 반환합니다.
         *     - URL 은 발급 시점부터 `expires_in` 초 동안 유효합니다.
         */
        get: operations["read_run_download_jobs__job_id__runs__run_id__download_get"];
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
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 검수 승인
         * @description 그 칸의 검수 대기(`STANDBY`) run 을 승인합니다.
         *
         *     승인한 run 은 큐(`REQUESTED`)로 들어가 다음 센서 주기에 보내집니다. Job 이 `STANDBY`
         *     면 `RUNNING` 이 됩니다. 본문을 비우면 칸 전체를 승인합니다. `run_ids` 를 주면 그
         *     run 만 승인하고 나머지는 검수 대기로 남습니다. 남은 수는 응답의 `remaining` 입니다.
         */
        post: operations["approve_stage_jobs__job_id__steps__stage_id__approve_post"];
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
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 검수 반려
         * @description 그 칸의 검수 대기(`STANDBY`) run 을 반려합니다.
         *
         *     반려한 run 은 `ABORTED` 로 접고 다음 칸은 열지 않습니다. 열린 run 이 없어지면 Job 은
         *     `DONE` 입니다. `run_ids` 를 주면 그 run 만 반려합니다. 추출 · 의미 분석처럼 문서마다
         *     run 이 따로인 칸에서는 그 문서만 빼고 나머지 문서로 계속 진행합니다. 관계 분석 ·
         *     패키징은 run 이 하나라 칸 전체 반려와 같습니다.
         */
        post: operations["reject_stage_jobs__job_id__steps__stage_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 단계 재실행
         * @description 그 단계의 `FAILED` run 에 새 시도를 주고, 빠진 run 을 엽니다.
         *
         *     - 성공한 run 은 다시 계산하지 않습니다 — 재계산은 새 Job 입니다.
         *     - `ABORTED`(정지 · 취소로 접은 run)는 건너뜁니다. 되살리려면 그 run 을 짚어
         *       `POST /runs/{run_id}/retry` 를 부르거나 범위 재수행을 씁니다.
         *     - 닫힌 Job(`DONE` · `FAILED`)은 재개한 run 이 있으면 다시 `RUNNING` 이 됩니다.
         *     - 그 단계가 보류 중이면 열리되 집히지 않습니다 — 응답의 `held` 가 `true` 입니다.
         *     - 재개된 run 은 엔진 백필이 아니라 이 API 가 연 것으로 기록됩니다 (`reopened_by`).
         */
        post: operations["retry_stage_jobs__job_id__steps__stage_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * 단계 검토 설정
         * @description 칸의 사용자 검토를 켜거나 끕니다. 등록 때 고른 `review_stages` 를 바꾸는 자리입니다.
         *
         *     - 켜면 그 칸에 도착하는 run 이 검수 대기(`STANDBY`)로 열립니다. 검토 대상은 앞 칸의
         *       결과입니다. 승인(`approve`)해야 큐에 들어갑니다.
         *     - `package` 는 봉인 앞에서만 멈춥니다. 발행은 이어서 돕니다.
         *     - 실행 중에 켜면 그 칸 대기열의 run 에 바로 적용됩니다. 보낸 run 은 끝까지 돕니다.
         *     - 끄면 이후 도착분부터 그냥 실행합니다. 이미 검수 대기인 run 은 승인 · 반려로만 움직입니다.
         *     - 같은 칸에 standby(pass)가 함께 걸려 있으면 pass 가 우선입니다.
         */
        put: operations["set_review_jobs__job_id__steps__stage_id__review_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/standby": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * 단계 standby
         * @description 칸의 standby 를 켜거나 끕니다. 동작은 칸의 종류가 정합니다.
         *
         *     - `ingest` · `extract` · `semantic` 은 **pass** — 컴포넌트를 부르지 않고 그 문서의 기존
         *       결과를 채택해 다음 칸으로 갑니다. 채택할 결과가 없는 문서가 있으면 409 입니다.
         *     - `relation` · `package` 는 **hold** — run 이 `STANDBY`(검수 대기)로 열립니다. 승인해야
         *       큐에 들어갑니다. 열린 run 이 전부 검수 대기면 Job 도 `STANDBY` 입니다.
         *     - 실행 중에 켜면 대기열의 run 에 바로 적용됩니다. 보낸 run 은 끝까지 돕니다.
         *     - 끄면 이후 도착분부터 그냥 실행합니다. 이미 검수 대기인 run 은 승인 · 반려로만 움직입니다.
         */
        put: operations["set_standby_jobs__job_id__steps__stage_id__standby_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/rerun-range": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 범위 재수행
         * @description 수행된 Job 의 `from` ~ `to` 칸을 **이어서 다시** 수행합니다. 결과가 있으면 덮어씁니다.
         *
         *     - 값은 retry 와 같은 화면 칸입니다 — `ingest` · `extract` · `semantic` · `relation` ·
         *       `package`. `package` 는 봉인과 발행을 함께 돕니다. 생략하면 `ingest` ~ `package`.
         *     - 입력은 이 Job 안의 «from 바로 앞 칸» 결과입니다. 없으면 409, 일부 문서만 있으면
         *       있는 것만 돌고 `skipped` 로 알립니다.
         *     - 같은 run_id 에 새 시도를 엽니다(`attempt_seq + 1`). 산출물 자리가 같아 덮어써지고,
         *       재시도 횟수는 새로 셉니다.
         *     - `to` 칸을 마치면 다음 칸을 열지 않습니다. 범위 밖 뒤쪽의 지난 결과는 그대로 남습니다.
         *     - 실행 중인 Job은 `from`과 `to`가 같은 완료 단계만 재실행합니다. 기존 진행 범위는
         *       유지하며, 후속 단계가 전송·처리 중이면 409입니다.
         *       대기 중인 후속 작업은 새 결과를 기다립니다.
         *     - 범위 안의 standby 칸은 pass(기존 결과 채택) · hold(검수 대기)로 동작합니다.
         *     - 검수 대기(`STANDBY`) Job 은 대기 칸 앞까지만 다시 수행합니다. 대기 칸은 그대로 남습니다.
         */
        post: operations["rerun_range_jobs__job_id__steps_rerun_range_post"];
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
    "/api/v1/jobs/definitions/kpis/components": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 컴포넌트별 KPI
         * @description 대시보드의 컴포넌트 카드 넷을 한 번에 조회합니다 — Job 전체에 걸친 누적입니다.
         *
         *     - 재료는 이 컴포넌트가 가진 run 기록뿐입니다. 다른 컴포넌트가 죽어 있어도 답합니다.
         *     - 건수는 run 의 «최신 시도» 로 셉니다. 재시도 끝에 성공한 run 은 성공 1건입니다.
         *     - 내용 수치(용량 · 파일 수 · Claim 수 …)는 성공 콜백의 `status_msg` 에서 꺼냅니다.
         *       컴포넌트가 그 값을 싣지 않았으면 `value` 는 `null` 입니다 — 0 으로 그리지 않습니다.
         *     - 의미 분석 · 관계 분석은 컨테이너가 하나라 `dce` 카드 한 장입니다.
         *
         *     카드별 `kpis[].key`:
         *
         *     - `connector` — `documents_collected` · `collect_failed` · `bytes_collected` ·
         *       `success_rate`
         *     - `extractor` — `documents_extracted` · `extract_failed` · `files_produced` ·
         *       `bytes_produced` · `avg_seconds` · `success_rate`
         *     - `dce` — `documents_analyzed` · `claims` · `claims_per_document` · `terms` ·
         *       `entities` · `fields` · `relation_pairs` · `relation_pairs_judged` · `avg_seconds` ·
         *       `success_rate`
         *     - `packager` — `packs_sealed` · `packs_published` · `publish_failed` ·
         *       `delivery_success_rate` · `last_pack_bytes` · `last_pack_documents`
         */
        get: operations["read_component_kpis_kpis_components_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/kpis/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 처리 추이
         * @description 대시보드의 처리 추이 · 재시도율 · 정책 판을 조회합니다.
         *
         *     - `days` 는 날마다 한 줄입니다. 닫힌 Job 이 없는 날도 0 으로 들어 있습니다.
         *     - 닫힌 날은 Job 이 마지막으로 `DONE` · `FAILED` 가 된 날입니다.
         *     - `retry_rate` 는 «실패한 뒤 다시 시도된» run 의 비율입니다. 범위 재수행이 연 새 시도는
         *       세지 않습니다.
         */
        get: operations["read_job_kpis_kpis_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/kpis/jobs/{job_id}/documents/{doc_id}/timeline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 문서 하나의 대기 · 처리 구간과 경합
         * @description 문서 하나의 시도별 구간, step 요약, 같은 컴포넌트를 함께 쓴 다른 시도를 조회합니다.
         *
         *     - `contention` 은 시도가 컴포넌트에 가 있던 동안 같은 모듈에 보내져 있던 다른
         *       시도입니다. 다른 Job 도 셉니다. 그들의 step 구간이 이 시도의 첫 step 전에 있으면
         *       차례를 기다린 것입니다
         *     - `steps` 의 `sum_ms / wall_ms` 가 평균 동시 수입니다
         */
        get: operations["read_document_timeline_kpis_jobs__job_id__documents__doc_id__timeline_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/kpis/jobs/{job_id}/timeline": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 의 문서별 대기 · 처리 구간
         * @description Job 의 모든 run 시도(재시도 포함)를 대기 · 처리 구간으로 나눠 조회합니다.
         *
         *     - 구간은 `queue_ms`(보내기 전) · `inner_ms`(컴포넌트 안, 첫 step 전) · `steps_ms` ·
         *       `tail_ms`(기록 없음) · `failed_ms`(실패 시도) 입니다
         *     - 문서는 경과가 긴 순서입니다. 문서 없는 run 은 `job_runs` 입니다
         */
        get: operations["read_job_timeline_kpis_jobs__job_id__timeline_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/kpis/step-timings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Job 들의 단계별 처리 시간
         * @description Job 들의 단계 처리 시간과 step 실행 기록을 조회합니다.
         *
         *     - 단계 시간은 Job 마다 실제 처리 시간(`processing_ms`)으로 잽니다. 대기열 · 검수 대기는
         *       빠지고, 병렬 run 은 한 번만 셉니다. step 시간의 합이 아닙니다
         *     - 시간과 `points` 모두 run별 마지막 시도만 사용합니다. 성공한 실행의 계보를 읽습니다.
         *     - `offset`과 `limit`으로 points를 분할 조회합니다. 후속 페이지는 `next_offset`입니다.
         *       Stage 비교만 필요하면 `include_points=false`로 조회합니다.
         *     - 없는 `job_id` 는 `jobs` 에서 빠집니다. 1 미만의 번호가 있으면 422 를 반환합니다
         *     - points 의 `concurrent_count` 는 계보 step 시각으로 셉니다. 다른 Job 의 run 도 포함합니다
         */
        get: operations["read_job_timings_kpis_step_timings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/kpis/step-timings/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 처리 시간 분석 대상 문서
         * @description `/kpis/step-timings/jobs` 와 같은 기간 · 상태의 Job 이 처리한 문서를 조회합니다.
         *
         *     같은 문서를 설정을 바꿔 여러 Job 으로 돌린 결과를 비교할 때 고르는 목록입니다.
         *     같은 문서인지는 사용자가 판단합니다. 미지정 시 기간은 오늘까지 14일입니다.
         */
        get: operations["read_timing_documents_kpis_step_timings_documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/kpis/step-timings/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 처리 시간 분석 대상 Job
         * @description 기간 안에 시작한 DONE, FAILED, STANDBY, CANCELED Job 을 조회합니다.
         *
         *     미지정 시 오늘까지 14일입니다. 최초 Stage 시작 시각의 내림차순입니다.
         */
        get: operations["read_timing_jobs_kpis_step_timings_jobs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/queues": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 컴포넌트별 큐
         * @description 파이프라인 여섯 단계의 큐를 컴포넌트 축으로 조회합니다.
         *
         *     - `waiting` 은 지금 집힐 수 있는 수입니다 — `claim()` 과 같은 조건입니다.
         *     - `waiting + claimed + held` 가 그 모듈의 `REQUESTED` 수입니다.
         *     - `next` 는 지금 순서대로 집힐 Job 상위 5개입니다. 우선순위가 보이는 자리입니다.
         *     - `package` 칸은 합치지 않습니다 — 봉인과 발행은 다른 큐입니다.
         */
        get: operations["read_queues_queues_get"];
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
    "/api/v1/jobs/definitions/runs/{run_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * run 정지
         * @description run 한 건을 `ABORTED` 로 접습니다 — 그 문서는 빼고 나머지로 계속 갑니다.
         *
         *     - 대기열 · 검수 대기의 run 은 바로 접힙니다.
         *     - 이미 보낸 run 은 컴포넌트가 끝까지 처리합니다(취소를 전달하지 않습니다). 그 결과는
         *       버립니다 — 응답의 `in_flight` 가 `true` 입니다.
         *     - 이 run 이 그 단계의 마지막 열린 run 이었으면 다음 묶음 단계(관계 분석)가 나머지
         *       문서로 열립니다. 열린 run 이 없어지면 Job 은 닫힙니다.
         *     - 다시 돌리려면 `POST /runs/{run_id}/retry` 입니다.
         */
        post: operations["cancel_run_runs__run_id__cancel_post"];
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
    "/api/v1/jobs/definitions/runs/{run_id}/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * run 재시도
         * @description `FAILED` · `ABORTED` run 한 건에 새 시도를 엽니다.
         *
         *     - 같은 run_id 에 새 시도(`attempt_seq + 1`)입니다. 재시도 횟수는 새로 셉니다.
         *     - 보낸 뒤 정지한 run 은 컴포넌트가 아직 처리 중일 수 있습니다. 그 콜백이 오거나 실행
         *       타임아웃이 지나기 전에는 409 입니다 — 두 시도가 같은 자리에 함께 쓰기 때문입니다.
         *     - 닫힌 Job(`DONE` · `FAILED`)과 검수 대기 Job 은 다시 `RUNNING` 이 됩니다.
         *     - 성공하면 뒤 단계가 이 문서로 이어집니다. 다만 이미 열린 묶음 단계(관계 분석 ·
         *       패키징)는 다시 돌지 않습니다 — 거기까지 넣으려면 범위 재수행을 씁니다.
         */
        post: operations["retry_run_runs__run_id__retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/jobs/definitions/storage/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * S3 URI 다운로드 URL
         * @description S3 URI 하나의 다운로드용 Presigned URL 을 발급합니다.
         *
         *     - `s3://` 가 아니거나 버킷 · 키가 비었으면 400 을 반환합니다.
         *     - 키에 `..` · `.` · 빈 칸이 있으면 400, 없는 객체는 404 를 반환합니다.
         *     - URL 은 발급 시점부터 `expires_in` 초 동안 유효합니다.
         */
        get: operations["read_storage_download_storage_download_get"];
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
         * CancelOut
         * @description `POST /jobs/{job_id}/cancel` 의 응답.
         */
        CancelOut: {
            /**
             * Aborted
             * @description `ABORTED` 로 접은 run 수 (대기열 · 검수 대기 · 보낸 것)
             */
            aborted: number;
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
        };
        /**
         * ComponentKpiOut
         * @description 컴포넌트 하나의 카드 — 컨테이너 하나가 카드 한 장이다.
         */
        ComponentKpiOut: {
            /**
             * Completed
             * @description 성공으로 끝난 run 수 (최신 시도 기준)
             */
            completed: number;
            /**
             * Component
             * @description `connector` · `extractor` · `dce` · `packager`
             */
            component: string;
            /**
             * Component Nms
             * @description 이 카드에 합친 카탈로그 컴포넌트 이름. `dce` 는 의미 분석 · 관계 분석 둘이다
             */
            component_nms: string[];
            /**
             * Component Version
             * @description 카탈로그가 마지막으로 들은 판
             */
            component_version: string | null;
            /**
             * Failed
             * @description 실패로 확정된 run 수 (최신 시도 기준)
             */
            failed: number;
            /** Kpis */
            kpis: components["schemas"]["KpiOut"][];
            /**
             * Running
             * @description 지금 컴포넌트가 처리 중인 run 수
             */
            running: number;
            /**
             * Waiting
             * @description 대기열의 run 수
             */
            waiting: number;
        };
        /**
         * ComponentKpisOut
         * @description `GET /kpis/components` 의 응답.
         */
        ComponentKpisOut: {
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** Components */
            components: components["schemas"]["ComponentKpiOut"][];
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
             * Source Name
             * @description 화면에 표시하는 이름입니다. 뿌리 run 의 `input_name` 이고, 013 이전에 등록된 Job 은 `null` 이라 화면이 `source_path` 로 대체합니다
             */
            source_name?: string | null;
            /**
             * Source Path
             * @description 원천 안의 경로 — 뿌리 run 의 `input_uri`
             */
            source_path: string;
            /** @description 흐름에서 «가장 멀리 간» run 의 상태 */
            status: components["schemas"]["RunStatus"];
        };
        /** DocumentTimelineOut */
        DocumentTimelineOut: {
            /**
             * Block Count
             * @description 추출 결과의 block 수입니다. 없으면 `null`
             */
            block_count: number | null;
            /** Contention */
            contention: components["schemas"]["TimelineContentionOut"][];
            document: components["schemas"]["TimelineDocumentOut"];
            /** Job Id */
            job_id: number;
            /** Job Runs */
            job_runs: components["schemas"]["TimelineRunOut"][];
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /** Status */
            status: string;
            /**
             * Steps
             * @description 성공 시도의 step 요약입니다
             */
            steps: components["schemas"]["TimelineStepOut"][];
            /** Title */
            title: string;
        };
        /**
         * DownloadUrlOut
         * @description `GET /jobs/{job_id}/runs/{run_id}/download` · `GET /storage/download` 의 응답입니다.
         */
        DownloadUrlOut: {
            /**
             * Expires In
             * @description `url` 의 유효 시간(초)입니다. 발급 시점부터 계산합니다
             */
            expires_in: number;
            /**
             * Url
             * @description 다운로드용 Presigned URL 입니다
             */
            url: string;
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
         * GdGroupJobOut
         * @description GD 그룹을 쓰는 Job 한 건.
         */
        GdGroupJobOut: {
            /** Job Id */
            job_id: number;
            /**
             * Name
             * @description Job 제목
             */
            name: string;
            /** Status */
            status: string;
        };
        /**
         * GdGroupJobsOut
         * @description `GET /gd_groups/{gdb_job_id}/jobs` 의 응답.
         */
        GdGroupJobsOut: {
            /** Jobs */
            jobs: components["schemas"]["GdGroupJobOut"][];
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
        /**
         * HoldIn
         * @description `POST /jobs/{job_id}/holds` 본문.
         */
        HoldIn: {
            /** Reason */
            reason?: string | null;
            /**
             * Stage Id
             * @description 보류할 화면 칸. `null` 이면 Job 전체. `ingest` · `extract` · `semantic` · `relation` · `package` 중 하나
             */
            stage_id?: string | null;
        };
        /**
         * HoldOut
         * @description 보류 한 줄. `stage_id` 가 `null` 이면 Job 전체.
         */
        HoldOut: {
            /** Held At */
            held_at: string | null;
            /**
             * Held By
             * @description 요청 헤더 `X-Ardp-User`. 없으면 `null`
             */
            held_by: string | null;
            /** Reason */
            reason: string | null;
            /**
             * Stage Id
             * @description 화면 칸 이름. `null` 이면 Job 전체 보류. `package` 는 봉인·발행 둘을 접은 것
             */
            stage_id: string | null;
        };
        /**
         * HoldsOut
         * @description `POST` · `DELETE /jobs/{job_id}/holds…` 의 응답 — 남은 보류 전부.
         */
        HoldsOut: {
            /** Holds */
            holds: components["schemas"]["HoldOut"][];
            /** Job Id */
            job_id: number;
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
             * @description 표시용 이름. 등록 시점 Connection 의 이름이다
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
             * Standby
             * @description 검수 대기 Job — 검수 요청 목록의 수 (019)
             * @default 0
             */
            standby: number;
            /**
             * Total
             * @description 아래 상태의 합. 취소된 Job 은 세지 않는다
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
            /**
             * Review Stages
             * @description 저장된 검토 칸. 칸 순서로 정렬된다 (023)
             */
            review_stages?: string[];
            status: components["schemas"]["JobStatus"];
        };
        /**
         * JobDestinationOut
         * @description Job 의 목적지 사본. `secret` 은 평문이라 내보내지 않습니다.
         */
        JobDestinationOut: {
            /**
             * Config
             * @description 등록 때 굳힌 접속 정보 사본입니다. 유형이 모양을 정합니다
             */
            config: {
                [key: string]: unknown;
            };
            /** Connection Nm */
            connection_nm: string;
            /** Connection Type */
            connection_type: string;
            /** Job Connection Id */
            job_connection_id: number;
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
         *
         *     쪽 형식은 다른 목록 조회와 같다 (`page` · `size` · `total` · `total_pages`) — 커넥터의
         *     `ConnectionPage` · `OR-IF-013` 과 한 규칙이다. `total` 은 **거른 뒤**의 문서 수다.
         */
        JobDocumentsLineageOut: {
            /** Documents */
            documents: components["schemas"]["DocumentLineageOut"][];
            /**
             * Documents Truncated
             * @description 문서가 상한(5000)을 넘어 `total` 이 그 상한까지만 센 것이면 `true`
             * @default false
             */
            documents_truncated: boolean;
            /**
             * Edges Truncated
             * @description Job 의 간선이 상한(10000)을 넘어 일부 흐름이 짧게 보일 수 있으면 `true`
             */
            edges_truncated: boolean;
            /** Job Id */
            job_id: number;
            /**
             * Page
             * @description 1부터
             */
            page: number;
            /**
             * Size
             * @description 한 쪽에 담은 문서 수
             */
            size: number;
            /**
             * Total
             * @description 거른 뒤의 문서 수. `total_pages` 의 분자
             */
            total: number;
            /**
             * Total Pages
             * @description `total` 이 0 이면 0
             */
            total_pages: number;
        };
        /**
         * JobErrorRow
         * @description 최신 시도가 실패한 run 한 건.
         */
        JobErrorRow: {
            /**
             * Completed At
             * @description 실패한 시각입니다
             */
            completed_at: string | null;
            /**
             * Error Msg
             * @description `status_msg` 가 `error` 키를 가진 JSON 이면 그 값, 아니면 원문입니다
             */
            error_msg: string;
            /**
             * File Name
             * @description 그 run 이 처리한 원본 파일명입니다. Jira 는 이슈 제목이고, 제목이 비어 있으면 이슈 키입니다. 원본이 여럿이면(n-file 단계) `""` 입니다
             */
            file_name: string;
            /**
             * Retry Count
             * @description 재시도 횟수입니다. 첫 시도에서 실패했으면 0
             */
            retry_count: number;
            /** Run Id */
            run_id: string;
            /**
             * Stage Id
             * @description 화면 칸 이름
             */
            stage_id: string;
        };
        /**
         * JobErrorsOut
         * @description `GET /jobs/{job_id}/errors` 의 응답.
         */
        JobErrorsOut: {
            /** Items */
            items: components["schemas"]["JobErrorRow"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /**
             * Total
             * @description 검색 뒤의 실패 run 수입니다
             */
            total: number;
            /** Total Pages */
            total_pages: number;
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
            /**
             * Destination Connection Id
             * @description 목적지로 쓸 Connection 의 번호. 커넥터 `ardp.con_connections.connection_id` 이고 `direction_type='destination'` 으로 등록된 것이어야 한다
             * @example 7
             */
            destination_connection_id: number;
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
             * Priority
             * @description 선점 순서. 클수록 먼저. 뒤에 `PUT /jobs/{job_id}/priority` 로 바꿀 수 있다
             * @default 0
             */
            priority: number;
            /**
             * Review Stages
             * @description 사용자 검토를 걸 칸. `extract` · `semantic` · `relation` · `package` 중에서 고른다. 그 칸의 run 은 검수 대기(`STANDBY`)로 열리고 승인해야 실행된다 — 검토 대상은 앞 칸의 결과다(`semantic` 이면 추출 결과). 모르는 칸이거나 `ingest` 면 422. 뒤에 `PUT /jobs/{job_id}/steps/{stage_id}/review` 로 바꿀 수 있다
             * @example [
             *       "semantic",
             *       "package"
             *     ]
             */
            review_stages?: string[];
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
         * JobKpisOut
         * @description `GET /kpis/jobs` 의 응답.
         */
        JobKpisOut: {
            /**
             * At
             * Format: date-time
             */
            at: string;
            /**
             * Days
             * @description 오래된 날부터. 마지막이 오늘이다
             */
            days: components["schemas"]["ThroughputDayOut"][];
            /**
             * Policy Version
             * @description 가장 최근 판 스냅샷의 판 번호. 스냅샷이 없거나 콜백에 없으면 `null`
             */
            policy_version: string | null;
            /**
             * Retry Rate
             * @description 실패 뒤 다시 시도된 run 의 비율(%). run 이 한 건도 없으면 `null`
             */
            retry_rate: number | null;
            /** Tz */
            tz: string;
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
            /**
             * Held
             * @description 보류 행이 하나라도 있으면 `true` (012)
             * @default false
             */
            held: boolean;
            /** Job Id */
            job_id: number;
            /**
             * Priority
             * @description 선점 순서. 클수록 먼저 (012)
             * @default 0
             */
            priority: number;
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
             * Created At
             * @description Job 을 등록한 시각입니다
             */
            created_at?: string | null;
            /**
             * Delivered Uri
             * @description 발행 run 이 실제로 쓴 산출물 주소. 발행 전이면 `null`
             */
            delivered_uri: string | null;
            /** @description 목적지 사본입니다. 없으면 `null` 입니다 */
            destination?: components["schemas"]["JobDestinationOut"] | null;
            /**
             * File Count
             * @description 1단계 run 의 수. 세면 나오는 값이라 저장하지 않는다
             */
            file_count: number;
            /**
             * Finished At
             * @description Job 이 닫힌 시각입니다. 진행 중이거나 재실행 중이면 `null` 입니다
             */
            finished_at?: string | null;
            /**
             * Holds
             * @description 걸려 있는 보류. 없으면 빈 목록 — 그것이 기본이다 (012)
             */
            holds?: components["schemas"]["HoldOut"][];
            /** Job Id */
            job_id: number;
            /**
             * Package Artifact Uri
             * @description 봉인(bundling) run 이 만든 팩(tar.gz) 주소. 봉인 전이면 `null`
             */
            package_artifact_uri: string | null;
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
            /**
             * Priority
             * @description 선점 순서. 클수록 먼저 (012)
             * @default 0
             */
            priority: number;
            /** @description 마지막 범위 재수행. 다음 재수행이 덮어쓴다. 한 번도 안 했으면 `null` (019) */
            rerun?: components["schemas"]["RerunStateOut"] | null;
            /**
             * Review Stages
             * @description 사용자 검토가 걸린 칸 (023). 그 칸의 run 은 검수 대기로 열린다
             */
            review_stages?: string[];
            /**
             * Standby Stages
             * @description standby 가 걸린 칸 (019). 동작은 칸의 종류가 정한다 — 수집 · 추출 · 의미 분석은 pass, 관계 분석 · 패키징은 hold(검수 대기)
             */
            standby_stages?: string[];
            /**
             * Started At
             * @description 1단계 run 을 처음 보낸 시각입니다. 보낸 run 이 없으면 `null` 입니다
             */
            started_at?: string | null;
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
        /**
         * JobOutputRow
         * @description 수집 run 한 건과 그 파일이 거친 단계.
         */
        JobOutputRow: {
            /** Connection Nm */
            connection_nm: string | null;
            /**
             * Input Name
             * @description `orc_run.input_name` 입니다. 없으면 `input_uri` 의 마지막 조각입니다
             */
            input_name: string;
            /**
             * Run Id
             * @description 수집 run 입니다. 이 줄의 대표 식별자입니다
             */
            run_id: string;
            /**
             * Stages
             * @description 다섯 칸이 화면 순서로 항상 옵니다
             */
            stages: components["schemas"]["JobOutputStageOut"][];
        };
        /**
         * JobOutputsOut
         * @description `GET /jobs/{job_id}/outputs` 의 응답.
         */
        JobOutputsOut: {
            /** Items */
            items: components["schemas"]["JobOutputRow"][];
            /** Job Id */
            job_id: number;
            /** Page */
            page: number;
            /** Size */
            size: number;
            /**
             * Total
             * @description 검색 뒤의 수집 run 수입니다
             */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * JobOutputStageOut
         * @description 파일 한 건의 단계 한 칸. 그 파일이 도달하지 않은 단계는 모든 값이 `null` 입니다.
         */
        JobOutputStageOut: {
            /**
             * Elapsed Seconds
             * @description 초 단위로 버립니다
             */
            elapsed_seconds: number | null;
            /**
             * Finished At
             * @description run 이 끝난 시각입니다. 진행 중이면 조회 시각입니다
             */
            finished_at: string | null;
            /**
             * Id
             * @description 화면 칸 이름
             */
            id: string;
            /**
             * Run Id
             * @description 이 칸의 run 입니다. `package` 는 발행 run 이 있으면 발행 run 입니다. n-file 단계는 같은 run 을 여러 파일이 공유합니다
             */
            run_id: string | null;
            /**
             * Started At
             * @description run 을 보낸 시각입니다. 보내기 전이면 `null`
             */
            started_at: string | null;
            /**
             * Status
             * @description `ardp.orc_run.status` 그대로입니다
             */
            status: string | null;
        };
        /**
         * JobPageOut
         * @description `GET /jobs` 의 응답.
         *
         *     쪽 형식(`page` · `size` · `total` · `total_pages`)은 커넥터 `ConnectionPage` ·
         *     `OR-IF-013` · `OR-IF-014` 와 같다 — 목록마다 모양이 다르면 화면이 쪽 계산을 여러 벌 쓴다.
         *     `counts` 는 이 조회에만 있다 (필터와 «무관한» 상태별 Job 수).
         */
        JobPageOut: {
            counts: components["schemas"]["JobCountsOut"];
            /** Items */
            items: components["schemas"]["JobListRowOut"][];
            /**
             * Page
             * @description 1부터
             * @default 1
             */
            page: number;
            /**
             * Size
             * @description 한 쪽에 담은 건수
             * @default 10
             */
            size: number;
            /**
             * Total
             * @description 필터를 적용한 건수. `counts` 와 달리 검색 · 상태에 따라 변한다
             */
            total: number;
            /**
             * Total Pages
             * @description `total` 이 0 이면 0
             * @default 0
             */
            total_pages: number;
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
            /**
             * Elapsed Seconds
             * @description `finished_at` 과 `started_at` 의 차이입니다. 초 단위로 버립니다
             */
            elapsed_seconds?: number | null;
            /**
             * Finished At
             * @description 처리 중이거나 요청 대기 중인 run 이 있으면 조회 시각입니다. 보류로 요청이 멈췄으면 보류 시각, 그 외에는 마지막 run 이 끝난 시각입니다. `started_at` 이 `null` 이면 `null` 입니다
             */
            finished_at?: string | null;
            /**
             * Held
             * @description 이 칸이 보류 중인가 — Job 전체 보류이거나 이 칸의 모듈에 보류가 있다 (012)
             * @default false
             */
            held: boolean;
            /** Id */
            id: string;
            /** Percent */
            percent: number;
            /**
             * Review
             * @description 이 칸에 사용자 검토가 걸려 있나 — 도착한 run 이 검수 대기로 열린다 (023)
             * @default false
             */
            review: boolean;
            /**
             * Standby
             * @description 이 칸에 standby 가 걸려 있나 (019)
             * @default false
             */
            standby: boolean;
            /**
             * Standby Kind
             * @description standby 를 걸면 어떻게 되나 — `pass`(기존 결과 채택) · `hold`(검수 대기)
             * @default
             */
            standby_kind: string;
            /**
             * Started At
             * @description 이 칸의 run 이 처음 생성된 시각입니다. 1단계는 첫 run 을 요청한 시각입니다. 해당 run 이 없으면 `null` 입니다
             */
            started_at?: string | null;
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
        /** JobStageTimingsOut */
        JobStageTimingsOut: {
            /** Job Id */
            job_id: number;
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /** Stages */
            stages: components["schemas"]["StageTimingOut"][];
            /** Status */
            status: string;
            /** Title */
            title: string;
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
         *     - `RUNNING → STANDBY` 는 `settle_job()`. 열린 run 이 전부 검수 대기일 때 (019)
         * @enum {string}
         */
        JobStatus: "DRAFT" | "RUNNING" | "STANDBY" | "DONE" | "FAILED" | "CANCELED";
        /** JobTimelineOut */
        JobTimelineOut: {
            /**
             * Documents
             * @description 경과가 긴 순서입니다
             */
            documents: components["schemas"]["TimelineDocumentOut"][];
            /** Job Id */
            job_id: number;
            /**
             * Job Runs
             * @description 문서 없는 Job 단위 run 입니다 (판 스냅샷 · 제안 가져오기 · 관계 분석 · 패키지)
             */
            job_runs: components["schemas"]["TimelineRunOut"][];
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /** Status */
            status: string;
            /** Title */
            title: string;
        };
        /** JobTimingsOut */
        JobTimingsOut: {
            /**
             * Jobs
             * @description 요청한 Job 중 있는 것만, `job_id` 순서입니다
             */
            jobs: components["schemas"]["JobStageTimingsOut"][];
            /** Next Offset */
            next_offset?: number | null;
            /**
             * Points
             * @description 성공한 시도의 step 실행 기록입니다. 한 점이 문서 또는 Chunk × step 실행 한 건입니다
             */
            points: components["schemas"]["TimingPointOut"][];
            /**
             * Truncated
             * @description `points` 가 한도에서 잘렸으면 참입니다
             */
            truncated: boolean;
        };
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
         * KpiOut
         * @description 지표 하나.
         */
        KpiOut: {
            /**
             * Key
             * @description 지표 이름. 화면이 이 값으로 라벨을 고른다
             */
            key: string;
            /**
             * Unit
             * @description `count` · `bytes` · `percent` · `seconds` · `ratio`
             */
            unit: string;
            /**
             * Value
             * @description 값. `null` 은 0 이 아니다 — 컴포넌트가 그 수치를 콜백에 싣지 않아 못 셌다
             */
            value: number | null;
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
        /** PriorityIn */
        PriorityIn: {
            /**
             * Priority
             * @description 클수록 먼저
             */
            priority: number;
        };
        /** PriorityOut */
        PriorityOut: {
            /** Job Id */
            job_id: number;
            /** Previous */
            previous: number;
            /** Priority */
            priority: number;
        };
        /** QueueCountsOut */
        QueueCountsOut: {
            /**
             * Claimed
             * @description `REQUESTED` · 선점됨(requested_at 최근) · 미전송
             */
            claimed: number;
            /**
             * Failed 1H
             * @description 최근 1시간 `FAILED` 확정
             */
            failed_1h: number;
            /**
             * Held
             * @description `REQUESTED` · 보류로 집히지 않는 것
             */
            held: number;
            /**
             * Running
             * @description `RUNNING` — in-flight
             */
            running: number;
            /**
             * Waiting
             * @description `REQUESTED` · 미선점 · 보류 아님 — 지금 집을 수 있는 것
             */
            waiting: number;
        };
        /** QueueNextOut */
        QueueNextOut: {
            /** Job Id */
            job_id: number;
            /** Priority */
            priority: number;
            /** Title */
            title: string;
            /** Waiting */
            waiting: number;
        };
        /**
         * QueueRowOut
         * @description 모듈 하나의 큐 — 컴포넌트 축. `package` 칸은 여기서 합치지 않는다 (봉인·발행은 다른 큐).
         */
        QueueRowOut: {
            /** Component Nm */
            component_nm: string;
            /**
             * Component Version
             * @description 카탈로그가 마지막으로 들은 판
             */
            component_version: string | null;
            counts: components["schemas"]["QueueCountsOut"];
            /**
             * Limit
             * @description in-flight 한도 (`settings.limit_for`)
             */
            limit: number;
            /** Module Nm */
            module_nm: string;
            /**
             * Next
             * @description 지금 순서대로 집힐 Job — 우선순위가 보이는 자리
             */
            next: components["schemas"]["QueueNextOut"][];
            /** Run Type */
            run_type: string;
            /** Sequence No */
            sequence_no: number;
            /** Stage Id */
            stage_id: string;
        };
        /**
         * QueuesOut
         * @description `GET /queues` 의 응답.
         */
        QueuesOut: {
            /**
             * At
             * Format: date-time
             */
            at: string;
            /** Queues */
            queues: components["schemas"]["QueueRowOut"][];
        };
        /**
         * RerunIn
         * @description `POST /jobs/{job_id}/rerun` 본문. 이름만 바꿀 수 있다.
         *
         *     실행 옵션(`parameters`)과 우선순위는 옛 Job 의 값을 그대로 쓴다. 옵션을 받으려면
         *     키를 검증할 스키마가 먼저 있어야 하는데, 아직 없다 — 모르는 키가 조용히 실린다.
         * @example {}
         */
        RerunIn: {
            /**
             * Job Name
             * @description 새 Job 이름. 없으면 옛 Job 이름을 그대로 쓴다
             */
            job_name?: string | null;
        };
        /**
         * RerunOut
         * @description `POST /jobs/{job_id}/rerun` 의 응답.
         */
        RerunOut: {
            /**
             * File Count
             * @description 새 Job 에 등록한 대상 수
             */
            file_count: number;
            /**
             * Job Id
             * @description 새로 만든 Job 번호
             */
            job_id: number;
            /** @description 늘 `RUNNING` — 만들면서 바로 시작한다 */
            status: components["schemas"]["JobStatus"];
            /**
             * Supersedes Job Id
             * @description 이 Job 이 대체하는 옛 Job — 요청 경로의 번호
             */
            supersedes_job_id: number;
        };
        /**
         * RerunRangeIn
         * @description `POST /jobs/{job_id}/steps/rerun-range` 본문. 값은 retry 와 같은 화면 칸 이름이다.
         */
        RerunRangeIn: {
            /**
             * From
             * @description 다시 시작할 칸. `ingest` · `extract` · `semantic` · `relation` · `package`
             * @default ingest
             */
            from: string;
            /**
             * To
             * @description 여기까지 다시 하고 멈춘다. `from` 보다 앞이면 422
             * @default package
             */
            to: string;
        };
        /**
         * RerunRangeOut
         * @description 범위 재수행을 «열었다». 보내는 것은 센서다 — 202.
         */
        RerunRangeOut: {
            /** From */
            from: string;
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /**
             * Reopened
             * @description from 칸에서 새 시도를 연(덮어쓰기) · 새로 연 · 패스한 run 수
             */
            reopened: number;
            /**
             * Skipped
             * @description 앞 칸 결과가 없어 이번에 돌지 않는 run 수
             */
            skipped: number;
            /** Started At */
            started_at: string | null;
            /** To */
            to: string;
        };
        /**
         * RerunStateOut
         * @description 마지막 범위 재수행 — `orc_job.rerun_to_stage` · `rerun_started_at` (019).
         */
        RerunStateOut: {
            /** Started At */
            started_at: string | null;
            /**
             * To
             * @description 범위의 끝 칸. 이 칸을 마치면 다음 칸을 열지 않는다
             */
            to: string;
        };
        /**
         * RetryOut
         * @description `POST /jobs/{job_id}/steps/{stage_id}/retry` 의 응답 — 한 일의 수.
         */
        RetryOut: {
            /**
             * Held
             * @description 재개한 run 이 보류에 걸려 있어 열렸어도 집히지 않는다
             */
            held: boolean;
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /**
             * Opened
             * @description 앞 단계는 끝났는데 자식이 없던 자리를 새로 열었다
             */
            opened: number;
            /**
             * Reopened
             * @description `FAILED` → 새 시도 `REQUESTED`
             */
            reopened: number;
            /**
             * Skipped
             * @description `COMPLETED` · 열린 시도가 있는 run — 손대지 않았다
             */
            skipped: number;
            /** Stage Id */
            stage_id: string;
        };
        /**
         * ReviewIn
         * @description 검수 승인 · 반려의 본문. 비우면 그 칸의 검수 대기 run 전부가 대상이다.
         * @example {}
         */
        ReviewIn: {
            /**
             * Run Ids
             * @description 골라서 처리할 run. 없으면 칸 전체다. 그 칸의 검수 대기(`STANDBY`)가 아닌 run 이 하나라도 섞이면 409 이고 아무것도 옮기지 않는다
             */
            run_ids?: string[] | null;
        };
        /**
         * ReviewOut
         * @description 검수 승인 · 반려의 응답.
         */
        ReviewOut: {
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /**
             * Moved
             * @description 승인이면 큐로 보낸 수, 반려면 접은 수
             */
            moved: number;
            /**
             * Remaining
             * @description 그 칸에 아직 남은 검수 대기 run 수 (023)
             * @default 0
             */
            remaining: number;
            /** Stage Id */
            stage_id: string;
        };
        /**
         * ReviewSetOut
         * @description `PUT /jobs/{job_id}/steps/{stage_id}/review` 의 응답.
         */
        ReviewSetOut: {
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /** On */
            on: boolean;
            /** Review Stages */
            review_stages: string[];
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
         * RunCancelOut
         * @description `POST /runs/{run_id}/cancel` 의 응답.
         */
        RunCancelOut: {
            /**
             * In Flight
             * @description 이미 컴포넌트에 보낸 run 이었다 — 컴포넌트는 끝까지 처리하고 결과는 버린다. 그 콜백이 오거나 실행 타임아웃이 지나야 재시도할 수 있다
             */
            in_flight: boolean;
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /** Run Id */
            run_id: string;
            /** @description 접은 뒤의 run 상태 — `ABORTED` */
            status: components["schemas"]["RunStatus"];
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
         * RunRetryOut
         * @description `POST /runs/{run_id}/retry` 의 응답.
         */
        RunRetryOut: {
            /**
             * Attempt Seq
             * @description 새로 연 시도 번호
             */
            attempt_seq: number;
            /**
             * Held
             * @description 그 단계가 보류 중이라 열렸어도 집히지 않는다
             */
            held: boolean;
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /** Run Id */
            run_id: string;
            /** @description 새 시도의 상태 — `REQUESTED` */
            status: components["schemas"]["RunStatus"];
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
         *     | 검수 대기 | `STANDBY` | standby 가 걸린 hold 칸에 도착 (019) |
         *     | 작업완료 | `COMPLETED` · `FAILED` · `ABORTED` | 콜백 · 타임아웃 스윕 · 패스 · 반려 |
         * @enum {string}
         */
        RunStatus: "REGISTERED" | "REQUESTED" | "STANDBY" | "RUNNING" | "COMPLETED" | "FAILED" | "ABORTED";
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
             * Standby
             * @description 검수 대기(`STANDBY`) — 승인해야 큐에 들어간다 (019)
             * @default 0
             */
            standby: number;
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
            /**
             * Total Pages
             * @description `total` 이 0 이어도 1. 커넥터 `ConnectionPage` 와 같은 규칙
             * @default 1
             */
            total_pages: number;
        };
        /**
         * StagePipelineOut
         * @description `GET /jobs/{job_id}/steps/{stage_id}/pipeline` 의 응답.
         *
         *     `/details` 의 `stages[]` 한 칸에 `job_id` 와 `stage_id` 를 앞에 붙인 것이다.
         */
        StagePipelineOut: {
            counts: components["schemas"]["StageCounts"];
            /**
             * Held
             * @description 이 칸이 보류 중인가 (012)
             * @default false
             */
            held: boolean;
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
        /** StageTimingOut */
        StageTimingOut: {
            /**
             * Attempts
             * @description 재시도를 포함한 시도 수입니다
             */
            attempts: number;
            /**
             * Chunk Count
             * @description 의미 분석 칸만 값이 있습니다. 성공한 run 의 Chunk 수 합입니다. 다른 칸 또는 계보에 Chunk 기록이 없으면 `null` 입니다
             */
            chunk_count: number | null;
            /** Completed Runs */
            completed_runs: number;
            /**
             * Ended At
             * @description 열린 시도가 있으면 `null` 입니다
             */
            ended_at: string | null;
            /** Failed Runs */
            failed_runs: number;
            /**
             * File Count
             * @default 0
             */
            file_count: number;
            /** Open Runs */
            open_runs: number;
            /**
             * Processing Ms
             * @description 대기를 뺀 실제 처리 시간입니다. 컴포넌트에 보낸 시각~콜백 시각 구간들의 합집합이라 병렬 run 은 한 번만 셉니다. 대기열 · 배리어 · 검수 대기는 빠지고 컴포넌트 내부 대기는 포함될 수 있습니다. `running` 이면 지금까지의 시간이라 확정값이 아닙니다. 보낸 시도가 없으면 `null` 입니다
             */
            processing_ms: number | null;
            /** Run Type */
            run_type: string;
            /**
             * Runs
             * @description run 수입니다. `1-file` 칸은 문서 수와 같습니다
             */
            runs: number;
            /** Stage Id */
            stage_id: string;
            /**
             * Started At
             * @description 컴포넌트에 처음 보낸 시각입니다
             */
            started_at: string | null;
            /**
             * Status
             * @description `completed` · `failed` · `running` · `standby`(검수 대기) · `adopted`(실행 없이 기존 결과 채택) · `not_run`(시도 없음)
             */
            status: string;
        };
        /** StandbyIn */
        StandbyIn: {
            /**
             * On
             * @description `true` 면 켜고 `false` 면 끈다
             */
            on: boolean;
        };
        /** StandbyOut */
        StandbyOut: {
            /** Job Id */
            job_id: number;
            job_status: components["schemas"]["JobStatus"];
            /**
             * Kind
             * @description `pass`(기존 결과 채택) · `hold`(검수 대기)
             */
            kind: string;
            /** On */
            on: boolean;
            /** Stage Id */
            stage_id: string;
            /** Standby Stages */
            standby_stages: string[];
        };
        /**
         * ThroughputDayOut
         * @description 하루치 닫힌 Job 수.
         */
        ThroughputDayOut: {
            /**
             * Date
             * Format: date
             */
            date: string;
            /**
             * Done
             * @description 그날 `DONE` 으로 닫힌 Job 수
             */
            done: number;
            /**
             * Failed
             * @description 그날 `FAILED` 로 닫힌 Job 수
             */
            failed: number;
        };
        /** TimelineAttemptOut */
        TimelineAttemptOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Completed At */
            completed_at: string | null;
            /** Component Version */
            component_version: string | null;
            /** First Step At */
            first_step_at: string | null;
            /** Last Step At */
            last_step_at: string | null;
            /**
             * Ready At
             * @description 보낼 수 있게 된 시각입니다. 첫 칸은 Job 의 첫 전송보다 이르지 않습니다
             */
            ready_at: string | null;
            /**
             * Reason
             * @description 성공이 아닌 시도의 사유(앞 500자)입니다
             */
            reason: string | null;
            segments: components["schemas"]["TimelineSegmentsOut"];
            /** Sent At */
            sent_at: string | null;
            /** Status */
            status: string;
        };
        /** TimelineContentionOut */
        TimelineContentionOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Overlaps */
            overlaps: components["schemas"]["TimelineOverlapOut"][];
            /** Run Id */
            run_id: string;
            /**
             * Total
             * @description 겹친 시도 수입니다. `overlaps` 는 앞 30건만입니다
             */
            total: number;
        };
        /**
         * TimelineDocumentOut
         * @description 문서 하나의 전 단계. 구간은 그 문서의 모든 시도에 대한 합입니다.
         */
        TimelineDocumentOut: {
            /** Chunk Count */
            chunk_count: number | null;
            /** Doc Id */
            doc_id: string;
            /** Doc Name */
            doc_name: string | null;
            /**
             * Elapsed Ms
             * @description 첫 준비 ~ 마지막 끝입니다
             */
            elapsed_ms: number | null;
            /** Failed Attempts */
            failed_attempts: number;
            /**
             * Failed Ms
             * @description 실패 · 취소 시도가 컴포넌트에 가 있던 시간입니다
             */
            failed_ms: number | null;
            /** File Size */
            file_size: number | null;
            /**
             * Inner Ms
             * @description 컴포넌트가 받은 뒤 첫 step 까지의 대기입니다
             */
            inner_ms: number | null;
            /**
             * Queue Ms
             * @description 보내기 전 대기입니다. 대기열 · 판 스냅샷 대기 · 재시도 백오프와, `reviewable` run 이면 검수 대기도 포함됩니다
             */
            queue_ms: number | null;
            /** Runs */
            runs: components["schemas"]["TimelineRunOut"][];
            /**
             * Steps Ms
             * @description 계보의 첫 step 시작 ~ 마지막 step 끝입니다
             */
            steps_ms: number | null;
            /**
             * Tail Ms
             * @description 마지막 step 뒤 콜백까지, 또는 step 시각이 없는 시도의 전체입니다
             */
            tail_ms: number | null;
        };
        /**
         * TimelineOverlapOut
         * @description 그 시도가 컴포넌트에 가 있던 동안 같은 모듈에 보내져 있던 다른 시도입니다.
         */
        TimelineOverlapOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Completed At */
            completed_at: string | null;
            /** Doc Name */
            doc_name: string | null;
            /** First Step At */
            first_step_at: string | null;
            /** Job Id */
            job_id: number;
            /** Last Step At */
            last_step_at: string | null;
            /** Run Id */
            run_id: string;
            /** Sent At */
            sent_at: string | null;
            /** Status */
            status: string;
        };
        /** TimelineRunOut */
        TimelineRunOut: {
            /** Attempts */
            attempts: components["schemas"]["TimelineAttemptOut"][];
            /** Component Nm */
            component_nm: string;
            /**
             * Lane
             * @description 사슬의 칸이면 `stage_id`, 사슬 밖이면 모듈 이름(`policy_snapshot` 등)입니다
             */
            lane: string;
            /** Module Nm */
            module_nm: string;
            /**
             * Reviewable
             * @description STANDBY(검수 대기)로 열렸을 수 있는 run 입니다. 승인 시각이 기록되지 않아 `queue_ms` 에 검수 대기가 섞였을 수 있습니다
             */
            reviewable: boolean;
            /** Run Id */
            run_id: string;
        };
        /**
         * TimelineSegmentsOut
         * @description 시도의 구간 길이(ms). 해당 없는 구간은 `null` 입니다 (`stages/timeline.py`).
         */
        TimelineSegmentsOut: {
            /**
             * Failed Ms
             * @description 실패 · 취소 시도가 컴포넌트에 가 있던 시간입니다
             */
            failed_ms: number | null;
            /**
             * Inner Ms
             * @description 컴포넌트가 받은 뒤 첫 step 까지의 대기입니다
             */
            inner_ms: number | null;
            /**
             * Queue Ms
             * @description 보내기 전 대기입니다. 대기열 · 판 스냅샷 대기 · 재시도 백오프와, `reviewable` run 이면 검수 대기도 포함됩니다
             */
            queue_ms: number | null;
            /**
             * Steps Ms
             * @description 계보의 첫 step 시작 ~ 마지막 step 끝입니다
             */
            steps_ms: number | null;
            /**
             * Tail Ms
             * @description 마지막 step 뒤 콜백까지, 또는 step 시각이 없는 시도의 전체입니다
             */
            tail_ms: number | null;
        };
        /** TimelineStepOut */
        TimelineStepOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Count */
            count: number;
            /** Ended At */
            ended_at: string | null;
            /** Lane */
            lane: string;
            /**
             * Models
             * @description 계보에 적힌 모델 이름입니다. 미기록이면 빈 목록입니다
             */
            models: string[];
            /** Run Id */
            run_id: string;
            /** Started At */
            started_at: string | null;
            /** Step */
            step: string;
            /** Sum Ms */
            sum_ms: number;
            /**
             * Wall Ms
             * @description 같은 step 실행 구간의 합집합입니다. `sum_ms / wall_ms` 가 평균 동시 수입니다
             */
            wall_ms: number | null;
        };
        /** TimingDocumentOut */
        TimingDocumentOut: {
            /**
             * Doc Id
             * @description 문서(수집 run) 번호입니다
             */
            doc_id: string;
            /** Doc Name */
            doc_name: string | null;
            /**
             * Ended At
             * @description 그 문서 run 들의 마지막 끝입니다
             */
            ended_at: string | null;
            /** Failed Attempts */
            failed_attempts: number;
            /** File Size */
            file_size: number | null;
            /** Job Id */
            job_id: number;
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /**
             * Started At
             * @description 그 문서 run 들의 첫 전송입니다
             */
            started_at: string | null;
            /** Status */
            status: string;
            /** Title */
            title: string;
        };
        /** TimingDocumentsOut */
        TimingDocumentsOut: {
            /**
             * Documents
             * @description 문서 이름 · 작업 번호 역순입니다
             */
            documents: components["schemas"]["TimingDocumentOut"][];
            /**
             * Truncated
             * @description 한도에서 잘렸으면 참입니다. 검색어로 좁힙니다
             */
            truncated: boolean;
        };
        /** TimingJobOut */
        TimingJobOut: {
            /** Chunk Count */
            chunk_count?: number | null;
            /**
             * Completed At
             * Format: date-time
             * @description 기간 안에서 마지막으로 끝난 단계 시도의 시각입니다
             */
            completed_at: string;
            /**
             * Failed File Count
             * @default 0
             */
            failed_file_count: number;
            /**
             * File Count
             * @default 0
             */
            file_count: number;
            /** Job Id */
            job_id: number;
            /** Parameters */
            parameters?: {
                [key: string]: unknown;
            };
            /** Processing Ms */
            processing_ms?: number | null;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            /** Status */
            status: string;
            /** Title */
            title: string;
        };
        /** TimingJobsOut */
        TimingJobsOut: {
            /** Jobs */
            jobs: components["schemas"]["TimingJobOut"][];
        };
        /** TimingPointOut */
        TimingPointOut: {
            /** Attempt Seq */
            attempt_seq: number;
            /** Chunk Length */
            chunk_length?: number | null;
            /** Chunk No */
            chunk_no: number | null;
            /** Chunk Retry Count */
            chunk_retry_count?: number | null;
            /**
             * Concurrent Count
             * @description 이 step 이 실행되는 동안 같은 단계에서 동시에 처리 중이던 단위의 최대 수(자신 포함)입니다. 단위는 의미 분석이 Chunk, 나머지가 문서(run)이고 다른 Job 도 셉니다. 계보에 시각이 없으면 `null` 입니다
             */
            concurrent_count?: number | null;
            /**
             * Doc Id
             * @description 문서의 수집 run 입니다. Job 단위인 `relation` 은 빈 문자열입니다
             */
            doc_id: string;
            /** Doc Name */
            doc_name: string | null;
            /** Duration Ms */
            duration_ms: number;
            /**
             * Ended At
             * @description 계보의 step 종료 시각입니다. 없으면 `null` 입니다
             */
            ended_at: string | null;
            /** File Length */
            file_length?: number | null;
            /**
             * File Size
             * @description 원본 파일 바이트 수입니다. 수집 run 이 보고한 값이고 없으면 `null` 입니다
             */
            file_size?: number | null;
            /** Job Id */
            job_id: number;
            /** Models */
            models: string;
            /** Run Id */
            run_id: string;
            /** Section Id */
            section_id: string | null;
            /** Section Piece */
            section_piece: number | null;
            /**
             * Stage
             * @description `ingest` · `extract`(문서 단위), `semantic`(Chunk 단위), `relation`(Job 단위) 중 하나입니다
             */
            stage: string;
            /**
             * Started At
             * @description 계보의 step 시작 시각입니다. 없으면 `null` 입니다
             */
            started_at: string | null;
            /** Step */
            step: string;
            /**
             * Step Seq
             * @description 계보에 적힌 step 순서입니다. 실행 순서 정렬 기준입니다
             */
            step_seq: number;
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
    gd_group_jobs_gd_groups__gdb_job_id__jobs_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description GDB `job_id`. 32자 hex */
                gdb_job_id: string;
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
                    "application/json": components["schemas"]["GdGroupJobsOut"];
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
            /** @description `destination_connection_id` 가 destination 으로 등록된 커넥션이 아니다 */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 모르는 `scan_ids`, 모르는 `destination_connection_id`, 또는 모르는 `supersedes_job_id` */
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
    cancel_job_jobs__job_id__cancel_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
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
                    "application/json": components["schemas"]["CancelOut"];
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
            /** @description 진행 중이 아니다 */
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
    read_job_errors_jobs__job_id__errors_get: {
        parameters: {
            query?: {
                /** @description 파일명 부분일치. 대소문자를 구분하지 않습니다 */
                file_name?: string;
                /** @description 1부터 셉니다 */
                page?: number;
                /** @description Run ID 정확 일치. 없으면 전체 run */
                run_id?: string;
                /** @description 한 쪽에 담을 건수 */
                size?: number;
                /** @description 화면 칸 이름. 콤마로 여럿을 줍니다 (`ingest,extract`). 없으면 전체 단계 */
                stage_id?: string;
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
                    "application/json": components["schemas"]["JobErrorsOut"];
                };
            };
            /** @description 존재하지 않는 job 입니다 */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 모르는 stage_id */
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
    hold_job_jobs__job_id__holds_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["HoldIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HoldsOut"];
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
            /** @description `RUNNING` 이 아니다 — 보류할 큐가 없다 */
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
    release_job_jobs__job_id__holds__stage_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 풀 화면 칸. `all` 이면 Job 전체 보류 «만» 푼다 — 단계 보류는 남는다 */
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
                    "application/json": components["schemas"]["HoldsOut"];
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
    read_job_lineage_documents_jobs__job_id__lineage_documents_get: {
        parameters: {
            query?: {
                /** @description 그 컴포넌트의 run 이 사슬에 «있는» 문서만 (`ardp-extractor` 등). 사슬 자체는 자르지 않는다 — 앞뒤가 그 run 이 먹고 낳은 것이다 */
                component?: string;
                /** @description `component` 와 같이 쓴다 (`semantic_analysis` 등) */
                module?: string;
                /** @description 1부터 센다 */
                page?: number;
                /** @description `source_path` 부분일치. 대소문자를 안 가린다. **여러 건이면 여러 건을 그대로 낸다** — 여기서 하나를 «고르지» 않는다. 하나로 정하는 것은 `run_id` 다 */
                q?: string;
                /** @description 문서 하나로 좁힌다 — 목록의 `source_id`(뿌리 = 1단계 run 의 `run_id`)를 그대로 준다. 이 Job 의 1단계 run 이 아니면 404 */
                run_id?: string;
                /** @description 한 쪽의 문서 수 */
                size?: number;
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
            /** @description 모르는 job · 표에 없는 컴포넌트 · 모르는 run_id */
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
    read_job_outputs_jobs__job_id__outputs_get: {
        parameters: {
            query?: {
                /** @description 1부터 셉니다 */
                page?: number;
                /** @description `input_name` 부분일치. 대소문자를 구분하지 않습니다 */
                q?: string;
                /** @description 한 쪽에 담을 건수 */
                size?: number;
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
                    "application/json": components["schemas"]["JobOutputsOut"];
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
    set_priority_jobs__job_id__priority_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PriorityIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PriorityOut"];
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
            /** @description 끝난 Job — 바꿔도 아무 일도 안 일어난다 */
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
    rerun_job_jobs__job_id__rerun_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description 다시 만들 «옛» Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["RerunIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RerunOut"];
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
            /** @description 끝나지 않은 Job · 목적지 사본이 없다 · 다시 돌릴 대상이 없다 */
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
    read_run_download_jobs__job_id__runs__run_id__download_get: {
        parameters: {
            query: {
                /** @description run 폴더 기준 상대 경로입니다. 하위 경로(`assets/x.png`)는 허용하고 `..` 은 거절합니다 */
                filename: string;
            };
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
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
                    "application/json": components["schemas"]["DownloadUrlOut"];
                };
            };
            /** @description run 폴더를 벗어나는 filename */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 모르는 job · 그 job 에 없는 run · 모르는 run · 그 run 에 없는 파일 */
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
            /** @description `ARDP_S3_PRESIGNED_URL_HOST` 가 없다 */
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
    approve_stage_jobs__job_id__steps__stage_id__approve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름 */
                stage_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ReviewIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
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
            /** @description 그 칸에 검수 대기(STANDBY) run 이 없다 · 앞 칸 재수행이 진행 중이다 · `run_ids` 에 그 칸의 검수 대기가 아닌 run 이 섞였다 */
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
    reject_stage_jobs__job_id__steps__stage_id__reject_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름 */
                stage_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ReviewIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewOut"];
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
            /** @description 그 칸에 검수 대기(STANDBY) run 이 없다 · `run_ids` 에 그 칸의 검수 대기가 아닌 run 이 섞였다 */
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
    retry_stage_jobs__job_id__steps__stage_id__retry_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름 */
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
                    "application/json": components["schemas"]["RetryOut"];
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
            /** @description `DRAFT` · `CANCELED` Job 이다 — 시작은 `POST /jobs/{job_id}/start` */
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
    set_review_jobs__job_id__steps__stage_id__review_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름. `extract` · `semantic` · `relation` · `package` 중 하나 */
                stage_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StandbyIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewSetOut"];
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
            /** @description 검토를 걸 수 없는 칸(`ingest`) */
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
    set_standby_jobs__job_id__steps__stage_id__standby_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description Job 번호 */
                job_id: number;
                /** @description 화면 칸 이름 */
                stage_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StandbyIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["StandbyOut"];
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
            /** @description pass 칸인데 채택할 기존 결과가 없는 문서가 있다 */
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
    rerun_range_jobs__job_id__steps_rerun_range_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
            path: {
                /** @description Job 번호 */
                job_id: number;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["RerunRangeIn"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RerunRangeOut"];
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
            /** @description 등록만 된 Job · 실행 중 · 검수 대기 칸에 닿는 범위 · 이전 결과 없음 · 패스할 결과 없음 · 목적지 없음 */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 모르는 칸이거나 from 이 to 보다 뒤 */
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
    read_component_kpis_kpis_components_get: {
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
                    "application/json": components["schemas"]["ComponentKpisOut"];
                };
            };
        };
    };
    read_job_kpis_kpis_jobs_get: {
        parameters: {
            query?: {
                /** @description 오늘을 포함해 며칠을 볼지 */
                days?: number;
                /** @description 날짜를 끊는 시간대(IANA 이름, 예: `Asia/Seoul`). 화면을 보는 사람의 하루 */
                tz?: string;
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
                    "application/json": components["schemas"]["JobKpisOut"];
                };
            };
            /** @description 모르는 시간대 */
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
    read_document_timeline_kpis_jobs__job_id__documents__doc_id__timeline_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description 문서(수집 run) 번호 */
                doc_id: string;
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
                    "application/json": components["schemas"]["DocumentTimelineOut"];
                };
            };
            /** @description 모르는 job 또는 문서 */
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
    read_job_timeline_kpis_jobs__job_id__timeline_get: {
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
                    "application/json": components["schemas"]["JobTimelineOut"];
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
    read_job_timings_kpis_step_timings_get: {
        parameters: {
            query: {
                /** @description 이 문서(수집 run)의 `points` 만 냅니다. 단계 시간은 그대로입니다 */
                doc_id?: string | null;
                include_points?: boolean;
                job_ids: number[];
                limit?: number;
                offset?: number;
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
                    "application/json": components["schemas"]["JobTimingsOut"];
                };
            };
            /** @description Job 번호가 없거나 잘못됨 */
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
    read_timing_documents_kpis_step_timings_documents_get: {
        parameters: {
            query?: {
                /** @description 시작일(포함, 한국 시간) */
                date_from?: string | null;
                /** @description 종료일(미포함, 한국 시간) */
                date_to?: string | null;
                limit?: number;
                /** @description 문서 이름 부분 일치 */
                q?: string | null;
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
                    "application/json": components["schemas"]["TimingDocumentsOut"];
                };
            };
            /** @description 잘못된 기간 */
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
    read_timing_jobs_kpis_step_timings_jobs_get: {
        parameters: {
            query?: {
                /** @description 시작일(포함, 한국 시간) */
                date_from?: string | null;
                /** @description 종료일(미포함, 한국 시간) */
                date_to?: string | null;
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
                    "application/json": components["schemas"]["TimingJobsOut"];
                };
            };
            /** @description 잘못된 기간 */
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
    read_queues_queues_get: {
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
                    "application/json": components["schemas"]["QueuesOut"];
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
    cancel_run_runs__run_id__cancel_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
            path: {
                /** @description run 번호 */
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
                    "application/json": components["schemas"]["RunCancelOut"];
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
            /** @description 열린 run 이 아니다 · Job 이 진행 중이 아니다 · Job 당 1건인 단계의 run 이다 */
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
    retry_run_runs__run_id__retry_post: {
        parameters: {
            query?: never;
            header?: {
                "X-Ardp-User"?: string | null;
            };
            path: {
                /** @description run 번호 */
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
                    "application/json": components["schemas"]["RunRetryOut"];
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
            /** @description `FAILED` · `ABORTED` 가 아니다 · 접은 시도를 컴포넌트가 아직 처리 중이다 · `DRAFT` · `CANCELED` Job 이다 · Job 당 1건인 단계의 run 이다 */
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
    read_storage_download_storage_download_get: {
        parameters: {
            query: {
                /** @description 객체의 완전한 S3 URI 입니다. 버킷은 제한하지 않습니다 */
                uri: string;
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
                    "application/json": components["schemas"]["DownloadUrlOut"];
                };
            };
            /** @description s3:// 가 아니거나 버킷 · 키가 비었거나 `..` 를 포함한 uri */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorOut"];
                };
            };
            /** @description 그 위치에 객체가 없다 */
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
            /** @description `ARDP_S3_PRESIGNED_URL_HOST` 가 없다 */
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
}
