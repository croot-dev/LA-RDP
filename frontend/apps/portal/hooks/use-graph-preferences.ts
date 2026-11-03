"use client";

import { useEffect, useState } from "react";

/**
 * 그래프 테마와 동작 줄이기 설정.
 *
 * @remarks
 * 다크 모드는 `html` 의 `dark` 클래스, 동작 줄이기는 `prefers-reduced-motion` 기준.
 * 값이 같으면 이전 객체를 유지해 차트 옵션 재계산 방지.
 */
export function useGraphPreferences() {
  const [preferences, setPreferences] = useState({ dark: false, reducedMotion: false });
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => {
      const dark = document.documentElement.classList.contains("dark");
      const reducedMotion = media.matches;
      setPreferences((current) =>
        current.dark === dark && current.reducedMotion === reducedMotion
          ? current
          : { dark, reducedMotion },
      );
    };
    const observer = new MutationObserver(update);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    media.addEventListener("change", update);
    update();
    return () => {
      observer.disconnect();
      media.removeEventListener("change", update);
    };
  }, []);
  return preferences;
}
