"use client";

import { CheckCircle2, CircleAlert, Info, TriangleAlert, X, type LucideIcon } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";

import { API_ERROR_EVENT, type ApiErrorEventDetail } from "@/lib/api/client";
import { cn } from "@/lib/utils";

/** 토스트 종류. 아이콘과 강조색을 결정한다. */
export type ToastType = "success" | "error" | "warning" | "info";

/** 토스트를 띄울 때 넘기는 값. */
export type ToastOptions = {
  title: string;
  description?: string;
  /** 기본값 `"info"`. */
  type?: ToastType;
  /** 표시 시간(ms). 기본값 {@link DEFAULT_DURATION}, `0` 이면 자동으로 닫히지 않는다. */
  duration?: number;
};

/** 화면에 떠 있는 토스트. */
type ToastItem = ToastOptions & { id: number; type: ToastType };

/** {@link useToast} 의 반환값. */
type ToastApi = {
  /** 토스트를 띄우고 id 를 반환한다. */
  toast: (options: ToastOptions) => number;
  /** 표시 시간과 무관하게 즉시 닫는다. */
  dismiss: (id: number) => void;
};

const ToastContext = createContext<ToastApi | null>(null);

/** 동시에 표시할 토스트의 최대 개수. 초과하면 오래된 것부터 제거한다. */
const MAX_VISIBLE = 4;

/** 기본 표시 시간(ms). */
const DEFAULT_DURATION = 2500;

const styles: Record<ToastType, { icon: LucideIcon; className: string }> = {
  success: {
    icon: CheckCircle2,
    className: "border-l-status-success text-status-success",
  },
  error: {
    icon: CircleAlert,
    className: "border-l-status-error text-status-error",
  },
  warning: {
    icon: TriangleAlert,
    className: "border-l-status-review text-status-review",
  },
  info: {
    icon: Info,
    className: "border-l-status-running text-status-running",
  },
};

/** 토스트 표시 영역을 만들고 {@link useToast} 를 제공한다. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const [mounted, setMounted] = useState(false);
  const nextId = useRef(0);
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>());

  /** 예약된 타이머를 해제한다. 같은 id 로 여러 번 호출해도 안전하다. */
  const clearTimer = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
  }, []);

  const dismiss = useCallback(
    (id: number) => {
      clearTimer(id);
      setItems((current) => current.filter((item) => item.id !== id));
    },
    [clearTimer],
  );

  const toast = useCallback(
    (options: ToastOptions) => {
      const id = ++nextId.current;
      const duration = options.duration ?? DEFAULT_DURATION;

      setItems((current) => {
        const next = [...current, { ...options, id, type: options.type ?? "info" }];
        // 초과분을 제거하면서 해당 타이머도 함께 해제한다.
        next.splice(0, next.length - MAX_VISIBLE).forEach((dropped) => clearTimer(dropped.id));
        return next;
      });

      if (duration > 0)
        timers.current.set(
          id,
          setTimeout(() => dismiss(id), duration),
        );
      return id;
    },
    [clearTimer, dismiss],
  );

  useEffect(() => {
    setMounted(true);
    const activeTimers = timers.current;
    return () => {
      activeTimers.forEach(clearTimeout);
      activeTimers.clear();
    };
  }, []);

  useEffect(() => {
    function handleApiError(event: Event) {
      const { detail } = event as CustomEvent<ApiErrorEventDetail>;
      toast({
        type: "error",
        title: "API 요청에 실패했습니다.",
        description: detail.message,
      });
    }
    window.addEventListener(API_ERROR_EVENT, handleApiError);
    return () => window.removeEventListener(API_ERROR_EVENT, handleApiError);
  }, [toast]);

  // 매 렌더마다 새 객체를 만들면 useToast 를 쓰는 컴포넌트가 모두 리렌더된다.
  const api = useMemo<ToastApi>(() => ({ toast, dismiss }), [toast, dismiss]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      {mounted
        ? createPortal(
            <div
              aria-live="polite"
              aria-atomic="false"
              className="pointer-events-none fixed inset-x-4 top-4 z-[100] flex flex-col items-end gap-3 sm:left-auto sm:w-96"
            >
              {items.map((item) => (
                <Toast key={item.id} item={item} onDismiss={dismiss} />
              ))}
            </div>,
            document.body,
          )
        : null}
    </ToastContext.Provider>
  );
}

/** 토스트 하나를 그린다. */
function Toast({ item, onDismiss }: { item: ToastItem; onDismiss: (id: number) => void }) {
  const { icon: Icon, className } = styles[item.type];

  return (
    <div
      role={item.type === "error" ? "alert" : "status"}
      className={cn(
        "bg-card text-card-foreground pointer-events-auto flex w-full items-start gap-3 rounded-lg border border-l-4 p-4 shadow-lg",
        "animate-in fade-in slide-in-from-right-4 duration-200",
        className,
      )}
    >
      <Icon className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold leading-5">{item.title}</p>
        {item.description ? (
          <p className="text-muted-foreground mt-1 break-words text-sm leading-5">
            {item.description}
          </p>
        ) : null}
      </div>
      <button
        type="button"
        className="text-muted-foreground hover:text-foreground focus-visible:ring-ring shrink-0 rounded-sm p-0.5 focus-visible:outline-none focus-visible:ring-2"
        aria-label="알림 닫기"
        onClick={() => onDismiss(item.id)}
      >
        <X className="size-4" />
      </button>
    </div>
  );
}

/**
 * 토스트를 띄우고 닫는 함수를 반환한다.
 *
 * @throws {@link ToastProvider} 밖에서 호출하면 예외를 던진다.
 */
export function useToast() {
  const api = useContext(ToastContext);
  if (!api) throw new Error("useToast는 ToastProvider 안에서만 사용할 수 있습니다.");
  return api;
}
