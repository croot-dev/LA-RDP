import { describe, expect, it } from "vitest";

import { validateExpressionDraft } from "./expression-form";

const types = [{ code: "SYNONYM" }, { code: "ABBREVIATION" }];

describe("표현 추가 검증", () => {
  it("공백 표현과 선택하지 않은 유형을 거부한다", () => {
    expect(validateExpressionDraft({ expression: " \t", expression_type: "" }, [], types)).toEqual({
      expression: "표현을 입력해 주세요.",
      expression_type: "표현 유형을 선택해 주세요.",
    });
  });

  it("유형이 달라도 같은 표현은 중복으로 처리한다", () => {
    expect(
      validateExpressionDraft(
        { expression: " 매출 ", expression_type: "ABBREVIATION" },
        [{ expression: "매출" }],
        types,
      ).expression,
    ).toContain("이미 등록된 표현");
  });

  it("200자 경계와 서버에서 제공하지 않은 유형을 검증한다", () => {
    const draft = { expression: "가".repeat(200), expression_type: "SYNONYM" };
    expect(validateExpressionDraft(draft, [], types)).toEqual({});
    expect(
      validateExpressionDraft({ ...draft, expression: "가".repeat(201) }, [], types).expression,
    ).toBeTruthy();
    expect(
      validateExpressionDraft({ ...draft, expression_type: "UNKNOWN" }, [], types).expression_type,
    ).toBeTruthy();
  });
});
