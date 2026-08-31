"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { pageCount, pageTokens, PAGE_SIZE_OPTIONS } from "@/lib/pagination";
import { cn } from "@/lib/utils";

/** {@link Pagination} 의 props. */
export interface PaginationProps {
  /** 현재 페이지. **1부터** 시작 */
  page: number;
  /** 한 쪽에 보여줄 행 수 */
  pageSize: number;
  /** 전체 건수 */
  total: number;
  /** 페이지 이동 요청 */
  onPage: (page: number) => void;
  /** 행 수 변경 요청. 생략 시 드롭다운 미표시 */
  onPageSize?: (size: number) => void;
  /** 건수 표기의 단위. 기본값 `개` */
  unit?: string;
  className?: string;
}

/**
 * 목록 하단 페이지 이동. 좌측에 전체 건수, 우측에 행 수 드롭다운과 페이지 버튼.
 *
 * @remarks
 * 페이지가 한 장뿐이면 페이지 버튼 미표시. 누를 수 없는 버튼은 목록이 더 있는데 막힌
 * 것으로 읽힌다. 건수와 드롭다운은 한 장이어도 유지.
 *
 * 쪽 번호는 **1부터** 센다 — 백엔드 계약과 같아야 화면마다 ±1 변환이 생기지 않는다.
 * 행 수 변경 시 이 컴포넌트가 첫 페이지로 복귀. 3쪽에서 50개씩으로 늘리면 그 페이지가
 * 사라져 빈 목록이 되는데, 화면마다 손으로 처리하면 다음 목록에서 누락.
 *
 * @example
 * ```tsx
 * <Pagination
 *   page={page}
 *   pageSize={pageSize}
 *   total={rows.length}
 *   onPage={setPage}
 *   onPageSize={setPageSize}
 * />
 * ```
 */
export function Pagination({
  page,
  pageSize,
  total,
  onPage,
  onPageSize,
  unit = "개",
  className,
}: PaginationProps) {
  const count = pageCount(total, pageSize);

  return (
    <nav
      aria-label="페이지"
      className={cn("flex flex-wrap items-center justify-between gap-3", className)}
    >
      <p className="text-muted-foreground text-sm">
        총{" "}
        <span className="text-foreground font-semibold tabular-nums">{total.toLocaleString()}</span>
        {unit}
      </p>

      <div className="flex flex-wrap items-center gap-3">
        {onPageSize ? (
          <Select
            value={String(pageSize)}
            onValueChange={(next) => {
              onPageSize(Number(next));
              onPage(1);
            }}
          >
            <SelectTrigger size="sm" className="w-28" aria-label="쪽당 행 수">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PAGE_SIZE_OPTIONS.map((size) => (
                <SelectItem key={size} value={String(size)}>
                  {size}개씩
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : null}

        {count > 1 ? (
          <div className="flex items-center gap-1">
            <Button
              type="button"
              variant="outline"
              size="icon-sm"
              aria-label="이전 페이지"
              disabled={page <= 1}
              onClick={() => onPage(page - 1)}
            >
              <ChevronLeft />
            </Button>

            {pageTokens(page, count).map((token, index) =>
              token === "gap" ? (
                <span
                  key={`gap-${index}`}
                  aria-hidden="true"
                  className="text-muted-foreground px-1"
                >
                  …
                </span>
              ) : (
                <Button
                  key={token}
                  type="button"
                  variant={token === page ? "default" : "outline"}
                  size="icon-sm"
                  aria-label={`${token} 페이지`}
                  aria-current={token === page ? "page" : undefined}
                  className="tabular-nums"
                  onClick={() => onPage(token)}
                >
                  {token}
                </Button>
              ),
            )}

            <Button
              type="button"
              variant="outline"
              size="icon-sm"
              aria-label="다음 페이지"
              disabled={page >= count}
              onClick={() => onPage(page + 1)}
            >
              <ChevronRight />
            </Button>
          </div>
        ) : null}
      </div>
    </nav>
  );
}
