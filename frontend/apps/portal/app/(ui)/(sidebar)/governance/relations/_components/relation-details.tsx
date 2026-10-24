import { ArrowRight, ExternalLink, Focus, Network } from "lucide-react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";
import type { Domain } from "@/lib/api/terms";

import { RelationDescription } from "./relation-description";
import { connectedItems, detailTarget, KIND_LABELS, STATUS_OPTIONS } from "./relation-selection";

export function RelationDetails({
  node,
  nodes,
  edges,
  domains,
  focused,
  truncated,
  onSelect,
  onExplore,
  onDetail,
}: {
  node: RelationNode;
  nodes: readonly RelationNode[];
  edges: readonly RelationEdge[];
  domains: readonly Domain[];
  focused: boolean;
  truncated: boolean;
  onSelect: (id: string) => void;
  onExplore: (id: string) => void;
  onDetail: (target: { kind: "term" | "rule"; id: number }) => void;
}) {
  const neighbors = connectedItems(node.id, nodes, edges);
  const target = detailTarget(node);
  const domain = domains.find((item) => item.code === node.domain_cd);
  const status = STATUS_OPTIONS.find((option) => option.code === node.status);

  return (
    <aside
      aria-label="선택한 항목"
      className="flex min-w-0 flex-col border-t lg:border-l lg:border-t-0"
    >
      <div className="space-y-4 p-5">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline">{KIND_LABELS[node.kind]}</Badge>
          {status && (
            <StatusBadge
              tone={
                status.code === "ACTIVE"
                  ? "success"
                  : status.code === "CANDIDATE"
                    ? "review"
                    : status.code === "REJECTED"
                      ? "error"
                      : "waiting"
              }
            >
              {status.name}
            </StatusBadge>
          )}
        </div>
        <div className="space-y-2">
          <h2 className="break-words text-base font-semibold">{node.label}</h2>
          <p className="text-muted-foreground break-all font-mono text-xs">{node.entity_id}</p>
          <RelationDescription key={node.id} description={node.description} />
        </div>
        {node.domain_cd && node.kind !== "domain" && (
          <div className="space-y-1 text-xs">
            <p className="text-muted-foreground">소속 도메인</p>
            <p>
              {domain?.name ?? node.domain_cd}{" "}
              <span className="text-muted-foreground">{domain ? `(${domain.code})` : ""}</span>
            </p>
          </div>
        )}
        {node.kind === "rule" && node.metadata.rule_policy && (
          <div className="text-muted-foreground flex flex-wrap gap-2 text-xs">
            <span>정책: {node.metadata.rule_policy}</span>
            {node.metadata.rule_type && <span>유형: {node.metadata.rule_type}</span>}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => onExplore(node.id)} disabled={focused}>
            <Focus className="size-4" />
            {focused ? "현재 탐색 중심" : "이 항목 중심으로"}
          </Button>
          {target && (
            <Button size="sm" variant="outline" onClick={() => onDetail(target)}>
              <ExternalLink className="size-4" />
              {node.kind === "expression" ? "표준용어 상세" : "상세 보기"}
            </Button>
          )}
        </div>
      </div>
      <div className="border-t p-5">
        <h3 className="flex items-center gap-2 text-sm font-medium">
          <Network className="size-4" />
          현재 화면의 연결{" "}
          <span className="text-muted-foreground tabular-nums">{neighbors.length}</span>
        </h3>
        <p className="text-muted-foreground mt-1 text-xs leading-relaxed">
          {truncated
            ? "일부 관계가 생략되었습니다. 검색 범위를 좁혀 확인하세요."
            : "항목을 선택하면 연결된 내용을 확인할 수 있습니다."}
        </p>
        {neighbors.length ? (
          <ul className="mt-3 max-h-80 space-y-1 overflow-y-auto">
            {neighbors.map(({ edgeId, node: neighbor, label }) => (
              <li key={edgeId}>
                <button
                  type="button"
                  onClick={() => onSelect(neighbor.id)}
                  className="hover:bg-accent focus-visible:ring-ring flex w-full items-center gap-2 rounded-md p-2 text-left outline-none focus-visible:ring-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="text-muted-foreground text-xs">{label}</p>
                    <p className="truncate text-sm">{neighbor.label}</p>
                  </div>
                  <ArrowRight className="text-muted-foreground size-3.5 shrink-0" />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground mt-4 text-sm">
            현재 조회 범위에서 연결된 항목이 없습니다.
          </p>
        )}
      </div>
    </aside>
  );
}
