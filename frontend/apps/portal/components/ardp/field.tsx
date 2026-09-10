"use client";

import type { ReactNode } from "react";

import { Label } from "@/components/ui/label";

/** {@link Field} 의 props. */
export interface FieldProps {
  /** 입력 요소의 `id`. `htmlFor` 와 오류 문구의 `id` 를 여기서 만든다 */
  id: string;
  label: string;
  /** 검증 실패 문구. 있으면 입력 아래에 표시되고 `{id}-error` 로 참조 가능 */
  error?: string;
  required?: boolean;
  children: ReactNode;
}

/**
 * 라벨·입력·오류 문구 한 벌.
 *
 * @remarks
 * 오류 문구의 `id` 를 `{id}-error` 로 고정한다. 입력 쪽에서 `aria-describedby` 로
 * 가리키는 이름이 화면마다 갈리면 보조기술이 문구를 못 읽는다.
 *
 * @example
 * ```tsx
 * <Field id="connection-host" label="호스트" error={errors.host} required>
 *   <Input id="connection-host" aria-describedby={errors.host && "connection-host-error"} />
 * </Field>
 * ```
 */
export function Field({ id, label, error, required, children }: FieldProps) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required ? <span className="text-destructive ml-1">*</span> : null}
      </Label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="text-destructive text-xs">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/** {@link ReadField} 의 props. */
export interface ReadFieldProps {
  label: string;
  /** 값이 없을 때 표시할 문구. 기본값 `-` */
  fallback?: string;
  children?: ReactNode;
}

/**
 * 입력 없이 값만 보여주는 한 줄. `<dl>` 안에 둔다.
 *
 * @remarks
 * 등록 화면의 {@link Field} 와 짝이다. 같은 값을 입력할 때와 되읽을 때의 라벨을
 * 한 어휘로 유지하기 위함.
 *
 * @example
 * ```tsx
 * <dl className="grid grid-cols-[7rem_1fr] gap-x-3 gap-y-2.5">
 *   <ReadField label="호스트">{config.host}</ReadField>
 * </dl>
 * ```
 */
export function ReadField({ label, fallback = "-", children }: ReadFieldProps) {
  const empty = children === null || children === undefined || children === "";

  return (
    <>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="min-w-0">{empty ? fallback : children}</dd>
    </>
  );
}
