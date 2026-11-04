/** 건수 표기. 천 단위 구분이 없으면 네 자리부터 자릿수를 세게 됨. */
export const formatCount = (value: number) => value.toLocaleString("ko-KR");
