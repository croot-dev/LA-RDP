/** 1단계가 2단계로 넘기는 값. 서버 계약이 아니라 마법사 안에서만 도는 화면 상태. */
export type JobSourceSelection = {
  jobName: string;
  scanIds: number[];
};
