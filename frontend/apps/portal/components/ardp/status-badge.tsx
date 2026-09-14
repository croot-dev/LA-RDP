import type { VariantProps } from "class-variance-authority";
import { cva } from "class-variance-authority";
import { Circle } from "lucide-react";
import type { HTMLAttributes } from "react";

import { cn } from "@/lib/utils";

const statusBadgeVariants = cva(
  "inline-flex h-5 shrink-0 items-center gap-1.5 rounded-full border px-1.5 text-[0.6875rem] font-semibold leading-none",
  {
    variants: {
      tone: {
        success: "border-status-success-border bg-status-success-subtle text-status-success",
        running: "border-status-running-border bg-status-running-subtle text-status-running",
        review: "border-status-review-border bg-status-review-subtle text-status-review",
        error: "border-status-error-border bg-status-error-subtle text-status-error",
        waiting: "border-status-waiting-border bg-status-waiting-subtle text-status-waiting",
      },
      emphasis: {
        subtle: "",
        strong: "border-transparent text-white dark:text-background",
      },
    },
    compoundVariants: [
      { tone: "success", emphasis: "strong", className: "bg-status-success" },
      { tone: "running", emphasis: "strong", className: "bg-status-running" },
      { tone: "review", emphasis: "strong", className: "bg-status-review" },
      { tone: "error", emphasis: "strong", className: "bg-status-error" },
      { tone: "waiting", emphasis: "strong", className: "bg-status-waiting" },
    ],
    defaultVariants: {
      tone: "waiting",
      emphasis: "subtle",
    },
  },
);

export interface StatusBadgeProps
  extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof statusBadgeVariants> {
  dot?: boolean;
}

export function StatusBadge({
  tone,
  emphasis,
  dot = true,
  className,
  children,
  ...props
}: StatusBadgeProps) {
  return (
    <span className={cn(statusBadgeVariants({ tone, emphasis }), className)} {...props}>
      {dot ? <Circle className="size-1.5 fill-current stroke-none" /> : null}
      {children}
    </span>
  );
}

export { statusBadgeVariants };
