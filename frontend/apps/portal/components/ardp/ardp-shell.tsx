"use client";

import { Database, FilePlus2, Gauge, GitBranch, Package, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { CSSProperties, ReactNode } from "react";

import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
} from "@/components/ui/sidebar";

// 메뉴는 화면의 구조다 — 코드에 둔다.
//
// 예전에는 product/customer 매니페스트에서 테마·메뉴를 «데이터로» 받았다.
// 그 계층은 ADR 0004 로 사라졌다. 고객사별 브랜딩이 실제로 필요해지면
// door 뒤의 API 로 올린다 — 프론트에 다시 설정 계층을 만들지 않는다.
const navigation = [
  { label: "개요", href: "/", icon: Gauge },
  { label: "원천 연결", href: "/connections", icon: Database },
  { label: "Job 생성", href: "/jobs/new", icon: FilePlus2 },
  { label: "데이터팩", href: "/datapacks", icon: Package },
  { label: "계보", href: "/lineage", icon: GitBranch },
] as const;

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

export function ArdpShell({ children, activePath }: { children: ReactNode; activePath?: string }) {
  const pathname = usePathname();
  const current = activePath ?? pathname;

  return (
    <SidebarProvider
      style={
        {
          "--sidebar-width": "var(--app-sidebar-width)",
          "--sidebar-width-icon": "4rem",
        } as CSSProperties
      }
    >
      <Sidebar collapsible="icon" className="border-sidebar-border">
        <SidebarHeader className="h-[var(--app-header-height)] justify-center border-b border-sidebar-border px-5">
          <Link href="/" className="flex min-w-0 items-center gap-3">
            <span className="grid size-8 shrink-0 place-items-center rounded-md bg-sidebar-primary text-xs font-bold text-sidebar-primary-foreground">
              LIG
            </span>
            <span className="group-data-[collapsible=icon]:hidden">
              <strong className="block text-sm tracking-[0.08em] text-white">ARDP</strong>
              <span className="block text-[0.5625rem] tracking-[0.12em] text-sidebar-foreground/70">
                AI READY DATA PLATFORM
              </span>
            </span>
          </Link>
        </SidebarHeader>

        <SidebarContent className="px-2 py-5">
          <SidebarGroup>
            <SidebarGroupContent>
              <SidebarMenu>
                {navigation.map((item) => (
                  <SidebarMenuItem key={item.href}>
                    <SidebarMenuButton
                      asChild
                      isActive={isActive(current, item.href)}
                      tooltip={item.label}
                      className="h-10 data-[active=true]:bg-sidebar-primary data-[active=true]:text-sidebar-primary-foreground"
                    >
                      <Link href={item.href}>
                        <item.icon className="size-4" />
                        <span>{item.label}</span>
                      </Link>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>

        <SidebarFooter className="border-t border-sidebar-border p-3">
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton className="h-10">
                <UserRound className="size-4" />
                <span>사용자</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
        <SidebarRail />
      </Sidebar>

      <SidebarInset className="min-w-0 bg-background">
        <header className="sticky top-0 z-30 flex h-[var(--app-header-height)] items-center gap-3 border-b bg-card/95 px-6 backdrop-blur">
          <SidebarTrigger className="-ml-1" />
          <div>
            <p className="text-lg font-semibold tracking-[-0.02em] text-foreground">
              ARDP Operations
            </p>
            <p className="text-xs text-muted-foreground">Workflow Manager</p>
          </div>
        </header>
        <main className="min-w-0 py-8">{children}</main>
      </SidebarInset>
    </SidebarProvider>
  );
}
