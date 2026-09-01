"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { detailOf } from "@/lib/api/client";

/** {@link useFormSubmit} 의 선택 인자. */
export interface FormSubmitOptions {
  /** 제출 성공 후 실행. 닫기·이동 등 후처리. */
  onSuccess?: () => void;
  /** 실패 사유를 받는다. 지정 시 `error` 대신 이쪽으로 전달되며 토스트 등에 사용. */
  onError?: (message: string) => void;
}

/** {@link useFormSubmit} 의 반환값. */
export interface FormSubmitApi {
  /** 제출 진행 여부. 버튼 비활성화와 스피너에 사용. */
  submitting: boolean;
  /** 직전 실패 사유. `onError` 를 지정하면 항상 빈 문자열. */
  error: string;
  /** `<form onSubmit>` 에 그대로 전달. */
  handleSubmit: (event: React.FormEvent) => void;
  /** 입력이 바뀌었을 때 직전 오류 제거. */
  clearError: () => void;
}

/**
 * 폼 제출 한 번의 생명주기.
 *
 * @remarks
 * `preventDefault`, 중복 제출 차단, 오류 문구 추출, 언마운트 후 setState 방지를
 * 한곳에서 처리. `stopPropagation` 도 함께 호출하므로 대화상자 안의 폼이 바깥 폼으로
 * 이벤트를 흘리지 않는다.
 *
 * @param action - 제출 시 실행할 비동기 작업. 실패는 예외로 알린다. 인자로 받는
 * `FormData` 는 uncontrolled 입력을 읽을 때 사용.
 *
 * @example
 * ```tsx
 * const { submitting, error, handleSubmit } = useFormSubmit(
 *   async () => {
 *     await createConnection(body);
 *   },
 *   { onSuccess: close },
 * );
 *
 * <form onSubmit={handleSubmit}>
 * ```
 */
export function useFormSubmit(
  action: (form: FormData) => Promise<void>,
  options: FormSubmitOptions = {},
): FormSubmitApi {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  /** 상태 반영 전에 두 번 눌리는 경우까지 막는다. */
  const submittingRef = useRef(false);

  /** 언마운트 후 setState 방지. */
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  // 최신 값을 참조해 handleSubmit 이 매 렌더 새로 만들어지지 않게 한다.
  const latest = useRef({ action, options });
  latest.current = { action, options };

  const handleSubmit = useCallback((event: React.FormEvent) => {
    event.preventDefault();
    // Radix 는 포털로 렌더하지만 React 트리에서는 자식이라 이벤트가 위로 전파.
    event.stopPropagation();

    if (submittingRef.current) return;

    // 이벤트는 곧 재사용되므로 비동기 작업 전에 값을 읽어 둔다.
    const form =
      event.currentTarget instanceof HTMLFormElement
        ? new FormData(event.currentTarget)
        : new FormData();

    submittingRef.current = true;
    setSubmitting(true);
    setError("");

    const { action: run, options: opts } = latest.current;
    void run(form)
      .then(() => {
        if (alive.current) opts.onSuccess?.();
      })
      .catch((cause: unknown) => {
        const message = messageOf(cause);
        if (!alive.current) return;
        if (opts.onError) opts.onError(message);
        else setError(message);
      })
      .finally(() => {
        submittingRef.current = false;
        if (alive.current) setSubmitting(false);
      });
  }, []);

  const clearError = useCallback(() => setError(""), []);

  return { submitting, error, handleSubmit, clearError };
}

/**
 * 예외에서 사람이 읽을 문구를 꺼낸다.
 *
 * @remarks
 * `Error` 는 message, FastAPI 응답은 `detail`, 나머지는 문자열로 변환.
 */
export function messageOf(cause: unknown): string {
  if (cause instanceof Error) return cause.message;
  return detailOf(cause);
}
