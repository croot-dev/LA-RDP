"use client";

import { ArrowDownToLine, ArrowUpFromLine } from "lucide-react";
import { useId } from "react";

import { cn } from "@/lib/utils";

export const CONNECTION_DIRECTIONS = [
  { value: "source", label: "Source", description: "수집할 원천", icon: ArrowDownToLine },
  {
    value: "destination",
    label: "Destination",
    description: "저장할 위치",
    icon: ArrowUpFromLine,
  },
] as const;

/** 목록과 읽기 전용 폼의 용도 표시. 모르는 값은 그대로 보여준다. */
export function ConnectionDirectionLabel({ value }: { value: string }) {
  const label = CONNECTION_DIRECTIONS.find((item) => item.value === value)?.label;
  return <span>{label || value || "—"}</span>;
}

/** 네이티브 라디오로 키보드 탐색과 단일 선택을 지원한다. */
export function ConnectionDirectionField({
  value,
  onChange,
  readOnly = false,
  error,
}: {
  value: string;
  onChange: (value: string) => void;
  readOnly?: boolean;
  error?: string;
}) {
  const id = useId();
  if (readOnly)
    return (
      <dl className="flex items-center gap-6 text-sm">
        <dt className="text-muted-foreground">용도</dt>
        <dd className="font-medium">
          <ConnectionDirectionLabel value={value} />
        </dd>
      </dl>
    );
  return (
    <fieldset className="w-full space-y-2" aria-describedby={error ? `${id}-error` : undefined}>
      <legend className="text-sm font-medium">
        용도 <span className="text-status-error">*</span>
        <span className="text-muted-foreground ml-2 text-xs font-normal">
          등록 후에는 변경할 수 없습니다
        </span>
      </legend>
      <div className="grid w-full grid-cols-2 gap-2">
        {CONNECTION_DIRECTIONS.map(({ value: choice, label, description, icon: Icon }) => (
          <label key={choice} className="min-w-0 cursor-pointer">
            <input
              type="radio"
              name={id}
              value={choice}
              checked={value === choice}
              onChange={() => onChange(choice)}
              className="peer sr-only"
              required
              aria-describedby={error ? `${id}-error` : undefined}
            />
            {/* 라디오 자체는 sr-only 라 선택 표시를 테두리와 점으로 대신한다. */}
            <span
              className={cn(
                "peer-focus-visible:ring-ring flex w-full items-center gap-2 rounded-md border px-3 py-1.5 transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-offset-2",
                value === choice
                  ? "border-primary bg-primary/5"
                  : "hover:border-muted-foreground/40 hover:bg-muted/40",
              )}
            >
              <span
                aria-hidden="true"
                className={cn(
                  "size-3.5 shrink-0 rounded-full border",
                  value === choice ? "border-primary border-[5px]" : "border-muted-foreground/40",
                )}
              />
              <Icon className="text-muted-foreground size-4 shrink-0" aria-hidden="true" />
              <span className="min-w-0 leading-tight">
                <span className="block truncate text-sm font-medium">{label}</span>
                <span className="text-muted-foreground block truncate text-xs">{description}</span>
              </span>
            </span>
          </label>
        ))}
      </div>
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-status-error text-xs">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
