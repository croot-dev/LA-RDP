"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useState, type KeyboardEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { pageCount, pageTokens, parsePageInput, PAGE_SIZE_OPTIONS } from "@/lib/pagination";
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
  /** 쪽 번호 직접 입력칸 표시 여부. 기본값 `true` */
  jumpable?: boolean;
  /** 이동 수단 전체 잠금. 조회 중이라 결과가 곧 바뀌는 동안 사용 */
  disabled?: boolean;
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
 * 쪽 번호 입력칸은 Enter 또는 포커스 이동 시 확정. 범위 밖은 양 끝으로 맞추고 숫자가
 * 아니면 현재 쪽으로 복귀하므로, 호출부는 항상 유효한 쪽 번호만 받는다.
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
  jumpable = true,
  disabled = false,
  className,
}: PaginationProps) {
  const count = pageCount(total, pageSize);
  /** 입력 중인 쪽 번호. 확정 전까지 이동 미발생. */
  const [draft, setDraft] = useState(String(page));

  // 버튼·행 수 변경으로 쪽이 바뀌면 입력칸도 따라간다.
  useEffect(() => setDraft(String(page)), [page]);

  /** 입력값 확정. 범위 밖은 양 끝으로 맞추고, 숫자가 아니면 현재 쪽으로 복귀. */
  function jump() {
    const next = parsePageInput(draft, count);
    if (next === null || next === page) {
      setDraft(String(page));
      return;
    }
    onPage(next);
  }

  function jumpOnEnter(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    // 목록이 폼 안에 있을 때 제출로 번지지 않게 한다.
    event.preventDefault();
    jump();
  }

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
            disabled={disabled}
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
              disabled={disabled || page <= 1}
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
                  disabled={disabled}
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
              disabled={disabled || page >= count}
              onClick={() => onPage(page + 1)}
            >
              <ChevronRight />
            </Button>

            {/* 생략 부호로 접힌 쪽은 버튼으로 닿지 않는다. 먼 쪽은 여기로 이동. */}
            {jumpable ? (
              <div className="text-muted-foreground ml-2 flex items-center gap-1.5 text-sm">
                <Input
                  value={draft}
                  inputMode="numeric"
                  disabled={disabled}
                  aria-label={`쪽 번호 (전체 ${count}쪽)`}
                  className="h-8 w-14 text-center tabular-nums"
                  onChange={(event) => setDraft(event.target.value)}
                  onKeyDown={jumpOnEnter}
                  onBlur={jump}
                />
                <span aria-hidden="true">/ {count}</span>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </nav>
  );
}
