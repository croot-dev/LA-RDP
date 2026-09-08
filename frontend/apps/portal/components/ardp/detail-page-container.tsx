"use client";

import type { FormEvent, ReactNode } from "react";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { typography } from "@/lib/ui-presets";

/** {@link DetailPageContainer} 의 props. */
export interface DetailPageContainerProps {
  /** 열림 여부. */
  open: boolean;
  /** 닫기 요청 콜백. `busy` 가 `true` 면 미호출. */
  onClose: () => void;
  /** 드로어 제목. */
  title: string;
  /** 제목 아래 보조 설명. */
  description?: ReactNode;
  /** 저장·전송 진행 여부. `true` 면 닫기 차단 및 본문 입력 비활성화. */
  busy?: boolean;
  /** backdrop 클릭으로 닫을지 여부. 기본값은 `true`. */
  closeOnBackdropClick?: boolean;
  /** 전달 시 본문을 `form` 으로 렌더링. 읽기 전용 상세는 생략. */
  onSubmit?: (event: FormEvent) => void;
  /** 하단 버튼 영역. 2열 그리드 배치. */
  footer?: ReactNode;
  /** 왼쪽 보조 작업. 지정하면 footer 버튼은 오른쪽에 묶어 배치. */
  footerStart?: ReactNode;
  /** 드로어 폭. 표나 그래프를 담으면 `wide`. 기본값은 `default`. */
  size?: "default" | "wide";
  /** 스크롤 본문 영역. */
  children: ReactNode;
}

/** 폭 단계별 클래스. `SheetContent` 기본값이 `sm:max-w-sm` 이라 항상 덮어쓴다. */
const SIZE_CLASS = {
  default: "w-full sm:max-w-lg",
  wide: "w-full sm:max-w-3xl",
} as const;

/**
 * 상세·등록·수정 화면 공통 레이아웃. 현재 드로어(Sheet)로 렌더링.
 *
 * @remarks
 * 이름에 `Sheet` 미포함은 드로어가 구현 방식이기 때문. 이후 라우트 페이지로 전환해도
 * 호출부 유지 가능. {@link ListPageContainer} 와 짝.
 *
 * `busy` 를 이 컴포넌트가 관리하는 이유는 저장 중 닫힘 방지. 요청 진행 중 드로어가 닫히면
 * 결과 전달 불가. 닫기 버튼 숨김, 오버레이 클릭 무시, 본문 `fieldset` 비활성화를 한곳에서 처리.
 *
 * @example
 * ```tsx
 * <DetailPageContainer
 *   open={open}
 *   onClose={close}
 *   busy={saving}
 *   onSubmit={handleSubmit}
 *   title="Connection 등록"
 *   footer={
 *     <>
 *       <Button type="button" variant="outline" onClick={close}>취소</Button>
 *       <Button type="submit" disabled={saving}>등록</Button>
 *     </>
 *   }
 * >
 *   {fields}
 * </DetailPageContainer>
 * ```
 */
export function DetailPageContainer({
  open,
  onClose,
  title,
  description,
  busy = false,
  closeOnBackdropClick = true,
  onSubmit,
  footer,
  footerStart,
  size = "default",
  children,
}: DetailPageContainerProps) {
  const body = (
    <>
      <SheetHeader className="border-b px-6 py-5">
        {/* SheetTitle 에 크기 클래스가 없어 본문 크기로 렌더링됨. 제목 위계를 여기서 지정 */}
        <SheetTitle className={typography.sectionTitle}>{title}</SheetTitle>
        {description ? <SheetDescription>{description}</SheetDescription> : null}
      </SheetHeader>

      <fieldset disabled={busy} className="contents">
        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">{children}</div>
      </fieldset>

      {footer || footerStart ? (
        <SheetFooter className="border-t px-6 py-4">
          <fieldset
            disabled={busy}
            className={
              footerStart
                ? "flex min-w-0 flex-wrap items-center justify-between gap-3"
                : "grid grid-cols-2 gap-2"
            }
          >
            {footerStart ? (
              <>
                <div className="flex flex-wrap items-center gap-2">{footerStart}</div>
                {footer ? (
                  <div className="ml-auto flex flex-wrap items-center justify-end gap-2">
                    {footer}
                  </div>
                ) : null}
              </>
            ) : (
              footer
            )}
          </fieldset>
        </SheetFooter>
      ) : null}
    </>
  );

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => {
        if (!next && !busy) onClose();
      }}
    >
      <SheetContent
        className={SIZE_CLASS[size]}
        showCloseButton={!busy}
        onPointerDownOutside={(event) => {
          if (shouldPreventBackdropClose(closeOnBackdropClick, busy)) event.preventDefault();
        }}
      >
        {onSubmit ? (
          <form onSubmit={onSubmit} className="flex h-full flex-col">
            {body}
          </form>
        ) : (
          <div className="flex h-full flex-col">{body}</div>
        )}
      </SheetContent>
    </Sheet>
  );
}

export function shouldPreventBackdropClose(closeOnBackdropClick: boolean, busy: boolean) {
  return !closeOnBackdropClick || busy;
}
