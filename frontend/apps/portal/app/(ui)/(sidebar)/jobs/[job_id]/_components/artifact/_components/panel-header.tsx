"use client";

import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** {@link PanelHeader} 의 props. */
export interface PanelHeaderProps {
  title: ReactNode;
  children?: ReactNode;
  /** 제목 단계. `section` 은 모달의 결과 영역, `panel` 은 그 안의 하위 영역. 기본 `panel` */
  level?: "section" | "panel";
}

/**
 * 영역 제목 행. primary 를 옅게 섞은 배경으로 콘텐츠와 구분.
 *
 * @remarks
 * secondary·muted 는 청록 계열이라 남색 기반 화면에서 톤이 어긋나므로 미사용.
 */
export function PanelHeader({ title, children, level = "panel" }: PanelHeaderProps) {
  return (
    <div
      className={cn(
        "flex shrink-0 flex-wrap items-center gap-x-2 gap-y-1 border-b px-3",
        level === "section"
          ? "bg-primary/[0.07] border-primary/15 min-h-11 py-2"
          : "bg-primary/[0.03] min-h-9 py-1.5",
      )}
    >
      <h3
        className={
          level === "section" ? "text-primary text-sm font-semibold" : "text-xs font-semibold"
        }
      >
        {title}
      </h3>
      {children}
    </div>
  );
}
