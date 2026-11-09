"use client";

import { useEffect, useState } from "react";

import styles from "./brand-panel.module.css";
import { createHangulTypingFrames } from "./hangul-typing";

const HEADLINE = "데이터를 연결하고,\nAI를 준비합니다.";
const FRAMES = createHangulTypingFrames(HEADLINE);
const MOTION_QUERY = "(min-width: 1024px) and (prefers-reduced-motion: no-preference)";
const INITIAL_DELAY_MS = 500;
const REPEAT_INTERVAL_MS = 12_000;

function frameDelay(text: string): number {
  if (text.endsWith("\n")) return 320;
  if (text.endsWith(",")) return 180;
  if (text.endsWith(" ")) return 80;
  return 65;
}

export function BrandHeadline() {
  const [frameIndex, setFrameIndex] = useState(-1);

  useEffect(() => {
    const media = window.matchMedia(MOTION_QUERY);
    let timer: ReturnType<typeof setTimeout> | undefined;
    let running = false;
    let current = -1;
    let cycleStartedAt = 0;

    function startCycle() {
      current = -1;
      cycleStartedAt = performance.now();
      advance();
    }

    function advance() {
      current += 1;
      setFrameIndex(current);
      if (current < FRAMES.length - 1) {
        timer = setTimeout(advance, frameDelay(FRAMES[current]));
      } else {
        // 완성 문구를 유지하다가 이전 타이핑 시작으로부터 12초가 되면 다시 재생한다.
        const remaining = REPEAT_INTERVAL_MS - (performance.now() - cycleStartedAt);
        timer = setTimeout(startCycle, Math.max(0, remaining));
      }
    }

    function syncMotion() {
      if (!media.matches) {
        // 재생 중 화면이 숨겨지거나 모션 줄이기를 켜면 완성 문구로 마무리한다.
        if (running) {
          clearTimeout(timer);
          running = false;
          setFrameIndex(FRAMES.length - 1);
        }
        return;
      }
      if (running) return;
      running = true;
      timer = setTimeout(startCycle, INITIAL_DELAY_MS);
    }

    syncMotion();
    media.addEventListener("change", syncMotion);
    return () => {
      clearTimeout(timer);
      media.removeEventListener("change", syncMotion);
    };
  }, []);

  const typing = frameIndex >= 0 && frameIndex < FRAMES.length - 1;

  return (
    <h2
      aria-label={HEADLINE.replace("\n", " ")}
      className={`${styles.headline} mt-5 text-[clamp(2rem,2.5vw,2.625rem)] font-semibold leading-[1.28] tracking-[-0.04em]`}
    >
      <span aria-hidden="true" className={styles.headlineLayout}>
        {HEADLINE}
      </span>
      <span aria-hidden="true" className={styles.headlineTyping} data-typing={typing}>
        {FRAMES[frameIndex] ?? ""}
      </span>
      <noscript>
        <span aria-hidden="true" className={styles.headlineFallback}>
          {HEADLINE}
        </span>
      </noscript>
    </h2>
  );
}
