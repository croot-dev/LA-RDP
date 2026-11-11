"use client";
import { useEffect, useRef, useState } from "react";

import { useScrollToPageBottom } from "@/hooks/use-scroll-to-page-bottom";

/** 전체 화면 중 Dialog·Popover 를 띄울 컨테이너. body 에 띄우면 전체 화면 요소 밖이라 미표시. */
export function fullscreenContainer(): HTMLElement | undefined {
  if (typeof document === "undefined") return undefined;
  return document.fullscreenElement instanceof HTMLElement ? document.fullscreenElement : undefined;
}

/** 분석 영역의 최소 높이를 확보하고 큰 화면에서는 남은 세로 공간까지 사용한다. 마운트되면 페이지를 맨 아래로 스크롤한다. */
export function useWorkspace() {
  const ref = useRef<HTMLElement>(null);
  const [size, setSize] = useState({ width: 1280, height: 780 });
  const [fullscreen, setFullscreen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const update = () => {
      const expanded = document.fullscreenElement === element;
      const rect = element.getBoundingClientRect();
      const viewportHeight = window.innerHeight;
      const next = {
        width: rect.width,
        height: expanded
          ? viewportHeight
          : Math.max(780, Math.round(viewportHeight * 0.85), viewportHeight - rect.top - 16),
      };
      setSize((current) =>
        current.width === next.width && current.height === next.height ? current : next,
      );
      setFullscreen(expanded);
    };
    const observer = new ResizeObserver(update);
    observer.observe(element);
    if (element.parentElement) observer.observe(element.parentElement);
    const container = element.closest(".ardp-page-container");
    if (container) observer.observe(container);
    window.addEventListener("resize", update);
    document.addEventListener("fullscreenchange", update);
    update();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", update);
      document.removeEventListener("fullscreenchange", update);
    };
  }, []);
  // 높이를 잰 위 effect 다음에 실행되어야 늘어난 높이 기준으로 이동
  useScrollToPageBottom();
  const toggle = async () => {
    try {
      setError(null);
      if (document.fullscreenElement === ref.current) await document.exitFullscreen();
      else await ref.current?.requestFullscreen();
    } catch {
      setError("전체 화면을 열 수 없습니다.");
    }
  };
  return { ref, ...size, fullscreen, toggle, error };
}
