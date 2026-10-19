"use client";

import type { FormEvent, ReactNode } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { typography } from "@/lib/ui-presets";

/** {@link DetailPageContainer} 의 props. */
export interface DetailPageContainerProps {
  /** 열림 여부. */
  open: boolean;
  /** 닫기 요청 콜백. `busy` 가 `true` 면 미호출. */
  onClose: () => void;
  /** 모달 제목. */
  title: string;
  /** 제목 아래 보조 설명. */
  description?: ReactNode;
  /** 저장·전송 진행 여부. `true` 면 닫기 차단 및 본문 입력 비활성화. */
  busy?: boolean;
  /** backdrop 클릭으로 닫을지 여부. 기본값은 `true`. */
  closeOnBackdropClick?: boolean;
  /** Esc 키로 닫을지 여부. 기본값은 `true`. */
  closeOnEscapeKeyDown?: boolean;
  /** 전달 시 본문을 `form` 으로 렌더링. 읽기 전용 상세는 생략. */
  onSubmit?: (event: FormEvent) => void;
  /** 하단 버튼 영역. 2열 그리드 배치. */
  footer?: ReactNode;
  /** 왼쪽 보조 작업. 지정하면 footer 버튼은 오른쪽에 묶어 배치. */
  footerStart?: ReactNode;
  /** 스크롤 본문 영역. */
  children: ReactNode;
}

/**
 * 상세·등록·수정 화면 공통 레이아웃. 가운데 모달로 렌더링.
 *
 * @remarks
 * {@link ListPageContainer} 와 짝.
 *
 * `busy` 를 이 컴포넌트가 관리하는 이유는 저장 중 닫힘 방지. 요청 진행 중 모달이 닫히면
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
  closeOnEscapeKeyDown = true,
  onSubmit,
  footer,
  footerStart,
  children,
}: DetailPageContainerProps) {
  const body = (
    <>
      <DialogHeader className="shrink-0 border-b px-6 py-5">
        <DialogTitle className={typography.sectionTitle}>{title}</DialogTitle>
        {description ? <DialogDescription>{description}</DialogDescription> : null}
      </DialogHeader>

      <fieldset disabled={busy} className="contents">
        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto px-6 py-5">{children}</div>
      </fieldset>

      {footer || footerStart ? (
        <DialogFooter className="shrink-0 border-t px-6 py-4 sm:justify-start">
          <fieldset
            disabled={busy}
            className={
              footerStart
                ? "flex w-full min-w-0 flex-wrap items-center justify-between gap-3"
                : "flex w-full flex-wrap items-center justify-end gap-2"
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
        </DialogFooter>
      ) : null}
    </>
  );

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next && !busy) onClose();
      }}
    >
      <DialogContent
        className="flex h-[min(90dvh,56rem)] w-full flex-col gap-0 overflow-hidden p-0 sm:max-w-3xl"
        showCloseButton={!busy}
        onPointerDownOutside={(event) => {
          if (!closeOnBackdropClick || busy) event.preventDefault();
        }}
        onEscapeKeyDown={(event) => {
          if (!closeOnEscapeKeyDown || busy) event.preventDefault();
        }}
      >
        {onSubmit ? (
          <form onSubmit={onSubmit} className="flex min-h-0 flex-1 flex-col">
            {body}
          </form>
        ) : (
          <div className="flex min-h-0 flex-1 flex-col">{body}</div>
        )}
      </DialogContent>
    </Dialog>
  );
}
