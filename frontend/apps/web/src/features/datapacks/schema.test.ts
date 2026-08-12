import { describe, expect, it } from "vitest";

import { dataPackList, dataPackRow } from "./schema";

// BFF 계약의 «화면용 모양»을 검증한다. 백엔드가 모르는 등급을 보내더라도
// 화면이 통째로 죽으면 안 된다 — 목록은 떠야 하고, 등급만 안전한 기본값이 된다.
describe("datapack 화면 계약", () => {
  it("정상 행을 통과시킨다", () => {
    const row = dataPackRow.parse({
      pack_id: "abc",
      run_id: "run-1",
      partition: "2026-08-01|handbook",
      created_at: "2026-08-01T00:00:00+00:00",
      classification: "confidential",
      record_count: 12,
      uri: "file:///pack.json",
      published_uri: "file:///pointer.json",
    });
    expect(row.classification).toBe("confidential");
  });

  it("모르는 등급은 화면을 죽이지 않고 기본값으로 내려앉는다", () => {
    const row = dataPackRow.parse({
      pack_id: "abc",
      run_id: "run-1",
      partition: null,
      created_at: "t",
      classification: "top-secret",
      record_count: 0,
      uri: "file:///pack.json",
      published_uri: "file:///pointer.json",
    });
    expect(row.classification).toBe("internal");
  });

  it("필수 필드가 빠지면 «조용히 통과»시키지 않는다", () => {
    expect(() => dataPackList.parse([{ pack_id: "abc" }])).toThrow();
  });
});
