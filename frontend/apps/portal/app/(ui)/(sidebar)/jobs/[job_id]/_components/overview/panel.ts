/** 처리 현황 탭의 카드 한 장. 섹션들이 같은 테두리·여백을 쓰도록 공유. */
export const panel = "bg-card min-w-0 rounded-xl border p-4";

/** 요약 칸 안의 텍스트형 링크·버튼. 후보 보기와 패키지 다운로드가 공유. */
export const textAction =
  "text-primary focus-visible:ring-ring inline-flex w-fit items-center gap-1.5 rounded-sm text-xs hover:underline focus-visible:outline-none focus-visible:ring-2";

/** 건수 표기. 천 단위 구분이 없으면 네 자리부터 자릿수를 세게 됨. */
export const format = (value: number) => value.toLocaleString("ko-KR");
