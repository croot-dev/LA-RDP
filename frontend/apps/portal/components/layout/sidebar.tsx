"use client";

import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useId, useState } from "react";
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
  useSidebar,
} from "@/components/ui/sidebar";
import { BrandLogo } from "./logo";

import { activeChild, matchesPath, navigation, type NavItem } from "./navigation";
function NavigationGroup({ item, current }: { item: NavItem; current: string }) {
  const selected = activeChild(current, item);
  const active = Boolean(selected) || matchesPath(current, item.href);
  const [expanded, setExpanded] = useState(active);
  const { state, setOpen, isMobile, setOpenMobile } = useSidebar();
  const id = useId();
  const label = (
    <>
      <item.icon className="size-5!" />
      <span>{item.label}</span>
    </>
  );
  const closeMobile = () => {
    if (isMobile) setOpenMobile(false);
  };
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        asChild={!item.items}
        isActive={active}
        tooltip={item.label}
        className="data-[active=true]:bg-sidebar-primary data-[active=true]:text-sidebar-primary-foreground h-10"
        {...(item.items
          ? {
              "aria-expanded": expanded,
              "aria-controls": id,
              onClick: () => {
                if (state === "collapsed" && !isMobile) {
                  setOpen(true);
                  setExpanded(true);
                } else setExpanded(!expanded);
              },
            }
          : {})}
      >
        {item.items ? (
          <>
            {label}
            <ChevronDown
              className={`ml-auto transition-transform ${expanded ? "rotate-180" : ""}`}
            />
          </>
        ) : (
          <Link href={item.href} onClick={closeMobile}>
            {label}
          </Link>
        )}
      </SidebarMenuButton>
      {item.items ? (
        <SidebarMenuSub id={id} className={expanded ? undefined : "hidden"}>
          {item.items.map((sub) => (
            <SidebarMenuSubItem key={sub.href}>
              <SidebarMenuSubButton asChild isActive={selected === sub.href}>
                <Link
                  href={sub.href}
                  aria-current={selected === sub.href ? "page" : undefined}
                  onClick={closeMobile}
                >
                  <span>{sub.label}</span>
                </Link>
              </SidebarMenuSubButton>
            </SidebarMenuSubItem>
          ))}
        </SidebarMenuSub>
      ) : null}
    </SidebarMenuItem>
  );
}

export function LayoutSidebar({ activePath }: { activePath?: string }) {
  const pathname = usePathname();
  const current = activePath ?? pathname;

  return (
    <Sidebar collapsible="icon" className="border-sidebar-border">
      <SidebarHeader className="border-sidebar-border h-[var(--app-header-height)] justify-center border-b">
        <Link href="/" className="px-2">
          <BrandLogo />
        </Link>
      </SidebarHeader>

      <SidebarContent className="px-2 py-5">
        <SidebarGroup>
          <SidebarGroupContent>
            <SidebarMenu>
              {navigation.map((item) => (
                <NavigationGroup key={`${item.label}-${current}`} item={item} current={current} />
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  );
}
