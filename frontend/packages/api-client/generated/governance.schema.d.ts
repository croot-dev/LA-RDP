export interface paths {
    "/api/v1/governance/candidates/terms": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 후보 표준용어 제안
         * @description 발견한 표준용어를 후보로 등록합니다.
         *
         *     등록된 용어는 `status=CANDIDATE` · `origin=AGENT` 이며 `source_ref` 에 `run_id`
         *     가 들어갑니다. 세 값 모두 서버가 정하므로 요청으로 바꿀 수 없습니다.
         *
         *     근거(`evidence`)를 최소 한 건 받습니다. 근거가 없으면 왜 제안했는지 답할 수
         *     없기 때문입니다. 후보와 근거는 같은 트랜잭션에 기록됩니다.
         *
         *     같은 도메인에 같은 용어명이 있으면 409, 모르는 도메인이나 근거 유형이면 400을
         *     반환합니다.
         */
        post: operations["propose_term_candidates_terms_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/governance/candidates/terms/{term_id}/expressions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * 후보 변형표현 제안
         * @description 발견한 변형표현을 후보로 등록합니다.
         *
         *     고정되는 값과 근거 요구는 후보 용어와 같습니다. 모르는 `term_id` 면 404, 같은
         *     용어에 같은 표현이 있으면 409를 반환합니다.
         */
        post: operations["propose_expression_candidates_terms__term_id__expressions_post"];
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
         *     - `status` 를 `CANDIDATE` 로 주면 검토 대기 목록이 됩니다.
         *     - `sort` 는 `term_nm` · `domain_cd` · `updated_at` · `status` 를 받습니다.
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
        /** 표준용어 삭제 */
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
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * CandidateExpressionCreate
         * @description 후보 변형표현 등록 요청입니다. 고정되는 값은 후보 용어와 같습니다.
         */
        CandidateExpressionCreate: {
            /** Evidence */
            evidence: components["schemas"]["EvidenceIn"][];
            /** Expression */
            expression: string;
            /** Expression Type */
            expression_type: string;
            /**
             * Run Id
             * Format: uuid
             * @description 이 제안을 낸 추론 run
             */
            run_id: string;
        };
        /**
         * CandidateTermCreate
         * @description 후보 용어 등록 요청입니다.
         *
         *     `status` 는 `CANDIDATE`, `origin` 은 `AGENT` 로 서버가 고정합니다. `source_ref`
         *     에는 `run_id` 가 들어갑니다 — 어느 추론에서 나온 제안인지 답해야 하기 때문입니다.
         */
        CandidateTermCreate: {
            /** Description */
            description: string;
            /** Domain Cd */
            domain_cd: string;
            /** Evidence */
            evidence: components["schemas"]["EvidenceIn"][];
            /**
             * Run Id
             * Format: uuid
             * @description 이 제안을 낸 추론 run
             */
            run_id: string;
            /** Term Nm */
            term_nm: string;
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
    propose_term_candidates_terms_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CandidateTermCreate"];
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
    propose_expression_candidates_terms__term_id__expressions_post: {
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
                "application/json": components["schemas"]["CandidateExpressionCreate"];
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
    list_terms_terms_get: {
        parameters: {
            query?: {
                domain_cd?: string;
                order?: string;
                page?: number;
                q?: string;
                size?: number;
                sort?: string;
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
}
