"use client";

import { ChevronDown, Info, Link2Off } from "lucide-react";
import { type ReactNode } from "react";

import { DetailRow, detailGrid, groupLabel } from "@/components/ardp/connection-detail";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";

import { AutoStatusBadge, formatConfidence, ReasonBadge } from "./badges";
import { REASON_GUIDE, type BlockView, type ExtractionModel } from "./model";

/** {@link BlockDetail} 의 props. */
export interface BlockDetailProps {
  block: BlockView;
  model: ExtractionModel;
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-1.5">
      <h4 className={groupLabel}>{title}</h4>
      {children}
    </section>
  );
}

const BASIS_LABEL = {
  recorded: "산출물에 기록된 자동 상태",
  confidence: "화면 임계값에 따른 신뢰도 분류",
  none: "판정 정보 없음",
} as const;

/** 블록 내용과 산출물의 자동 판정 정보. */
export function BlockDetail({ block, model }: BlockDetailProps) {
  const kinds = [...new Set(block.reasons.map((item) => item.kind))];

  return (
    <div className="space-y-4 p-3 text-xs">
      <div className="flex flex-wrap items-center gap-1.5">
        <h3 className="text-sm font-semibold tabular-nums">{block.id}</h3>
        {block.type ? <StatusBadge dot={false}>{block.type}</StatusBadge> : null}
        <AutoStatusBadge auto={block.auto} />
        {block.generated ? <ReasonBadge kind="ai" short /> : null}
      </div>

      {block.reasons.length ? (
        <Group title="검토 사유">
          <ul className="space-y-1.5">
            {block.reasons.map((item, index) => (
              <li key={index} className="space-y-0.5">
                <ReasonBadge kind={item.kind} />
                <p className="text-muted-foreground pl-1">{item.message}</p>
              </li>
            ))}
          </ul>
        </Group>
      ) : (
        ""
      )}

      {kinds.length ? (
        <Group title="확인할 사항">
          <ul className="list-disc space-y-0.5 pl-4">
            {kinds.map((kind) => (
              <li key={kind}>{REASON_GUIDE[kind]}</li>
            ))}
          </ul>
        </Group>
      ) : null}

      <Group title="Confidence">
        <dl className={detailGrid}>
          <DetailRow label="값" value={formatConfidence(block.confidence)} />
          <DetailRow
            label="화면 분류"
            value={
              block.auto.basis === "confidence" && model.thresholds
                ? `${BASIS_LABEL.confidence} (green ≥ ${model.thresholds.greenMin}, yellow ≥ ${model.thresholds.yellowMin})`
                : BASIS_LABEL[block.auto.basis]
            }
          />
          <DetailRow
            label="원본 자동 판정"
            value={
              block.recordedAuto.status
                ? `산출물 기록: ${block.recordedAuto.status}`
                : BASIS_LABEL.none
            }
          />
        </dl>
        <p className="text-muted-foreground flex gap-1">
          <Info aria-hidden="true" className="mt-0.5 size-3 shrink-0" />
          confidence 는 정확도나 정확할 확률이 아니라 추출기가 낸 점수입니다.
        </p>
      </Group>

      <Group title="추출 방식과 출처">
        <dl className={detailGrid}>
          <DetailRow label="추출 방식" value={block.generated ? "AI 생성" : "원문 추출"} />
          <DetailRow label="파서" value={block.source.parser ?? "—"} />
          {block.source.model ? <DetailRow label="모델" value={block.source.model} /> : null}
        </dl>
      </Group>

      <Group title="위치">
        {block.location.length ? (
          <dl className={detailGrid}>
            {block.location.map((entry) => (
              <DetailRow key={entry.label} label={entry.label} value={entry.value} />
            ))}
          </dl>
        ) : (
          <p className="text-muted-foreground">위치 정보가 없습니다.</p>
        )}
        {model.markdownLoaded && block.segmentIndex === null ? (
          <StatusBadge tone="error" dot={false}>
            <Link2Off aria-hidden="true" className="size-3" />
            연결 위치 없음 · MD 에서 이 블록을 찾을 수 없어 위 내용으로 확인해 주세요
          </StatusBadge>
        ) : null}
        {block.bbox ? (
          <Collapsible>
            <CollapsibleTrigger className="text-muted-foreground flex items-center gap-1 hover:underline">
              <ChevronDown aria-hidden="true" className="size-3" />
              bbox 보조 정보
            </CollapsibleTrigger>
            <CollapsibleContent className="text-muted-foreground pt-1 tabular-nums">
              [{block.bbox.join(", ")}]
            </CollapsibleContent>
          </Collapsible>
        ) : null}
      </Group>
    </div>
  );
}
