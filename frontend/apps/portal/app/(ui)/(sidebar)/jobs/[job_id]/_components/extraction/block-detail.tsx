"use client";

import { ChevronDown, Info, Link2Off } from "lucide-react";
import { useState, type ReactNode } from "react";

import { DetailRow, detailGrid, groupLabel } from "@/components/ardp/connection-detail";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import type { BlockReview, UserReviewStatus } from "@/lib/api/extractions";
import { formatWhen } from "@/lib/format";
import { useSaveBlockReview } from "@/lib/queries/extractions";

import { AutoStatusBadge, formatConfidence, ReasonBadge, UserReviewBadge } from "./badges";
import { ContentTable } from "./content-table";
import { REASON_GUIDE, type BlockView, type ExtractionModel } from "./model";

/** {@link BlockDetail} 의 props. */
export interface BlockDetailProps {
  block: BlockView;
  model: ExtractionModel;
  review: BlockReview | undefined;
  /** 수정 시 고를 수 있는 블록 유형. 산출물에 나온 유형 목록 */
  types: string[];
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-1.5">
      <h4 className={groupLabel}>{title}</h4>
      {children}
    </section>
  );
}

/** 블록 내용. 실제 이미지가 없어 이미지 자리 대신 추출 텍스트나 AI 생성 설명을 표시. */
function BlockContent({ block }: { block: BlockView }) {
  if (block.table) return <ContentTable header={block.table.header} rows={block.table.rows} />;
  const visual = block.type === "image" || block.type === "chart" || block.type === "figure";
  return (
    <div className="space-y-1">
      {visual ? (
        <p className="text-muted-foreground text-[11px]">
          {block.generated ? "AI 생성 설명" : "추출 텍스트"} · 이미지 원본은 표시하지 않습니다
        </p>
      ) : null}
      <p className={!block.text ? "text-muted-foreground text-sm" : "whitespace-pre-line text-sm"}>
        {block.text || "(빈 내용)"}
      </p>
    </div>
  );
}

const BASIS_LABEL = {
  recorded: "산출물에 기록된 자동 상태",
  confidence: "화면 임계값에 따른 신뢰도 분류",
  none: "판정 정보 없음",
} as const;

/** 블록 상세와 사용자 검토. 자동 판정과 사용자 검토 상태를 따로 표시. */
export function BlockDetail({ block, model, review, types }: BlockDetailProps) {
  const save = useSaveBlockReview(model.runId);
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(review?.edited_text ?? block.text);
  const [type, setType] = useState(review?.edited_type ?? block.type ?? "");
  const [reason, setReason] = useState("");

  const kinds = [...new Set(block.reasons.map((item) => item.kind))];

  const submit = (status: UserReviewStatus) => {
    const changedText = text !== block.text ? text : null;
    const changedType = type && type !== block.type ? type : null;
    save.mutate(
      {
        blockId: block.id,
        input: {
          status,
          edited_text: status === "edited" ? changedText : null,
          edited_type: status === "edited" ? changedType : null,
          reason: reason || null,
        },
      },
      { onSuccess: () => setEditing(false) },
    );
  };

  return (
    <div className="space-y-4 p-3 text-xs">
      <div className="flex flex-wrap items-center gap-1.5">
        <h3 className="text-sm font-semibold tabular-nums">{block.id}</h3>
        {block.type ? <StatusBadge dot={false}>{block.type}</StatusBadge> : null}
        <AutoStatusBadge auto={block.auto} />
        {block.generated ? <ReasonBadge kind="ai" short /> : null}
      </div>

      <Group title="추출된 내용">
        <div className="bg-muted/30 rounded-md border p-2">
          <BlockContent block={block} />
        </div>
      </Group>

      <Group title="1. 검토 사유">
        {block.reasons.length ? (
          <ul className="space-y-1.5">
            {block.reasons.map((item, index) => (
              <li key={index} className="space-y-0.5">
                <ReasonBadge kind={item.kind} />
                <p className="text-muted-foreground pl-1">{item.message}</p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">검토 사유가 없습니다.</p>
        )}
      </Group>

      {kinds.length ? (
        <Group title="2. 확인할 사항">
          <ul className="list-disc space-y-0.5 pl-4">
            {kinds.map((kind) => (
              <li key={kind}>{REASON_GUIDE[kind]}</li>
            ))}
          </ul>
        </Group>
      ) : null}

      <Group title="3. Confidence">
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

      <Group title="4. 추출 방식과 출처">
        <dl className={detailGrid}>
          <DetailRow label="추출 방식" value={block.generated ? "AI 생성" : "원문 추출"} />
          <DetailRow label="파서" value={block.source.parser ?? "—"} />
          {block.source.model ? <DetailRow label="모델" value={block.source.model} /> : null}
        </dl>
      </Group>

      <Group title="5. 위치">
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

      <section className="space-y-2 border-t pt-3" aria-label="사용자 검토">
        <div className="flex flex-wrap items-center gap-2">
          <h4 className="text-sm font-semibold">사용자 검토</h4>
          <UserReviewBadge review={review} />
          <div className="ml-auto flex gap-1.5">
            <Button
              size="sm"
              disabled={save.isPending}
              onClick={() => submit("confirmed")}
              aria-describedby="review-confirm-note"
            >
              확인
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={save.isPending}
              aria-expanded={editing}
              onClick={() => setEditing((value) => !value)}
            >
              수정
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={save.isPending}
              onClick={() => submit("held")}
            >
              보류
            </Button>
          </div>
        </div>
        <Input
          aria-label="검토 사유"
          placeholder="검토 사유 (선택)"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          className="h-8 text-xs"
        />
        {editing ? (
          <div className="bg-muted/30 space-y-2 rounded-md border p-2">
            <Textarea
              aria-label="수정할 텍스트"
              value={text}
              onChange={(event) => setText(event.target.value)}
              className="min-h-24 text-xs"
            />
            <div className="flex items-center gap-2">
              <Select value={type} onValueChange={setType}>
                <SelectTrigger size="sm" aria-label="블록 유형" className="w-40 text-xs">
                  <SelectValue placeholder="블록 유형" />
                </SelectTrigger>
                <SelectContent>
                  {types.map((value) => (
                    <SelectItem key={value} value={value}>
                      {value}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                size="sm"
                className="ml-auto"
                disabled={save.isPending || (text === block.text && type === (block.type ?? ""))}
                onClick={() => submit("edited")}
              >
                수정본 저장
              </Button>
            </div>
            <p className="text-muted-foreground">
              원래 산출물은 바꾸지 않고 수정본과 사유, 검토자, 시간을 따로 기록합니다.
            </p>
          </div>
        ) : null}
        {save.isError ? (
          <p role="alert" className="text-status-error">
            {save.error.message} 검토 상태는 바뀌지 않았습니다.
          </p>
        ) : null}
        {review ? (
          <dl className={detailGrid}>
            <DetailRow label="검토자" value={review.reviewer} />
            <DetailRow
              label="검토 시간"
              value={formatWhen(review.reviewed_at, { seconds: true })}
            />
            {review.reason ? <DetailRow label="사유" value={review.reason} /> : null}
            {review.edited_type ? <DetailRow label="수정 유형" value={review.edited_type} /> : null}
            {review.edited_text !== null ? (
              <DetailRow label="수정본" value={review.edited_text} />
            ) : null}
          </dl>
        ) : null}
        <p id="review-confirm-note" className="text-muted-foreground flex gap-1">
          <Info aria-hidden="true" className="mt-0.5 size-3 shrink-0" />
          확인은 추출 결과를 검토했다는 뜻이며 원문 대조 완료를 뜻하지 않습니다. 자동 판정과 사용자
          검토 상태는 따로 관리합니다.
        </p>
      </section>
    </div>
  );
}
