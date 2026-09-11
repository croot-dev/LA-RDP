import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { cancelScan, getScanSelectedCount, type Scan } from "./scans";

/** `lib/api/client` 이 첫 요청 시 읽는 값. 미설정 시 예외 발생. */
beforeEach(() => {
  vi.stubEnv("NEXT_PUBLIC_API_HOST", "localhost");
  vi.stubEnv("NEXT_PUBLIC_API_PORT", "8000");
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

const scan = (status: string) => ({ scan_id: 7, status }) as Scan;

/**
 * 요청 경로별 응답을 반환하는 `fetch` 대역.
 *
 * @param routes - 경로별 상태 코드와 본문
 * @returns 호출된 `메서드 경로` 목록. 호출 순서 유지
 */
function stubFetch(routes: Record<string, { status: number; body: unknown }>) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", (input: Request | string, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input.url);
    const method = init?.method ?? (typeof input === "string" ? "GET" : input.method);
    calls.push(`${method} ${url.pathname}`);

    const match = routes[url.pathname];
    if (!match) throw new Error(`대역에 없는 경로: ${url.pathname}`);
    return Promise.resolve(
      new Response(JSON.stringify(match.body), {
        status: match.status,
        headers: { "content-type": "application/json" },
      }),
    );
  });
  return calls;
}

const CANCEL = "/api/v1/data-connector/scans/7/cancel";
const DETAIL = "/api/v1/data-connector/scans/7";

describe("registration selection summary", () => {
  it("uses the scan-wide selected count instead of the returned page length", async () => {
    stubFetch({ [`${DETAIL}/items`]: { status: 200, body: { items: [{}], selected_count: 123 } } });
    expect(await getScanSelectedCount(7)).toBe(123);
  });
  it("does not disguise a failed summary request as zero selected files", async () => {
    stubFetch({ [`${DETAIL}/items`]: { status: 500, body: { detail: "unavailable" } } });
    await expect(getScanSelectedCount(7)).rejects.toThrow("선택한 파일 수");
  });
});

describe("cancelling a scan", () => {
  it("reports the cancellation when the server accepts it", async () => {
    const calls = stubFetch({ [CANCEL]: { status: 200, body: scan("cancelled") } });

    const result = await cancelScan(7);

    expect(result.cancelled).toBe(true);
    expect(result.scan.status).toBe("cancelled");
    // 취소 성공 시 상태 재조회 불필요.
    expect(calls).toEqual([`POST ${CANCEL}`]);
  });

  // 스캔이 짧으면 버튼을 누른 시점에 이미 완료. 드문 경합이 아니라 흔한 경로.
  it("fetches the finished scan when it was already too late", async () => {
    const calls = stubFetch({
      [CANCEL]: {
        status: 409,
        body: { code: "scan_not_cancellable", detail: "이미 끝난 스캔이다", status: 409 },
      },
      [DETAIL]: { status: 200, body: scan("done") },
    });

    const result = await cancelScan(7);

    expect(result.cancelled).toBe(false);
    expect(result.scan.status).toBe("done");
    expect(calls).toEqual([`POST ${CANCEL}`, `GET ${DETAIL}`]);
  });

  it("still fails on errors that are not a finished scan", async () => {
    stubFetch({
      [CANCEL]: { status: 404, body: { code: "not_found", detail: "없는 스캔이다" } },
    });

    await expect(cancelScan(7)).rejects.toThrow("스캔 취소 실패");
  });
});
