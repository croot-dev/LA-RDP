import { Activity, Cable, Gauge, Landmark, Package, Settings, type LucideIcon } from "lucide-react";

export type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  items?: readonly { label: string; href: string }[];
};

export const navigation: readonly NavItem[] = [
  { label: "Dashboard", href: "/", icon: Gauge },
  { label: "Connection", href: "/connections", icon: Cable },
  { label: "Project", href: "/jobs", icon: Package },
  {
    label: "Governance",
    href: "/governance/terms",
    icon: Landmark,
    items: [
      { label: "용어 관리", href: "/governance/terms" },
      { label: "규칙 관리", href: "/governance/rules" },
      { label: "관계 탐색", href: "/governance/relations" },
      { label: "지식 관리", href: "/governance/knowledge" },
      { label: "후보 관리", href: "/governance/candidates" },
    ],
  },
  {
    label: "Management",
    href: "/manage/domains",
    icon: Settings,
    items: [
      { label: "도메인 관리", href: "/manage/domains" },
      { label: "스토리지", href: "/manage/storage" },
      { label: "Performance", href: "/manage/performance" },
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
