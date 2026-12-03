export interface paths {
    "/api/v1/governance/candidates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 후보 검토 목록
         * @description AGENT 제안을 통합 조회한다. 상태별 건수는 같은 유형·검색·도메인 조건으로 집계한다.
         */
        get: operations["list_candidates_candidates_get"];
        put?: never;
        /**
         * 후보 제안 묶음 등록
         * @description terms·expressions·rules를 포함한 제안 JSON 전체를 한 번에 처리합니다.
         *
         *     - 모든 신규 항목은 CANDIDATE·AGENT이며 batch_id가 source_ref와 근거의 run_id입니다.
         *     - 같은 묶음의 새 용어는 key로 참조합니다. 이미 있는 항목은 skipped로 처리합니다.
         *     - 거부가 하나라도 있으면 전체 롤백하고 HTTP 400과 항목별 사유를 반환합니다.
         *     - 성공과 dry_run은 HTTP 200입니다. applied=false이면 created 결과도 저장되지 않습니다.
         *     - 요청 형식·근거·묶음 내부 참조 검증 실패는 HTTP 422입니다.
         */
        post: operations["propose_candidates_candidates_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/candidates/{candidate_type}/{subject_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 후보 상세와 발견 근거
         * @description 발견 근거를 5건씩 반환한다. 승인·반려는 기존 유형별 상태 전환 API를 사용한다.
         */
        get: operations["get_candidate_candidates__candidate_type___subject_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/domains": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 도메인 목록
         * @description 화면의 Domain 필터가 조회하는 코드표입니다. 사용 중인 도메인만 반환합니다.
         */
        get: operations["list_domains_domains_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/expression-types": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 표현 유형 목록
         * @description 표현 등록 화면의 유형 드롭다운이 조회하는 코드표입니다.
         */
        get: operations["list_expression_types_expression_types_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/expressions/{expression_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** 변형표현 삭제 */
        delete: operations["delete_expression_expressions__expression_id__delete"];
        options?: never;
        head?: never;
        /**
         * 변형표현 수정
         * @description 전달된 필드만 수정합니다.
         */
        patch: operations["update_expression_expressions__expression_id__patch"];
        trace?: never;
    };
    "/api/v1/governance/expressions/{expression_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 변형표현 상태 전환
         * @description 표현을 활성화하거나 비활성화합니다.
         *
         *     오탐이 발생하는 표현의 비활성화 사유를 보존하려면 `INACTIVE` 로 둡니다.
         */
        post: operations["change_expression_status_expressions__expression_id__status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Groups
         * @description GD 그룹 목록을 최근 생성 순으로 반환합니다.
         *
         *     `status` 미지정 시 `DELETED` 를 제외합니다. 작업 옵션은 `status=READY` 로 조회합니다.
         */
        get: operations["list_groups_gd_groups_get"];
        put?: never;
        /**
         * Create Group
         * @description GD 그룹을 만들고 업로드 위치를 정합니다.
         *
         *     `input_uri` 는 `s3://{ARDP_S3_BUCKET}/{ARDP_GD_UPLOAD_ROOT}/{yyyyMMddHHmmss}_{id}`
         *     입니다. 이어서 `POST /gd_groups/{id}/files` 로 파일을 올리고 `POST /gd_groups/{id}/start`
         *     로 빌드를 시작합니다. 생성 중인 그룹이 있으면 409 입니다.
         */
        post: operations["create_group_gd_groups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Group
         * @description GD 그룹의 저장된 상태를 반환합니다. GDB 를 직접 조회하지 않습니다.
         */
        get: operations["get_group_gd_groups__group_id__get"];
        put?: never;
        post?: never;
        /**
         * Delete Group
         * @description GD 그룹의 데이터를 삭제합니다.
         *
         *     `READY` · `FAILED` · `DELETING` 만 가능합니다. 다른 그룹이 생성 중이면 409 입니다.
         *     이 그룹을 쓰는 작업이 있으면 409 와 함께 `detail.jobs` 로 작업 목록을 반환하고 원래
         *     상태로 복원합니다. 참조 조회나 Lance 삭제가 실패하면 502 입니다. Lance 삭제 실패 시
         *     `DELETING` 으로 남으며 다시 요청하면 남은 행을 지웁니다.
         */
        delete: operations["delete_group_gd_groups__group_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Group
         * @description 생성 중인 GD 그룹의 GDB 빌드 취소를 요청합니다.
         *
         *     `CREATING` 이고 `gdb_job_id` 가 있을 때만 가능하며, 아니면 409 입니다. GDB 가 요청을
         *     받으면 `CANCELLING` 이 되고, GDB 가 `cancelled` 를 알리면 `FAILED` 가 됩니다. 그 사이
         *     빌드가 먼저 끝나면 `READY` 입니다. `CANCELLING` 동안에도 생성 슬롯은 점유합니다.
         */
        post: operations["cancel_group_gd_groups__group_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}/files": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Group Files
         * @description 그룹의 `input_uri` 밑에 올린 문서 목록을 이름 순으로 반환합니다.
         *
         *     `name` 은 `input_uri` 기준 상대 키로, `report.json` 의 문서 `name` 과 같습니다.
         *     S3 를 읽지 못하면 502 입니다.
         */
        get: operations["list_group_files_gd_groups__group_id__files_get"];
        put?: never;
        /**
         * Upload File
         * @description 요청 본문을 파일 하나로 그룹의 `input_uri` 밑에 저장합니다.
         *
         *     빌드를 시작하기 전의 `CREATING` 그룹만 받습니다. 같은 이름이 이미 있으면 409,
         *     허용 확장자가 아니거나 비어 있으면 400, 최대 크기를 넘으면 413 입니다. 허용 확장자와
         *     최대 크기는 `GET /gd_groups/upload_rules` 로 조회합니다.
         */
        post: operations["upload_file_gd_groups__group_id__files_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}/rebuild": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Rebuild Group
         * @description `FAILED` 그룹을 기존 업로드 파일로 다시 생성합니다.
         *
         *     이전 빌드의 Lance 행을 먼저 지웁니다. 지우지 못하면 `FAILED` 로 남고 502 입니다.
         *     다른 그룹이 생성 중이면 409 입니다.
         */
        post: operations["rebuild_group_gd_groups__group_id__rebuild_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}/report": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Report
         * @description GDB 가 남긴 `report.json` 내용을 반환합니다.
         *
         *     `report_uri` 가 아직 없으면 404 입니다. 경로는 GDB 상태 응답의 값을 그대로 씁니다.
         */
        get: operations["get_report_gd_groups__group_id__report_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Group
         * @description 올린 파일로 GDB 빌드를 요청합니다.
         *
         *     파일이 없거나 이미 빌드를 요청했으면 409 입니다. GDB 요청이 실패하면 그룹은
         *     `FAILED` 로 남고 502 를 반환합니다.
         */
        post: operations["start_group_gd_groups__group_id__start_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/{group_id}/tables/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Group Rows
         * @description 이 GD 그룹(GDB 빌드 `job_id`)이 만든 Lance 표의 행을 쪽 단위로 반환합니다.
         *
         *     빌드를 시작하지 않아 `job_id` 가 없거나, 표에 `job_id` 컬럼이 없으면 409 입니다.
         *     표 이름은 `GET /gd_tables` 로 조회합니다.
         */
        get: operations["group_rows_gd_groups__group_id__tables__name__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_groups/upload_rules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Upload Rules
         * @description 업로드 허용 확장자(`.md` 형식)와 파일당 최대 크기(바이트)를 반환합니다.
         */
        get: operations["get_upload_rules_gd_groups_upload_rules_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_tables": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Tables
         * @description GD LanceDB 의 표 이름과 저장 경로를 반환합니다.
         */
        get: operations["list_tables_gd_tables_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/gd_tables/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Rows
         * @description 모든 GD 그룹을 합친 Lance 표의 행을 쪽 단위로 반환합니다.
         *
         *     `q` 는 표마다 정한 내용 컬럼을 표 전체에서 찾습니다(대소문자 무시).
         *     그룹 하나의 행은 `GET /gd_groups/{id}/tables/{name}` 으로 조회합니다.
         */
        get: operations["rows_gd_tables__name__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 헬스 체크
         * @description 프로세스 생존 여부를 응답합니다.
         *
         *     Postgres 등 의존 자원의 상태는 확인하지 않고 프로세스 생존만 응답합니다.
         *     여기서 DB 연결까지 확인하면 DB가 일시적으로 끊기는 순간 정상 동작 중인
         *     프로세스가 재시작 대상으로 오인됩니다. 의존 자원을 항목별로 확인하려면
         *     `python -m src doctor` 를 사용합니다.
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
    "/api/v1/governance/origins": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 출처 목록
         * @description 목록의 출처 필터가 조회하는 코드표입니다.
         */
        get: operations["list_origins_origins_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/relations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 거버넌스 관계 탐색
         * @description 실제 저장된 참조 관계만 반환합니다. 전체 관계망이나 정책 스냅샷은 아닙니다.
         *
         *     - 기본 조회는 등록된 용어·표현·규칙에서 시작합니다.
         *     - 검토 대기(`CANDIDATE`) 객체는 승인 전 제안이므로 포함하지 않습니다.
         *       `focus`로 지정하면 404, `status=CANDIDATE`는 빈 결과입니다.
         *     - `q`는 이름·설명·식별자를 검색하고, `focus`는 해당 객체의 이웃을 탐색합니다.
         *       둘 다 전달하면 `focus`가 우선합니다. 없는 객체는 404입니다.
         *     - `domain_cd`는 하위 도메인까지, `status`는 반복해서 지정할 수 있습니다.
         *       필터는 검색 결과와 이웃에 적용합니다. 명시한 중심 객체와 상위 참조 객체는
         *       필터 밖이어도 연결 맥락을 위해 포함될 수 있습니다.
         *     - `limit`은 상위 객체를 포함한 노드 수의 상한입니다. `truncated=true`이면 검색이나
         *       연결 범위 일부가 생략되었으므로 중심 객체나 필터로 범위를 좁혀야 합니다.
         */
        get: operations["get_relations_relations_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rule-policies": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 규칙 정책 분류 목록
         * @description 목록의 정책 분류 필터가 조회하는 코드표입니다.
         */
        get: operations["list_rule_policies_rule_policies_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rule-types": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 규칙 유형 목록
         * @description 목록의 유형 필터가 조회하는 코드표입니다.
         *
         *     `pattern` 을 읽는 법을 이 값이 정합니다.
         */
        get: operations["list_rule_types_rule_types_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 규칙 목록 조회
         * @description 규칙 목록을 페이지 단위로 조회합니다.
         *
         *     - `q` 는 규칙명·설명과 대상 용어명을 함께 검색합니다.
         *     - `status` 는 반복해서 줄 수 있습니다. 검토 대기 목록은 `status=CANDIDATE` 입니다.
         *       생략하면 상태를 거르지 않습니다.
         *     - 정렬은 최근 수정순으로 고정이며 바꿀 수 없습니다.
         *     - 대상 용어의 이름과 상태가 각 행에 함께 담깁니다.
         *     - `domain_cd`를 지정하면 해당 도메인과 코드 규칙으로 계산한 하위 도메인에
         *       속한 규칙까지 포함합니다. 생략하면 도메인을 거르지 않습니다.
         */
        get: operations["list_rules_rules_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rules/{rule_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 규칙 상세 조회
         * @description 규칙 하나와 대상 용어 정보를 조회합니다.
         *
         *     발견 근거와 변경 이력은 담기지 않습니다. 각각 `/rules/{rule_id}/evidences` 와
         *     `/rules/{rule_id}/history` 로 조회합니다. 없는 규칙이면 404를 반환합니다.
         */
        get: operations["get_rule_rules__rule_id__get"];
        put?: never;
        post?: never;
        /**
         * 규칙 삭제
         * @description 규칙과 연결된 발견 근거를 함께 삭제합니다.
         *
         *     `ACTIVE` 규칙은 삭제할 수 없습니다. 먼저 비활성화해야 하며, 직접 요청하면 409를
         *     반환합니다. 다른 기록이 참조하는 경우도 409입니다. 없는 규칙이면 404입니다.
         */
        delete: operations["delete_rule_rules__rule_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rules/{rule_id}/evidences": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 규칙 발견 근거 조회
         * @description 왜 이 규칙이 제안됐는지의 근거를 조회합니다.
         *
         *     `AGENT` 출처 규칙에는 근거가 붙습니다. 사람이 등록한 규칙은 빈 목록입니다.
         */
        get: operations["rule_evidences_rules__rule_id__evidences_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rules/{rule_id}/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 규칙 변경 이력
         * @description 규칙의 변경 이력을 최신순으로 조회합니다.
         *
         *     규칙 마스터의 변경만 담습니다. 발견 근거의 변경은 합치지 않습니다.
         */
        get: operations["rule_history_rules__rule_id__history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/rules/{rule_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 규칙 상태 전환
         * @description 상태를 전환하고 검토 의견을 저장합니다.
         *
         *     허용되는 전환은 승인(`CANDIDATE`→`ACTIVE`), 반려(`CANDIDATE`→`REJECTED`),
         *     비활성화(`ACTIVE`→`INACTIVE`), 활성화(`INACTIVE`→`ACTIVE`),
         *     재승인(`REJECTED`→`ACTIVE`) 입니다. `CANDIDATE` 로는 되돌릴 수 없습니다.
         *
         *     반려와 비활성화는 `review_comment` 가 필수이며 공백만 있는 값은 400을
         *     반환합니다. 그 밖의 허용되지 않는 전환도 400입니다.
         *
         *     이미 그 상태면 아무것도 바꾸지 않고 현재 값을 반환합니다. 검토자와 검토 시각은
         *     서버가 기록합니다. 없는 규칙이면 404를 반환합니다.
         */
        post: operations["change_rule_status_rules__rule_id__status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/terms": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 표준용어 목록 조회
         * @description 표준용어 목록을 페이지 단위로 조회합니다.
         *
         *     - `q` 는 용어명·설명과 변형표현을 함께 검색합니다. 표현이 매칭되면 해당 표현이
         *       `matched_expressions` 에 담겨, 목록에서 매칭 근거를 확인할 수 있습니다.
         *     - `status` 는 반복해서 줄 수 있습니다. 검토 대기 목록은 `status=CANDIDATE` 입니다.
         *       생략하면 상태를 거르지 않습니다.
         *     - `sort` 는 `term_nm` · `domain_cd` · `updated_at` · `status` 를 받습니다.
         *     - `domain_cd`를 지정하면 해당 도메인과 코드 규칙으로 계산한 하위 도메인에
         *       속한 용어까지 포함합니다. 생략하면 도메인을 거르지 않습니다.
         */
        get: operations["list_terms_terms_get"];
        put?: never;
        /**
         * 표준용어 등록
         * @description 표준용어를 등록합니다.
         *
         *     등록된 용어는 `origin=LEGACY` · `status=ACTIVE` 입니다. 같은 도메인에 같은
         *     용어명이 있으면 409를 반환합니다. 도메인이 다르면 같은 이름이라도 다른
         *     용어이므로 허용됩니다.
         */
        post: operations["create_term_terms_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/terms/{term_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 표준용어 상세 조회
         * @description 표준용어 하나와 그 변형표현 목록을 조회합니다.
         */
        get: operations["get_term_terms__term_id__get"];
        put?: never;
        post?: never;
        /**
         * 표준용어 삭제
         * @description 표준용어와 소속 변형표현을 함께 삭제합니다.
         *
         *     `ACTIVE` 용어는 삭제할 수 없습니다. 먼저 비활성화해야 하며, 직접 요청하면 409를
         *     반환합니다. 다른 용어나 규칙이 참조하는 경우도 409입니다. 없는 용어면 404입니다.
         */
        delete: operations["delete_term_terms__term_id__delete"];
        options?: never;
        head?: never;
        /**
         * 표준용어 수정
         * @description 전달된 필드만 수정합니다.
         *
         *     `domain_cd` 는 변경할 수 없습니다. 도메인이 용어 신원의 일부라 도메인 이동은
         *     다른 용어가 되는 것과 같기 때문입니다.
         */
        patch: operations["update_term_terms__term_id__patch"];
        trace?: never;
    };
    "/api/v1/governance/terms/{term_id}/expressions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 변형표현 추가
         * @description 표준용어에 변형표현을 추가합니다.
         *
         *     같은 용어에 같은 표현이 있으면 409를 반환합니다.
         */
        post: operations["add_expression_terms__term_id__expressions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/terms/{term_id}/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 용어 변경 이력
         * @description 용어와 소속 표현의 이력을 최신순으로 조회한다. 삭제된 표현도 포함한다.
         */
        get: operations["term_history_terms__term_id__history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/terms/{term_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 표준용어 상태 전환
         * @description 상태를 전환합니다. `ACTIVE` · `INACTIVE` · `REJECTED` 중 하나입니다.
         *
         *     용어를 보존하면서 사용 여부를 변경합니다. `CANDIDATE` 로는 전환할 수 없습니다. 후보는
         *     Domain Agent 가 발견 시 생성하는 상태입니다.
         */
        post: operations["change_term_status_terms__term_id__status_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/v1/policy_snapshot/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 판 스냅샷(gov.json) 쓰기
         * @description 봉인된 판 하나를 `output_uri` 밑 `gov.json` 으로 쓰고 결과를 콜백으로 보냅니다.
         */
        post: operations["execute_v1_policy_snapshot_execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/v1/proposal_import/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 제안 가져오기 — candidates.json 을 후보로 등록
         * @description 문서마다 `candidates.json` 을 후보로 등록하고 결과를 콜백으로 보냅니다.
         */
        post: operations["execute_v1_proposal_import_execute_post"];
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
        /** AcceptedOut */
        AcceptedOut: {
            /**
             * Accepted
             * @default true
             */
            accepted: boolean;
            /** Component Version */
            component_version: string;
        };
        /** CandidateDetail */
        CandidateDetail: {
            /**
             * Candidate Type
             * @enum {string}
             */
            candidate_type: "TERM" | "EXPRESSION" | "RULE";
            /** Confidence */
            confidence: number | null;
            /** Description */
            description: string | null;
            /** Discovered Text */
            discovered_text: string;
            /** Domain Cd */
            domain_cd: string;
            /** Evidence Count */
            evidence_count: number;
            /** Evidence Page */
            evidence_page: number;
            /** Evidences */
            evidences: components["schemas"]["CandidateEvidence"][];
            /** Expression Type */
            expression_type: string | null;
            /** Job Ids */
            job_ids: string[];
            /** Pattern */
            pattern: string | null;
            /** Proposal Detail */
            proposal_detail: string | null;
            /**
             * Proposed At
             * @description 최초 INSERT 이력 시각. 이력이 없으면 null
             */
            proposed_at: string | null;
            /** Review Comment */
            review_comment: string | null;
            /** Reviewed At */
            reviewed_at: string | null;
            /** Reviewed By */
            reviewed_by: string | null;
            /** Rule Policy */
            rule_policy: string | null;
            /** Rule Type */
            rule_type: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Subject Id */
            subject_id: number;
            /** Target Term Id */
            target_term_id: number | null;
            /** Target Term Nm */
            target_term_nm: string | null;
            /** Target Term Status */
            target_term_status: ("CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED") | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** CandidateEvidence */
        CandidateEvidence: {
            /** Evidence Id */
            evidence_id: number;
            /** Job Id */
            job_id: string | null;
            /** Ref Confidence */
            ref_confidence: number | null;
            /** Ref Id */
            ref_id: string;
            /** Ref Reason */
            ref_reason: string | null;
            /** Ref Type */
            ref_type: string;
            /** Run Id */
            run_id: string | null;
        };
        /**
         * CandidateImportReport
         * @description 전체 반영 여부와 항목별 결과. 거부·dry-run이면 created 항목도 저장되지 않는다.
         */
        CandidateImportReport: {
            /** Applied */
            applied: boolean;
            /** Batch Id */
            batch_id: string;
            /** Counts */
            counts: {
                [key: string]: {
                    [key: string]: number;
                };
            };
            /** Dry Run */
            dry_run: boolean;
            /** Outcomes */
            outcomes: components["schemas"]["Outcome"][];
            /** Warnings */
            warnings: string[];
        };
        /**
         * CandidateOut
         * @description Domain Agent 제안과 검토 결과. 신원은 유형과 subject_id의 조합이다.
         */
        CandidateOut: {
            /**
             * Candidate Type
             * @enum {string}
             */
            candidate_type: "TERM" | "EXPRESSION" | "RULE";
            /** Confidence */
            confidence: number | null;
            /** Discovered Text */
            discovered_text: string;
            /** Domain Cd */
            domain_cd: string;
            /** Evidence Count */
            evidence_count: number;
            /** Job Ids */
            job_ids: string[];
            /** Proposal Detail */
            proposal_detail: string | null;
            /**
             * Proposed At
             * @description 최초 INSERT 이력 시각. 이력이 없으면 null
             */
            proposed_at: string | null;
            /** Review Comment */
            review_comment: string | null;
            /** Reviewed At */
            reviewed_at: string | null;
            /** Reviewed By */
            reviewed_by: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Subject Id */
            subject_id: number;
            /** Target Term Id */
            target_term_id: number | null;
            /** Target Term Nm */
            target_term_nm: string | null;
            /** Target Term Status */
            target_term_status: ("CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED") | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** CandidatePage */
        CandidatePage: {
            /** Counts */
            counts: {
                [key: string]: number;
            };
            /**
             * Domain Cds
             * @description 모든 AGENT 후보의 도메인 선택지. 필터·페이지와 무관
             */
            domain_cds: string[];
            /** Items */
            items: components["schemas"]["CandidateOut"][];
            /**
             * Job Ids
             * @description 모든 AGENT 후보의 Job 선택지. 필터·페이지와 무관한 내림차순
             */
            job_ids: string[];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * CodeOut
         * @description 코드표 한 줄입니다. 화면의 드롭다운이 조회합니다.
         */
        CodeOut: {
            /** Code */
            code: string;
            /** Description */
            description: string;
        };
        /**
         * CreateGroup
         * @description GD 그룹 생성 요청.
         */
        CreateGroup: {
            /** Name */
            name: string;
        };
        /**
         * DomainOut
         * @description 도메인입니다. 표시용 이름을 별도로 갖습니다.
         */
        DomainOut: {
            /** Code */
            code: string;
            /** Description */
            description: string;
            /** Name */
            name: string;
            /**
             * Parent Cd
             * @description 코드 규칙으로 계산한 상위 도메인 코드(예: IND-A). 최상위는 null입니다.
             */
            parent_cd: string | null;
        };
        /**
         * EvidenceIn
         * @description 제안의 근거 한 줄입니다.
         *
         *     `ref_id` 를 읽는 법은 `ref_type` 이 정합니다. `doc` 이면 완전한 URI 입니다
         *     (`s3://…`) — 조립해야 아는 위치는 과거 행이 어디였는지 잃기 때문입니다.
         */
        EvidenceIn: {
            /** Ref Confidence */
            ref_confidence?: number | null;
            /**
             * Ref Id
             * @description 그 종류에서 대상을 가리키는 식별자
             */
            ref_id: string;
            /**
             * Ref Reason
             * @description 왜 이것이 근거가 되는가
             */
            ref_reason?: string | null;
            /**
             * Ref Type
             * @description doc · block · section · page · chunk
             */
            ref_type: string;
        };
        /**
         * ExpressionCreate
         * @description 표현 등록 요청입니다. 출처는 LEGACY, 기본 상태는 ACTIVE입니다.
         */
        ExpressionCreate: {
            /** Expression */
            expression: string;
            /** Expression Type */
            expression_type: string;
            /**
             * Status
             * @default ACTIVE
             * @enum {string}
             */
            status: "ACTIVE" | "INACTIVE" | "REJECTED";
        };
        /**
         * ExpressionOut
         * @description 변형표현 한 줄입니다.
         */
        ExpressionOut: {
            /** Expression */
            expression: string;
            /** Expression Id */
            expression_id: number;
            /** Expression Type */
            expression_type: string;
            /**
             * Origin
             * @enum {string}
             */
            origin: "AGENT" | "EXPERT" | "LEGACY";
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Term Id */
            term_id: number;
        };
        /**
         * ExpressionProposal
         * @description 후보 변형표현 한 건.
         */
        ExpressionProposal: {
            /** Evidence */
            evidence: components["schemas"]["EvidenceIn"][];
            /** Expression */
            expression: string;
            /** Expression Type */
            expression_type: string;
            term: components["schemas"]["TermRef"];
        };
        /**
         * ExpressionUpdate
         * @description 표현 수정 요청입니다. 전달된 필드만 반영됩니다.
         */
        ExpressionUpdate: {
            /** Expression */
            expression?: string | null;
            /** Expression Type */
            expression_type?: string | null;
        };
        /**
         * HealthOut
         * @description `GET /health` 의 응답입니다.
         *
         *     세 필드는 모든 컴포넌트가 공통으로 응답합니다. 오케스트레이터가 이 셋만으로
         *     작업 전송 가능 여부를 판단하므로 이름 변경 불가.
         */
        HealthOut: {
            /**
             * Component
             * @description 계약이 사용하는 이름. 패키지 이름과 상이
             */
            component: string;
            /** Component Version */
            component_version: string;
            /**
             * Runs
             * @description 여는 실행 모듈(`POST /v1/{module}/execute`). 오케스트레이터가 보내기 전 본다
             */
            runs?: string[];
            /**
             * Status
             * @description 프로세스가 살아 있으면 `ok`
             */
            status: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * Outcome
         * @description 항목 하나의 처리 결과. `result` 는 `created` · `skipped` · `rejected` 중 하나.
         */
        Outcome: {
            /** Id */
            id?: number | null;
            /** Kind */
            kind: string;
            /** Label */
            label: string;
            /** Reason */
            reason?: string | null;
            /** Result */
            result: string;
        };
        /**
         * ProposalBatch
         * @description 제안 묶음 하나.
         *
         *     `batch_id` 는 근거의 `run_id` 와 후보의 `source_ref` 로 저장된다. 파이프라인 밖에서
         *     만든 묶음에는 실행이 없으므로 묶음 번호가 그 자리를 대신함.
         */
        ProposalBatch: {
            /** Base Policy Version */
            base_policy_version?: string | null;
            /**
             * Batch Id
             * Format: uuid
             */
            batch_id: string;
            /** Expressions */
            expressions?: components["schemas"]["ExpressionProposal"][];
            /** Format */
            format: string;
            /** Proposed By */
            proposed_by: string;
            /** Rules */
            rules?: components["schemas"]["RuleProposal"][];
            /** Terms */
            terms?: components["schemas"]["TermProposal"][];
        };
        /** RelationEdge */
        RelationEdge: {
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "domain_parent" | "domain_term" | "domain_rule" | "term_parent" | "term_expression" | "term_rule";
            /** Label */
            label: string;
            /** Source */
            source: string;
            /** Target */
            target: string;
        };
        /** RelationGraph */
        RelationGraph: {
            /**
             * Domain Cds
             * @description 탐색 대상 용어·규칙이 있는 도메인과 상위 도메인. 필터·탐색 범위·표시 한도와 무관
             */
            domain_cds?: string[];
            /** Edges */
            edges: components["schemas"]["RelationEdge"][];
            /** Focus Id */
            focus_id: string | null;
            /** Limit */
            limit: number;
            /** Nodes */
            nodes: components["schemas"]["RelationNode"][];
            /**
             * Truncated
             * @description 표시 한도로 생략한 검색 결과나 연결 객체가 있는지 여부
             */
            truncated: boolean;
        };
        /** RelationNode */
        RelationNode: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string | null;
            /** Entity Id */
            entity_id: string;
            /** Id */
            id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "domain" | "term" | "expression" | "rule";
            /** Label */
            label: string;
            /** Metadata */
            metadata: {
                [key: string]: string | null;
            };
            /** Origin */
            origin: string | null;
            /** Status */
            status: string | null;
        };
        /**
         * RuleChangeOut
         * @description 규칙의 변경 이력 한 건입니다. DB 트리거가 남긴 기록입니다.
         */
        RuleChangeOut: {
            /**
             * Action
             * @enum {string}
             */
            action: "INSERT" | "UPDATE" | "DELETE";
            /** After */
            after?: {
                [key: string]: unknown;
            } | null;
            /** Before */
            before?: {
                [key: string]: unknown;
            } | null;
            /** Change Id */
            change_id: number;
            /**
             * Changed At
             * Format: date-time
             */
            changed_at: string;
            /** Changed By */
            changed_by: string;
            /** Changed Columns */
            changed_columns?: string[] | null;
            /** Row Pk */
            row_pk: string;
            /** Table Nm */
            table_nm: string;
        };
        /**
         * RuleDetail
         * @description 상세입니다. 목록 필드에 출처 지목과 검토 정보가 추가됩니다.
         */
        RuleDetail: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /**
             * Origin
             * @enum {string}
             */
            origin: "AGENT" | "EXPERT" | "LEGACY";
            /** Pattern */
            pattern?: string | null;
            /** Review Comment */
            review_comment?: string | null;
            /** Reviewed At */
            reviewed_at?: string | null;
            /** Reviewed By */
            reviewed_by?: string | null;
            /** Rule Id */
            rule_id: number;
            /** Rule Nm */
            rule_nm: string;
            /** Rule Policy */
            rule_policy: string;
            /** Rule Type */
            rule_type: string;
            /** Source Ref */
            source_ref?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Term Id */
            term_id: number;
            /** Term Nm */
            term_nm: string;
            /**
             * Term Status
             * @enum {string}
             */
            term_status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Updated By */
            updated_by: string;
        };
        /**
         * RuleEvidenceOut
         * @description 발견 근거 한 건입니다. 왜 이 규칙이 제안됐는지의 답입니다.
         */
        RuleEvidenceOut: {
            /** Evidence Id */
            evidence_id: number;
            /** Ref Confidence */
            ref_confidence?: number | null;
            /** Ref Id */
            ref_id: string;
            /** Ref Reason */
            ref_reason?: string | null;
            /** Ref Type */
            ref_type: string;
            /** Rule Id */
            rule_id: number;
            /** Run Id */
            run_id?: string | null;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Updated By */
            updated_by: string;
        };
        /**
         * RuleEvidencePage
         * @description 발견 근거 한 페이지입니다.
         */
        RuleEvidencePage: {
            /** Items */
            items?: components["schemas"]["RuleEvidenceOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * RuleHistoryPage
         * @description 변경 이력 한 페이지입니다.
         */
        RuleHistoryPage: {
            /** Items */
            items?: components["schemas"]["RuleChangeOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * RuleOut
         * @description 목록 한 줄입니다.
         *
         *     대상 용어의 이름과 상태를 함께 담습니다. 행마다 용어를 다시 조회하지 않기
         *     위해서입니다.
         */
        RuleOut: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /**
             * Origin
             * @enum {string}
             */
            origin: "AGENT" | "EXPERT" | "LEGACY";
            /** Pattern */
            pattern?: string | null;
            /** Rule Id */
            rule_id: number;
            /** Rule Nm */
            rule_nm: string;
            /** Rule Policy */
            rule_policy: string;
            /** Rule Type */
            rule_type: string;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Term Id */
            term_id: number;
            /** Term Nm */
            term_nm: string;
            /**
             * Term Status
             * @enum {string}
             */
            term_status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Updated By */
            updated_by: string;
        };
        /**
         * RulePage
         * @description 목록 한 페이지입니다.
         */
        RulePage: {
            /**
             * Domain Cds
             * @description 후보 제외 규칙이 있는 도메인과 상위 도메인. 필터·페이지와 무관
             */
            domain_cds?: string[];
            /** Items */
            items?: components["schemas"]["RuleOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * RuleProposal
         * @description 후보 규칙 한 건. 대상 용어가 없는 규칙은 표가 받지 않음 (`term_id NOT NULL`).
         */
        RuleProposal: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /** Evidence */
            evidence: components["schemas"]["EvidenceIn"][];
            /** Pattern */
            pattern?: string | null;
            /** Rule Nm */
            rule_nm: string;
            /** Rule Policy */
            rule_policy: string;
            /** Rule Type */
            rule_type: string;
            term: components["schemas"]["TermRef"];
        };
        /**
         * RuleStatusChange
         * @description 상태 전환 요청입니다.
         *
         *     `REJECTED` 와 `INACTIVE` 로 바꿀 때는 `review_comment` 가 필수이며 공백만 있는
         *     값은 거부됩니다. 전환 가능 여부는 서버가 읽은 현재 상태로 판정합니다.
         */
        RuleStatusChange: {
            /** Review Comment */
            review_comment?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
        };
        /**
         * ExecuteIn
         * @description 공통 본문 4필드 (interface.md §2.2).
         */
        src__api__proposals_run__ExecuteIn: {
            /** Callback Url */
            callback_url: string;
            /**
             * Input Uri
             * @description 의미 분석 컴포넌트 프리픽스. 읽지 않는다 — run 의 신원 재료
             */
            input_uri: string;
            /**
             * Output Uri
             * @description run 프리픽스. 슬래시로 끝난다. 결과 보고서가 여기 놓인다
             */
            output_uri: string;
            /**
             * Parameters
             * @description `documents` — [{document_id, uri}]. uri 는 output_uri 밑에 놓인 묶음 사본
             */
            parameters?: {
                [key: string]: unknown;
            };
        };
        /**
         * ExecuteIn
         * @description 공통 본문 4필드 (interface.md §2.2).
         */
        src__api__snapshot__ExecuteIn: {
            /** Callback Url */
            callback_url: string;
            /**
             * Input Uri
             * @description Job 프리픽스. 읽지 않는다 — run 의 신원 재료일 뿐이다
             */
            input_uri: string;
            /**
             * Output Uri
             * @description run 프리픽스. 슬래시로 끝난다. gov.json 이 여기 놓인다
             */
            output_uri: string;
            /**
             * Parameters
             * @description `policy_version` 이 있으면 그 판, 없으면 지금의 ACTIVE 기준을 봉인한 판
             */
            parameters?: {
                [key: string]: unknown;
            };
        };
        /**
         * StatusChange
         * @description 상태 전환 요청입니다.
         */
        StatusChange: {
            /** Review Comment */
            review_comment?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
        };
        /**
         * TermChangeOut
         * @description 용어 또는 표현의 변경 이력 한 건이다.
         */
        TermChangeOut: {
            /**
             * Action
             * @enum {string}
             */
            action: "INSERT" | "UPDATE" | "DELETE";
            /** After */
            after?: {
                [key: string]: unknown;
            } | null;
            /** Before */
            before?: {
                [key: string]: unknown;
            } | null;
            /** Change Id */
            change_id: number;
            /**
             * Changed At
             * Format: date-time
             */
            changed_at: string;
            /** Changed By */
            changed_by: string;
            /** Changed Columns */
            changed_columns?: string[] | null;
            /** Row Pk */
            row_pk: string;
            /** Table Nm */
            table_nm: string;
        };
        /**
         * TermCreate
         * @description 용어 등록 요청입니다.
         *
         *     `status` 와 `origin` 은 받지 않습니다. 서버가 `ACTIVE` · `LEGACY` 로 정하며,
         *     `CANDIDATE` 는 Domain Agent 가 생성합니다.
         */
        TermCreate: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /** Term Nm */
            term_nm: string;
        };
        /**
         * TermDetail
         * @description 상세입니다. 목록 필드에 표현 목록이 추가됩니다.
         */
        TermDetail: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /** Expression Count */
            expression_count: number;
            /** Expressions */
            expressions?: components["schemas"]["ExpressionOut"][];
            /** Matched Expressions */
            matched_expressions?: string[];
            /**
             * Origin
             * @enum {string}
             */
            origin: "AGENT" | "EXPERT" | "LEGACY";
            /** Review Comment */
            review_comment?: string | null;
            /** Reviewed At */
            reviewed_at?: string | null;
            /** Reviewed By */
            reviewed_by?: string | null;
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Term Id */
            term_id: number;
            /** Term Nm */
            term_nm: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Updated By */
            updated_by: string;
        };
        /**
         * TermHistoryPage
         * @description 삭제된 표현을 포함하는 용어 변경 이력 페이지다.
         */
        TermHistoryPage: {
            /** Items */
            items: components["schemas"]["TermChangeOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * TermOut
         * @description 목록 한 줄입니다.
         */
        TermOut: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /** Expression Count */
            expression_count: number;
            /** Matched Expressions */
            matched_expressions?: string[];
            /**
             * Origin
             * @enum {string}
             */
            origin: "AGENT" | "EXPERT" | "LEGACY";
            /**
             * Status
             * @enum {string}
             */
            status: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
            /** Term Id */
            term_id: number;
            /** Term Nm */
            term_nm: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Updated By */
            updated_by: string;
        };
        /**
         * TermPage
         * @description 목록 한 페이지입니다.
         */
        TermPage: {
            /**
             * Domain Cds
             * @description 후보 제외 용어가 있는 도메인과 상위 도메인. 필터·페이지와 무관
             */
            domain_cds?: string[];
            /** Items */
            items: components["schemas"]["TermOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
        };
        /**
         * TermProposal
         * @description 후보 표준용어 한 건.
         */
        TermProposal: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /** Evidence */
            evidence: components["schemas"]["EvidenceIn"][];
            /**
             * Key
             * @description 이 파일 안에서 이 용어를 가리키는 이름
             */
            key: string;
            parent?: components["schemas"]["TermRef"] | null;
            /** Term Nm */
            term_nm: string;
        };
        /**
         * TermRef
         * @description 용어를 가리키는 값. 이미 있는 용어는 `term_id`, 이 파일의 새 용어는 `key`.
         */
        TermRef: {
            /** Key */
            key?: string | null;
            /** Term Id */
            term_id?: number | null;
        };
        /**
         * TermUpdate
         * @description 용어 수정 요청입니다. 전달된 필드만 반영됩니다.
         *
         *     `domain_cd` 는 변경 불가. `(domain_cd, term_nm)` 이 유일 제약이라 도메인이
         *     용어 신원의 일부이며, 도메인 이동은 다른 용어가 되는 것과 같기 때문.
         */
        TermUpdate: {
            /** Description */
            description?: string | null;
            /** Term Nm */
            term_nm?: string | null;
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
    list_candidates_candidates_get: {
        parameters: {
            query?: {
                candidate_type?: ("TERM" | "EXPRESSION" | "RULE") | null;
                domain_cd?: string;
                /** @description 발견 근거의 S3 경로에 기록된 Job ID */
                job_id?: number | null;
                page?: number;
                q?: string;
                size?: number;
                status?: "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";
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
                    "application/json": components["schemas"]["CandidatePage"];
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
    propose_candidates_candidates_post: {
        parameters: {
            query?: {
                /** @description 검증 후 롤백하고 결과만 반환 */
                dry_run?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProposalBatch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateImportReport"];
                };
            };
            /** @description 항목 거부로 전체 롤백 */
            400: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CandidateImportReport"];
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
    get_candidate_candidates__candidate_type___subject_id__get: {
        parameters: {
            query?: {
                evidence_page?: number;
            };
            header?: never;
            path: {
                candidate_type: "TERM" | "EXPRESSION" | "RULE";
                subject_id: number;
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
                    "application/json": components["schemas"]["CandidateDetail"];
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
    list_domains_domains_get: {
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
                    "application/json": components["schemas"]["DomainOut"][];
                };
            };
        };
    };
    list_expression_types_expression_types_get: {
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
                    "application/json": components["schemas"]["CodeOut"][];
                };
            };
        };
    };
    delete_expression_expressions__expression_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                expression_id: number;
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
    update_expression_expressions__expression_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                expression_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExpressionUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExpressionOut"];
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
    change_expression_status_expressions__expression_id__status_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                expression_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StatusChange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExpressionOut"];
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
    list_groups_gd_groups_get: {
        parameters: {
            query?: {
                status?: string | null;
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
                    "application/json": unknown;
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
    create_group_gd_groups_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateGroup"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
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
    get_group_gd_groups__group_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    delete_group_gd_groups__group_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    cancel_group_gd_groups__group_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    list_group_files_gd_groups__group_id__files_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    upload_file_gd_groups__group_id__files_post: {
        parameters: {
            query: {
                filename: string;
            };
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    rebuild_group_gd_groups__group_id__rebuild_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    get_report_gd_groups__group_id__report_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    start_group_gd_groups__group_id__start_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                group_id: number;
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
                    "application/json": unknown;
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
    group_rows_gd_groups__group_id__tables__name__get: {
        parameters: {
            query?: {
                id?: string | null;
                limit?: number;
                offset?: number;
                q?: string | null;
            };
            header?: never;
            path: {
                group_id: number;
                name: string;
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
                    "application/json": unknown;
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
    get_upload_rules_gd_groups_upload_rules_get: {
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
                    "application/json": unknown;
                };
            };
        };
    };
    list_tables_gd_tables_get: {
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
                    "application/json": unknown;
                };
            };
        };
    };
    rows_gd_tables__name__get: {
        parameters: {
            query?: {
                id?: string | null;
                limit?: number;
                offset?: number;
                q?: string | null;
            };
            header?: never;
            path: {
                name: string;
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
                    "application/json": unknown;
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
    list_origins_origins_get: {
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
                    "application/json": components["schemas"]["CodeOut"][];
                };
            };
        };
    };
    get_relations_relations_get: {
        parameters: {
            query?: {
                domain_cd?: string;
                focus?: string | null;
                limit?: number;
                q?: string;
                status?: ("CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED")[];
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
                    "application/json": components["schemas"]["RelationGraph"];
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
    list_rule_policies_rule_policies_get: {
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
                    "application/json": components["schemas"]["CodeOut"][];
                };
            };
        };
    };
    list_rule_types_rule_types_get: {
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
                    "application/json": components["schemas"]["CodeOut"][];
                };
            };
        };
    };
    list_rules_rules_get: {
        parameters: {
            query?: {
                domain_cd?: string;
                page?: number;
                q?: string;
                rule_policy?: string;
                rule_type?: string;
                size?: number;
                status?: string[];
                term_id?: number | null;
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
                    "application/json": components["schemas"]["RulePage"];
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
    get_rule_rules__rule_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                rule_id: number;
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
                    "application/json": components["schemas"]["RuleDetail"];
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
    delete_rule_rules__rule_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                rule_id: number;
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
    rule_evidences_rules__rule_id__evidences_get: {
        parameters: {
            query?: {
                page?: number;
                size?: number;
            };
            header?: never;
            path: {
                rule_id: number;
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
                    "application/json": components["schemas"]["RuleEvidencePage"];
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
    rule_history_rules__rule_id__history_get: {
        parameters: {
            query?: {
                page?: number;
                size?: number;
            };
            header?: never;
            path: {
                rule_id: number;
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
                    "application/json": components["schemas"]["RuleHistoryPage"];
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
    change_rule_status_rules__rule_id__status_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                rule_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RuleStatusChange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RuleDetail"];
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
    list_terms_terms_get: {
        parameters: {
            query?: {
                domain_cd?: string;
                order?: string;
                page?: number;
                q?: string;
                size?: number;
                sort?: string;
                status?: string[];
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
                    "application/json": components["schemas"]["TermPage"];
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
    create_term_terms_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TermCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TermDetail"];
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
    get_term_terms__term_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                term_id: number;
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
                    "application/json": components["schemas"]["TermDetail"];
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
    delete_term_terms__term_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                term_id: number;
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
    update_term_terms__term_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                term_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TermUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TermDetail"];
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
    add_expression_terms__term_id__expressions_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                term_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExpressionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExpressionOut"];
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
    term_history_terms__term_id__history_get: {
        parameters: {
            query?: {
                expression_id?: number | null;
                page?: number;
                size?: number;
            };
            header?: never;
            path: {
                term_id: number;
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
                    "application/json": components["schemas"]["TermHistoryPage"];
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
    change_term_status_terms__term_id__status_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                term_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["StatusChange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TermDetail"];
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
    execute_v1_policy_snapshot_execute_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["src__api__snapshot__ExecuteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AcceptedOut"];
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
    execute_v1_proposal_import_execute_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["src__api__proposals_run__ExecuteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AcceptedOut"];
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
