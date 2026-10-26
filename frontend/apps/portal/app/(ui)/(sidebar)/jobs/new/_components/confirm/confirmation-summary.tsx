import { Check, Minus } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** 생성 확인의 작업 정보와 분석 옵션이 같은 제목 단계와 열 정렬을 사용한다. */
export function ConfirmationSummaryGroup({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="@min-[44rem]:grid-cols-[8rem_minmax(0,1fr)] grid gap-x-6 gap-y-3 py-4 first:pt-0 last:pb-0">
      <h3 className="text-xs font-medium leading-5">{title}</h3>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function ConfirmationSummaryValues({
  items,
}: {
  items: { label: string; value: string; enabled?: boolean; muted?: boolean }[];
}) {
  return (
    <dl className="@min-[44rem]:grid-cols-3 grid gap-x-6 gap-y-3 text-xs leading-5">
      {items.map(({ label, value, enabled, muted }) => (
        <div
          key={label}
          className="@min-[44rem]:block flex min-w-0 items-start justify-between gap-3"
        >
          <dt className="text-muted-foreground">{label}</dt>
          <dd
            className={cn(
              "@min-[44rem]:mt-1 flex shrink-0 items-center gap-1.5 font-medium tabular-nums",
              (muted || enabled === false) && "text-muted-foreground",
              enabled && "text-primary",
            )}
          >
            {enabled === undefined ? null : enabled ? (
              <Check aria-hidden="true" className="size-3.5" />
            ) : (
              <Minus aria-hidden="true" className="size-3.5" />
            )}
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}
