import type { ReactNode } from "react";

import { themeVars } from "@ardp/ui";

import { NavBar } from "@/components/nav-bar";
import { loadProduct } from "@/features/product/load";

import "./globals.css";

export const metadata = { title: "ARDP" };

// 테마와 메뉴는 서버에서 «데이터로» 받는다. 코드에 박으면 고객 브랜딩이
// 재배포가 되고, product/customer 구분이 무의미해진다.
export default async function RootLayout({ children }: { children: ReactNode }) {
  const product = await loadProduct();
  const ui = product.ui?.config ?? {};
  return (
    <html lang="ko">
      <body style={themeVars(ui.theme)}>
        <NavBar brand={ui.theme?.brand ?? product.name} items={ui.navigation ?? []} />
        <main>{children}</main>
      </body>
    </html>
  );
}
