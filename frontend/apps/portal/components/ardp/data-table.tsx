"use client";

import { Fragment, type ReactNode } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHeader, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

/** 로딩 중에 세워 둘 빈 행 수. 실제 쪽 크기보다 작게 잡아 첫 화면이 과하게 길어지지 않게 한다. */
const SKELETON_ROWS = 4;

/** {@link DataTable} 의 props. */
export interface DataTableProps<T> {
  /** `as const` 로 고정한 상수 목록도 그대로 받도록 `readonly` 로 둔다 */
  rows: readonly T[];
  /** 행의 React key. 목록마다 식별자 이름이 달라 호출부가 정한다 */
  rowKey: (row: T) => string | number;
  /** 열 머리. `<TableHead>` 들을 그대로 넘긴다 */
  head: ReactNode;
  /** 한 행의 셀들. `<TableCell>` 들을 그대로 반환한다 */
  renderRow: (row: T) => ReactNode;
  /** `head` 의 열 수. 로딩·빈 상태 행의 `colSpan` 에 쓰인다 */
  columnCount: number;
  /**
   * 행이 없을 때의 문구. 조건 검색 결과가 비었을 때와 애초에 없을 때를 호출부가 가른다.
   * 생략하면 빈 행을 두지 않으므로, `overlay` 로 빈 상태를 직접 그릴 때만 비운다
   */
  empty?: ReactNode;
  isPending?: boolean;
  /** 표 위에 겹쳐 덮는 층. 스캔 진행처럼 표 전체를 가려야 할 때 사용 */
  overlay?: ReactNode;
  /** 표의 최소 높이. 쪽 이동 시 아래 요소가 움직이지 않게 잡아 둘 때 사용 */
  minHeight?: string;
  /** 행에 부여할 속성. 선택 표시나 클릭 처리에 사용 */
  rowProps?: (row: T) => { className?: string; onClick?: () => void; selected?: boolean };
  /** 행 바로 아래에 펼칠 내용. 전체 열을 차지하는 행 하나로 그린다. `null` 이면 접힘 */
  renderExpanded?: (row: T) => ReactNode;
  /**
   * 테두리 제거. `CardContent` 에 `p-0` 으로 붙여 카드 테두리를 그대로 쓸 때만 지정한다.
   * 테두리가 겹치면 선이 두 줄로 보인다
   */
  flush?: boolean;
  className?: string;
}

/**
 * 목록 표의 공통 껍데기. 테두리 · 열 머리 배경 · 로딩 · 빈 상태를 담당한다.
 *
 * @remarks
 * 「어떤 열인가」는 화면마다 다르므로 `head` 와 `renderRow` 로 받는다. 열 정의를 배열로
 * 받지 않는 이유는 셀 안에 HoverCard · Checkbox · 버튼이 들어가는 표가 있어서다 —
 * 배열로 좁히면 그런 셀을 표현할 수 없다.
 *
 * `columnCount` 를 따로 받는 것은 `head` 가 `ReactNode` 라 셀 수를 셀 수 없기 때문이다.
 * 열을 고칠 때 같이 고쳐야 하는 값이라, 어긋나면 로딩·빈 상태 행의 너비가 틀어진다.
 *
 * @example
 * ```tsx
 * <DataTable
 *   rows={rows}
 *   rowKey={(row) => row.connection_id}
 *   columnCount={5}
 *   isPending={query.isPending}
 *   empty="등록된 Connection 이 없습니다."
 *   head={
 *     <>
 *       <TableHead className="w-64">이름</TableHead>
 *       <TableHead>접속 정보</TableHead>
 *     </>
 *   }
 *   renderRow={(row) => (
 *     <>
 *       <TableCell>{row.name}</TableCell>
 *       <TableCell>{connectionUriOf(row)}</TableCell>
 *     </>
 *   )}
 * />
 * ```
 */
export function DataTable<T>({
  rows,
  rowKey,
  head,
  renderRow,
  columnCount,
  empty,
  isPending = false,
  overlay,
  minHeight,
  rowProps,
  renderExpanded,
  flush = false,
  className,
}: DataTableProps<T>) {
  return (
    <div
      className={cn(
        "relative overflow-hidden",
        !flush && "rounded-lg border",
        minHeight,
        className,
      )}
    >
      <Table className="[&_td]:py-3">
        <TableHeader>
          {/* hover 를 같은 색으로 고정해야 열 머리가 행처럼 반응하지 않는다. */}
          <TableRow className="bg-muted/70 hover:bg-muted/70">{head}</TableRow>
        </TableHeader>

        <TableBody>
          {isPending ? (
            Array.from({ length: SKELETON_ROWS }, (_, index) => (
              <TableRow key={index}>
                <TableCell colSpan={columnCount}>
                  <Skeleton className="h-5 w-full" />
                </TableCell>
              </TableRow>
            ))
          ) : rows.length === 0 ? (
            empty === undefined ? null : (
              <TableRow>
                <TableCell
                  colSpan={columnCount}
                  className="text-muted-foreground py-10 text-center"
                >
                  {empty}
                </TableCell>
              </TableRow>
            )
          ) : (
            rows.map((row) => {
              const extra = rowProps?.(row);
              const expanded = renderExpanded?.(row);
              return (
                <Fragment key={rowKey(row)}>
                  <TableRow
                    data-state={extra?.selected ? "selected" : undefined}
                    aria-selected={extra?.selected}
                    className={extra?.className}
                    onClick={extra?.onClick}
                  >
                    {renderRow(row)}
                  </TableRow>
                  {/* 하위 단계는 한 단계 어둡게. 안쪽 카드(bg-card)가 그 위에 떠 보이게 한다 */}
                  {expanded != null && (
                    <TableRow className="bg-background hover:bg-background shadow-[inset_0_2px_4px_rgb(0_0_0/0.05)]">
                      <TableCell colSpan={columnCount} className="whitespace-normal p-0">
                        {expanded}
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              );
            })
          )}
        </TableBody>
      </Table>

      {overlay}
    </div>
  );
}
