"use client";

import { useContext } from "react";

import { DialogContext } from "@/components/ardp/confirm-dialog";

function useDialog() {
  const api = useContext(DialogContext);
  if (!api) {
    // 확인 없이 조용히 진행되는 것이 최악. provider 누락 시 즉시 알린다.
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

/** 알리기만 하는 대화상자. 선택지는 `확인` 하나. */
export function useAlert() {
  return useDialog().alert;
}
