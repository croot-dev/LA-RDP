"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

/** 클릭 후 이 시간 안에 끝나면 막대를 띄우지 않는다. 짧은 전환에서 깜빡이지 않게. */
const SHOW_AFTER_MS = 150;

/** 다 찬 막대를 잠깐 두었다 지운다. */
const HIDE_AFTER_MS = 200;

/** {@link startsNavigation} 이 보는 클릭 정보. */
export type ClickIntent = {
  defaultPrevented: boolean;
  button: number;
  modified: boolean;
  href: string | null;
  target: string | null;
  download: boolean;
};

/**
 * 이 클릭이 페이지 전환을 일으키는지.
 *
 * @param at - 현재 주소.
 */
export function startsNavigation(intent: ClickIntent, at: URL) {
  if (intent.defaultPrevented || intent.button !== 0 || intent.modified) return false;
  if (!intent.href || intent.download) return false;
  if (intent.target && intent.target !== "_self") return false;

  let url: URL;
  try {
    url = new URL(intent.href, at.href);
  } catch {
    return false;
  }

  if (url.origin !== at.origin) return false;

  // 해시만 다른 링크는 페이지를 새로 그리지 않는다.
  return url.pathname !== at.pathname || url.search !== at.search;
}

function intentOf(event: MouseEvent): ClickIntent {
  const anchor = (event.target as Element | null)?.closest?.("a") ?? null;

  return {
    defaultPrevented: event.defaultPrevented,
    button: event.button,
    modified: event.metaKey || event.ctrlKey || event.shiftKey || event.altKey,
    href: anchor?.getAttribute("href") ?? null,
    target: anchor?.getAttribute("target") ?? null,
    download: anchor?.hasAttribute("download") ?? false,
  };
}

/**
 * 페이지 전환 중 상단에 표시하는 진행 막대.
 *
 * @remarks
 * App Router 는 전환 상태를 전역으로 알려주지 않아 링크 클릭으로 시작하고 경로가
 * 바뀌면 끝낸다. 뒤로가기는 클릭이 없어 막대 없이 넘어간다.
 */
export function RouteProgress() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [state, setState] = useState<"idle" | "loading" | "done">("idle");
  const showTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const hideTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    function onClick(event: MouseEvent) {
      if (!startsNavigation(intentOf(event), new URL(window.location.href))) return;
      if (showTimer.current) clearTimeout(showTimer.current);
      showTimer.current = setTimeout(() => setState("loading"), SHOW_AFTER_MS);
    }

    document.addEventListener("click", onClick, { capture: true });
    return () => document.removeEventListener("click", onClick, { capture: true });
  }, []);

  // 경로가 바뀌면 전환이 끝난 것이다.
  useEffect(() => {
    if (showTimer.current) clearTimeout(showTimer.current);

    setState((current) => (current === "loading" ? "done" : "idle"));
    hideTimer.current = setTimeout(() => setState("idle"), HIDE_AFTER_MS);

    return () => {
      if (hideTimer.current) clearTimeout(hideTimer.current);
    };
  }, [pathname, searchParams]);

  useEffect(() => {
    return () => {
      if (showTimer.current) clearTimeout(showTimer.current);
      if (hideTimer.current) clearTimeout(hideTimer.current);
    };
  }, []);

  if (state === "idle") return null;

  return (
    <div
      role="progressbar"
      aria-label="페이지를 불러오는 중"
      aria-busy={state === "loading"}
      className="pointer-events-none fixed inset-x-0 top-0 z-[200] h-0.5"
    >
      <span
        className={`bg-primary block h-full transition-[width,opacity] ${
          state === "done"
            ? "w-full opacity-0 duration-200"
            : "ardp-route-progress opacity-100 duration-300"
        }`}
      />
    </div>
  );
}
