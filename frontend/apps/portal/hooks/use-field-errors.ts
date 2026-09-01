"use client";

import { useCallback, useState } from "react";

/** 필드 이름별 오류 문구. 값이 없는 필드는 통과. */
export type FieldErrors<T> = Partial<Record<keyof T, string>>;

/** {@link useFieldErrors} 의 반환값. */
export interface FieldErrorsApi<T> {
  /** 화면이 필드마다 읽는 오류 문구. */
  errors: FieldErrors<T>;
  /** 검증 실행. 통과하면 값을 그대로, 아니면 `null`. 오류는 내부 상태에 반영. */
  validate: (draft: T) => T | null;
  /** 그 필드의 오류만 제거. 입력이 바뀔 때 호출. */
  clearField: (key: keyof T) => void;
  /** 전체 제거. 폼을 다시 열 때 호출. */
  clearAll: () => void;
  /** 특정 필드에 오류를 직접 지정. 서버 응답으로 알게 된 문제에 사용. */
  setFieldError: (key: keyof T, message: string) => void;
}

/**
 * 필드별 검증 오류 상태.
 *
 * @remarks
 * 검증 규칙은 순수 함수로 각 폼이 갖고, 이 훅은 결과를 담는 상태만 관리.
 *
 * @param validator - 값을 받아 오류 맵을 돌려주는 함수. 통과하면 빈 객체.
 *
 * @example
 * ```ts
 * const { errors, validate, clearField } = useFieldErrors(validateConnectionDraft);
 *
 * const valid = validate(draft);
 * if (!valid) return;
 * ```
 */
export function useFieldErrors<T>(validator: (draft: T) => FieldErrors<T>): FieldErrorsApi<T> {
  const [errors, setErrors] = useState<FieldErrors<T>>({});

  const validate = useCallback(
    (draft: T) => {
      const found = validator(draft);
      setErrors(found);
      return Object.keys(found).length > 0 ? null : draft;
    },
    [validator],
  );

  const clearField = useCallback((key: keyof T) => {
    setErrors((current) => ({ ...current, [key]: undefined }));
  }, []);

  const clearAll = useCallback(() => setErrors({}), []);

  const setFieldError = useCallback((key: keyof T, message: string) => {
    setErrors((current) => ({ ...current, [key]: message }));
  }, []);

  return { errors, validate, clearField, clearAll, setFieldError };
}
