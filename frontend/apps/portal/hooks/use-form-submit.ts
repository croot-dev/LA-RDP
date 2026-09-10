"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { detailOf } from "@/lib/api/client";

/** {@link useFormSubmit} 의 선택 인자. */
export interface FormSubmitOptions {
  /** 제출 성공 후 실행. 언마운트된 뒤에는 미호출 */
  onSuccess?: () => void;
  /** 실패 사유 수신. 지정 시 {@link FormSubmitApi.error} 대신 이쪽으로만 전달 */
  onError?: (message: string) => void;
}

/** {@link useFormSubmit} 의 반환값. */
export interface FormSubmitApi {
  submitting: boolean;
  /** 직전 실패 사유. {@link FormSubmitOptions.onError} 지정 시 항상 빈 문자열 */
  error: string;
  /** `<form onSubmit>` 에 그대로 전달 */
  handleSubmit: (event: React.FormEvent) => void;
  /** 표시 중인 오류 제거. 대화상자를 다시 열 때처럼 직전 실패를 지워야 할 때 사용 */
  clearError: () => void;
}

/**
 * 폼 제출 한 번의 생명주기.
 *
 * @remarks
 * `preventDefault`, 중복 제출 차단, 오류 문구 추출, 언마운트 후 setState 방지를
 * 한곳에서 처리. `stopPropagation` 도 호출하므로 대화상자 폼의 제출이 바깥 폼에 미전파.
 *
 * `action` 과 `options` 는 매 렌더 새 함수여도 무관. `handleSubmit` 은 한 번만 만들어지고
 * 최신 값을 ref 로 읽으므로, 호출부가 `useCallback` 으로 감쌀 필요 없음.
 *
 * @param action - 제출 시 실행할 비동기 작업. 실패는 예외로 전달. 인자 `FormData` 는
 * uncontrolled 입력 조회용.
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

  // `submitting` 은 다음 렌더에야 반영되므로 연타를 막지 못한다. 같은 틱에서 판단할
  // 값이 따로 필요.
  const submittingRef = useRef(false);

  const alive = useRef(true);
  useEffect(() => {
    // StrictMode 의 두 번째 마운트에서 `false` 로 남지 않도록 다시 세운다.
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  // 의존성 없는 `handleSubmit` 이 매번 새 `action` 을 보게 하는 통로.
  const latest = useRef({ action, options });
  latest.current = { action, options };

  const handleSubmit = useCallback((event: React.FormEvent) => {
    event.preventDefault();
    // Radix 는 포털로 렌더하지만 React 트리에서는 자식이라 이벤트가 위로 전파.
    event.stopPropagation();

    if (submittingRef.current) return;

    // `currentTarget` 은 핸들러가 끝나면 비므로 await 전에 읽어 둔다. 폼이 아닌 곳에서
    // 부르면(버튼 `onClick` 등) 빈 `FormData`.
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
 * 한 줄 입력에서의 Enter 로 인한 폼 암묵적 제출 차단. `<form onKeyDown>` 에 그대로 전달.
 *
 * @remarks
 * 제출 버튼이 「다음」처럼 단계 이동인 폼에만 사용한다. 등록·저장·로그인처럼 제출이
 * 확정인 폼에는 붙이지 않는다 — 그쪽은 Enter 제출이 관례이므로 막으면 오히려 어색.
 *
 * 막는 대상은 `<input>` 하나뿐이라 textarea 의 줄바꿈과 버튼·링크의 Enter 는 그대로
 * 동작. `isComposing` 을 함께 보는 것은 한글 조합을 확정하는 Enter 를 IME 가 소비해야
 * 하기 때문 — 이 확인이 없으면 한글 입력 중 조합을 끝내는 순간 폼이 제출된다.
 *
 * @example
 * ```tsx
 * <form onSubmit={handleSubmit} onKeyDown={blockImplicitSubmit}>
 * ```
 */
export function blockImplicitSubmit(event: React.KeyboardEvent<HTMLFormElement>) {
  if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
  const target = event.target as HTMLElement;
  if (target instanceof HTMLInputElement && target.type !== "button" && target.type !== "submit") {
    event.preventDefault();
  }
}

/**
 * `catch` 로 받은 값에서 표시용 문구 추출.
 *
 * @remarks
 * 판정은 {@link detailOf} 가 한다 — `Error` 는 `message`, 백엔드 응답은 `detail`,
 * 그 밖은 JSON 으로 적는다. 여기서 `Error` 를 먼저 거르는 것은 그 경로가 압도적으로
 * 많아서이고, 결과는 `detailOf` 에 맡겨도 같다.
 */
export function messageOf(cause: unknown): string {
  if (cause instanceof Error) return cause.message;
  return detailOf(cause);
}
