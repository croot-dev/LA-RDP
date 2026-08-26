import { describe, expect, it } from "vitest";

import { patchConnection } from "./store";

describe("connection status invalidation", () => {
  it("returns a tested connection to unchecked when its password changes", () => {
    const updated = patchConnection("conn-03", {}, "replacement-secret");

    expect(updated?.status).toBe("unchecked");
    expect(updated?.checked_at).toBe("");
  });

  it("returns a tested connection to unchecked when its config changes", () => {
    const updated = patchConnection("conn-02", { config: { passive: false } });

    expect(updated?.status).toBe("unchecked");
    expect(updated?.status_message).toBe("");
  });
});
