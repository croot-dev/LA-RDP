import { Database, FilePlus2, Gauge, Package, type LucideIcon } from "lucide-react";

export type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  items?: readonly { label: string; href: string }[];
};

export const navigation: readonly NavItem[] = [
  { label: "대시보드", href: "/", icon: Gauge },
  {
    label: "Job",
    href: "/jobs",
    icon: Database,
    items: [
      { label: "Job 목록", href: "/jobs" },
      { label: "Job 생성", href: "/jobs/new" },
    ],
  },
  {
    label: "Connection",
    href: "/connections",
    icon: FilePlus2,
    items: [
      { label: "Connection 목록", href: "/connections" },
      { label: "Connection 생성", href: "/connections/new" },
    ],
  },
  {
    label: "거버넌스",
    href: "/governance/terms",
    icon: Package,
    items: [
      { label: "용어 관리", href: "/governance/terms" },
      { label: "데이터 정책", href: "/governance/policies" },
    ],
  },
];

export function matchesPath(pathname: string, href: string) {
  return pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));
}

/** 가장 구체적인 경로 하나만 활성화한다. 상세는 목록, /new는 생성에 속한다. */
export function activeChild(pathname: string, item: NavItem) {
  return item.items
    ?.filter((child) => matchesPath(pathname, child.href))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href;
}
