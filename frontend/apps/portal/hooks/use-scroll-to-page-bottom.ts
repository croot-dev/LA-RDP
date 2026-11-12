"use client";

import { useEffect, useRef } from "react";

/**
 * 화면에 들어오면 페이지를 맨 아래로 한 번 스크롤. 화면 아래쪽의 큰 작업 영역이 바로 보이게 함.
 *
 * @remarks
 * 높이 변경이 반영된 다음 프레임에 계산. 한 번 이동한 뒤에는 `ready` 가 다시 바뀌어도 이동하지 않음.
 *
 * @param ready - 작업 영역의 높이가 정해진 상태. 기본 `true`
 */
export function useScrollToPageBottom(ready = true) {
  const done = useRef(false);
  useEffect(() => {
    if (!ready || done.current) return;
    const frame = window.requestAnimationFrame(() => {
      done.current = true;
      window.scrollTo({
        top: document.documentElement.scrollHeight,
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "instant"
          : "smooth",
      });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [ready]);
}
