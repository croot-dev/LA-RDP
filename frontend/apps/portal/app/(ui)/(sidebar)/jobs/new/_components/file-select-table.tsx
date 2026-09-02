"use client";

import { FileJson, FileSpreadsheet, FileText, Folder, LoaderCircle, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ScanItem } from "@/lib/api/scans";
import { formatBytes, formatWhen } from "@/lib/format";

/** 쪽당 항목 수. */
export const PAGE_SIZE = 20;

const ICONS: Record<string, typeof FileText> = {
  json: FileJson,
  xlsx: FileSpreadsheet,
  xls: FileSpreadsheet,
  csv: FileSpreadsheet,
};

/** 이름 끝의 확장자. 테이블 등 확장자 미보유 시 빈 문자열. */
function extOf(name: string) {
  const dot = name.lastIndexOf(".");
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : "";
}

/** 스캔이 찾은 항목 목록. 선택한 항목이 수집 대상. */
export function FileSelectTable({
  items,
  total,
  selectedCount,
  sourceName,
  page,
  query,
  scanning,
  busy,
  onQuery,
  onPage,
  onToggle,
  onToggleVisible,
  onCancelScan,
  onRescan,
}: {
  items: ScanItem[];
  total: number;
  selectedCount: number;
  /** 현재 표시 중인 Source. 다중 Source 구분용. */
  sourceName: string;
  /** 쪽 번호. **1부터** 센다 — 커넥터 계약. */
  page: number;
  query: string;
  scanning: boolean;
  busy: boolean;
  onQuery: (value: string) => void;
  onPage: (page: number) => void;
  onToggle: (item: ScanItem, selected: boolean) => void;
  onToggleVisible: (selected: boolean) => void;
  onCancelScan: () => void;
  onRescan: () => void;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const allVisibleSelected = items.length > 0 && items.every((item) => item.is_selected);

  return (
    <section className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <h2 className="text-sm font-semibold">File 선택</h2>
          <span className="text-muted-foreground truncate text-sm">{sourceName}</span>
          <span className="text-muted-foreground shrink-0 text-sm">
            선택 <strong className="text-primary">{selectedCount}개</strong>
          </span>
        </div>
        <div className="relative w-64">
          <Search className="text-muted-foreground absolute left-3 top-1/2 size-4 -translate-y-1/2" />
          <Input
            className="pl-9"
            value={query}
            placeholder="이름·경로 검색"
            disabled={scanning}
            onChange={(event) => onQuery(event.target.value)}
          />
        </div>
      </header>

      {/* 쪽 이동 시 표 아래 요소의 이동 방지용 최소 높이. */}
      <div className="relative min-h-[26rem] overflow-hidden rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-12">
                <Checkbox
                  checked={allVisibleSelected}
                  disabled={busy || scanning || items.length === 0}
                  aria-label="검색 결과 전체 선택"
                  onCheckedChange={(checked) => onToggleVisible(checked === true)}
                />
              </TableHead>
              <TableHead>이름</TableHead>
              <TableHead>경로</TableHead>
              <TableHead className="w-20">형식</TableHead>
              <TableHead className="w-24">크기</TableHead>
              <TableHead className="w-40">수정일</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((item) => {
              const ext = extOf(item.name);
              const Icon = ICONS[ext] ?? FileText;

              return (
                <TableRow key={item.item_id} data-state={item.is_selected ? "selected" : undefined}>
                  <TableCell>
                    <Checkbox
                      checked={item.is_selected}
                      disabled={busy || scanning}
                      aria-label={`${item.name} 선택`}
                      onCheckedChange={(checked) => onToggle(item, checked === true)}
                    />
                  </TableCell>
                  {/* max-w-0 부재 시 셀이 내용만큼 확장되어 truncate 미적용. */}
                  <TableCell className="max-w-0">
                    <span className="flex items-center gap-2 font-medium">
                      <Icon className="text-muted-foreground size-4 shrink-0" />
                      {/* 확장자는 형식 열에 별도 표시. 뒤가 잘려도 식별 가능. */}
                      <span className="truncate" title={item.name}>
                        {item.name}
                      </span>
                    </span>
                  </TableCell>
                  <TableCell className="max-w-0">
                    {/* Tooltip 미사용. 포인터를 안으로 옮기면 닫혀 드래그 선택과 복사 불가. */}
                    <HoverCard openDelay={200} closeDelay={120}>
                      <HoverCardTrigger asChild>
                        {/* span 은 기본적으로 포커스 불가. 키보드로 펼치려면 tabIndex 필요. */}
                        <span
                          tabIndex={0}
                          className="text-muted-foreground focus-visible:ring-ring/50 block cursor-default truncate rounded-sm font-mono text-xs focus-visible:outline-none focus-visible:ring-[3px]"
                        >
                          {item.source_path}
                        </span>
                      </HoverCardTrigger>
                      <HoverCardContent className="w-auto max-w-[28rem] p-3">
                        <p className="select-text break-all font-mono text-xs">
                          {item.source_path}
                        </p>
                      </HoverCardContent>
                    </HoverCard>
                  </TableCell>
                  <TableCell className="text-muted-foreground text-xs uppercase">
                    {ext || item.item_type}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-sm">
                    {/* 0 으로 표기 시 빈 파일로 오인. */}
                    {item.size_bytes === null ? "-" : formatBytes(item.size_bytes)}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-sm">
                    {item.modified_at ? formatWhen(item.modified_at) : "-"}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>

        {items.length === 0 && !scanning ? (
          <div className="absolute inset-x-0 bottom-0 top-11 flex flex-col items-center justify-center gap-3">
            <Folder className="text-muted-foreground/50 size-12" strokeWidth={1.5} />
            <p className="text-muted-foreground text-sm">
              {query ? "검색과 맞는 항목이 없습니다." : "Scan 결과가 없습니다."}
            </p>
            {query ? null : (
              <Button type="button" variant="outline" onClick={onRescan}>
                Scan 재실행
              </Button>
            )}
          </div>
        ) : null}

        {scanning ? (
          <div
            role="status"
            className="bg-card/80 absolute inset-0 flex flex-col items-center justify-center gap-3 backdrop-blur-[1px]"
          >
            <LoaderCircle className="text-primary size-10 animate-spin" strokeWidth={2.5} />
            <p className="text-primary font-semibold">파일을 스캔하고 있습니다.</p>
            <Button type="button" variant="outline" onClick={onCancelScan}>
              취소
            </Button>
          </div>
        ) : null}
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page <= 1 || busy || scanning}
            onClick={() => onPage(page - 1)}
          >
            이전
          </Button>
          <span className="text-muted-foreground px-3 text-sm">
            {page} / {pages}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page >= pages || busy || scanning}
            onClick={() => onPage(page + 1)}
          >
            다음
          </Button>
        </div>
        <span className="text-muted-foreground text-sm">총 {total}개</span>
      </footer>
    </section>
  );
}
