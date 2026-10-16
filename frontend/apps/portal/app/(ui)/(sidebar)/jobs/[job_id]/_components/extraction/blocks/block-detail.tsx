"use client";

import { Link2Off } from "lucide-react";
import { type ReactNode } from "react";

import { DetailRow, detailGrid, groupLabel } from "@/components/ardp/connection-detail";
import { StatusBadge } from "@/components/ardp/status-badge";

import { type BlockView, type ExtractionModel } from "../model";
import { AutoStatusBadge, formatConfidence, ReasonBadge } from "./badges";
import { STATUS_LABEL } from "./status-label";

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

/** 블록 내용과 산출물의 자동 판정 정보. */
export function BlockDetail({ block, model }: BlockDetailProps) {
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

      <Group title="Confidence">
        <dl className={detailGrid}>
          <DetailRow label="값" value={formatConfidence(block.confidence)} />
          <DetailRow
            label="원본 자동 판정"
            value={block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 정보 없음"}
          />
        </dl>
      </Group>

      {/* <Group title="추출 방식과 출처">
        <dl className={detailGrid}>
          <DetailRow label="추출 방식" value={block.generated ? "AI 생성" : "원문 추출"} />
          <DetailRow label="파서" value={block.source.parser ?? "—"} />
          {block.source.model && <DetailRow label="모델" value={block.source.model} />}
        </dl>
      </Group> */}

      <Group title="위치">
        {block.location.length ? (
          <dl className={detailGrid}>
            {block.location.map((entry) => (
              <>
                <DetailRow key={entry.label} label={entry.label} value={entry.value} />
              </>
            ))}
            {block.bbox && (
              <DetailRow label="bbox 보조 정보" value={`[${block.bbox.join(", ")}]`} />
            )}
          </dl>
        ) : (
          <p className="text-muted-foreground">위치 정보가 없습니다.</p>
        )}
        {model.markdownLoaded && block.segmentIndex === null && (
          <StatusBadge tone="error" dot={false}>
            <Link2Off aria-hidden="true" className="size-3" />
            연결 위치 없음 · MD 에서 이 블록을 찾을 수 없어 위 내용으로 확인해 주세요
          </StatusBadge>
        )}
      </Group>
    </div>
  );
}
