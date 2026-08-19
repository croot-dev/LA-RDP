import type { CSSProperties, ReactNode } from "react";

import { AuthGuard } from "@/components/layout/auth-guard";
import { LayoutHeader } from "@/components/layout/header";
import { LayoutSidebar } from "@/components/layout/sidebar";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";

export default function UiLayout({ children }: { children: ReactNode }) {
  return (
    <AuthGuard>
      <SidebarProvider
        style={
          {
            "--sidebar-width": "var(--app-sidebar-width)",
            "--sidebar-width-icon": "4rem",
          } as CSSProperties
        }
      >
        <LayoutSidebar />

        <SidebarInset className="bg-background min-w-0">
          <LayoutHeader />

          <main className="min-w-0 py-8">
            <div className="ardp-page-container space-y-5">{children}</div>
          </main>
        </SidebarInset>
      </SidebarProvider>
    </AuthGuard>
  );
}
