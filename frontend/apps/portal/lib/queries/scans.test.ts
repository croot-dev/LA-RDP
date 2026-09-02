import { describe, expect, it } from "vitest";

import type { Scan } from "@/lib/api/scans";

import { isScanLive } from "./scans";

const scan = (status: string) => ({ scan_id: 1, status }) as Scan;

describe("scans still worth polling", () => {
  // 종료된 스캔을 식별하지 못하면 폴링이 무한 반복.
  it("stops for anything that will not change again", () => {
    for (const status of ["done", "failed", "cancelled", "canceled", "DONE"]) {
      expect(isScanLive(scan(status))).toBe(false);
    }
  });

  it("keeps going while a scan is queued or running", () => {
    expect(isScanLive(scan("queued"))).toBe(true);
    expect(isScanLive(scan("running"))).toBe(true);
  });

  // 미지의 status 를 종료로 간주하면 진행 중인 스캔의 갱신이 중단.
  it("keeps going on a status it does not know", () => {
    expect(isScanLive(scan("whatever"))).toBe(true);
  });
});
