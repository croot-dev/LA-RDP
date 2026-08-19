"use client";

import type { LucideIcon } from "lucide-react";
import { Database, FilePlus2, Gauge, GitBranch, Package, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
  SidebarRail,
} from "@/components/ui/sidebar";

// href 가 없는 항목은 갈 곳이 없는 «묶음»이다 — 링크를 걸지 않고 하위만 펼친다.
type NavItem = {
  label: string;
  href?: string;
  icon: LucideIcon;
  items?: readonly { label: string; href: string }[];
};

const navigation: readonly NavItem[] = [
  { label: "Dashboard", href: "/", icon: Gauge },
  { label: "Job", href: "/jobs", icon: Database },
  { label: "Connections", href: "/connections", icon: FilePlus2 },
  {
    label: "Governance",
    href: "/governance",
    icon: Package,
    items: [{ label: "데이터 정책", href: "/governance/policies" }],
  },
];

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

// 묶음은 자기 주소가 없으니 하위 중 하나가 열려 있으면 자기도 열린 것으로 본다.
function isItemActive(pathname: string, item: NavItem) {
  if (item.href) return isActive(pathname, item.href);
  return item.items?.some((sub) => isActive(pathname, sub.href)) ?? false;
}

export function LayoutSidebar({ activePath }: { activePath?: string }) {
  const pathname = usePathname();
  const current = activePath ?? pathname;

  return (
    <Sidebar collapsible="icon" className="border-sidebar-border">
      <SidebarHeader className="border-sidebar-border h-[var(--app-header-height)] justify-center border-b px-5">
        <Link href="/" className="flex min-w-0 items-center gap-3">
          <span className="bg-sidebar-primary text-sidebar-primary-foreground grid size-8 shrink-0 place-items-center rounded-md text-xs font-bold">
            LIG
          </span>
          <span className="group-data-[collapsible=icon]:hidden">
            <strong className="block text-sm tracking-[0.08em] text-white">ARDP</strong>
            <span className="text-sidebar-foreground/70 block text-[0.5625rem] tracking-[0.12em]">
              AI READY DATA PLATFORM
            </span>
          </span>
        </Link>
      </SidebarHeader>

      <SidebarContent className="px-2 py-5">
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu>
              {navigation.map((item) => {
                const active = isItemActive(current, item);
                const label = (
                  <>
                    <item.icon className="size-4" />
                    <span>{item.label}</span>
                  </>
                );

                return (
                  <SidebarMenuItem key={item.label}>
                    <SidebarMenuButton
                      asChild={item.href !== undefined}
                      isActive={active}
                      tooltip={item.label}
                      className="data-[active=true]:bg-sidebar-primary data-[active=true]:text-sidebar-primary-foreground h-10"
                    >
                      {item.href ? <Link href={item.href}>{label}</Link> : label}
                    </SidebarMenuButton>

                    {/* 갈 곳이 있는 항목은 그 섹션에 들어왔을 때만, 묶음은 클릭으로 열 방법이 없으니 항상 펼친다. */}
                    {item.items && (active || !item.href) ? (
                      <SidebarMenuSub>
                        {item.items.map((sub) => (
                          <SidebarMenuSubItem key={sub.href}>
                            <SidebarMenuSubButton asChild isActive={current === sub.href}>
                              <Link href={sub.href}>
                                <span>{sub.label}</span>
                              </Link>
                            </SidebarMenuSubButton>
                          </SidebarMenuSubItem>
                        ))}
                      </SidebarMenuSub>
                    ) : null}
                  </SidebarMenuItem>
                );
              })}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  );
}
