import { describe, expect, it } from "vitest";

import { shouldPreventBackdropClose } from "./detail-page-container";

describe("shouldPreventBackdropClose", () => {
  it("prevents backdrop close when backdrop dismissal is disabled or the page is busy", () => {
    expect(shouldPreventBackdropClose(false, false)).toBe(true);
    expect(shouldPreventBackdropClose(true, true)).toBe(true);
    expect(shouldPreventBackdropClose(true, false)).toBe(false);
  });
});
