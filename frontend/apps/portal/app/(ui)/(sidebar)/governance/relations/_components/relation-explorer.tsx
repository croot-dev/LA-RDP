"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Info, Loader2, Network, RotateCcw, Search } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";

import { DomainSelect } from "@/components/ardp/domain-select";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { MultiSelect } from "@/components/ardp/multi-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import type { RelationFilter, RelationNode, RelationResult } from "@/lib/api/governance-relations";
import type { Domain } from "@/lib/api/terms";
import { relationsQueryOptions } from "@/lib/queries/governance-relations";
import { domainsQueryOptions } from "@/lib/queries/terms";

import { RuleDetail } from "../../rules/_components/rule-detail";
import { TermDetailSheet } from "../../terms/_components/detail/term-detail-sheet";
import { RelationDetails } from "./relation-details";
import { RelationGraph } from "./relation-graph";
import { RELATION_KINDS, STATUS_OPTIONS, visibleRelations } from "./relation-selection";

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
}: {
  data: RelationResult;
  domains: readonly Domain[];
  visibleKinds: readonly RelationNode["kind"][];
  onVisibleKindsChange: (kinds: readonly RelationNode["kind"][]) => void;
  onExplore: (id: string) => void;
  onRefresh: () => void;
}) {
  const [selection, setSelection] = useState<string | null>(data.focus_id);
  const [detail, setDetail] = useState<{ kind: "term" | "rule"; id: number } | null>(null);
  const visible = useMemo(
    () => visibleRelations(data.nodes, data.edges, visibleKinds),
    [data.nodes, data.edges, visibleKinds],
  );
  const selected =
    visible.nodes.find((node) => node.id === selection) ??
    visible.nodes.find((node) => node.id === data.focus_id) ??
    visible.nodes[0];
  const closeDetail = () => {
    setDetail(null);
    onRefresh();
  };

  return (
    <>
      <div className="bg-card grid min-w-0 overflow-hidden rounded-lg border lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0">
          <RelationGraph
            nodes={data.nodes}
            edges={data.edges}
            visibleKinds={visibleKinds}
            onVisibleKindsChange={onVisibleKindsChange}
            selectedId={selected?.id ?? null}
            onSelect={setSelection}
            onExplore={onExplore}
          />
        </div>
        {selected ? (
          <RelationDetails
            node={selected}
            nodes={visible.nodes}
            edges={visible.edges}
            domains={domains}
            focused={selected.id === data.focus_id}
            truncated={data.truncated}
            onSelect={setSelection}
            onExplore={onExplore}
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
  const limit = searchParams.get("limit") === "200" ? 200 : 80;
  const filter: RelationFilter = {
    q: keyword || undefined,
    domain_cd: domainCd || undefined,
    focus: focus || undefined,
    status: statuses.length ? statuses : undefined,
    limit,
  };
  const relations = useQuery(relationsQueryOptions(filter));
  const domains = useQuery(domainsQueryOptions());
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
  const filtered = Boolean(keyword || domainCd || statuses.length || focus || limit !== 80);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <RelationSearch
          key={keyword}
          keyword={keyword}
          onSearch={(q) => navigate({ q, focus: null, limit: null })}
        />
        <DomainSelect
          domains={domains.data ?? []}
          value={domainCd}
          onValueChange={(value) => navigate({ domain_cd: value, focus: null, limit: null })}
          isPending={domains.isPending}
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
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          {focus ? (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate({ focus: null, limit: null })}
              >
                <ArrowLeft className="size-4" />
                전체 관계
              </Button>
              <span className="truncate font-medium">{focusNode?.label ?? "선택한 항목"} 중심</span>
            </>
          ) : (
            <span className="font-medium">
              {keyword
                ? `“${keyword}” 검색 결과`
                : domainCd
                  ? "선택한 도메인과 하위 도메인"
                  : "등록된 항목의 관계"}
            </span>
          )}
          {relations.isFetching && (
            <Loader2
              aria-label="관계 조회 중"
              className="text-muted-foreground size-4 animate-spin"
            />
          )}
        </div>
        {relations.data && !relations.isError && (
          <span className="text-muted-foreground tabular-nums" aria-live="polite">
            조회 결과: 항목 {relations.data.nodes.length}개 · 연결 {relations.data.edges.length}개
          </span>
        )}
      </div>
      {relations.data?.truncated && !relations.isError && (
        <div
          role="status"
          className="bg-muted/30 flex flex-wrap items-center gap-2 rounded-md border p-3 text-sm"
        >
          <Info className="text-muted-foreground size-4 shrink-0" />
          <p className="min-w-0 flex-1">
            관계가 많아 최대 {relations.data.limit}개 항목을 표시합니다. 검색·도메인으로 범위를
            좁히거나 항목 중심으로 탐색하세요.
          </p>
          {limit < 200 && (
            <Button size="sm" variant="outline" onClick={() => navigate({ limit: "200" })}>
              200개까지 보기
            </Button>
          )}
        </div>
      )}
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
          key={searchParams.toString()}
          data={relations.data}
          domains={domains.data ?? []}
          visibleKinds={visibleKinds}
          onVisibleKindsChange={setVisibleKinds}
          onExplore={explore}
          onRefresh={() => void relations.refetch()}
        />
      )}
      <p className="text-muted-foreground text-xs leading-relaxed">
        등록된 소속·상하위·참조 관계를 표시합니다. 탐색 중심과 상위 참조 항목은 검색·도메인·상태
        조건과 관계없이 함께 조회하며, 표시 유형을 끄면 해당 항목과 연결선은 숨겨집니다. ‘이 항목
        중심으로’를 누르면 조회 조건을 해제하고 주변 관계를 탐색합니다.
      </p>
    </div>
  );
}
