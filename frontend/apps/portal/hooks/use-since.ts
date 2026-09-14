"use client";

import { useEffect, useState } from "react";

import day from "@/lib/dayjs";

/**
 * 어떤 시각이 지금으로부터 얼마나 지난 것인지 나타내는 문구.
 *
 * @remarks
 * 첫 렌더는 `null` 이다. 서버와 브라우저의 시계가 달라 서버가 그린 값을 그대로 두면
 * hydration 이 깨진다.
 *
 * @param at - 기준 시각. ISO 8601. 미지정 시 갱신 중단
 * @param live - `false` 면 갱신하지 않는다. 끝난 Job 에 사용
 * @returns `2시간 전` 형식. 그릴 수 없으면 `null`
 */
export function useSince(at: string | null | undefined, live = true): string | null {
  const [text, setText] = useState<string | null>(null);

  useEffect(() => {
    if (!at) {
      setText(null);
      return;
    }

    const parsed = day(at);
    if (!parsed.isValid()) {
      setText(null);
      return;
    }

    const read = () => setText(parsed.fromNow());
    read();
    if (!live) return;

    const timer = setInterval(read, 1_000);
    return () => clearInterval(timer);
  }, [at, live]);

  return text;
}
