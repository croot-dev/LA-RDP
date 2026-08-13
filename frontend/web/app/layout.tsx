import type { ReactNode } from "react";

import { themeVars } from "@ardp/ui";

import { NavBar, type NavItem } from "@/components/nav-bar";

import "./globals.css";

export const metadata = { title: "ARDP" };

// 메뉴는 화면의 구조다 — 코드에 둔다.
//
// 예전에는 product/customer 매니페스트에서 테마·메뉴를 «데이터로» 받았다.
// 그 계층은 ADR 0004 로 사라졌다. 고객사별 브랜딩이 실제로 필요해지면
// door 뒤의 API 로 올린다 — 프론트에 다시 설정 계층을 만들지 않는다.
const NAV: NavItem[] = [
  { id: "overview", label: "개요", path: "/" },
  { id: "connections", label: "원천 연결", path: "/connections" },
  { id: "jobs", label: "Job 생성", path: "/jobs/new" },
  { id: "datapacks", label: "데이터팩", path: "/datapacks" },
  { id: "lineage", label: "계보", path: "/lineage" },
];

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ko">
      <body style={themeVars()}>
        <NavBar brand="ARDP" items={NAV} />
        <main>{children}</main>
      </body>
    </html>
  );
}
