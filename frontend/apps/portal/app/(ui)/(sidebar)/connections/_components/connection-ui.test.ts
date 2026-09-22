import { describe, expect, it } from "vitest";

import { statusView } from "./connection-ui";

// 커넥터의 ConnectionStatus 를 화면 어휘로 옮긴다. 원시 값이 그대로 나가면 안 된다.
describe("connection status view", () => {
  it.each([
    ["unverified", "미확인", "waiting"],
    ["ok", "정상", "success"],
    // 붙기는 하는데 느린 것이라 오류와 다르게 보인다.
    ["warning", "확인 필요", "review"],
    ["error", "오류", "error"],
  ] as const)("shows %s as %s", (status, label, tone) => {
    expect(statusView(status)).toEqual({ label, tone });
  });

  // 커넥터가 상태를 늘려도 화면이 깨지지 않아야 한다.
  it.each(["degraded", ""])("falls back to unverified for %s", (status) => {
    expect(statusView(status)).toEqual({ label: "미확인", tone: "waiting" });
  });
});
