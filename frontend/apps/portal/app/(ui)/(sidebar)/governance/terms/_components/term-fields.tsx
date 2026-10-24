"use client";

import { Field } from "@/components/ardp/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

interface TermFieldProps {
  id: string;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}

/** 등록과 수정에서 같은 입력 제한·접근성·스타일을 사용한다. */
export function TermNameField({ id, value, error, onChange }: TermFieldProps) {
  return (
    <Field id={id} label="용어명" required error={error}>
      <Input
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        maxLength={200}
        placeholder="예: 매출액"
        aria-required="true"
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
      />
    </Field>
  );
}

export function TermDescriptionField({
  id,
  value,
  error,
  onChange,
  rows = 6,
}: TermFieldProps & { rows?: number }) {
  return (
    <Field id={id} label="설명" required error={error}>
      <Textarea
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        rows={rows}
        placeholder="용어의 의미와 사용 기준을 설명해 주세요."
        className="min-w-0 resize-y"
        aria-required="true"
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
      />
    </Field>
  );
}
