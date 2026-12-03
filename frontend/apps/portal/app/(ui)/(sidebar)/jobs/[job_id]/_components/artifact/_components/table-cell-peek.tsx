"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";

/** 클릭해도 열린 상자를 유지하는 대상. 잘린 셀(다른 패널 포함)과 다른 패널의 상자 */
const KEEP_OPEN_SELECTOR = "[data-truncated], [data-table-cell-peek]";

interface Peek {
  cell: HTMLTableCellElement;
  column: string | null;
  text: string;
  container: HTMLElement | undefined;
}

/** 셀이 속한 열의 헤더 문구. 헤더 셀 자신이거나 헤더가 없으면 `null`. */
function columnOf(cell: HTMLTableCellElement): string | null {
  if (cell.tagName === "TH") return null;
  const header = cell.closest("table")?.tHead?.rows[0]?.cells[cell.cellIndex];
  return header?.textContent?.trim() || null;
}

/** 이벤트 대상이 영역 DOM 안의, 한 줄로 잘린 표 셀이면 그 셀. */
function truncatedCellOf(area: HTMLElement, target: EventTarget): HTMLTableCellElement | null {
  // 포털로 렌더링한 상자의 이벤트도 React 트리를 따라 올라오므로 영역 밖 DOM 은 무시
  if (!(target instanceof Element) || !area.contains(target)) return null;
  const cell = target.closest<HTMLTableCellElement>("td, th");
  return cell && cell.scrollWidth > cell.clientWidth ? cell : null;
}

/**
 * 한 줄로 잘린 표 셀을 클릭하면 전체 내용을 넓은 상자로 표시하는 영역.
 *
 * @remarks
 * 패널마다 하나씩 두어 추출 결과와 의미분석 결과의 상자를 동시에 열고 비교 가능.
 * 그래서 잘린 셀이나 다른 상자를 클릭할 때는 유지하고, 그 밖을 클릭하거나 Esc · 같은 셀 재클릭 시 닫음.
 * 셀 클릭은 캡처 단계에서 `preventDefault` 해 `DocumentItem` 의 블록 선택을 막음.
 * 선택이 일어나면 옆 패널이 연결된 위치로 스크롤되어 비교 중인 상자가 밀려나기 때문.
 * 상자는 셀이 속한 dialog 안에 렌더링. dialog 밖이면 dialog 의 포인터 차단에 걸려 스크롤 · 선택 불가.
 */
export function TableCellPeek({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  const [peek, setPeek] = useState<Peek | null>(null);
  useEffect(() => {
    if (!peek) return;
    peek.cell.setAttribute("data-peek-open", "");
    return () => peek.cell.removeAttribute("data-peek-open");
  }, [peek]);

  return (
    <div
      className={className}
      onMouseOver={(event) => {
        if (!(event.target instanceof Element)) return;
        const cell = event.target.closest<HTMLTableCellElement>("td, th");
        if (!cell || !event.currentTarget.contains(cell)) return;
        // 클릭 가능한 셀에만 포인터 커서 표시
        cell.toggleAttribute("data-truncated", cell.scrollWidth > cell.clientWidth);
      }}
      onClickCapture={(event) => {
        const cell = truncatedCellOf(event.currentTarget, event.target);
        if (!cell) return;
        event.preventDefault();
        setPeek((current) =>
          current?.cell === cell
            ? null
            : {
                cell,
                column: columnOf(cell),
                text: cell.textContent?.trim() ?? "",
                container: cell.closest<HTMLElement>('[role="dialog"]') ?? undefined,
              },
        );
      }}
    >
      {children}
      <Popover
        open={peek !== null}
        onOpenChange={(open) => {
          if (!open) setPeek(null);
        }}
      >
        {peek && <PopoverAnchor virtualRef={{ current: peek.cell }} />}
        {peek && (
          <PopoverContent
            container={peek.container}
            side="bottom"
            align="start"
            collisionPadding={12}
            onOpenAutoFocus={(event) => event.preventDefault()}
            onCloseAutoFocus={(event) => event.preventDefault()}
            onInteractOutside={(event) => {
              if (event.target instanceof Element && event.target.closest(KEEP_OPEN_SELECTOR))
                event.preventDefault();
            }}
            data-table-cell-peek=""
            className="flex max-h-80 w-[min(36rem,calc(100vw-2rem))] flex-col overflow-hidden p-0"
          >
            <p className="text-muted-foreground shrink-0 truncate border-b px-3 py-1.5 text-xs font-medium">
              {peek.column ?? "셀 내용"}
            </p>
            <p className="min-h-0 overflow-auto whitespace-pre-wrap break-words px-3 py-2 text-sm leading-6">
              {peek.text}
            </p>
          </PopoverContent>
        )}
      </Popover>
    </div>
  );
}
