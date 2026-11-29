"use client";

import { useQuery } from "@tanstack/react-query";
import { Check, Search } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { gdGroupsQueryOptions } from "@/lib/queries/gd-groups";
import type { GdScope } from "../../_lib/gd-scope";

const modes = [
  { value: "all", title: "전체 사용", description: "실행 시 사용 가능한 모든 그룹" },
  { value: "none", title: "사용 안 함", description: "추가 지식 없이 분석" },
  {
    value: "some",
    title: "직접 선택",
    description: "이 작업에 필요한 그룹만 사용",
  },
] as const;

export function GdGroupPicker({
  value,
  onChange,
}: {
  value: GdScope;
  onChange: (value: GdScope) => void;
}) {
  const query = useQuery(gdGroupsQueryOptions("READY"));
  const [search, setSearch] = useState("");
  const groups = (query.data ?? []).filter((group) => group.gdb_job_id);
  const selected = value.kind === "some" ? value.ids : [];
  const visible = groups.filter((group) =>
    group.name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
  );
  return (
    <div className="@min-[36rem]:grid-cols-[8rem_minmax(0,1fr)] grid items-start gap-3">
      <div className="space-y-2">
        <div className="text-muted-foreground flex h-8 items-center text-xs font-medium">
          지식 그룹
        </div>
        <div
          role="group"
          aria-label="지식 그룹 사용 범위"
          className="@min-[36rem]:flex-col flex flex-wrap gap-1"
        >
          {modes.map(({ value: mode, title }) => (
            <Button
              key={mode}
              type="button"
              variant={value.kind === mode ? "secondary" : "ghost"}
              size="sm"
              aria-pressed={value.kind === mode}
              className="@min-[36rem]:w-full data-[active=true]:text-primary data-[active=true]:bg-primary/10 justify-between gap-2"
              data-active={value.kind === mode}
              onClick={() =>
                onChange(mode === "some" ? { kind: mode, ids: selected } : { kind: mode })
              }
            >
              {title}
              {value.kind === mode && <Check className="size-3.5" aria-hidden="true" />}
            </Button>
          ))}
        </div>
      </div>
      {value.kind !== "some" && (
        <div className="text-muted-foreground @min-[36rem]:pt-10 flex min-h-8 items-center text-sm">
          {value.kind === "all"
            ? "실행 시점에 사용 가능한 모든 지식 그룹을 참조합니다."
            : "지식 그룹을 참조하지 않습니다."}
        </div>
      )}
      {value.kind === "some" && (
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-medium">
              <span role="status" className="text-primary text-xs">
                {selected.length}개 선택
              </span>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-xs"
              disabled={!selected.length}
              onClick={() => onChange({ kind: "some", ids: [] })}
            >
              선택 해제
            </Button>
            <div className="relative order-first mr-auto min-w-32 flex-1">
              <Search
                className="text-muted-foreground absolute left-2.5 top-2 size-4"
                aria-hidden="true"
              />
              <Input
                aria-label="지식 그룹 검색"
                placeholder="그룹 이름으로 검색"
                className="bg-background h-8 pl-8"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
          </div>
          {query.isPending ? (
            <div className="space-y-2 p-3" role="status" aria-label="지식 그룹 불러오는 중">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : query.isError ? (
            <div className="space-y-2 p-3 text-center">
              <p role="alert" className="text-destructive text-sm">
                지식 그룹을 불러오지 못했습니다.
              </p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void query.refetch()}
              >
                다시 불러오기
              </Button>
            </div>
          ) : !visible.length ? (
            <div className="space-y-2 px-3 py-4 text-center">
              <p className="text-muted-foreground text-sm">
                {groups.length ? "검색 결과가 없습니다." : "사용 가능한 지식 그룹이 없습니다."}
              </p>
            </div>
          ) : (
            <div className="bg-card border-border/70 max-h-44 overflow-y-auto rounded-md border">
              <Table>
                <TableHeader className="bg-muted/60">
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="h-8 w-8 px-2" />
                    <TableHead className="text-muted-foreground h-8 px-2 text-xs font-medium">
                      그룹 이름
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {visible.map((group) => {
                    const id = group.gdb_job_id!;
                    const checked = selected.includes(id);
                    return (
                      <TableRow
                        key={id}
                        data-state={checked ? "selected" : undefined}
                        className="border-border/50 hover:bg-muted/40 data-[state=selected]:bg-primary/8 data-[state=selected]:hover:bg-primary/12"
                      >
                        <TableCell className="w-8 px-2 py-1.5">
                          <Checkbox
                            id={`gd-group-${id}`}
                            checked={checked}
                            aria-label={group.name}
                            onCheckedChange={(next) =>
                              onChange({
                                kind: "some",
                                ids:
                                  next === true
                                    ? [...new Set([...selected, id])]
                                    : selected.filter((item) => item !== id),
                              })
                            }
                          />
                        </TableCell>
                        <TableCell className="px-2 py-1.5">
                          <Label
                            htmlFor={`gd-group-${id}`}
                            className={`block cursor-pointer whitespace-normal break-words text-xs leading-5 ${checked ? "text-primary font-medium" : "text-foreground font-normal"}`}
                          >
                            {group.name}
                          </Label>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
          {!selected.length && (
            <p className="text-muted-foreground px-1 pt-1 text-xs">
              그룹을 하나 이상 선택하면 다음 단계로 이동할 수 있습니다.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
