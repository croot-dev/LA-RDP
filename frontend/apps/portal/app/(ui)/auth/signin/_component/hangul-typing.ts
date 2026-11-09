const INITIALS = Array.from("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ");
const VOWELS = Array.from("ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ");
const FINALS = ["", ...Array.from("ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")];

const COMPOUND_VOWELS: Readonly<Record<string, string>> = {
  ㅘ: "ㅗ",
  ㅙ: "ㅗ",
  ㅚ: "ㅗ",
  ㅝ: "ㅜ",
  ㅞ: "ㅜ",
  ㅟ: "ㅜ",
  ㅢ: "ㅡ",
};

const COMPOUND_FINALS: Readonly<Record<string, string>> = {
  ㄳ: "ㄱㅅ",
  ㄵ: "ㄴㅈ",
  ㄶ: "ㄴㅎ",
  ㄺ: "ㄹㄱ",
  ㄻ: "ㄹㅁ",
  ㄼ: "ㄹㅂ",
  ㄽ: "ㄹㅅ",
  ㄾ: "ㄹㅌ",
  ㄿ: "ㄹㅍ",
  ㅀ: "ㄹㅎ",
  ㅄ: "ㅂㅅ",
};

type Syllable = { initial: number; vowel: number; final: number };

// Unicode §3.12: 현대 한글은 초성 19 × 중성 21 × 종성 28개의 조합이다.
// https://www.unicode.org/versions/Unicode17.0.0/core-spec/chapter-3/
function decompose(character: string): Syllable | null {
  if (character.length !== 1) return null;
  const offset = character.charCodeAt(0) - 0xac00;
  if (offset < 0 || offset >= 11172) return null;
  return {
    initial: Math.floor(offset / 588),
    vowel: Math.floor((offset % 588) / 28),
    final: offset % 28,
  };
}

function compose(initial: number, vowel: number, final = 0): string {
  return String.fromCharCode(0xac00 + initial * 588 + vowel * 28 + final);
}

function typeInitial(prefix: string, initial: string): string {
  const previous = decompose(prefix.slice(-1));
  if (!previous) return prefix + initial;

  const combinedFinal = previous.final
    ? Object.entries(COMPOUND_FINALS).find(
        ([, parts]) => parts === FINALS[previous.final] + initial,
      )?.[0]
    : initial;
  const final = FINALS.indexOf(combinedFinal ?? "");
  if (final <= 0) return prefix + initial;

  // 가 + ㄴ → 간 → 가나처럼 다음 모음이 입력되기 전에는 앞 음절의 받침이 된다.
  return prefix.slice(0, -1) + compose(previous.initial, previous.vowel, final);
}

/** 한글 조합 단계와 비한글 grapheme을 보존하는 타이핑 프레임. 마지막 프레임은 NFC 원문이다. */
export function createHangulTypingFrames(text: string): string[] {
  const frames: string[] = [];
  const segments = new Intl.Segmenter("ko", { granularity: "grapheme" }).segment(
    text.normalize("NFC"),
  );
  let prefix = "";

  for (const { segment } of segments) {
    const syllable = decompose(segment);
    if (syllable) {
      const { initial, vowel, final } = syllable;
      frames.push(typeInitial(prefix, INITIALS[initial]));

      const firstVowel = COMPOUND_VOWELS[VOWELS[vowel]];
      if (firstVowel) frames.push(prefix + compose(initial, VOWELS.indexOf(firstVowel)));
      frames.push(prefix + compose(initial, vowel));

      const firstFinal = COMPOUND_FINALS[FINALS[final]]?.[0];
      if (firstFinal) frames.push(prefix + compose(initial, vowel, FINALS.indexOf(firstFinal)));
      if (final) frames.push(prefix + segment);
    } else {
      frames.push(prefix + segment);
    }
    prefix += segment;
  }

  return frames;
}
