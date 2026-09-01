"use client";

import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** 입력과 애드온을 한 테두리로 묶는다. 포커스·오류 표시를 그룹이 받는다. */
function InputGroup({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="input-group"
      role="group"
      className={cn(
        "group/input-group border-input shadow-xs dark:bg-input/30 relative flex h-9 w-full items-center rounded-md border transition-[color,box-shadow]",
        "has-[>[data-slot=input-group-control]:focus-visible]:border-ring has-[>[data-slot=input-group-control]:focus-visible]:ring-ring/50 has-[>[data-slot=input-group-control]:focus-visible]:ring-[3px]",
        "has-[>[data-slot][aria-invalid=true]]:border-destructive has-[>[data-slot][aria-invalid=true]]:ring-destructive/20 dark:has-[>[data-slot][aria-invalid=true]]:ring-destructive/40",
        "has-[>[data-slot=input-group-control]:disabled]:opacity-50",
        className,
      )}
      {...props}
    />
  );
}

const inputGroupAddonVariants = cva(
  "flex h-auto cursor-text items-center justify-center gap-2 py-1.5 text-sm font-medium text-muted-foreground select-none [&>svg:not([class*='size-'])]:size-4",
  {
    variants: {
      align: {
        "inline-start": "order-first pl-3 has-[>button]:ml-[-0.45rem]",
        "inline-end": "order-last pr-3 has-[>button]:mr-[-0.45rem]",
      },
    },
    defaultVariants: { align: "inline-start" },
  },
);

/** 입력 칸 앞뒤에 붙는 자리. 클릭하면 옆의 입력으로 포커스를 넘긴다. */
function InputGroupAddon({
  className,
  align = "inline-start",
  ...props
}: React.ComponentProps<"div"> & VariantProps<typeof inputGroupAddonVariants>) {
  return (
    <div
      data-slot="input-group-addon"
      data-align={align}
      className={cn(inputGroupAddonVariants({ align }), className)}
      onClick={(event) => {
        if ((event.target as Element).closest("button")) return;
        event.currentTarget.parentElement?.querySelector("input")?.focus();
      }}
      {...props}
    />
  );
}

/** 애드온 안의 글자. 여러 줄이 아니라 한 덩어리로 읽히게 묶는다. */
function InputGroupText({ className, ...props }: React.ComponentProps<"span">) {
  return (
    <span
      className={cn(
        "flex items-center gap-2 text-sm [&_svg:not([class*='size-'])]:size-4",
        className,
      )}
      {...props}
    />
  );
}

/** 애드온 안에 들어가는 버튼. 높이를 칸에 맞춘다. */
function InputGroupButton({
  className,
  type = "button",
  variant = "ghost",
  size = "icon-sm",
  ...props
}: React.ComponentProps<typeof Button>) {
  return (
    <Button
      type={type}
      data-size={size}
      variant={variant}
      size={size}
      className={cn("shadow-none", className)}
      {...props}
    />
  );
}

/** 그룹 안의 입력. 자기 테두리를 버리고 그룹의 것을 쓴다. */
function InputGroupInput({ className, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      data-slot="input-group-control"
      className={cn(
        "selection:bg-primary selection:text-primary-foreground placeholder:text-muted-foreground h-full w-full min-w-0 flex-1 rounded-md bg-transparent px-3 py-1 text-base outline-none disabled:cursor-not-allowed md:text-sm",
        className,
      )}
      {...props}
    />
  );
}

export { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput, InputGroupText };
