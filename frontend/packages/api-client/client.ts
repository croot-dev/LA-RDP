import createClient, { type ClientOptions } from "openapi-fetch";

import type { paths } from "./schema";

type UnknownJsonOperation = {
  parameters: {
    query?: Record<string, unknown>;
    header?: Record<string, unknown>;
    path?: Record<string, unknown>;
    cookie?: Record<string, unknown>;
  };
  requestBody?: {
    content: { "application/json": unknown };
  };
  responses: {
    200: {
      headers: Record<string, unknown>;
      content: { "application/json": unknown };
    };
    default: {
      headers: Record<string, unknown>;
      content: { "application/json": unknown };
    };
  };
};

/** OpenAPI에 아직 없는 JSON GET/POST 경로를 같은 client에서 쓰기 위한 임시 타입. */
export type UnknownJsonPaths<Path extends string> = Record<
  Path,
  {
    parameters: UnknownJsonOperation["parameters"];
    get: UnknownJsonOperation;
    post: UnknownJsonOperation;
    put: UnknownJsonOperation;
    patch: UnknownJsonOperation;
    delete: UnknownJsonOperation;
  }
>;

/**
 * OpenAPI 계약으로 경로·메서드·요청·응답을 추론하는 HTTP client를 만든다.
 *
 * 환경변수, 인증 방식, fallback 정책은 사용하는 앱이 options로 결정한다.
 */
export function createApiClient<AdditionalPaths extends {} = {}>(
  options: ClientOptions = {},
) {
  return createClient<paths & AdditionalPaths>(options);
}

export type ApiClient<AdditionalPaths extends {} = {}> = ReturnType<
  typeof createApiClient<AdditionalPaths>
>;
