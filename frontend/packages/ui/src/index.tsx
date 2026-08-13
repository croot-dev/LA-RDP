// 디자인 토큰 + 최소 프리미티브.
//
// 테마 «값»의 출처였던 product/ui/config.yaml 은 ADR 0004 로 사라졌다.
// 지금은 FALLBACK_THEME 이 기본이고, 고객사 브랜딩이 실제로 필요해지면
// API door 뒤에서 내려받아 themeVars(theme) 로 넘긴다.
import type { CSSProperties, ReactNode } from "react";

export type Theme = { brand: string; primary: string; accent: string };

export const FALLBACK_THEME: Theme = {
  brand: "ARDP",
  primary: "#1f2937",
  accent: "#2563eb",
};

export function themeVars(theme?: Partial<Theme>): CSSProperties {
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
