"use client";

import { Link2Off } from "lucide-react";
import { memo, useCallback, useEffect, useRef, type KeyboardEvent } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import type { BlockReview } from "@/lib/api/extractions";
import { cn } from "@/lib/utils";

import { ReasonBadge } from "./badges";
import { ContentTable } from "./content-table";
import type { MdNode, MdSegment } from "./markdown";
import { isReviewDone, type ExtractionModel, type ReasonKind } from "./model";

/** 스크롤 요청. 같은 구간을 다시 요청해도 동작하도록 `key` 로 구분. */
export interface ScrollRequest {
  segmentIndex: number;
  key: number;
}

/** {@link MarkdownPanel} 의 props. */
export interface MarkdownPanelProps {
  model: ExtractionModel;
  reviews: ReadonlyMap<string, BlockReview>;
  selectedBlockId: string | null;
  reviewMode: boolean;
  scrollRequest: ScrollRequest | null;
  onSelectBlock: (blockId: string) => void;
}

function Node({ node }: { node: MdNode }) {
  switch (node.kind) {
    case "heading": {
      const size = node.level <= 1 ? "text-lg" : node.level === 2 ? "text-base" : "text-sm";
      return (
        <p
          role="heading"
          aria-level={Math.min(node.level + 2, 6)}
          className={cn(size, "font-semibold")}
        >
          {node.text}
        </p>
      );
    }
    case "table":
      return <ContentTable header={node.header} rows={node.rows} />;
    case "quote":
      return (
        <blockquote className="text-muted-foreground whitespace-pre-line border-l-2 pl-3">
          {node.text}
        </blockquote>
      );
    case "item":
      return (
        <ul className="list-disc pl-5">
          <li className="whitespace-pre-line">{node.text}</li>
        </ul>
      );
    case "paragraph":
      return <p className="whitespace-pre-line">{node.text}</p>;
  }
}

interface SegmentProps {
  segment: MdSegment;
  selected: boolean;
  /** 검토 필요 모드에서 강조할 미완료 대상 */
  emphasized: boolean;
  /** 사유 분류를 쉼표로 이은 값. 배열이면 매 렌더링 새 참조라 memo 무효 */
  kinds: string;
  done: boolean;
  broken: boolean;
  onActivate: (segment: MdSegment) => void;
}

const Segment = memo(function Segment({
  segment,
  selected,
  emphasized,
  kinds,
  done,
  broken,
  onActivate,
}: SegmentProps) {
  const linked = segment.blockIds.length > 0;
  const reasonKinds = kinds ? (kinds.split(",") as ReasonKind[]) : [];
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onActivate(segment);
    }
  };
  return (
    <div
      data-segment={segment.index}
      role={linked ? "button" : undefined}
      tabIndex={linked ? 0 : undefined}
      aria-pressed={linked ? selected : undefined}
      onClick={linked ? () => onActivate(segment) : undefined}
      onKeyDown={linked ? onKeyDown : undefined}
      // 문서가 길어 화면 밖 구간의 레이아웃 계산 생략
      style={{ contentVisibility: "auto", containIntrinsicSize: "auto 48px" }}
      className={cn(
        "relative space-y-2 rounded-md border border-transparent px-3 py-2 text-sm leading-6 outline-none",
        linked && "hover:bg-muted/50 focus-visible:ring-ring cursor-pointer focus-visible:ring-2",
        emphasized && "bg-status-review-subtle/60",
        selected && "border-primary bg-primary/5 ring-primary/30 ring-1",
      )}
    >
      {reasonKinds.length > 0 || broken ? (
        <div className="flex flex-wrap justify-end gap-1">
          {reasonKinds.map((kind) => (
            <ReasonBadge key={kind} kind={kind} short />
          ))}
          {reasonKinds.length > 0 && done ? (
            <StatusBadge tone="success">검토 완료</StatusBadge>
          ) : null}
          {broken ? (
            <StatusBadge tone="error" dot={false}>
              <Link2Off aria-hidden="true" className="size-3" />
              연결 위치 없음
            </StatusBadge>
          ) : null}
        </div>
      ) : null}
      {segment.nodes.map((node, index) => (
        <Node key={index} node={node} />
      ))}
    </div>
  );
});

/**
 * 읽기용 MD. 선택 블록만 강조하고 문서 전체와 앞뒤 문맥은 유지.
 *
 * @remarks
 * 식별자 주석은 표시하지 않고 구간의 `data-segment` 로만 연결. 텍스트 유사도로 블록을
 * 찾지 않음.
 */
export function MarkdownPanel({
  model,
  reviews,
  selectedBlockId,
  reviewMode,
  scrollRequest,
  onSelectBlock,
}: MarkdownPanelProps) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!scrollRequest) return;
    container.current
      ?.querySelector(`[data-segment="${scrollRequest.segmentIndex}"]`)
      ?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [scrollRequest]);

  const onActivate = useCallback(
    (segment: MdSegment) => {
      const block = segment.blockIds.find((id) => model.blockById.has(id));
      if (block) onSelectBlock(block);
    },
    [model, onSelectBlock],
  );

  if (model.segments.length === 0) {
    return <p className="text-muted-foreground p-4 text-sm">표시할 MD 내용이 없습니다.</p>;
  }

  return (
    <div ref={container} className="space-y-1 p-3">
      {model.segments.map((segment) => {
        const blocks = segment.blockIds.flatMap((id) => model.blockById.get(id) ?? []);
        const targets = blocks.filter((block) => block.target);
        const kinds = [
          ...new Set(targets.flatMap((block) => block.reasons.map((reason) => reason.kind))),
        ].join(",");
        const done = targets.every((block) => isReviewDone(reviews.get(block.id)));
        return (
          <Segment
            key={segment.index}
            segment={segment}
            selected={selectedBlockId !== null && segment.blockIds.includes(selectedBlockId)}
            emphasized={reviewMode && targets.length > 0 && !done}
            kinds={kinds}
            done={done}
            broken={
              model.blocksLoaded &&
              (segment.unknownTokens.length > 0 || blocks.length < segment.blockIds.length)
            }
            onActivate={onActivate}
          />
        );
      })}
    </div>
  );
}
