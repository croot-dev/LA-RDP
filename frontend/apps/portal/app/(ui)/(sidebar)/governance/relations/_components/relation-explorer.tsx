"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Loader2, Network, RotateCcw, Search } from "lucide-react";
import dynamic from "next/dynamic";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { DomainSelect } from "@/components/ardp/domain-select";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { MultiSelect } from "@/components/ardp/multi-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useScrollToPageBottom } from "@/hooks/use-scroll-to-page-bottom";
import type { RelationFilter, RelationNode, RelationResult } from "@/lib/api/governance-relations";
import type { Domain } from "@/lib/api/terms";
import { availableDomains } from "@/lib/domains";
import { domainsQueryOptions } from "@/lib/queries/domains";
import { relationsQueryOptions } from "@/lib/queries/governance-relations";
import { cn } from "@/lib/utils";

import { RuleDetail } from "../../rules/_components/rule-detail";
import { TermDetailSheet } from "../../terms/_components/detail/term-detail-sheet";
import { RelationDetails } from "./relation-details";
import { RelationGraph } from "./relation-graph";
import {
  mostConnectedNode,
  RELATION_KINDS,
  STATUS_OPTIONS,
  visibleRelations,
} from "./relation-selection";

const RelationGraph3D = dynamic(() => import("./relation-graph-3d"), {
  ssr: false,
  loading: () => <Skeleton className="h-[720px] w-full" aria-label="3D 보기 준비 중" />,
});

function RelationSearch({ keyword, onSearch }: { keyword: string; onSearch: (q: string) => void }) {
  const [draft, setDraft] = useState(keyword);
  return (
    <form
      className="flex min-w-0 flex-1 gap-2 sm:min-w-72"
      onSubmit={(event) => {
        event.preventDefault();
        onSearch(draft.trim());
      }}
    >
      <div className="relative min-w-0 flex-1">
        <Search className="text-muted-foreground pointer-events-none absolute left-3 top-2.5 size-4" />
        <Input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          aria-label="관계 검색"
          placeholder="이름, 코드, 설명 검색"
          maxLength={200}
          className="pl-9"
        />
      </div>
      <Button type="submit" variant="outline">
        검색
      </Button>
    </form>
  );
}

function RelationResults({
  data,
  domains,
  visibleKinds,
  onVisibleKindsChange,
  onExplore,
  onRefresh,
  view,
}: {
  view: "2d" | "3d";
  data: RelationResult;
  domains: readonly Domain[];
  visibleKinds: readonly RelationNode["kind"][];
  onVisibleKindsChange: (kinds: readonly RelationNode["kind"][]) => void;
  onExplore: (id: string) => void;
  onRefresh: () => void;
}) {
  const [selection, setSelection] = useState<string | null>(data.focus_id);
  const [highlightId, setHighlightId] = useState<string | null>(null);
  const selectNode = (id: string) => {
    setSelection(id);
    setHighlightId(id);
  };
  const [detail, setDetail] = useState<{ kind: "term" | "rule"; id: number } | null>(null);
  const visible = useMemo(
    () => visibleRelations(data.nodes, data.edges, visibleKinds),
    [data.nodes, data.edges, visibleKinds],
  );
  const selected =
    visible.nodes.find((node) => node.id === selection) ??
    visible.nodes.find((node) => node.id === data.focus_id) ??
    mostConnectedNode(visible.nodes, visible.edges);
  const closeDetail = () => {
    setDetail(null);
    onRefresh();
  };
  const explore = (id: string) => (id === data.focus_id ? setSelection(id) : onExplore(id));
  const Graph = view === "3d" ? RelationGraph3D : RelationGraph;

  return (
    <>
      <div className="bg-card grid min-w-0 overflow-hidden rounded-lg border lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0">
          <Graph
            nodes={data.nodes}
            edges={data.edges}
            visibleKinds={visibleKinds}
            onVisibleKindsChange={onVisibleKindsChange}
            selectedId={selected?.id ?? null}
            onSelect={selectNode}
            highlightId={visible.nodes.some((node) => node.id === highlightId) ? highlightId : null}
            onClearHighlight={() => setHighlightId(null)}
            onExplore={explore}
          />
        </div>
        {selected ? (
          <RelationDetails
            node={selected}
            nodes={visible.nodes}
            edges={visible.edges}
            domains={domains}
            onSelect={selectNode}
            onDetail={setDetail}
          />
        ) : (
          <aside
            aria-label="선택한 항목"
            className="flex items-center justify-center border-t p-6 lg:border-l lg:border-t-0"
          >
            <p className="text-muted-foreground text-center text-sm leading-relaxed">
              표시할 유형을 켜고 항목을 선택하면
              <br />
              연결된 내용을 확인할 수 있습니다.
            </p>
          </aside>
        )}
      </div>
      {detail?.kind === "term" && <TermDetailSheet termId={detail.id} onClose={closeDetail} />}
      {detail?.kind === "rule" && (
        <RuleDetail key={detail.id} id={detail.id} onClose={closeDetail} />
      )}
    </>
  );
}

export function RelationExplorer() {
  const [view, setView] = useState<"2d" | "3d">("2d");
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [visibleKinds, setVisibleKinds] = useState<readonly RelationNode["kind"][]>(RELATION_KINDS);
  const keyword = searchParams.get("q") ?? "";
  const domainCd = searchParams.get("domain_cd");
  const focus = searchParams.get("focus");
  const statuses = STATUS_OPTIONS.filter((option) =>
    searchParams.getAll("status").includes(option.code),
  ).map((option) => option.code);
  const limit = searchParams.get("limit") === "500" ? 500 : 100;
  const filter: RelationFilter = {
    q: keyword || undefined,
    domain_cd: domainCd || undefined,
    focus: focus || undefined,
    status: statuses.length ? statuses : undefined,
    limit,
  };
  const relations = useQuery(relationsQueryOptions(filter));
  const domains = useQuery(domainsQueryOptions);
  const navigate = (updates: Record<string, string | string[] | null>) => {
    const params = new URLSearchParams(searchParams.toString());
    for (const [key, value] of Object.entries(updates)) {
      params.delete(key);
      if (Array.isArray(value)) value.forEach((entry) => params.append(key, entry));
      else if (value) params.set(key, value);
    }
    const query = params.toString();
    router.push(query ? `${pathname}?${query}` : pathname, { scroll: false });
  };
  const explore = (id: string) =>
    navigate({ focus: id, q: null, domain_cd: null, status: null, limit: null });
  const focusNode = relations.data?.nodes.find((node) => node.id === focus);
  const filtered = Boolean(keyword || domainCd || statuses.length || focus);
  // 그래프가 처음 그려지면 한 번만 이동. 조건을 바꿔 다시 조회할 때는 이동하지 않음
  useScrollToPageBottom(Boolean(relations.data?.nodes.length));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <DomainSelect
          domains={availableDomains(domains.data, relations.data?.domain_cds)}
          value={domainCd}
          onValueChange={(value) => navigate({ domain_cd: value, focus: null, limit: null })}
          isPending={domains.isPending || relations.isPending}
          disabled={domains.isError}
          className="w-full sm:w-64"
        />
        <MultiSelect
          options={STATUS_OPTIONS}
          value={statuses}
          onValueChange={(value) => navigate({ status: value, limit: null })}
          getOptionValue={(option) => option.code}
          getOptionLabel={(option) => option.name}
          placeholder="전체 상태"
          showSearch={false}
          applyOnConfirm
          className="w-full sm:w-auto sm:min-w-32"
        />
        <Select
          value={String(limit)}
          onValueChange={(value) => navigate({ limit: value === "100" ? null : value })}
        >
          <SelectTrigger className="w-28" aria-label="표시할 최대 항목 수">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[100, 500].map((size) => (
              <SelectItem key={size} value={String(size)}>
                최대 {size}개
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <RelationSearch
          key={keyword}
          keyword={keyword}
          onSearch={(q) => navigate({ q, focus: null, limit: null })}
        />
        {filtered && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => router.push(pathname, { scroll: false })}
          >
            <RotateCcw className="size-4" />
            초기화
          </Button>
        )}
      </div>
      {domains.isError && (
        <ErrorRetry
          variant="inline"
          message="도메인 필터를 불러오지 못했습니다."
          onRetry={() => void domains.refetch()}
        />
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-sm">
        <div className="flex min-w-0 items-center gap-2">
          {focus && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => navigate({ focus: null, limit: null })}
            >
              <ArrowLeft className="size-4" />
              전체 관계
            </Button>
          )}
          <span className="min-w-0 truncate font-medium">
            {focus
              ? `${focusNode?.label ?? "선택한 항목"} 중심`
              : keyword
                ? `“${keyword}” 검색 결과`
                : domainCd
                  ? "선택한 도메인과 하위 도메인"
                  : "등록된 항목의 관계"}
          </span>
          {relations.data && !relations.isError && (
            <span className="text-muted-foreground shrink-0 tabular-nums" aria-live="polite">
              항목 {relations.data.nodes.length}개 · 연결 {relations.data.edges.length}개
            </span>
          )}
          {relations.isFetching && (
            <Loader2
              aria-label="관계 조회 중"
              className="text-muted-foreground size-4 shrink-0 animate-spin"
            />
          )}
        </div>
        <div className="flex items-center gap-2">
          <div
            role="group"
            aria-label="관계 보기 방식"
            className="bg-muted inline-flex h-8 items-center rounded-md p-0.5"
          >
            {(["2d", "3d"] as const).map((mode) => (
              <Button
                key={mode}
                size="sm"
                variant="ghost"
                aria-pressed={view === mode}
                title={`${mode.toUpperCase()} 보기`}
                className={cn(
                  "h-full px-3",
                  view === mode
                    ? "bg-background hover:bg-background shadow-xs"
                    : "text-muted-foreground",
                )}
                onClick={() => setView(mode)}
              >
                {mode.toUpperCase()}
              </Button>
            ))}
          </div>
        </div>
      </div>
      {relations.isError ? (
        <ErrorRetry message={relations.error.message} onRetry={() => void relations.refetch()} />
      ) : relations.isPending ? (
        <div role="status" aria-label="관계를 불러오는 중">
          <Skeleton className="h-[600px] w-full" />
        </div>
      ) : relations.data.nodes.length === 0 ? (
        <div className="flex min-h-96 flex-col items-center justify-center gap-3 rounded-lg border p-6 text-center">
          <Network className="text-muted-foreground size-9" />
          <h2 className="font-medium">조회할 항목이 없습니다</h2>
          <p className="text-muted-foreground text-sm">
            검색어나 도메인·상태 조건을 변경해 보세요.
          </p>
          {filtered && (
            <Button variant="outline" onClick={() => router.push(pathname, { scroll: false })}>
              조회 조건 초기화
            </Button>
          )}
        </div>
      ) : (
        <RelationResults
          view={view}
          key={searchParams.toString()}
          data={relations.data}
          domains={domains.data ?? []}
          visibleKinds={visibleKinds}
          onVisibleKindsChange={setVisibleKinds}
          onExplore={explore}
          onRefresh={() => void relations.refetch()}
        />
      )}
    </div>
  );
}
