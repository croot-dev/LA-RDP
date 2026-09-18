import { describe, expect, it } from "vitest";

import { messageOf } from "./use-form-submit";

describe("submit failure message", () => {
  it("takes the message from an Error", () => {
    expect(messageOf(new Error("연결 테스트 실패"))).toBe("연결 테스트 실패");
  });

  // API 계층이 던지는 것은 대부분 Error 지만, 응답 본문이 그대로 올 수도 있다.
  it("takes detail from a FastAPI response body", () => {
    expect(messageOf({ detail: "경로를 찾을 수 없습니다" })).toBe("경로를 찾을 수 없습니다");
  });

  it("stringifies a detail that is not text", () => {
    expect(messageOf({ detail: { loc: ["body", "name"] } })).toBe('{"loc":["body","name"]}');
  });

  it("falls back to the value itself", () => {
    expect(messageOf("네트워크 오류")).toBe("네트워크 오류");
  });

  // `null` · `undefined` 를 문자열로 만들면 화면에 `null` 이 그대로 노출된다.
  it("replaces an absent body with readable text", () => {
    expect(messageOf(null)).toBe("응답 본문 없음");
    expect(messageOf(undefined)).toBe("응답 본문 없음");
  });
});
