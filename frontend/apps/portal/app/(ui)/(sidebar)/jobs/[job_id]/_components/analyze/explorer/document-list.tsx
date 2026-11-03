"use client";
import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TooltipProvider } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { documentAnalysisAvailability } from "../data/document-availability";
import type { AnalysisData } from "../data/types";
import { PanelToggle } from "../panel-toggle";
import styles from "../workspace/analysis.module.css";
import { DocumentItem } from "./document-item";

interface Props {
  data: AnalysisData;
  selectedId: string | null;
  search: string;
  page: number;
  onSearch: (search: string) => void;
  onPage: (page: number) => void;
  onSelect: (id: string | null) => void;
  onCollapse: () => void;
}
const PAGE_SIZE = 15;
export function DocumentList({
  data,
  selectedId,
  search,
  page,
  onSearch,
  onPage,
  onSelect,
  onCollapse,
}: Props) {
  const [availableOnly, setAvailableOnly] = useState(false);
  const documents = useMemo(
    () =>
      data.documents
        .map((document) => ({
          document,
          status: documentAnalysisAvailability(document),
        }))
        .sort((a, b) => Number(b.status.available === true) - Number(a.status.available === true)),
    [data.documents],
  );
  const searched = useMemo(
    () =>
      documents.filter(({ document }) =>
        `${document.name} ${document.lineage.source_path}`
          .toLocaleLowerCase()
          .includes(search.trim().toLocaleLowerCase()),
      ),
    [documents, search],
  );
  const available = searched.filter(({ status }) => status.available === true);
  const availableCount = available.length;
  const filtered = availableOnly ? available : searched;
  const currentPage = Math.min(page, Math.max(1, Math.ceil(filtered.length / PAGE_SIZE)));
  return (
    <aside className={styles.panel} aria-label="대상 문서 목록">
      <header className={styles.panelHeader}>
        <h2 className="text-sm font-semibold">
          대상 문서
          <span className="text-muted-foreground ml-1 text-xs font-normal">
            {data.documents.length}건
          </span>
        </h2>
        <PanelToggle side="left" open onToggle={onCollapse} />
      </header>
      <div className="shrink-0 space-y-2 p-3">
        <div className="relative">
          <Search className="text-muted-foreground absolute left-2.5 top-2.5 size-3.5" />
          <Input
            aria-label="문서 검색"
            placeholder="문서명 또는 경로 검색"
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            className="h-9 pl-8 text-xs"
          />
        </div>
        <Button
          variant={availableOnly ? "secondary" : "ghost"}
          size="xs"
          className="h-6 gap-1.5 text-[11px]"
          aria-pressed={availableOnly}
          onClick={() => {
            setAvailableOnly(!availableOnly);
            onPage(1);
          }}
        >
          조회 가능만 <span className="tabular-nums">{availableCount.toLocaleString()}</span>
        </Button>
      </div>
      <div className={cn(styles.scrollBody, "px-2")}>
        <TooltipProvider delayDuration={250}>
          <ul className="space-y-1">
            {filtered
              .slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE)
              .map(({ document, status }) => (
                <li key={document.id}>
                  <DocumentItem
                    document={document}
                    status={status}
                    selected={selectedId === document.id}
                    onSelect={onSelect}
                  />
                </li>
              ))}
          </ul>
        </TooltipProvider>
        {!filtered.length && (
          <p className="text-muted-foreground p-3 text-xs">
            {availableOnly && !search.trim()
              ? "조회 가능한 문서가 없습니다."
              : "검색 결과가 없습니다."}
          </p>
        )}
      </div>
      <div className="shrink-0 border-t p-3">
        <Pagination
          page={currentPage}
          pageSize={PAGE_SIZE}
          total={filtered.length}
          jumpable={false}
          onPage={onPage}
          className="[&_p]:text-sm"
        />
      </div>
    </aside>
  );
}
