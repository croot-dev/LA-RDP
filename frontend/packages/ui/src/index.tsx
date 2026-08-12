// 디자인 토큰 + 최소 프리미티브.
//
// 테마 «값»은 여기 있지 않다. product/ui/config.yaml 이 소유하고 API 가 내려준다.
// 색을 여기 박으면 고객 브랜딩이 코드 변경이 되고, 그 순간 product/customer 구분이 무의미해진다.
import type { CSSProperties, ReactNode } from "react";

export type Theme = { brand: string; primary: string; accent: string };

export const FALLBACK_THEME: Theme = {
  brand: "ARDP",
  primary: "#1f2937",
  accent: "#2563eb",
};

export function themeVars(theme: Partial<Theme> | undefined): CSSProperties {
  const merged = { ...FALLBACK_THEME, ...(theme ?? {}) };
  return {
    ["--ardp-primary" as string]: merged.primary,
    ["--ardp-accent" as string]: merged.accent,
  };
}

export function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

export function Badge({ tone, children }: { tone: string; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function Empty({ message }: { message: string }) {
  return <p className="empty">{message}</p>;
}
