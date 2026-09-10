"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";

import { useConfirm } from "@/hooks/use-confirm";

/** {@link useLeaveGuard} 의 선택 인자. */
export interface LeaveGuardOptions {
  title?: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
}

const DEFAULTS = {
  title: "작성 중인 내용이 사라집니다.",
  description: "이 페이지를 벗어나면 입력한 내용과 선택이 저장되지 않습니다.",
  confirmLabel: "나가기",
  cancelLabel: "계속 작성",
} as const;

/**
 * 작성 중인 화면에서의 이탈을 되묻는다.
 *
 * @remarks
 * 이탈 경로가 둘이고 막는 수단이 다르다. 브라우저를 닫거나 새로고침하는 경로는
 * `beforeunload` 로 브라우저 기본 창이 뜨고, 문구는 브라우저가 정하므로 지정 불가.
 * 앱 안의 `<Link>` 이동은 `beforeunload` 가 미발생하므로 클릭을 가로채 직접 되묻는다.
 *
 * App Router 에는 `router.events` 가 없어 이동을 취소할 지점이 없다. 그래서 이동이
 * 시작되기 전인 클릭 시점을 캡처 단계에서 잡는다.
 *
 * `when` 이 `false` 면 아무것도 걸지 않는다 — 빈 화면에서까지 되물으면 사용자가
 * 확인 창을 읽지 않고 누르는 습관이 생긴다.
 *
 * @param when - 지킬 내용이 있는가. 입력이나 선택이 남아 있을 때만 `true`
 *
 * @example
 * ```ts
 * useLeaveGuard(jobName.trim() !== "" || sources.length > 0);
 * ```
 */
export function useLeaveGuard(when: boolean, options: LeaveGuardOptions = {}) {
  const router = useRouter();
  const confirm = useConfirm();

  // 리스너를 다시 붙이지 않고 최신 값을 읽는다.
  const latest = useRef({ when, options, confirm, router });
  latest.current = { when, options, confirm, router };

  useEffect(() => {
    function beforeUnload(event: BeforeUnloadEvent) {
      if (!latest.current.when) return;
      event.preventDefault();
    }

    /**
     * 앱 안 이동을 가로챈다. 확인되면 같은 주소로 다시 이동.
     *
     * @remarks
     * 캡처 단계에서 듣고 `stopPropagation` 까지 호출해야 Next 의 `<Link>` 핸들러에
     * 닿기 전에 멈춘다. 버블 단계면 이동이 이미 시작된 뒤다.
     */
    function click(event: MouseEvent) {
      if (!latest.current.when) return;
      // 새 탭·다운로드는 이 화면을 떠나지 않는다.
      if (event.defaultPrevented || event.button !== 0) return;
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;

      const anchor = (event.target as HTMLElement | null)?.closest("a");
      const href = anchor?.getAttribute("href");
      if (!anchor || !href || anchor.target === "_blank" || anchor.hasAttribute("download")) return;
      // 페이지 안 앵커와 외부 스킴은 라우터가 다루지 않는다.
      if (!href.startsWith("/")) return;
      if (href === window.location.pathname + window.location.search) return;

      event.preventDefault();
      event.stopPropagation();

      const { confirm: ask, router: go, options: text } = latest.current;
      void ask({ ...DEFAULTS, ...text }).then((leave) => {
        if (leave) go.push(href);
      });
    }

    window.addEventListener("beforeunload", beforeUnload);
    document.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("beforeunload", beforeUnload);
      document.removeEventListener("click", click, true);
    };
  }, []);
}

/**
 * 버튼처럼 링크가 아닌 이탈에 쓰는 확인. 답이 `true` 일 때만 이동한다.
 *
 * @example
 * ```ts
 * const askLeave = useLeaveConfirm();
 * onClick={() => void askLeave(dirty).then((ok) => ok && router.push("/jobs"))}
 * ```
 */
export function useLeaveConfirm(options: LeaveGuardOptions = {}) {
  const confirm = useConfirm();

  return async function askLeave(when: boolean): Promise<boolean> {
    if (!when) return true;
    return confirm({ ...DEFAULTS, ...options });
  };
}
