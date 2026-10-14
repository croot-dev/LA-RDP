import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ConfidenceThresholdControl } from "./confidence-threshold-control";

describe("confidence threshold control", () => {
  it("exposes two distinct keyboard-accessible slider thumbs and classification counts", () => {
    const markup = renderToStaticMarkup(
      createElement(ConfidenceThresholdControl, {
        value: { yellowMin: 0.5, greenMin: 0.85 },
        counts: { green: 10, yellow: 4, red: 2, unknown: 1 },
        onChange: () => undefined,
      }),
    );
    expect(markup.match(/role="slider"/g)).toHaveLength(2);
    expect(markup).toContain('aria-label="주의 분류 시작 임계값"');
    expect(markup).toContain('aria-label="높음 분류 시작 임계값"');
    expect(markup).toContain('tabindex="0"');
    expect(markup).toContain("10개");
    expect(markup).toContain("미정");
  });

  it("disables the slider until block data can be classified", () => {
    const markup = renderToStaticMarkup(
      createElement(ConfidenceThresholdControl, {
        value: { yellowMin: 0.5, greenMin: 0.85 },
        counts: { green: 0, yellow: 0, red: 0, unknown: 0 },
        onChange: () => undefined,
        disabled: true,
      }),
    );
    expect(markup).toContain('data-disabled=""');
    expect(markup).toContain("disabled");
  });
});
