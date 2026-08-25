"use client";

import { Plus, Search, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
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
import { deleteConnection, listConnections, type ConnectionRow } from "@/lib/api/connections";
import { formatWhen } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ConnectionSheet } from "./connection-sheet";
import {
  GROUP_BADGE,
  groupOf,
  hasDetail,
  serverInfoOf,
  TYPE_GROUPS,
  TYPE_LABEL,
} from "./connection-ui";

/** 유형 필터의 «전체». Radix Select 는 빈 문자열을 값으로 쓰지 못한다. */
const ALL_TYPES = "all";

export function ConnectionTable() {
  const confirm = useConfirm();
  const alert = useAlert();

  const [keyword, setKeyword] = useState("");
  const [type, setType] = useState<string>(ALL_TYPES);
  const [rows, setRows] = useState<ConnectionRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<ConnectionRow | null>(null);
  const [creating, setCreating] = useState(false);
  /** 고치거나 지운 뒤 목록을 다시 받는 신호. */
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    setLoading(true);

    // 글자마다 부르면 like 검색이 타자 속도만큼 돈다.
    const timer = setTimeout(() => {
      void listConnections({ q: keyword, type }).then((found) => {
        if (!alive) return;
        setRows(found);
        setLoading(false);
      });
    }, 250);

    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [keyword, type, reload]);

  async function remove(row: ConnectionRow) {
    const answered = await confirm({
      title: `Connection 삭제`,
      description: `선택한 연결("${row.connection_name}")을 정말 삭제하시겠습니까?`,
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
                onChange={(event) => setKeyword(event.target.value)}
                placeholder="Connection 명 또는 서버 정보"
                aria-label="Connection 검색"
                className="pl-9"
              />
            </div>

            <Select value={type} onValueChange={setType}>
              <SelectTrigger className="w-40" aria-label="유형 필터">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={ALL_TYPES}>유형 전체</SelectItem>
                {TYPE_GROUPS.map((group) => (
                  <SelectGroup key={group.key}>
                    <SelectLabel>{group.label}</SelectLabel>
                    {group.types.map((value) => (
                      <SelectItem key={value} value={value}>
                        {TYPE_LABEL[value]}
                      </SelectItem>
                    ))}
                  </SelectGroup>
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
                  <TableHead>이름</TableHead>
                  <TableHead className="w-44">유형</TableHead>
                  <TableHead>서버 정보</TableHead>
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
                    <TableRow
                      key={row.connection_id}
                      tabIndex={0}
                      aria-label={`${row.connection_name} 수정`}
                      className="cursor-pointer"
                      onClick={() => setEditing(row)}
                      onKeyDown={(event) => {
                        if (event.key !== "Enter" && event.key !== " ") return;
                        event.preventDefault();
                        setEditing(row);
                      }}
                    >
                      <TableCell className="font-medium">{row.connection_name}</TableCell>

                      <TableCell>
                        <Badge
                          variant="outline"
                          className={cn(
                            "gap-1.5 px-2.5 py-1 text-[0.8125rem]",
                            GROUP_BADGE[groupOf(row.connection_type).key],
                          )}
                        >
                          {groupOf(row.connection_type).label}
                          {hasDetail(row.connection_type) ? (
                            <>
                              <span aria-hidden className="h-2 w-px bg-current opacity-30" />
                              <span className="text-[0.6875rem] opacity-70">
                                {TYPE_LABEL[row.connection_type]}
                              </span>
                            </>
                          ) : null}
                        </Badge>
                      </TableCell>

                      <TableCell>{serverInfoOf(row)}</TableCell>

                      <TableCell>{formatWhen(row.updated_at, { seconds: true })}</TableCell>

                      <TableCell>
                        <div className="flex justify-end">
                          <Tooltip>
                            <TooltipTrigger asChild>
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon-sm"
                                aria-label={`${row.connection_name} 삭제`}
                                onClick={(event) => {
                                  event.stopPropagation();
                                  void remove(row);
                                }}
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
