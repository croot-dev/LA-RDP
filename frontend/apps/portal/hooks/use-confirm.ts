"use client";

import { useContext } from "react";

import { DialogContext } from "@/components/ardp/confirm-dialog";

function useDialog() {
  const api = useContext(DialogContext);
  if (!api) {
    // 화면이 조용히 «확인 없이» 진행되는 것이 가장 나쁘다. 붙이는 걸 잊으면 바로 알린다.
    throw new Error("ConfirmProvider 안에서만 쓸 수 있다 — app/(ui)/layout.tsx 를 확인한다.");
  }
  return api;
}

/**
 * 되묻고 답을 기다린다.
 *
 * ```ts
 * const confirm = useConfirm();
 * if (!(await confirm({ title: "삭제할까요?", tone: "destructive" }))) return;
 * ```
 */
export function useConfirm() {
  return useDialog().confirm;
}

/** 알리기만 하고 답은 「확인」 하나다. */
export function useAlert() {
  return useDialog().alert;
}
