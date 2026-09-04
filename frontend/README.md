# ARDP Frontend

ARDP Portal은 Next.js 기반의 프론트엔드 애플리케이션이다. `ardp-web` 이미지로
빌드되며 Node.js 런타임에 독립적으로 배포된다.

## 개요

워크스페이스는 `apps/portal` 애플리케이션 하나를 포함한다. Portal의 모든 백엔드
요청은 `ardp-app-api`를 통해 전달한다. 프론트엔드 코드에서 다른 백엔드 서비스의
주소를 직접 참조하지 않으며, Next.js Route Handler 기반의 BFF와 데이터베이스 접근
계층을 사용하지 않는다.

| 항목        | 값                                                  |
| ----------- | --------------------------------------------------- |
| 프레임워크  | Next.js 15 (App Router) · React 19                  |
| 스타일      | Tailwind CSS 4 · shadcn/ui                          |
| 데이터      | `@ardp/api-client` (openapi-fetch + 생성 계약 타입) |
| 패키지 관리 | pnpm workspace                                      |

## 요구 사항

- Node.js 18.18 이상 (Next.js 15 요구사항)
- pnpm 9.15.4 (`packageManager` 필드에서 버전 고정)
- 저장소 루트의 `.env` (`frontend/` 내부에는 별도의 `.env`를 생성하지 않음)

## 시작하기

```bash
# 저장소 루트에서
make env          # .env가 없으면 .env.example을 복사하여 생성
cd frontend
pnpm install
```

실행은 저장소 루트에서 한다.

```bash
make dev          # Portal과 API 실행
make dev-web      # Portal만 실행
make dev-api      # API만 실행 (Swagger UI: /docs)
```

`frontend/`에서 `pnpm dev`를 실행할 수도 있다. 이 명령은 `dotenv-cli`를 통해 루트
`.env`를 로드한다.

### 환경 변수

환경변수는 루트 `.env`에서 로드한다. 클라이언트 코드에서는 `next.config.mjs`를 통해
공개된 `NEXT_PUBLIC_*` 변수만 참조할 수 있다.

| 변수               | 기본값    | 용도                                                        |
| ------------------ | --------- | ----------------------------------------------------------- |
| `ARDP_API_HOST`    | `0.0.0.0` | API 호스트. 클라이언트에서는 `0.0.0.0`을 `localhost`로 변환 |
| `ARDP_API_PORT`    | `8000`    | API 포트                                                    |
| `ARDP_PORTAL_PORT` | `3000`    | Portal 포트                                                 |

## 디렉터리 구조

```
frontend/
├── apps/
│   └── portal/                        앱 하나 (src 중첩 없음)
│       ├── app/
│       │   └── (ui)/                  root layout · globals.css
│       │       └── (sidebar)/         사이드바 레이아웃 사용 화면-
│       ├── components/
│       │   ├── ui/                    shadcn 컴포넌트
│       │   ├── ardp/                  합성 컴포넌트
│       │   └── layout/                레이아웃 컴포넌트
│       ├── hooks/
│       ├── lib/
│       │   ├── api/
│       │   │   ├── client.ts          Typed client 생성 및 API base URL 설정
│       │   │   ├── <도메인>.ts         화면이 부르는 load · mutate 함수
│       │   ├── ui-presets.ts          반복 사용하는 Tailwind 클래스 조합
│       │   ├── format.ts
│       │   └── utils.ts
└── packages/                          공통 설정 및 백엔드 계약 패키지
    ├── coding-convention/             @ardp/coding-convention (ESLint, Prettier, tsconfig)
    └── api-client/                    @ardp/api-client
        ├── client.ts                  createApiClient · UnknownJsonPaths
        └── schema.d.ts                openapi-typescript 생성물 (수정 금지)
```

### 작업별 파일 위치

| 작업                                | 파일 또는 디렉터리                                 |
| ----------------------------------- | -------------------------------------------------- |
| 화면 추가 (사이드바 있음)           | `app/(ui)/(sidebar)/<route>/page.tsx`              |
| 화면 추가 (사이드바 없는 전체 화면) | `app/(ui)/<route>/page.tsx`                        |
| 사이드바 메뉴                       | `components/layout/sidebar.tsx` 의 `navigation`    |
| 백엔드 호출                         | `lib/api/<도메인>.ts`                              |
| API 주소 · 공통 헤더 · 캐시         | `lib/api/client.ts`                                |
| 계약 타입 갱신                      | `pnpm codegen` → `packages/api-client/schema.d.ts` |
| ESLint · Prettier · tsconfig        | `packages/coding-convention/`                      |

## 스크립트

`frontend/` 에서 실행한다.

| 명령             | 설명                                                         |
| ---------------- | ------------------------------------------------------------ |
| `pnpm dev`       | 개발 서버                                                    |
| `pnpm build`     | 프로덕션 빌드 (standalone)                                   |
| `pnpm lint`      | ESLint 검사 (`--max-warnings 0`)                             |
| `pnpm typecheck` | 워크스페이스 전체 `tsc --noEmit`                             |
| `pnpm test`      | Vitest                                                       |
| `pnpm format`    | Prettier 적용 (`format:check` 는 검사만)                     |
| `pnpm codegen`   | `contracts/openapi.json` → `packages/api-client/schema.d.ts` |

저장소 루트의 `make check`는 구조 및 계약 검사를 포함한 전체 검사를 실행한다.

## 아키텍처

### API 접근 경계

API base URL은 `lib/api/client.ts`에서만 참조한다. 컴포넌트와 도메인 API 모듈은
절대 URL이나 환경변수를 직접 사용하지 않는다.

다음 검사에서 이 경계를 검증한다.

- ESLint: `client.ts` 외부의 절대 URL, `fetch`, `process.env` 사용 검사
- `tests/architecture/test_05_frontend_boundary.py`: API 주소 설정 위치와 워크플로우
  엔진 직접 호출 검사

### API 모듈

`@ardp/api-client`는 OpenAPI `paths` 타입이 적용된 client factory를 제공한다. Portal은
base URL을 주입하고 `lib/api/<도메인>.ts`에서 기능별 오류 및 fallback 정책을 정의한다.

```ts
// lib/api/client.ts
type UncontractedPaths = UnknownJsonPaths<`/api/v1/data-connector/${string}`>;
export const apiClient = createApiClient<UncontractedPaths>({ baseUrl: BASE, ... });
```

```ts
// lib/api/datapacks.ts
export type { DataPackView } from "@ardp/api-client";

export async function loadDataPacks() {
  const { data, error } = await apiClient.GET("/api/v1/datapacks");
  return error ? [] : data;
}
```

경로, HTTP 메서드, 요청 및 응답 타입은 `GET`/`POST` 호출 시 OpenAPI 계약에서 추론된다.

## 규약

- OpenAPI에 정의된 응답 타입을 수동으로 다시 선언하지 않는다. 화면 전용 모델이 필요한
  경우에만 별도의 타입을 정의한다.
- Zod는 폼과 사용자 입력 검증에 사용한다. OpenAPI에 정의된 API 응답 타입을 Zod
  스키마로 중복 선언하지 않는다.
- `lib/api/connections.schema.ts`와 `jobs.schema.ts`는 `data-connector` 경로가 OpenAPI
  계약에 포함될 때까지 런타임 응답 검증에 사용한다. 계약 추가 후 해당 스키마를 제거한다.
- 저장된 검색, 대시보드 배치, 사용자 설정 등의 UI 상태가 영속성을 요구하는 경우
  `ardp-app-api`에서 API를 제공한다. Portal에 별도의 데이터베이스 계층을 추가하지 않는다.

## 관련 문서

- [ADR 0004 — 구조 축소](../docs/adr/0004-structure-reduction.md)
- [ADR 0009 — API gateway](../docs/adr/0009-api-as-gateway.md)
- [ADR 0008 — Data Connector](../docs/adr/0008-data-connector.md)
