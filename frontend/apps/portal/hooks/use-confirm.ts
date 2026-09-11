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

export function useConfirm() {
  return useDialog().confirm;
}

export function useAlert() {
  return useDialog().alert;
}
