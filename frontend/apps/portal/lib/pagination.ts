/**
 * 프론트 공통 목록 처리에 사용하는 페이지 구조.
 *
 * @remarks
 * API 함수의 반환 타입은 OpenAPI 생성 타입을 유지한다. 같은 구조의 응답을
 * 공통 컴포넌트나 유틸리티에서 받을 때 이 타입을 사용한다.
 */
export interface Page<T> {
  items: T[];
  /** 현재 페이지 번호. 1부터 시작. */
  page: number;
  /** 페이지당 행 수. */
  size: number;
  /** 조회 조건에 해당하는 전체 행 수. */
  total: number;
  /** 전체 페이지 수. */
  total_pages: number;
}

/** 조회 행 수 드롭다운의 선택지. */
export const PAGE_SIZE_OPTIONS = [10, 20, 30, 50] as const;

/** 목록 기본 페이지 크기. 리터럴로 좁혀지면 `useState` 세터가 다른 선택지를 거부한다. */
export const DEFAULT_PAGE_SIZE: number = PAGE_SIZE_OPTIONS[0];

/** 페이지 번호 자리에 들어가는 값. `gap` 은 생략 부호. */
export type PageToken = number | "gap";

/** 한 줄에 늘어놓을 번호 칸 수. 초과분은 생략 부호로 접음. */
const WINDOW = 7;

/**
 * 전체 건수를 페이지 수로 환산.
 *
 * @param total - 전체 건수
 * @param size - 페이지 크기
 * @returns 최소 1. 비어 있어도 페이지는 한 장
 */
export function pageCount(total: number, size: number): number {
  if (size <= 0) return 1;
  return Math.max(1, Math.ceil(total / size));
}

/**
 * 페이지 번호 버튼 구성. 양 끝은 항상 유지하고 가운데를 접음.
 *
 * @param page - 현재 페이지. **1부터** 시작
 * @param count - 전체 페이지 수
 * @returns 번호와 생략 부호가 섞인 배열
 */
export function pageTokens(page: number, count: number): PageToken[] {
  if (count <= WINDOW) return Array.from({ length: count }, (_, index) => index + 1);

  const current = Math.max(1, page);
  const near = new Set<number>([1, count, current, current - 1, current + 1]);

  // 끝에 붙으면 반대쪽으로 한 칸 더 펼침. 버튼 수를 일정하게 유지.
  if (current <= 3) [2, 3, 4].forEach((n) => near.add(n));
  if (current >= count - 2) [count - 1, count - 2, count - 3].forEach((n) => near.add(n));

  const shown = [...near].filter((n) => n >= 1 && n <= count).sort((a, b) => a - b);

  const tokens: PageToken[] = [];
  shown.forEach((n, index) => {
    // 앞 번호와 한 칸 차이면 생략 부호 대신 그 번호를 그대로 삽입.
    if (index > 0) {
      const previous = shown[index - 1];
      if (n - previous === 2) tokens.push(previous + 1);
      else if (n - previous > 2) tokens.push("gap");
    }
    tokens.push(n);
  });
  return tokens;
}

/**
 * 직접 입력한 쪽 번호를 이동 가능한 값으로 정리.
 *
 * @param input - 입력값. 공백·숫자 아닌 값·범위 밖을 모두 받는다
 * @param count - 전체 페이지 수
 * @returns 이동할 쪽 번호. 숫자로 읽을 수 없으면 `null`
 */
export function parsePageInput(input: string, count: number): number | null {
  const trimmed = input.trim();
  // `Number("")` 은 0 이라 빈 문자열이 1쪽 이동이 되는 것을 막는다.
  if (trimmed === "") return null;

  const parsed = Number(trimmed);
  if (!Number.isInteger(parsed)) return null;

  return Math.min(Math.max(parsed, 1), count);
}

/**
 * 현재 페이지에 해당하는 조각.
 *
 * @param items - 전체 목록
 * @param page - 현재 페이지. **1부터** 시작. 1 미만은 첫 쪽으로 다룬다
 * @param size - 페이지 크기
 */
export function pageSlice<T>(items: T[], page: number, size: number): T[] {
  const start = Math.max(0, Math.max(1, page) - 1) * size;
  return items.slice(start, start + size);
}
