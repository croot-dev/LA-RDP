import { describe, expect, it } from "vitest";

import { classifyConfidence, DEFAULT_CONFIDENCE_THRESHOLDS } from "./confidence";

describe("confidence classification", () => {
  it.each([
    [0, "red"],
    [0.49, "red"],
    [0.5, "yellow"],
    [0.84, "yellow"],
    [0.85, "green"],
    [1, "green"],
  ] as const)("classifies boundary %s as %s", (score, expected) => {
    expect(classifyConfidence(score, DEFAULT_CONFIDENCE_THRESHOLDS)).toBe(expected);
  });

  it.each([null, -0.1, 1.1, NaN, Infinity])("keeps absent or invalid score %s unknown", (score) => {
    expect(classifyConfidence(score, DEFAULT_CONFIDENCE_THRESHOLDS)).toBeNull();
  });
});
