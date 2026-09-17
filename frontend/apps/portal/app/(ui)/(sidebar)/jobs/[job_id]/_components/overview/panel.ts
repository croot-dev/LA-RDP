/** 처리 현황 탭의 카드 한 장. 섹션들이 같은 테두리·여백을 쓰도록 공유. */
export const panel = "bg-card min-w-0 rounded-xl border p-4";

/** 건수 표기. 천 단위 구분이 없으면 네 자리부터 자릿수를 세게 됨. */
export const format = (value: number) => value.toLocaleString("ko-KR");
