import { Suspense, type ReactNode } from "react";

import { ConfirmProvider } from "@/components/ardp/confirm-dialog";
import { QueryProvider } from "@/components/ardp/query-provider";
import { RouteProgress } from "@/components/ardp/route-progress";
import { ToastProvider } from "@/components/ardp/toast-provider";

import "./globals.css";

export const metadata = { title: "ARDP" };

// 확인 창은 로그인 화면에서도 쓸 수 있어야 하므로 셸이 아니라 여기서 감싼다.
export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ko">
      <body>
        {/* useSearchParams 를 쓰므로 경계가 필요하다. 없으면 전체가 클라이언트 렌더로 밀린다. */}
        <Suspense fallback={null}>
          <RouteProgress />
        </Suspense>

        <QueryProvider>
          <ToastProvider>
            <ConfirmProvider>{children}</ConfirmProvider>
          </ToastProvider>
        </QueryProvider>
      </body>
    </html>
  );
}
