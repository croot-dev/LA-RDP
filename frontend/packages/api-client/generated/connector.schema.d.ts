export interface paths {
    "/api/v1/data-connector/connection-types": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 커넥션 유형 목록 조회
         * @description 등록 가능한 커넥션 유형과 유형별 설정 스키마, 목록 컬럼 정의를 반환합니다.
         *
         *     화면은 이 응답으로 커넥션 등록 폼을 그리고, 스캔 결과 목록의 컬럼 머리를
         *     구성합니다. 저장소를 조회하지 않으므로 DB 연결 상태와 무관하게 항상
         *     응답합니다.
         *
         *     - `config_schema` 는 JSON Schema 형식이며, 등록 폼의 입력 필드를 정의합니다.
         *     - `list_columns` 는 해당 유형의 스캔 결과에서 어떤 컬럼을 어떤 이름으로
         *       보여줄지 정의합니다.
         */
        get: operations["list_connection_types_connection_types_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/connections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 커넥션 목록 조회
         * @description 등록된 커넥션 목록을 페이지 단위로 조회합니다. 최신 등록 순으로 정렬됩니다.
         *
         *     - `q` 로 이름과 접속 정보를 검색합니다. 비밀번호는 검색 대상이 아닙니다.
         *     - `connection_type` 과 `direction_type`, `status` 로 결과를 좁힐 수 있습니다.
         *     - `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다.
         */
        get: operations["list_connections_connections_get"];
        put?: never;
        /**
         * 커넥션 등록
         * @description 새 커넥션을 등록합니다.
         *
         *     `config` 의 접속 정보는 `connection_type` 에 맞는 스키마로 검증됩니다.
         *     `secret` 은 이후 어떤 응답에도 그대로 노출되지 않습니다.
         *
         *     `direction_type` 은 `source` 또는 `destination` 입니다. 등록 시점에 그 방향으로
         *     실제 접속해서 권한까지 확인하고, 확인하지 못하면 저장하지 않고 422를
         *     반환합니다. 유형이 그 방향을 아예 지원하지 않으면(예: `postgres` 에
         *     `destination`) 400입니다. 저장하기 전에 값만 시험하려면
         *     `POST /connections/test` 를 먼저 호출하세요.
         *
         *     같은 이름의 커넥션이 이미 있으면 409를 반환합니다.
         */
        post: operations["create_connection_connections_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/connections/{connection_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 커넥션 단건 조회
         * @description 커넥션 하나의 상세 정보를 조회합니다.
         *
         *     존재하지 않는 `connection_id` 를 요청하면 404를 반환합니다.
         */
        get: operations["get_connection_connections__connection_id__get"];
        put?: never;
        post?: never;
        /**
         * 커넥션 삭제
         * @description 커넥션을 삭제합니다.
         *
         *     soft delete가 아니라 실제로 행을 지웁니다. 해당 커넥션에 속한 스캔과
         *     스캔 항목도 함께 삭제됩니다. 존재하지 않는 `connection_id` 를 요청하면
         *     404를 반환합니다.
         */
        delete: operations["delete_connection_connections__connection_id__delete"];
        options?: never;
        head?: never;
        /**
         * 커넥션 수정
         * @description 커넥션의 설정을 수정합니다.
         *
         *     `name`, `config`, `secret`, `description` 모두 선택 항목이며 보낸
         *     필드만 반영됩니다. `secret` 을 아예 보내지 않으면 기존 값을 그대로
         *     유지합니다.
         *
         *     `config` 를 보내면 커넥션 유형에 맞는 스키마로 다시 검증합니다.
         *
         *     `config` 나 `secret` 을 보내면 저장하기 전에 등록 때와 같은 방법으로 실제
         *     접속과 권한을 확인하고, 확인하지 못하면 아무것도 바꾸지 않고 422를
         *     반환합니다. `name` 과 `description` 만 보내면 원천에 접속하지 않습니다.
         *     원천이 죽어 있는 동안에도 이름은 고칠 수 있어야 하기 때문입니다.
         *
         *     존재하지 않는 `connection_id` 를 요청하면 404를 반환합니다.
         */
        patch: operations["update_connection_connections__connection_id__patch"];
        trace?: never;
    };
    "/api/v1/data-connector/connections/{connection_id}/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 저장된 커넥션 테스트
         * @description 저장된 커넥션의 접속 정보로 실제 연결을 시도하고 결과를 반환합니다.
         *
         *     연결에 실패해도 200 을 반환합니다. "연결해 봤더니 안 되더라"는 정상적인
         *     검사 결과이지 서버 오류가 아니기 때문입니다. 성공 여부는 응답 본문의
         *     `connected` 필드로 판단하세요.
         *
         *     검사 결과는 커넥션에 기록되어 목록의 연결 상태 표시에 반영됩니다.
         *
         *     - `path` 를 지정하면 접속뿐 아니라 해당 경로 접근 가능 여부까지 확인합니다.
         *     - 응답의 `latency_ms` 는 원천에 접속하는 데 걸린 시간입니다.
         */
        post: operations["test_saved_connection_connections__connection_id__test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/connections/options/{connection_type}/{field_name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 유형별 선택 목록 조회
         * @description 등록 폼의 한 칸에 넣을 수 있는 값을 원천에 물어 반환합니다.
         *
         *     예를 들어 `connection_type=jira` 와 `field_name=project` 로 부르면 그 계정이 볼 수 있는
         *     JIRA 프로젝트 목록이 돌아옵니다. `field_name=statuses` 로 바꾸면 상태 목록입니다.
         *
         *     아직 저장하지 않은 접속 정보로 호출합니다. 비밀번호를 본문으로 받기 위해
         *     POST 입니다. URL 에 실으면 접근 로그에 남습니다.
         *
         *     `field_name` 은 `GET /connection-types` 의 `config_schema.properties` 에 있는
         *     필드 이름입니다.
         *
         *     앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
         *     예를 들어 JIRA 의 상태 목록은 `config.project` 가 있으면 그 프로젝트에서
         *     실제로 쓰이는 상태만 반환합니다. 없으면 서버 전체의 상태를 반환합니다.
         *
         *     목록으로 고를 값이 없는 유형은 빈 목록을 반환합니다. 그 칸은 직접 입력합니다.
         *
         *     거절하는 경우입니다.
         *
         *     - 모르는 커넥션 유형이면 422 이고 `code` 는 `unknown_type` 입니다.
         *     - 그 유형에 없는 `field_name` 이면 422 이고 `code` 는 `unknown_field_name` 입니다.
         *     - 접속 정보가 모자라거나 형식이 틀리면 422 이고 `code` 는 `invalid_config` 입니다.
         *     - 원천이 거절하거나 닿지 않으면 422 이고 `code` 는 `option_lookup_failed` 입니다.
         *       연결 시험과 달리 200 으로 끝나지 않습니다. 목록을 받지 못한 것은 결과가
         *       아니라 실패이기 때문입니다.
         */
        post: operations["list_options_connections_options__connection_type___field_name__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/connections/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 커넥션 설정 테스트
         * @description 아직 저장하지 않은 접속 정보로 연결을 시도하고 결과를 반환합니다.
         *
         *     커넥션을 등록하기 전에 입력한 값이 실제로 연결되는지 미리 확인할 때
         *     사용합니다. 연결에 실패해도 200을 반환합니다. 연결을 시도해서 그 결과가
         *     "연결 안 됨"으로 나온 것이지 요청 자체가 실패한 것이 아니기 때문입니다.
         *     성공 여부는 응답의 `connected` 필드로 판단하세요.
         *
         *     이 API 는 아무것도 저장하지 않습니다. 이미 등록된 커넥션을 테스트하려면
         *     `POST /connections/{connection_id}/test` 를 사용하세요.
         */
        post: operations["test_connection_config_connections_test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 헬스 체크
         * @description 프로세스가 살아 있는지 확인합니다.
         *
         *     저장소 등 의존 자원의 상태는 보지 않고 프로세스 생존만 답합니다. 여기서
         *     DB 연결까지 확인하면 DB가 잠깐 끊기는 순간 정상 동작 중인 프로세스가
         *     재시작 대상으로 오인될 수 있습니다. 요청을 실제로 처리할 수 있는지는
         *     `GET /ready` 로 확인하세요.
         *
         *     `runs` 는 이 컴포넌트가 여는 모듈 이름입니다. `POST /{이름}/execute` 로 부릅니다.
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
    "/api/v1/data-connector/main/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 수집 요청 접수
         * @description 원천의 항목 1건을 오브젝트 스토리지로 옮겨 달라는 요청을 접수합니다.
         *
         *     접수하면 즉시 202 로 응답하고, 실제 전송은 백그라운드 워커가 진행합니다.
         *     끝나면 `callback_url` 로 결과를 1번 보냅니다. 본문은
         *     `{status, status_msg, output_uri, component_version}` 이고 `status` 는
         *     `COMPLETED` 또는 `FAILED` 입니다.
         *
         *     **같은 run 을 다시 보내도 안전합니다.** `callback_url` 의 run_id 로 판단합니다.
         *
         *     - 처음 온 run 이면 큐에 넣습니다.
         *     - 대기 중이거나 전송 중이면 아무것도 하지 않습니다.
         *     - 실패로 끝난 run 이면 다시 큐에 넣습니다. 오케스트레이터가 재시도를 만든 것입니다.
         *     - 성공으로 끝난 run 이면 전송하지 않고 콜백만 다시 보냅니다. 콜백이 유실된 것입니다.
         *
         *     `output_uri` 는 슬래시로 끝나는 `s3://버킷/키/` 프리픽스입니다. 그 안의 파일 이름은
         *     커넥터가 정합니다. FTP 는 원본 이름 그대로이고, PostgreSQL 테이블은 `schema.table.csv` 입니다.
         *
         *     거절하는 경우입니다.
         *
         *     - `callback_url` 에 run_id 가 없거나 `output_uri` 가 `s3://` 프리픽스가 아니면 422 입니다.
         *     - `parameters.job_connection_id` 로 접속 정보를 찾지 못하면 400 입니다.
         *     - 접속 정보를 조회하는 것 자체가 실패하면 503 입니다. 다시 보내면 됩니다.
         *     - 오브젝트 스토리지 설정이 없으면 503 입니다.
         */
        post: operations["execute_main_execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 준비 상태 확인
         * @description 요청을 받을 준비가 됐는지 확인합니다.
         *
         *     저장소(Postgres) 연결을 시도해 그 결과로 응답하며, 연결에 실패하면
         *     503을 반환합니다. `GET /health` 와는 다른 질문입니다. `/health` 는
         *     프로세스가 살아 있는지를 보고, `/ready` 는 지금 요청을 처리할 수
         *     있는지를 봅니다.
         */
        get: operations["ready_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/scans": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 스캔 목록 조회
         * @description 등록된 스캔 목록을 페이지 단위로 조회합니다. 최근에 생성된 순서로 정렬됩니다.
         *
         *     - `scan_id` 로 특정 스캔들만 조회합니다. `?scan_id=12,13` 처럼 콤마로 구분해
         *       여러 개를 넘길 수 있습니다. 스캔을 요청한 화면이 응답으로 받은 `scan_id` 를
         *       보관하고 있다가 그 스캔들의 상태를 한 번에 확인하는 용도입니다. 이 방식으로 조회하면
         *       다른 사용자가 만든 스캔이 결과에 섞이지 않습니다. 숫자가 아닌 값이 섞여 있으면
         *       422를 반환합니다.
         *     - `connection_id` 로 특정 커넥션의 스캔만 조회합니다.
         *     - `source_path` 로 특정 경로의 스캔만 조회합니다. 같은 경로를 다시
         *       스캔하기 전에 가장 최근에 끝난 스캔을 찾는 용도로 사용합니다.
         *     - `status` 로 상태를 지정해 범위를 좁힐 수 있습니다. 알 수 없는 값을
         *       지정하면 422를 반환합니다.
         *     - `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다.
         */
        get: operations["list_scans_scans_get"];
        put?: never;
        /**
         * 스캔 요청
         * @description 커넥션에 연결해 파일 목록을 수집하는 작업을 등록합니다.
         *
         *     요청을 접수하면 즉시 응답하고, 실제 수집은 백그라운드에서 진행합니다.
         *     파일이 많은 원천은 수집에 수 분이 걸립니다. 요청을 붙잡은 채로 처리하면
         *     프록시 타임아웃 때문에 연결이 끊길 수 있어서 이렇게 분리했습니다.
         *
         *     진행 상태와 수집된 항목 수는 `GET /scans/{scan_id}` 로 조회합니다.
         *
         *     - `source_path` 는 **어디부터 수집할지**입니다. FTP 는 디렉터리 경로,
         *       PostgreSQL 은 스키마 이름을 넣습니다.
         *     - 생략하면 유형별 기본값을 사용합니다. FTP 는 커넥션의 `base_path` 를,
         *       PostgreSQL 은 `public` 스키마를 사용합니다.
         *     - FTP 는 값을 지정해도 `base_path` 를 대체하지 않습니다. `base_path`
         *       아래에 이어 붙인 경로가 최종 수집 대상이 됩니다. 예를 들어
         *       `base_path=/download` 이고 `source_path=/upload` 이면 실제 대상은
         *       `/download/upload` 입니다. PostgreSQL 은 값을 지정하면 그 스키마 이름을
         *       그대로 사용합니다.
         *     - 커넥션 상태가 `error` 여도 접수합니다. 연결 상태는 참고 정보이며
         *       스캔을 막는 조건이 아닙니다.
         */
        post: operations["start_scan_scans_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/scans/{scan_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 스캔 단건 조회
         * @description 스캔 하나의 진행 상태와 결과 요약을 조회합니다.
         *
         *     화면은 스캔이 진행되는 동안 이 API 를 주기적으로 호출해 진행 상태를
         *     갱신합니다. `status` 가 `running` 인 동안에는 `item_count` 와
         *     `total_bytes` 가 계속 늘어날 수 있습니다. 존재하지 않는 `scan_id` 를
         *     요청하면 404를 반환합니다.
         */
        get: operations["get_scan_scans__scan_id__get"];
        put?: never;
        post?: never;
        /**
         * 스캔 삭제
         * @description 스캔을 삭제합니다.
         *
         *     해당 스캔에 속한 스캔 항목도 함께 삭제됩니다. 존재하지 않는 `scan_id` 를
         *     요청하면 404를 반환합니다.
         */
        delete: operations["delete_scan_scans__scan_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/scans/{scan_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 스캔 취소
         * @description 진행 중인 스캔을 취소합니다.
         *
         *     요청을 받아도 즉시 중단되지는 않습니다. 실행 중이던 배치 처리가 끝나는
         *     시점에 상태가 `cancelled` 로 바뀌기 때문에, 응답을 받은 직후에도 `status`
         *     가 아직 `running` 으로 보일 수 있습니다.
         *
         *     취소하면 그때까지 수집된 항목이 삭제되고, `item_count` 등 집계도
         *     0으로 돌아갑니다. 되돌릴 수 없는 동작입니다.
         *
         *     이미 `cancelled` 인 스캔에 다시 요청하면 그 상태 그대로를 반환합니다.
         *     같은 요청을 두 번 보내도 결과가 같습니다.
         *
         *     이미 끝난 스캔(`done` · `failed` · `interrupted`)에 취소를 요청하면
         *     `scan_not_cancellable` 코드와 함께 409를 반환합니다. 항목이 적은 원천은
         *     스캔이 1초 안에 끝나기 때문에, 사용자가 취소를 누른 시점에 이미 끝나 있는
         *     경우가 자주 생깁니다. 이때 화면은 이미 완료되어 취소하지 못했다는 사실을
         *     안내하고, 갱신된 상태가 필요하면 `GET /scans/{scan_id}` 로 다시 조회하십시오.
         *
         *     존재하지 않는 `scan_id` 를 요청하면 404를 반환합니다.
         */
        post: operations["cancel_scan_scans__scan_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/data-connector/scans/{scan_id}/items": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * 스캔 항목 목록 조회
         * @description 스캔으로 수집된 항목 목록을 페이지 단위로 조회합니다.
         *
         *     - `q` 로 이름과 경로를 검색합니다.
         *     - `include_archives` 를 `true` 로 지정하지 않으면 압축 파일은 목록에서
         *       제외됩니다. 이 값은 다시 스캔하지 않아도 즉시 반영되는 조회 필터입니다.
         *     - `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다.
         *
         *     응답의 `selected_count` 는 현재 페이지가 아니라 이 스캔 전체에서 선택된
         *     항목 수입니다. 존재하지 않는 `scan_id` 를 요청하면 404를 반환합니다.
         */
        get: operations["list_scan_items_scans__scan_id__items_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * 스캔 항목 선택 변경
         * @description 스캔 결과 항목의 선택 상태를 변경합니다.
         *
         *     선택 대상은 두 가지 방식 중 하나로만 지정합니다.
         *
         *     - `item_ids`: 지정한 항목만 변경합니다. 이때 `q` 와 `include_archives` 는
         *       적용하지 않습니다.
         *     - `all`: 현재 필터(`q`, `include_archives`)에 해당하는 항목 전체를 변경합니다.
         *       항목 수가 많을 때 ID 목록을 모두 전송하지 않기 위한 방식입니다.
         *
         *     두 값을 함께 보내거나 둘 다 생략하면 422를 반환합니다. 대상이 불분명한
         *     요청을 전체 선택으로 처리하면 의도하지 않은 대량 변경이 발생하기 때문입니다.
         *
         *     응답의 `selected_count` 는 필터와 무관하게 해당 스캔에서 선택된 전체 항목 수입니다.
         */
        patch: operations["update_selection_scans__scan_id__items_patch"];
        trace?: never;
    };
    "/api/v1/data-connector/scans/{scan_id}/rerun": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 스캔 재실행
         * @description 같은 커넥션과 경로로 새 스캔을 등록합니다.
         *
         *     기존 스캔 행을 덮어쓰지 않고 새 `scan_id` 로 스캔을 하나 더 만듭니다.
         *     이전 스캔의 기록은 그대로 남으므로, 그 결과를 사용한 후속 작업의
         *     이력을 계속 추적할 수 있습니다.
         *
         *     응답의 `previous_scan_id` 는 이번 재실행의 기준이 된 이전 스캔의
         *     `scan_id` 입니다. 이미 `queued` 이거나 `running` 상태인 스캔을 다시
         *     실행하려 하면 409를 반환합니다.
         */
        post: operations["rerun_scan_scans__scan_id__rerun_post"];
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
        /** ColumnOut */
        ColumnOut: {
            /** Field */
            field: string;
            /** Label */
            label: string;
            /** Type */
            type: string;
        };
        /** ConnectionCreate */
        ConnectionCreate: {
            /** Config */
            config?: {
                [key: string]: unknown;
            };
            /** Connection Type */
            connection_type: string;
            /**
             * Description
             * @default
             */
            description: string;
            /** Direction Type */
            direction_type: string;
            /** Name */
            name: string;
            /** Secret */
            secret?: string | null;
        };
        /**
         * ConnectionOut
         * @description 커넥션 한 건입니다. 비밀번호는 어떤 응답에도 실리지 않습니다.
         */
        ConnectionOut: {
            /** Config */
            config: {
                [key: string]: unknown;
            };
            /** Connection Id */
            connection_id: number;
            /** Connection Type */
            connection_type: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Description */
            description: string;
            /** Direction Type */
            direction_type: string;
            /** Info Primary */
            info_primary: string;
            /** Info Secondary */
            info_secondary: string;
            /** Last Error */
            last_error: string | null;
            /** Last Latency Ms */
            last_latency_ms: number | null;
            /** Last Tested At */
            last_tested_at: string | null;
            /** Name */
            name: string;
            /** Status */
            status: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** ConnectionPage */
        ConnectionPage: {
            /** Items */
            items: components["schemas"]["ConnectionOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /** ConnectionTypeList */
        ConnectionTypeList: {
            /** Types */
            types: components["schemas"]["ConnectionTypeOut"][];
        };
        /** ConnectionTypeOut */
        ConnectionTypeOut: {
            /** Config Schema */
            config_schema: {
                [key: string]: unknown;
            };
            /** Connection Type */
            connection_type: string;
            /** Label */
            label: string;
            /** List Columns */
            list_columns: components["schemas"]["ColumnOut"][];
        };
        /**
         * ConnectionUpdate
         * @description 커넥션 수정 요청입니다. 보낸 필드만 반영되고 나머지는 그대로 남습니다.
         *
         *     **`null` 은 보내지 마세요.** 바꾸지 않을 필드는 아예 빼는 것으로 표현합니다.
         *     값을 비우려면 빈 문자열을 보냅니다.
         */
        ConnectionUpdate: {
            /** Config */
            config?: {
                [key: string]: unknown;
            } | null;
            /** Description */
            description?: string | null;
            /** Name */
            name?: string | null;
            /** Secret */
            secret?: string | null;
        };
        /**
         * ExecuteAcceptedOut
         * @description 접수 결과입니다. 받았다는 뜻이지 끝났다는 뜻이 아닙니다.
         */
        ExecuteAcceptedOut: {
            /**
             * Accepted
             * @description 접수했습니다. 202 와 함께 항상 true 입니다
             * @default true
             */
            accepted: boolean;
            /**
             * Component Version
             * @description 이 요청을 접수한 커넥터의 버전입니다
             */
            component_version: string;
        };
        /**
         * ExecuteIn
         * @description 수집 요청 본문입니다. 모양은 모든 컴포넌트가 같습니다.
         *
         *     정본은 루트 `contracts/interface.md` 2.2절입니다.
         */
        ExecuteIn: {
            /**
             * Callback Url
             * @description 끝났을 때 결과를 보낼 주소입니다. 경로의 마지막 세그먼트가 run_id 입니다
             */
            callback_url: string;
            /**
             * Input Uri
             * @description 원천 안의 주소입니다. FTP 는 경로, PostgreSQL 은 schema.table 입니다
             */
            input_uri: string;
            /**
             * Output Uri
             * @description 산출물을 놓을 자리입니다. 슬래시로 끝나는 HTTP 프리픽스이고 파일 이름은 커넥터가 정합니다
             */
            output_uri: string;
            parameters: components["schemas"]["MainParameters"];
        };
        /**
         * HealthOut
         * @description 헬스 체크 응답입니다. 모든 컴포넌트가 같은 모양입니다 (contracts/interface.md 2.1절).
         */
        HealthOut: {
            /** Component */
            component: string;
            /** Component Version */
            component_version: string;
            /**
             * Runs
             * @description 이 컴포넌트가 여는 모듈 이름입니다. POST /{이름}/execute 로 부릅니다
             */
            runs: string[];
            /** Status */
            status: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * MainParameters
         * @description `POST /main/execute` 의 `parameters` 입니다. 커넥터가 읽는 것은 하나뿐이고
         *     나머지 키는 그대로 통과합니다.
         */
        MainParameters: {
            /**
             * Job Connection Id
             * @description 어느 접속 정보로 원천에 접속할지입니다. 오케스트레이터 ardp.orc_job_connection 의 PK 입니다
             */
            job_connection_id: number;
        } & {
            [key: string]: unknown;
        };
        /** OptionList */
        OptionList: {
            /** Options */
            options: components["schemas"]["OptionOut"][];
        };
        /**
         * OptionOut
         * @description 선택 목록의 한 칸입니다.
         * @example {
         *       "label": "XCAL Mobile",
         *       "value": "XM"
         *     }
         */
        OptionOut: {
            /**
             * Label
             * @description 화면에 표시할 이름입니다
             */
            label: string;
            /**
             * Value
             * @description 커넥션의 config 에 저장할 값입니다
             */
            value: string;
        };
        /**
         * OptionsIn
         * @description 선택 목록 요청입니다. 아직 저장하지 않은 접속 정보를 그대로 보냅니다.
         *
         *     앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
         */
        OptionsIn: {
            /** Config */
            config?: {
                [key: string]: unknown;
            };
            /** Secret */
            secret?: string | null;
        };
        /**
         * ProbeOut
         * @description 연결 테스트 결과입니다.
         *
         *     **연결에 실패해도 HTTP 상태는 200 입니다.** 성공 여부는 `connected` 로 판단하세요.
         */
        ProbeOut: {
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            /**
             * Code
             * @description 왜 그렇게 끝났는지를 나타내는 안정적인 키입니다. 화면은 이 값으로 분기하세요. ok · unreachable · timeout · auth_failed · database_not_found · path_not_found · unknown 중 하나입니다. 모르는 값을 받으면 unknown 과 같이 다루세요. 값은 앞으로 늘어날 수 있습니다.
             */
            code: string;
            /**
             * Connected
             * @description 이 설정으로 접속해서 요청한 경로까지 쓸 수 있으면 true 입니다. 네트워크 도달 여부만 뜻하지 않습니다. 인증 실패나 경로 없음도 false 입니다. 실패한 이유는 detail 에 있습니다.
             */
            connected: boolean;
            /**
             * Detail
             * @description 사람이 읽는 결과 설명입니다. 문구는 예고 없이 바뀔 수 있으니 분기 조건으로 쓰지 마세요.
             */
            detail: string;
            /**
             * Latency Ms
             * @description 원천에 접속하는 데 걸린 시간입니다.
             */
            latency_ms: number;
            /**
             * Path Checked
             * @description 요청에 path 를 넣어서 경로까지 확인했으면 true 입니다.
             */
            path_checked: boolean;
        };
        /** ProbeRequest */
        ProbeRequest: {
            /** Config */
            config?: {
                [key: string]: unknown;
            };
            /** Connection Type */
            connection_type: string;
            /** Direction Type */
            direction_type: string;
            /** Path */
            path?: string | null;
            /** Secret */
            secret?: string | null;
        };
        /**
         * RerunOut
         * @description 재실행으로 새로 만들어진 스캔입니다. 이전 스캔은 그대로 남습니다.
         */
        RerunOut: {
            /** Connection Id */
            connection_id: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error */
            error: string | null;
            /** Finished At */
            finished_at: string | null;
            /** Item Count */
            item_count: number;
            /** Previous Scan Id */
            previous_scan_id: number;
            /** Scan Id */
            scan_id: number;
            /** Source Path */
            source_path: string;
            /** Started At */
            started_at: string | null;
            /** Status */
            status: string;
            /** Total Bytes */
            total_bytes: number;
            /** Unknown Size Count */
            unknown_size_count: number;
        };
        /** SavedProbeRequest */
        SavedProbeRequest: {
            /** Path */
            path?: string | null;
        };
        /** ScanCreate */
        ScanCreate: {
            /** Connection Id */
            connection_id: number;
            /**
             * Source Path
             * @description 어디부터 수집할지. FTP 는 커넥션의 base_path 아래로 합성되는 디렉터리 경로이고, PostgreSQL 은 그대로 쓰이는 스키마 이름입니다.
             */
            source_path?: string | null;
        };
        /**
         * ScanItemOut
         * @description 스캔이 찾아낸 항목 하나입니다. 파일일 수도 테이블일 수도 있습니다.
         *
         *     커넥션 유형과 관계없이 필드 구성이 같습니다. 어느 필드를 어떤 이름으로
         *     보여줄지는 `GET /connection-types` 의 `list_columns` 를 따르세요.
         */
        ScanItemOut: {
            /** Is Archive */
            is_archive: boolean;
            /** Is Selected */
            is_selected: boolean;
            /** Item Id */
            item_id: number;
            /** Item Type */
            item_type: string;
            /** Modified At */
            modified_at: string | null;
            /** Name */
            name: string;
            /** Size Bytes */
            size_bytes: number | null;
            /** Source Path */
            source_path: string;
        };
        /** ScanItemPage */
        ScanItemPage: {
            /** Items */
            items: components["schemas"]["ScanItemOut"][];
            /** Page */
            page: number;
            /** Selected Count */
            selected_count: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /**
         * ScanOut
         * @description 스캔 한 건의 진행 상태와 집계입니다.
         */
        ScanOut: {
            /** Connection Id */
            connection_id: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error */
            error: string | null;
            /** Finished At */
            finished_at: string | null;
            /** Item Count */
            item_count: number;
            /** Scan Id */
            scan_id: number;
            /** Source Path */
            source_path: string;
            /** Started At */
            started_at: string | null;
            /** Status */
            status: string;
            /** Total Bytes */
            total_bytes: number;
            /** Unknown Size Count */
            unknown_size_count: number;
        };
        /** ScanPage */
        ScanPage: {
            /** Items */
            items: components["schemas"]["ScanOut"][];
            /** Page */
            page: number;
            /** Size */
            size: number;
            /** Total */
            total: number;
            /** Total Pages */
            total_pages: number;
        };
        /** SelectionResult */
        SelectionResult: {
            /** Changed */
            changed: number;
            /** Selected Count */
            selected_count: number;
        };
        /** SelectionUpdate */
        SelectionUpdate: {
            /**
             * All
             * @default false
             */
            all: boolean;
            /**
             * Include Archives
             * @default false
             */
            include_archives: boolean;
            /** Is Selected */
            is_selected: boolean;
            /** Item Ids */
            item_ids?: number[] | null;
            /**
             * Q
             * @default
             */
            q: string;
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
    list_connection_types_connection_types_get: {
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
                    "application/json": components["schemas"]["ConnectionTypeList"];
                };
            };
        };
    };
    list_connections_connections_get: {
        parameters: {
            query?: {
                connection_type?: string;
                direction_type?: string;
                page?: number;
                q?: string;
                size?: number | null;
                status?: string;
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
                    "application/json": components["schemas"]["ConnectionPage"];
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
    create_connection_connections_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionOut"];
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
    get_connection_connections__connection_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: number;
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
                    "application/json": components["schemas"]["ConnectionOut"];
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
    delete_connection_connections__connection_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: number;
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
    update_connection_connections__connection_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectionUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionOut"];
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
    test_saved_connection_connections__connection_id__test_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: number;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["SavedProbeRequest"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProbeOut"];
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
    list_options_connections_options__connection_type___field_name__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                /** @description 커넥션 유형입니다. `GET /connection-types` 가 등록 가능한 유형을 알려줍니다. */
                connection_type: string;
                /** @description 선택지를 받을 필드의 이름입니다. 그 유형의 `config_schema.properties` 에 있는 이름이어야 하며, 없는 이름이면 422 입니다. JIRA 는 `project` 와 `statuses` 입니다. */
                field_name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OptionsIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OptionList"];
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
    test_connection_config_connections_test_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProbeRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProbeOut"];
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
    execute_main_execute_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExecuteIn"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExecuteAcceptedOut"];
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
    ready_ready_get: {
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
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
        };
    };
    list_scans_scans_get: {
        parameters: {
            query?: {
                connection_id?: number | null;
                page?: number;
                scan_id?: string;
                size?: number | null;
                source_path?: string;
                status?: string;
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
                    "application/json": components["schemas"]["ScanPage"];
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
    start_scan_scans_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ScanCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ScanOut"];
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
    get_scan_scans__scan_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scan_id: number;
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
                    "application/json": components["schemas"]["ScanOut"];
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
    delete_scan_scans__scan_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scan_id: number;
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
    cancel_scan_scans__scan_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scan_id: number;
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
                    "application/json": components["schemas"]["ScanOut"];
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
    list_scan_items_scans__scan_id__items_get: {
        parameters: {
            query?: {
                include_archives?: boolean;
                page?: number;
                q?: string;
                size?: number | null;
            };
            header?: never;
            path: {
                scan_id: number;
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
                    "application/json": components["schemas"]["ScanItemPage"];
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
    update_selection_scans__scan_id__items_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scan_id: number;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SelectionUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SelectionResult"];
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
    rerun_scan_scans__scan_id__rerun_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                scan_id: number;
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
                    "application/json": components["schemas"]["RerunOut"];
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
