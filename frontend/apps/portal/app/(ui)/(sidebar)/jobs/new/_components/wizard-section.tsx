import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";

/** Job 생성의 모든 단계가 공유하는 패널과 섹션. */
export function WizardPanel({ children }: { children: ReactNode }) {
  return <div className="bg-card divide-y overflow-hidden rounded-xl border">{children}</div>;
}

export function WizardSection({
  title,
  description,
  action,
  actionPlacement = "end",
  required,
  children,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  actionPlacement?: "end" | "title";
  required?: boolean;
  children: ReactNode;
}) {
  return (
    <section aria-label={title} className="space-y-4 px-5 py-5 sm:px-6">
      <header className="flex min-h-8 items-center justify-between gap-3">
        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-3">
            <h2 className="text-sm font-semibold">
              {required ? <span className="text-status-error">* </span> : null}
              {title}
            </h2>
            {actionPlacement === "title" && action}
          </div>
          {description ? <p className="text-muted-foreground text-xs">{description}</p> : null}
        </div>
        {actionPlacement === "end" && action ? <div className="shrink-0">{action}</div> : null}
      </header>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

export function WizardFooter({
  onBack,
  backLabel = "이전",
  backDisabled = false,
  submitLabel = "다음",
  submitDisabled = false,
  hint,
}: {
  onBack: () => void;
  backLabel?: string;
  backDisabled?: boolean;
  submitLabel?: string;
  submitDisabled?: boolean;
  hint?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-end gap-3">
      {hint ? <div className="text-muted-foreground mr-auto text-sm">{hint}</div> : null}
      <Button type="button" variant="outline" disabled={backDisabled} onClick={onBack}>
        {backLabel}
      </Button>
      <Button type="submit" disabled={submitDisabled}>
        {submitLabel}
      </Button>
    </div>
  );
}

export function WizardEmptyState({
  icon,
  title,
  description,
}: {
  icon: ReactNode;
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-5 py-8 text-center sm:flex-row sm:text-left">
      <div className="text-muted-foreground/50 shrink-0" aria-hidden="true">
        {icon}
      </div>
      <div className="space-y-1">
        <p className="text-sm font-medium">{title}</p>
        <p className="text-muted-foreground text-xs">{description}</p>
      </div>
    </div>
  );
}
