"use client";

import { Search } from "lucide-react";

import { Button } from "@/components/ui/button";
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

export const PAGE_SIZE = 20;

/**
 * File 선택 표 — 화면의 «237개 · 12페이지 · 파일 검색».
 *
 * ── 페이지네이션을 서버가 하는 이유 ───────────────────────────────
 * 전부 받아 와서 브라우저에서 자르면 원천이 커질수록 첫 화면이 느려진다.
 * 237개일 때는 안 보이고 20만 개일 때 보인다. 그래서 `total` 을 같이 받아
 * 페이지 수를 그린다.
 *
 * ── «전체 선택»이 현재 페이지만 고르는 이유 ───────────────────────
 * 보이지 않는 것을 고르게 하면 고객은 자기가 무엇을 골랐는지 모른 채 확정한다.
 * 전체를 고르고 싶으면 그것은 별도의 «명시적인» 동작이어야 한다.
 */
export function FileTable({
  files,
  total,
  page,
  query,
  busy,
  onQuery,
  onPage,
  onToggle,
  onToggleVisible,
}: {
  files: SpecFile[];
  total: number;
  page: number;
  query: string;
  busy: boolean;
  onQuery: (value: string) => void;
  onPage: (value: number) => void;
  onToggle: (file: SpecFile, selected: boolean) => void;
  onToggleVisible: (selected: boolean) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const visibleSelected = files.length > 0 && files.every((file) => file.selected);

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        <div className="relative w-64">
          <Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-9"
            value={query}
            onChange={(event) => onQuery(event.target.value)}
            placeholder="파일명 또는 경로"
            aria-label="파일 검색"
          />
        </div>
        <span className="text-sm text-muted-foreground">총 {total}개</span>
      </div>

      {busy ? (
        <p className="text-sm text-muted-foreground">파일을 불러오는 중…</p>
      ) : files.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {query
            ? "검색 결과가 없다. 검색어를 지우면 전체가 보인다."
            : "Scan 결과가 없다. Scan 을 실행한다."}
        </p>
      ) : (
        <div className="overflow-hidden rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/70 hover:bg-muted/70">
                <TableHead className="w-10">
                  <input
                    type="checkbox"
                    checked={visibleSelected}
                    onChange={(event) => onToggleVisible(event.target.checked)}
                    aria-label="이 페이지 전체 선택"
                  />
                </TableHead>
                <TableHead>파일명</TableHead>
                <TableHead>경로</TableHead>
                <TableHead>형식</TableHead>
                <TableHead className="text-right">크기</TableHead>
                <TableHead>수정일</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {files.map((file) => (
                <TableRow key={file.id}>
                  <TableCell>
                    <input
                      type="checkbox"
                      checked={file.selected && !file.excluded}
                      onChange={(event) => onToggle(file, event.target.checked)}
                      aria-label={`${file.name} 선택`}
                    />
                  </TableCell>
                  <TableCell className="font-medium">{file.name}</TableCell>
                  <TableCell className="font-mono text-xs">{file.path}</TableCell>
                  <TableCell>{file.ext.toUpperCase() || "-"}</TableCell>
                  <TableCell className="text-right">{formatBytes(file.size_bytes)}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {formatWhen(file.modified_at)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {pages > 1 ? (
        <nav aria-label="페이지" className="flex items-center gap-3">
          <Button
            type="button"
            variant="outline"
            disabled={page <= 0}
            onClick={() => onPage(page - 1)}
          >
            이전
          </Button>
          <span className="text-sm text-muted-foreground">
            {page + 1} / {pages}
          </span>
          <Button
            type="button"
            variant="outline"
            disabled={page + 1 >= pages}
            onClick={() => onPage(page + 1)}
          >
            다음
          </Button>
        </nav>
      ) : null}
    </div>
  );
}
