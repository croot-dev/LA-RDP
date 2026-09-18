import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

/** 인접 버튼의 테두리를 공유하는 수평 그룹. 선택 동작은 호출부에서 관리한다. */
export function ButtonGroup({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      role="group"
      data-slot="button-group"
      className={cn(
        "isolate inline-flex w-fit shrink-0 items-stretch [&>[data-slot=button]+[data-slot=button]]:-ml-px [&>[data-slot=button]:first-child]:rounded-l-md [&>[data-slot=button]:focus-visible]:z-20 [&>[data-slot=button]:last-child]:rounded-r-md [&>[data-slot=button][aria-pressed=true]]:z-10 [&>[data-slot=button]]:rounded-none [&>[data-slot=button]]:shadow-none",
        className,
      )}
      {...props}
    />
  );
}
