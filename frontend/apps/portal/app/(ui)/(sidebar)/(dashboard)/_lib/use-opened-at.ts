"use client";

import type { Dayjs } from "dayjs";
import { useEffect, useState } from "react";

import day from "@/lib/dayjs";

/**
 * 화면을 연 시각. 브라우저 시간대 기준.
 *
 * @remarks
 * 첫 렌더는 `null`. 서버와 브라우저의 시계·시간대가 달라 서버 렌더 값을 쓰면 hydration 불일치.
 */
export function useOpenedAt(): Dayjs | null {
  const [openedAt, setOpenedAt] = useState<Dayjs | null>(null);

  useEffect(() => {
    setOpenedAt(day());
  }, []);

  return openedAt;
}
