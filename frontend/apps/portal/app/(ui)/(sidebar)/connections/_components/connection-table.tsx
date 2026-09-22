"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus, Search, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { useToast } from "@/components/ardp/toast-provider";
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
import { TableCell, TableHead } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { useAlert, useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import { type ConnectionRow } from "@/lib/api/connections";
import { connectionUriOf } from "@/lib/connection-uri";
import { formatWhen } from "@/lib/format";
import { DEFAULT_PAGE_SIZE, pageCount } from "@/lib/pagination";
import {
  connectionTypesQueryOptions,
  useConnectionTypeLabel,
} from "@/lib/queries/connection-types";
import { connectionsQueryOptions, useDeleteConnection } from "@/lib/queries/connections";
import { cn } from "@/lib/utils";

import { ConnectionDetailSheet } from "./connection-detail-sheet";
import { ConnectionDirectionLabel } from "./connection-direction";
import { badgeOf } from "./connection-ui";
import { ConnectionCreateSheet } from "./create/create-sheet";

/** 유형 필터의 `전체`. Radix Select 는 빈 문자열을 값으로 쓰지 못한다. */
const ALL_TYPES = "all";

/** 검색어 입력이 멈춘 뒤 질의를 보내기까지의 대기 시간. */
const TYPING_PAUSE_MS = 250;

export function ConnectionTable() {
  const confirm = useConfirm();
  const alert = useAlert();
  const { toast } = useToast();
  const removing = useRef(false);

  const [keyword, setKeyword] = useState("");
  const [type, setType] = useState<string>(ALL_TYPES);
  const [direction, setDirection] = useState(ALL_TYPES);
  const { data: types = [] } = useQuery(connectionTypesQueryOptions);
  const labelOfType = useConnectionTypeLabel();
  const [creating, setCreating] = useState(false);
  // 행 자체가 아니라 번호를 들고 목록에서 찾는다. 상세가 연결을 다시 확인하면 목록이
  // 새로 오는데, 클릭 시점의 행을 쥐고 있으면 그 결과가 화면에 반영되지 않는다.
  const [viewingId, setViewingId] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);

  /** 질의에 실리는 검색어. 글자마다 부르면 like 검색이 타자 속도만큼 돈다. */
  const [settled, setSettled] = useState(keyword);

  useEffect(() => {
    const timer = setTimeout(() => setSettled(keyword), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [keyword]);

  const { data, isPending, isPlaceholderData } = useQuery(
    connectionsQueryOptions({
      q: settled,
      connection_type: type === ALL_TYPES ? "" : type,
      direction_type: direction === ALL_TYPES ? "" : direction,
      page,
      size: pageSize,
    }),
  );
  const rows = data?.items ?? [];
  const total = data?.total ?? 0;

  // 마지막 행 삭제 등으로 현재 페이지가 사라지면 남아 있는 마지막 페이지로 이동한다.
  useEffect(() => {
    if (!data || isPlaceholderData) return;
    const last = pageCount(data.total, pageSize);
    if (page > last) setPage(last);
  }, [data, isPlaceholderData, page, pageSize]);

  const removal = useDeleteConnection();

  async function remove(row: ConnectionRow) {
    if (removing.current) return;
    removing.current = true;
    try {
      const answered = await confirm({
        title: `Connection 삭제`,
        description: `선택한 연결("${row.name}")을 정말 삭제하시겠습니까?`,
        confirmLabel: "삭제",
        tone: "destructive",
      });
      if (!answered) return;

      await removal.mutateAsync(row.connection_id);
      toast({ type: "success", title: "Connection을 삭제했습니다.", description: row.name });
    } catch (cause) {
      await alert({
        title: "삭제하지 못했습니다.",
        description: messageOf(cause),
      });
    } finally {
      removing.current = false;
    }
  }

  const filtered = keyword.trim() !== "" || type !== ALL_TYPES || direction !== ALL_TYPES;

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
              value={direction}
              onValueChange={(next) => {
                setDirection(next);
                setPage(1);
              }}
            >
              <SelectTrigger className="w-40" aria-label="용도 필터">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_TYPES}>용도 전체</SelectItem>
                <SelectItem value="source">Source</SelectItem>
                <SelectItem value="destination">Destination</SelectItem>
              </SelectContent>
            </Select>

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

            <Button
              type="button"
              className="ml-auto"
              onClick={() => setCreating(true)}
            >
              <Plus />
              Connection 생성
            </Button>
          </div>

          <DataTable
            rows={rows}
            rowKey={(row) => row.connection_id}
            columnCount={6}
            isPending={isPending}
            empty={
              filtered
                ? "조건에 맞는 Connection 이 없습니다."
                : "등록된 Connection 이 없습니다. Connection을 생성해 주세요."
            }
            head={
              <>
                <TableHead className="w-64">이름</TableHead>
                <TableHead className="w-32">용도</TableHead>
                <TableHead className="w-32">유형</TableHead>
                <TableHead>접속 정보</TableHead>
                <TableHead className="w-40">수정일자</TableHead>
                <TableHead className="w-16 text-right">작업</TableHead>
              </>
            }
            renderRow={(row) => (
              <>
                <TableCell className="max-w-0 font-medium">
                  {/* 상세로 가는 곳은 이름 하나. 행 전체를 눌리게 두면 삭제 버튼을
                      노리다 빗나간 클릭이 상세를 연다 */}
                  <button
                    type="button"
                    title={row.name}
                    className="hover:text-primary focus-visible:ring-ring/50 block max-w-full truncate rounded-sm text-left underline-offset-4 hover:underline focus-visible:outline-none focus-visible:ring-[3px]"
                    onClick={() => setViewingId(row.connection_id)}
                  >
                    {row.name}
                  </button>
                </TableCell>

                <TableCell>
                  <ConnectionDirectionLabel value={row.direction_type} />
                </TableCell>

                <TableCell>
                  <Badge
                    variant="outline"
                    className={cn(
                      "gap-1.5 px-2.5 py-1 text-[0.8125rem]",
                      badgeOf(row.connection_type),
                    )}
                  >
                    {labelOfType(row.connection_type)}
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
                        {connectionUriOf(row, { withScheme: true })}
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
                          disabled={removal.isPending}
                          onClick={() => void remove(row)}
                        >
                          <Trash2 className="text-status-error" />
                        </Button>
                      </TooltipTrigger>
                      <TooltipContent>삭제</TooltipContent>
                    </Tooltip>
                  </div>
                </TableCell>
              </>
            )}
          />

          {isPending ? null : (
            <Pagination
              page={page}
              pageSize={pageSize}
              total={total}
              onPage={setPage}
              onPageSize={(size) => {
                setPageSize(size);
                setPage(1);
              }}
            />
          )}
        </CardContent>
      </Card>

      <ConnectionDetailSheet
        row={rows.find((row) => row.connection_id === viewingId) ?? null}
        onClose={() => setViewingId(null)}
      />

      <ConnectionCreateSheet
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(connection) => {
          toast({
            type: "success",
            title: "Connection을 생성했습니다.",
            description: connection.name,
          });
        }}
      />
    </TooltipProvider>
  );
}
