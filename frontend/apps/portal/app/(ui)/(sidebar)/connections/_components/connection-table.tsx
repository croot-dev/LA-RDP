"use client";

import { Plus, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/ardp/pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { useAlert, useConfirm } from "@/hooks/use-confirm";
import {
  deleteConnection,
  listConnections,
  listConnectionTypes,
  type ConnectionRow,
  type ConnectionTypeInfo,
} from "@/lib/api/connections";
import { connectionUriOf } from "@/lib/connection-uri";
import { formatWhen } from "@/lib/format";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { cn } from "@/lib/utils";

import { ConnectionSheet } from "./connection-sheet";

import { badgeOf } from "./connection-ui";

/** 유형 필터의 «전체». Radix Select 는 빈 문자열을 값으로 쓰지 못한다. */
const ALL_TYPES = "all";

export function ConnectionTable() {
  const confirm = useConfirm();
  const alert = useAlert();

  const [keyword, setKeyword] = useState("");
  const [type, setType] = useState<string>(ALL_TYPES);
  const [rows, setRows] = useState<ConnectionRow[]>([]);
  const [types, setTypes] = useState<ConnectionTypeInfo[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<ConnectionRow | null>(null);
  const [creating, setCreating] = useState(false);
  /** 고치거나 지운 뒤 목록을 다시 받는 신호. */
  const [reload, setReload] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);

  useEffect(() => {
    let alive = true;
    setLoading(true);

    // 글자마다 부르면 like 검색이 타자 속도만큼 돈다.
    const timer = setTimeout(() => {
      void listConnections({
        q: keyword,
        connection_type: type === ALL_TYPES ? "" : type,
        page,
        size: pageSize,
      }).then((found) => {
        if (!alive) return;
        setRows(found.items);
        setTotal(found.total);
        setLoading(false);
      });
    }, 250);

    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [keyword, type, page, pageSize, reload]);

  useEffect(() => {
    void listConnectionTypes().then(setTypes);
  }, []);

  async function remove(row: ConnectionRow) {
    const answered = await confirm({
      title: `Connection 삭제`,
      description: `선택한 연결("${row.name}")을 정말 삭제하시겠습니까?`,
      confirmLabel: "삭제",
      tone: "destructive",
    });
    if (!answered) return;

    try {
      await deleteConnection(row.connection_id);
      setReload((n) => n + 1);
    } catch (cause) {
      await alert({
        title: "삭제하지 못했습니다.",
        description: cause instanceof Error ? cause.message : String(cause),
      });
    }
  }

  const filtered = keyword.trim() !== "" || type !== ALL_TYPES;

  return (
    <TooltipProvider>
      <Card>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative w-72">
              <Search className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
              <Input
                value={keyword}
                onChange={(event) => {
                  setKeyword(event.target.value);
                  setPage(1);
                }}
                placeholder="Connection 명 또는 서버 정보"
                aria-label="Connection 검색"
                className="pl-9"
              />
            </div>

            <Select
              value={type}
              onValueChange={(next) => {
                setType(next);
                setPage(1);
              }}
            >
              <SelectTrigger className="w-40" aria-label="유형 필터">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_TYPES}>유형 전체</SelectItem>
                {types.map((info) => (
                  <SelectItem key={info.connection_type} value={info.connection_type}>
                    {info.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Button type="button" className="ml-auto" onClick={() => setCreating(true)}>
              <Plus />
              Connection 등록
            </Button>
          </div>

          <div className="overflow-hidden rounded-lg border">
            <Table className="[&_td]:py-3">
              <TableHeader>
                <TableRow className="bg-muted/70 hover:bg-muted/70">
                  <TableHead className="w-64">이름</TableHead>
                  <TableHead className="w-32">유형</TableHead>
                  <TableHead>접속 정보</TableHead>
                  <TableHead className="w-40">수정일자</TableHead>
                  <TableHead className="w-16 text-right">작업</TableHead>
                </TableRow>
              </TableHeader>

              <TableBody>
                {loading ? (
                  Array.from({ length: 4 }, (_, index) => (
                    <TableRow key={index}>
                      <TableCell colSpan={5}>
                        <Skeleton className="h-5 w-full" />
                      </TableCell>
                    </TableRow>
                  ))
                ) : rows.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5} className="text-muted-foreground py-10 text-center">
                      {filtered
                        ? "조건에 맞는 연결이 없다."
                        : "등록된 연결이 없다. Connection 을 등록한다."}
                    </TableCell>
                  </TableRow>
                ) : (
                  rows.map((row) => (
                    <TableRow key={row.connection_id}>
                      <TableCell className="max-w-0 font-medium">
                        {/* 상세로 가는 곳은 이름 하나. 행 전체를 눌리게 두면 삭제 버튼을
                            노리다 빗나간 클릭이 상세를 연다 */}
                        <button
                          type="button"
                          title={row.name}
                          className="hover:text-primary focus-visible:ring-ring/50 block max-w-full truncate rounded-sm text-left underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-[3px]"
                          onClick={() => setEditing(row)}
                        >
                          {row.name}
                        </button>
                      </TableCell>

                      <TableCell>
                        <Badge
                          variant="outline"
                          className={cn(
                            "gap-1.5 px-2.5 py-1 text-[0.8125rem]",
                            badgeOf(row.connection_type),
                          )}
                        >
                          {types.find((info) => info.connection_type === row.connection_type)
                            ?.label ?? row.connection_type}
                        </Badge>
                      </TableCell>

                      <TableCell className="max-w-0">
                        {/* 툴팁이 아니라 HoverCard 를 쓰는 이유 — 툴팁은 마우스를 안으로
                            옮기면 닫혀서 드래그 선택과 복사가 되지 않는다 */}
                        <HoverCard openDelay={200} closeDelay={120}>
                          <HoverCardTrigger asChild>
                            {/* 잘린 값을 키보드로도 펼칠 수 있어야 한다. span 은 기본으로
                                포커스를 받지 못해 tabIndex 를 준다 */}
                            <span
                              tabIndex={0}
                              className="focus-visible:ring-ring/50 block cursor-default truncate rounded-sm font-mono text-xs focus-visible:outline-none focus-visible:ring-[3px]"
                            >
                              {connectionUriOf(row)}
                            </span>
                          </HoverCardTrigger>
                          <HoverCardContent className="w-auto max-w-[28rem] p-3">
                            <p className="select-text break-all font-mono text-xs">
                              {connectionUriOf(row, true)}
                            </p>
                          </HoverCardContent>
                        </HoverCard>
                      </TableCell>

                      <TableCell>{formatWhen(row.updated_at, { seconds: true })}</TableCell>

                      <TableCell>
                        <div className="flex justify-end">
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon-sm"
                                aria-label={`${row.name} 삭제`}
                                onClick={() => void remove(row)}
                              >
                                <Trash2 className="text-status-error" />
                              </Button>
                            </TooltipTrigger>
                            <TooltipContent>삭제</TooltipContent>
                          </Tooltip>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>

          {loading ? null : (
            <Pagination
              page={page}
              pageSize={pageSize}
              total={total}
              onPage={setPage}
              onPageSize={setPageSize}
            />
          )}
        </CardContent>
      </Card>

      <ConnectionSheet
        open={creating || editing !== null}
        row={editing}
        onClose={() => {
          setCreating(false);
          setEditing(null);
        }}
        onSaved={() => setReload((n) => n + 1)}
      />
    </TooltipProvider>
  );
}
