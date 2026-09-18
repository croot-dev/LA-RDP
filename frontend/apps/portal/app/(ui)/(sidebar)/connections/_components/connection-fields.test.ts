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
  it("locks direction and type when editing an existing Connection", () => {
    const html = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        editing: true,
        draft: emptyConnectionDraft(),
      }),
    );
    // 잠긴 값은 입력이 아니라 읽기 전용 표시로 나온다.
    expect(html).not.toContain('type="radio"');
    expect(html).not.toContain('id="connection-type"');
    expect(html).toContain("Source");
    expect(html).toContain("용도와 유형은 등록 후 변경할 수 없습니다");
  });

  it("shows both direction choices with the current value checked", () => {
    const html = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        draft: { ...emptyConnectionDraft(), direction_type: "destination" },
      }),
    );
    expect(html).toContain("수집할 원천");
    expect(html).toContain("저장할 위치");
    expect(html.match(/<input[^>]*value="destination"[^>]*>/)?.[0]).toContain("checked");
    expect(html.match(/<input[^>]*value="source"[^>]*>/)?.[0]).not.toContain("checked");
  });

  // Job 에서 들어온 등록은 용도가 정해져 있다. 유형은 여전히 고를 수 있어야 한다.
  it("fixes the direction but keeps the type selectable", () => {
    const html = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        directionLocked: true,
        draft: { ...emptyConnectionDraft(), direction_type: "destination" },
      }),
    );
    expect(html).toContain("Destination");
    expect(html).not.toContain('type="radio"');
    expect(html).toContain('id="connection-type"');
  });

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
