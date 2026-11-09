import { describe, expect, it } from "vitest";

import { createHangulTypingFrames } from "./hangul-typing";

describe("createHangulTypingFrames", () => {
  it.each([
    ["데", ["ㄷ", "데"]],
    ["합", ["ㅎ", "하", "합"]],
    ["과", ["ㄱ", "고", "과"]],
    ["꿰", ["ㄲ", "꾸", "꿰"]],
    ["값", ["ㄱ", "가", "갑", "값"]],
    ["읽", ["ㅇ", "이", "일", "읽"]],
    ["쌍", ["ㅆ", "싸", "쌍"]],
  ])("%s의 초성·겹모음·겹받침을 입력 순서로 조합한다", (text, frames) => {
    expect(createHangulTypingFrames(text)).toEqual(frames);
  });

  it("다음 음절의 모음이 입력될 때 임시 받침을 초성으로 옮긴다", () => {
    expect(createHangulTypingFrames("가나")).toEqual(["ㄱ", "가", "간", "가나"]);
    expect(createHangulTypingFrames("갈가")).toEqual(["ㄱ", "가", "갈", "갉", "갈가"]);
    expect(createHangulTypingFrames("갑사")).toEqual(["ㄱ", "가", "갑", "값", "갑사"]);
    expect(createHangulTypingFrames("각다")).toEqual(["ㄱ", "가", "각", "각ㄷ", "각다"]);
  });

  it("영문·공백·문장부호·줄바꿈은 유지하고 단어 경계를 넘어 조합하지 않는다", () => {
    expect(createHangulTypingFrames("AI 가,\n나.")).toEqual([
      "A",
      "AI",
      "AI ",
      "AI ㄱ",
      "AI 가",
      "AI 가,",
      "AI 가,\n",
      "AI 가,\nㄴ",
      "AI 가,\n나",
      "AI 가,\n나.",
    ]);
  });

  it("분해된 한글은 정규화하고 이모지·결합 문자는 중간에서 자르지 않는다", () => {
    expect(createHangulTypingFrames("한".normalize("NFD"))).toEqual(["ㅎ", "하", "한"]);
    expect(createHangulTypingFrames("👩‍💻👍🏽e\u0301")).toEqual(["👩‍💻", "👩‍💻👍🏽", "👩‍💻👍🏽é"]);
    expect(createHangulTypingFrames("ㄱㅏ")).toEqual(["ㄱ", "ㄱㅏ"]);
    expect(createHangulTypingFrames("")).toEqual([]);
  });

  it("로그인 문구의 받침 조합과 최종 두 줄을 보존한다", () => {
    const headline = "데이터를 연결하고,\nAI를 준비합니다.";
    const frames = createHangulTypingFrames(headline);
    expect(frames).toContain("데이터를 여");
    expect(frames).toContain("데이터를 연");
    expect(frames).toContain("데이터를 연결하고,\nAI를 준비합");
    expect(frames.at(-1)).toBe(headline);
  });

  it("현대 한글 11,172자의 마지막 프레임은 원래 음절과 같다", () => {
    for (let codePoint = 0xac00; codePoint <= 0xd7a3; codePoint += 1) {
      const syllable = String.fromCharCode(codePoint);
      expect(createHangulTypingFrames(syllable).at(-1)).toBe(syllable);
    }
  });
});
