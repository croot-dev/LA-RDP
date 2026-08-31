import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ConnectionFields } from "./connection-fields";
import { emptyConnectionDraft, resetDraftForType } from "./connection-form";

const commonProps = {
  errors: {},
  editing: false,
  showPassword: false,
  types: [],
  onFieldChange: () => undefined,
  onTypeChange: () => undefined,
  onTogglePassword: () => undefined,
};

describe("ConnectionFields", () => {
  it("renders the connection fields for the selected type", () => {
    const postgres = renderToStaticMarkup(
      createElement(ConnectionFields, { ...commonProps, draft: emptyConnectionDraft() }),
    );
    const ftp = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        draft: resetDraftForType(emptyConnectionDraft(), "ftp"),
      }),
    );

    expect(postgres).toContain("데이터베이스명");
    expect(postgres).toContain("SSL 연결 사용");
    expect(ftp).toContain("시작 경로");
    expect(ftp).toContain("Passive 모드 사용");
  });
});
