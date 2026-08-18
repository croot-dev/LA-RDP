import type { ReactNode } from "react";

import { ArdpShell } from "@/components/ardp/ardp-shell";

// 운영 화면은 전부 이 셸(다크 사이드바 + 헤더) 안에서 그린다.
// /design-system 은 이 그룹 밖 — 검증용 페이지가 자기 셸을 직접 두른다.
export default function UiLayout({ children }: { children: ReactNode }) {
  return (
    <ArdpShell>
      <div className="ardp-page-container space-y-5">{children}</div>
    </ArdpShell>
  );
}
