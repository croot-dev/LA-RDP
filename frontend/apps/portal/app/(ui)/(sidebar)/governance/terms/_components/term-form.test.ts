import { describe, expect, it } from "vitest";

import {
  createFromTermDraft,
  validateTermDraft,
  validateTermUpdate,
  updateFromTermDraft,
} from "./term-form";

describe("용어 등록 입력", () => {
  it("공백만 입력한 필수값을 거부한다", () => {
    expect(
      Object.keys(validateTermDraft({ domain_cd: " ", term_nm: "\t", description: "\n" })),
    ).toEqual(["domain_cd", "term_nm", "description"]);
  });

  it("용어명의 200자 경계를 검증한다", () => {
    const draft = { domain_cd: "SALES", term_nm: "가".repeat(200), description: "설명" };
    expect(validateTermDraft(draft)).toEqual({});
    expect(validateTermDraft({ ...draft, term_nm: "가".repeat(201) }).term_nm).toBeTruthy();
  });

  it("앞뒤 공백을 제거하고 설명의 줄바꿈을 보존한다", () => {
    expect(
      createFromTermDraft({
        domain_cd: " SALES ",
        term_nm: " 매출액 ",
        description: " 정의\n사용 기준 ",
      }),
    ).toEqual({ domain_cd: "SALES", term_nm: "매출액", description: "정의\n사용 기준" });
  });
});

describe("기본정보 수정 입력", () => {
  it("도메인 없이 수정 가능한 필드만 검증한다", () => {
    expect(validateTermUpdate({ term_nm: "매출액", description: "정의" })).toEqual({});
    expect(Object.keys(validateTermUpdate({ term_nm: " ", description: "\n" }))).toEqual([
      "term_nm",
      "description",
    ]);
  });

  it("수정 요청에 도메인을 섞지 않고 앞뒤 공백을 제거한다", () => {
    const draft = { domain_cd: "COMMON", term_nm: " 매출액 ", description: " 정의\n기준 " };
    expect(updateFromTermDraft(draft)).toEqual({ term_nm: "매출액", description: "정의\n기준" });
  });
});
