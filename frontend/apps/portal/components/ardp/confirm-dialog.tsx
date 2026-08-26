"use client";

import { createContext, useCallback, useRef, useState, type ReactNode } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { buttonVariants } from "@/components/ui/button";

// 화면마다 확인 창의 상태와 마크업을 다시 만들면 문구와 버튼 순서가 갈린다.
// 여기 하나만 떠 있고, 화면은 «묻고 답을 기다리는» 함수만 부른다.

export type ConfirmOptions = {
  title: string;
  description?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  /** 되돌릴 수 없는 동작이면 destructive. 확인 버튼 색이 바뀐다. */
  tone?: "default" | "destructive";
};

export type AlertOptions = Omit<ConfirmOptions, "cancelLabel" | "tone">;

export type DialogApi = {
  confirm: (options: ConfirmOptions) => Promise<boolean>;
  alert: (options: AlertOptions) => Promise<void>;
};

export const DialogContext = createContext<DialogApi | null>(null);

type Request = ConfirmOptions & { kind: "confirm" | "alert" };

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [request, setRequest] = useState<Request | null>(null);
  // resolve 를 state 에 두면 열릴 때마다 리렌더가 한 번 더 돈다. ref 로 충분하다.
  const settleRef = useRef<((answer: boolean) => void) | null>(null);

  const ask = useCallback((next: Request) => {
    return new Promise<boolean>((resolve) => {
      // 앞선 물음이 아직 떠 있으면 «취소» 로 닫고 새 물음을 띄운다.
      settleRef.current?.(false);
      settleRef.current = resolve;
      setRequest(next);
    });
  }, []);

  const confirm = useCallback(
    (options: ConfirmOptions) => ask({ ...options, kind: "confirm" }),
    [ask],
  );

  const alert = useCallback(
    async (options: AlertOptions) => {
      await ask({ ...options, kind: "alert" });
    },
    [ask],
  );

  // Esc · 취소 · 확인이 모두 여기를 지난다. 어떤 경로로 닫혀도 약속은 반드시 지켜진다.
  function settle(answer: boolean) {
    settleRef.current?.(answer);
    settleRef.current = null;
    setRequest(null);
  }

  return (
    <DialogContext.Provider value={{ confirm, alert }}>
      {children}

      <AlertDialog
        open={request !== null}
        onOpenChange={(open) => {
          if (!open) settle(false);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{request?.title}</AlertDialogTitle>
            {request?.description ? (
              <AlertDialogDescription>{request.description}</AlertDialogDescription>
            ) : null}
          </AlertDialogHeader>

          <AlertDialogFooter>
            {request?.kind === "confirm" ? (
              <AlertDialogCancel onClick={() => settle(false)}>
                {request.cancelLabel ?? "취소"}
              </AlertDialogCancel>
            ) : null}

            <AlertDialogAction
              onClick={() => settle(true)}
              className={
                request?.tone === "destructive"
                  ? buttonVariants({ variant: "destructive" })
                  : undefined
              }
            >
              {request?.confirmLabel ?? "확인"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </DialogContext.Provider>
  );
}
