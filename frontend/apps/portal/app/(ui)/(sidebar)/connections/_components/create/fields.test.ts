import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ConnectionFields } from "./fields";
import { emptyConnectionDraft, resetDraftForType } from "./form";

const commonProps = {
  errors: {},
  showPassword: false,
  collectionUnlocked: true,
  types: [],
  onFieldChange: () => undefined,
  onTypeChange: () => undefined,
  onTogglePassword: () => undefined,
};

describe("ConnectionFields", () => {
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

  // 어디를 수집할지는 연결된 뒤에 정한다. 붙지도 않는 서버의 스키마를 먼저 받지 않는다.
  it("hides the collection section until the connection is verified", () => {
    const locked = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        collectionUnlocked: false,
        draft: emptyConnectionDraft(),
      }),
    );

    expect(locked).not.toContain("수집 정보");
    expect(locked).not.toContain('id="connection-schema-name"');
    // 접속 대상 자체인 데이터베이스명은 그대로 남는다.
    expect(locked).toContain('id="connection-path"');
  });

  // 서버가 화면보다 먼저 유형을 늘릴 수 있다. 그때도 기본 정보는 그린다.
  it("still renders the basics for a type it has no form for", () => {
    const html = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        draft: { ...emptyConnectionDraft(), connection_type: "mysql" },
      }),
    );

    expect(html).toContain('id="connection-name"');
    expect(html).not.toContain("접속 정보");
  });

  // FTP 는 시작 경로가 접속 정보라 따로 받을 수집 범위가 없다.
  it("gives FTP no collection section", () => {
    const html = renderToStaticMarkup(
      createElement(ConnectionFields, {
        ...commonProps,
        draft: resetDraftForType(emptyConnectionDraft(), "ftp"),
      }),
    );

    expect(html).not.toContain("수집 정보");
    expect(html).toContain("시작 경로");
  });
});
