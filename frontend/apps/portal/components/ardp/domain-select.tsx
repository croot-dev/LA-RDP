"use client";

import { Check, ChevronDown, ChevronRight, ChevronsUpDown, Search } from "lucide-react";
import { useDeferredValue, useId, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import {
  buildDomainTree,
  domainPath,
  domainTreeRows,
  type DomainNode,
  type DomainOption,
} from "@/lib/domain-tree";
import { cn } from "@/lib/utils";

const SEARCH_LIMIT = 100;

/** 코드·이름 검색과 키보드 탐색을 지원하는 단일 도메인 필터. null은 전체. */
export function DomainSelect({
  domains,
  value,
  onValueChange,
  disabled = false,
  isPending = false,
  id,
  label = "도메인",
  className,
}: {
  domains: readonly DomainOption[];
  value: string | null;
  onValueChange: (value: string | null) => void;
  disabled?: boolean;
  isPending?: boolean;
  id?: string;
  label?: string;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  const [keyword, setKeyword] = useState("");
  const deferredKeyword = useDeferredValue(keyword);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [activeId, setActiveId] = useState<string | null>(null);
  const treeId = useId();
  const treeRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const tree = useMemo(() => buildDomainTree(domains), [domains]);
  const selected = value ? tree.byCode.get(value) : undefined;
  const selectedPath = selected
    ? domainPath(selected)
        .map((node) => node.name)
        .join(" › ")
    : "";
  const searching = Boolean(deferredKeyword.trim());
  const allRows = useMemo(
    () => domainTreeRows(tree.roots, expanded, deferredKeyword),
    [tree, expanded, deferredKeyword],
  );
  const rows = searching ? allRows.slice(0, SEARCH_LIMIT) : allRows;
  const focusId = rows.some(({ node }) => node.id === activeId) ? activeId : rows[0]?.node.id;
  const toggle = (node: DomainNode) =>
    setExpanded((previous) => {
      const next = new Set(previous);
      if (next.has(node.id)) next.delete(node.id);
      else next.add(node.id);
      return next;
    });
  const choose = (code: string | null) => {
    onValueChange(code);
    setOpen(false);
  };
  const focusRow = (index: number) => {
    const elements = treeRef.current?.querySelectorAll<HTMLElement>("[data-domain-row]");
    elements?.[index]?.focus();
  };

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) {
          setKeyword("");
          setActiveId(value);
          setExpanded(
            new Set([
              ...tree.roots.map((node) => node.id),
              ...(selected
                ? domainPath(selected)
                    .slice(0, -1)
                    .map((node) => node.id)
                : []),
            ]),
          );
        }
      }}
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <PopoverTrigger asChild>
            <Button
              id={id}
              type="button"
              variant="outline"
              disabled={disabled || isPending}
              aria-label={`${label}: ${isPending ? "불러오는 중" : (selected?.name ?? value ?? "전체 도메인")}`}
              className={cn("w-64 min-w-0 justify-between font-normal", className)}
            >
              <span className="truncate">
                {isPending ? "도메인 불러오는 중…" : (selected?.name ?? value ?? "전체 도메인")}
              </span>
              <ChevronsUpDown className="text-muted-foreground size-4" aria-hidden="true" />
            </Button>
          </PopoverTrigger>
        </TooltipTrigger>
        <TooltipContent>{selectedPath || "전체 도메인"}</TooltipContent>
      </Tooltip>
      <PopoverContent
        align="start"
        className="w-[28rem] max-w-[calc(100vw-2rem)] p-0"
        aria-label={`${label} 선택`}
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          searchRef.current?.focus();
        }}
      >
        <div className="space-y-2 border-b p-3">
          <div className="relative">
            <Search
              className="text-muted-foreground pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2"
              aria-hidden="true"
            />
            <Input
              ref={searchRef}
              value={keyword}
              onChange={(event) => {
                setKeyword(event.target.value);
                setActiveId(null);
              }}
              placeholder="도메인명 또는 코드 검색"
              aria-label="도메인명 또는 코드 검색"
              aria-controls={treeId}
              className="pl-8"
              onKeyDown={(event) => {
                if (event.key === "ArrowDown" && rows.length) {
                  event.preventDefault();
                  focusRow(0);
                }
              }}
            />
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="w-full justify-start"
            onClick={() => choose(null)}
          >
            <Check className={cn("size-4", value !== null && "invisible")} aria-hidden="true" />
            전체 도메인
          </Button>
        </div>
        <div
          ref={treeRef}
          id={treeId}
          role="tree"
          aria-label={`${label} 목록`}
          aria-busy={keyword !== deferredKeyword}
          className="max-h-80 overflow-auto p-1"
        >
          {rows.map(({ node, depth }, index) => {
            const branch = !searching && node.children.length > 0;
            const isExpanded = expanded.has(node.id);
            const isSelected = node.id === value;
            const path = searching
              ? domainPath(node)
                  .slice(0, -1)
                  .map((item) => item.name)
                  .join(" › ")
              : "";
            const siblings = searching
              ? rows.length
              : (node.parent?.children.length ?? tree.roots.length);
            const position = searching
              ? index
              : (node.parent?.children ?? tree.roots).indexOf(node);
            return (
              <div
                key={node.id}
                role="treeitem"
                data-domain-row
                tabIndex={focusId === node.id ? 0 : -1}
                aria-label={`${node.name}${node.domain ? ` (${node.id})` : ""}`}
                aria-level={depth + 1}
                aria-setsize={siblings}
                aria-posinset={position + 1}
                aria-expanded={branch ? isExpanded : undefined}
                aria-selected={node.domain ? isSelected : undefined}
                onFocus={() => setActiveId(node.id)}
                onClick={() => (node.domain ? choose(node.id) : toggle(node))}
                onKeyDown={(event) => {
                  if (event.target !== event.currentTarget) return;
                  switch (event.key) {
                    case "ArrowDown":
                      event.preventDefault();
                      focusRow(Math.min(index + 1, rows.length - 1));
                      break;
                    case "ArrowUp":
                      event.preventDefault();
                      if (index === 0) searchRef.current?.focus();
                      else focusRow(index - 1);
                      break;
                    case "Home":
                      event.preventDefault();
                      focusRow(0);
                      break;
                    case "End":
                      event.preventDefault();
                      focusRow(rows.length - 1);
                      break;
                    case "ArrowRight":
                      event.preventDefault();
                      if (branch) {
                        if (!isExpanded) toggle(node);
                        else focusRow(index + 1);
                      }
                      break;
                    case "ArrowLeft": {
                      event.preventDefault();
                      if (branch && isExpanded) toggle(node);
                      else if (!searching && node.parent)
                        focusRow(rows.findIndex((row) => row.node === node.parent));
                      break;
                    }
                    case "Enter":
                    case " ":
                      event.preventDefault();
                      if (node.domain) choose(node.id);
                      else toggle(node);
                      break;
                  }
                }}
                className={cn(
                  "hover:bg-accent focus-visible:ring-ring flex cursor-pointer items-center gap-1 rounded-sm py-1 pr-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-inset",
                  isSelected && "bg-accent text-accent-foreground",
                )}
                style={{ paddingLeft: 4 + depth * 16 }}
              >
                {branch ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-xs"
                    tabIndex={-1}
                    aria-label={`${node.name} ${isExpanded ? "접기" : "펼치기"}`}
                    onClick={(event) => {
                      event.stopPropagation();
                      event.currentTarget.parentElement?.focus();
                      toggle(node);
                    }}
                  >
                    {isExpanded ? (
                      <ChevronDown aria-hidden="true" />
                    ) : (
                      <ChevronRight aria-hidden="true" />
                    )}
                  </Button>
                ) : (
                  <span className="size-6 shrink-0" aria-hidden="true" />
                )}
                <span className="min-w-0 flex-1">
                  <span className={cn("block break-words", !node.domain && "font-medium")}>
                    {node.name}
                  </span>
                  {path && <span className="text-muted-foreground block text-xs">{path}</span>}
                </span>
                {node.domain && (
                  <span className="text-muted-foreground shrink-0 font-mono text-xs">
                    {node.id}
                  </span>
                )}
                {isSelected && <Check className="size-4 shrink-0" aria-hidden="true" />}
              </div>
            );
          })}
        </div>
        <div role="status" className="text-muted-foreground border-t px-3 py-2 text-xs">
          {allRows.length === 0
            ? "일치하는 도메인이 없습니다."
            : searching && allRows.length > SEARCH_LIMIT
              ? `${allRows.length}개 중 ${SEARCH_LIMIT}개 표시 · 검색어를 더 입력해 주세요.`
              : "상위 도메인을 선택하면 하위 도메인도 포함합니다."}
        </div>
      </PopoverContent>
    </Popover>
  );
}
