"use client";

import { FileJson, FileSpreadsheet, FileText, Folder, LoaderCircle, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { SpecFile } from "@/lib/api/jobs.schema";
import { formatBytes, formatWhen } from "@/lib/format";

/** 한 쪽에 담는 파일 수. */
export const PAGE_SIZE = 20;

const ICONS: Record<string, typeof FileText> = {
  json: FileJson,
  xlsx: FileSpreadsheet,
  xls: FileSpreadsheet,
  csv: FileSpreadsheet,
};

function iconOf(ext: string) {
  return ICONS[ext.toLowerCase()] ?? FileText;
}

/**
 * 스캔이 찾은 파일 목록. 선택한 파일이 수집 대상이 된다.
 *
 * @remarks
 * 스캔 중에는 목록 위에 오버레이를 덮는다. 빈 목록으로 두면 파일이 없는 것으로 보인다.
 */
export function FileSelectTable({
  files,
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
  files: SpecFile[];
  total: number;
  selectedCount: number;
  /** 지금 보고 있는 Source. 여러 개일 때 어느 것의 파일인지 알려준다. */
  sourceName: string;
  page: number;
  query: string;
  scanning: boolean;
  busy: boolean;
  onQuery: (value: string) => void;
  onPage: (page: number) => void;
  onToggle: (file: SpecFile, selected: boolean) => void;
  onToggleVisible: (selected: boolean) => void;
  onCancelScan: () => void;
  onRescan: () => void;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const allVisibleSelected = files.length > 0 && files.every((file) => file.selected);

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
            placeholder="파일 검색"
            disabled={scanning}
            onChange={(event) => onQuery(event.target.value)}
          />
        </div>
      </header>

      <div className="relative overflow-hidden rounded-lg border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-12">
                <Checkbox
                  checked={allVisibleSelected}
                  disabled={scanning || files.length === 0}
                  aria-label="이 쪽의 파일 모두 선택"
                  onCheckedChange={(checked) => onToggleVisible(checked === true)}
                />
              </TableHead>
              <TableHead>파일명</TableHead>
              <TableHead>경로</TableHead>
              <TableHead className="w-20">형식</TableHead>
              <TableHead className="w-24">크기</TableHead>
              <TableHead className="w-40">수정일</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {files.map((file) => {
              const Icon = iconOf(file.ext);
              return (
                <TableRow key={file.id} data-state={file.selected ? "selected" : undefined}>
                  <TableCell>
                    <Checkbox
                      checked={file.selected}
                      aria-label={`${file.name} 선택`}
                      onCheckedChange={(checked) => onToggle(file, checked === true)}
                    />
                  </TableCell>
                  <TableCell>
                    <span className="flex items-center gap-2 font-medium">
                      <Icon className="text-muted-foreground size-4 shrink-0" />
                      {file.name}
                    </span>
                  </TableCell>
                  <TableCell className="text-muted-foreground font-mono text-xs">
                    {file.path}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-xs uppercase">
                    {file.ext}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-sm">
                    {formatBytes(file.size_bytes)}
                  </TableCell>
                  <TableCell className="text-muted-foreground text-sm">
                    {formatWhen(file.modified_at)}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>

        {files.length === 0 && !scanning ? (
          <div className="flex flex-col items-center gap-3 py-14">
            <Folder className="text-muted-foreground/50 size-12" strokeWidth={1.5} />
            <p className="text-muted-foreground text-sm">
              {query ? "검색과 맞는 파일이 없습니다." : "Scan 결과가 없습니다."}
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
            disabled={page === 0 || busy || scanning}
            onClick={() => onPage(page - 1)}
          >
            이전
          </Button>
          <span className="text-muted-foreground px-3 text-sm">
            {page + 1} / {pages}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page + 1 >= pages || busy || scanning}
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
