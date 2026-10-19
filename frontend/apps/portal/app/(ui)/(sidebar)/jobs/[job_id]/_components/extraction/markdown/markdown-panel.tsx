"use client";
import { Link2Off } from "lucide-react";
import { createContext, memo, useContext, useEffect, useMemo, useRef } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { StatusBadge } from "@/components/ardp/status-badge";
import { cn } from "@/lib/utils";
import { ReasonBadge } from "../blocks/badges";
import type { ExtractionModel } from "../model";
import type { MdSegment } from "./markdown";
import { MarkdownImage, MarkdownLink, markdownAssetUrlTransform } from "./markdown-assets";
import { rehypeBlockSegments } from "./markdown-segments";

export interface ScrollRequest {
  segmentIndex: number;
  key: number;
}
export interface MarkdownPanelProps {
  model: ExtractionModel;
  jobId: number;
  mode: "rendered" | "text";
  selectedBlockId: string | null;
  scrollRequest: ScrollRequest | null;
  onSelectBlock: (blockId: string) => void;
}
const AssetContext = createContext({ jobId: 0, runId: "" });
const SelectionContext = createContext<Pick<
  MarkdownPanelProps,
  "model" | "selectedBlockId" | "onSelectBlock"
> | null>(null);

const RenderImage: NonNullable<Components["img"]> = ({ src, alt, title }) => {
  const context = useContext(AssetContext);
  return (
    <MarkdownImage
      {...context}
      src={typeof src === "string" ? src : undefined}
      alt={alt}
      title={title}
    />
  );
};
const RenderLink: NonNullable<Components["a"]> = ({ href, title, children }) => {
  const context = useContext(AssetContext);
  return (
    <MarkdownLink {...context} href={href} title={title}>
      {children}
    </MarkdownLink>
  );
};
const RenderSegment: NonNullable<Components["div"]> = ({ node, children, ...props }) => {
  const selection = useContext(SelectionContext);
  const index = node?.properties["data-segment"];
  if (typeof index !== "number" || !selection) return <div {...props}>{children}</div>;
  const { model, selectedBlockId, onSelectBlock } = selection;
  const segment = model.segments[index];
  const blocks = segment.blockIds.flatMap((id) => model.blockById.get(id) ?? []);
  const kinds = [
    ...new Set(
      blocks
        .filter((block) => block.target)
        .flatMap((block) => block.reasons.map((reason) => reason.kind)),
    ),
  ];
  const linked = segment.blockIds.length > 0;
  const selected = selectedBlockId !== null && segment.blockIds.includes(selectedBlockId);
  const broken =
    model.blocksLoaded &&
    (segment.unknownTokens.length > 0 || blocks.length < segment.blockIds.length);
  const activate = () => {
    const id = segment.blockIds.find((value) => model.blockById.has(value));
    if (id) onSelectBlock(id);
  };
  return (
    <div
      data-segment={index}
      role={linked ? "button" : undefined}
      tabIndex={linked ? 0 : undefined}
      aria-pressed={linked ? selected : undefined}
      onClick={
        linked
          ? (event) => {
              if (!(event.target as HTMLElement).closest("a,button")) activate();
            }
          : undefined
      }
      onKeyDown={
        linked
          ? (event) => {
              if (
                event.target === event.currentTarget &&
                (event.key === "Enter" || event.key === " ")
              ) {
                event.preventDefault();
                activate();
              }
            }
          : undefined
      }
      style={{ contentVisibility: "auto", containIntrinsicSize: "auto 48px" }}
      className={cn(
        "relative space-y-2 rounded-md border border-transparent px-3 py-2 text-sm leading-6 outline-none",
        linked && "hover:bg-muted/50 focus-visible:ring-ring cursor-pointer focus-visible:ring-2",
        selected && "border-primary bg-primary/5 ring-primary/30 ring-1",
      )}
    >
      {kinds.length || broken ? (
        <div className="flex flex-wrap justify-end gap-1">
          {kinds.map((kind) => (
            <ReasonBadge key={kind} kind={kind} short />
          ))}
          {broken ? (
            <StatusBadge tone="error" dot={false}>
              <Link2Off aria-hidden="true" className="size-3" />
              연결 위치 없음
            </StatusBadge>
          ) : null}
        </div>
      ) : null}
      {children}
    </div>
  );
};
// 컴포넌트 타입은 선택·임계값 변경에도 유지되어 이미지와 파일 링크를 재마운트하지 않는다.
const COMPONENTS: Components = { img: RenderImage, a: RenderLink, div: RenderSegment };
const REMARK_PLUGINS = [remarkGfm];
const MarkdownDocument = memo(function MarkdownDocument({
  markdown,
  segments,
}: {
  markdown: string;
  segments: MdSegment[];
}) {
  const plugins = useMemo(
    () => [
      [rehypeBlockSegments, { segments }] as [
        typeof rehypeBlockSegments,
        { segments: MdSegment[] },
      ],
    ],
    [segments],
  );
  return (
    <ReactMarkdown
      remarkPlugins={REMARK_PLUGINS}
      rehypePlugins={plugins}
      components={COMPONENTS}
      urlTransform={markdownAssetUrlTransform}
      skipHtml
    >
      {markdown}
    </ReactMarkdown>
  );
});

export function MarkdownPanel({
  model,
  jobId,
  mode,
  selectedBlockId,
  scrollRequest,
  onSelectBlock,
}: MarkdownPanelProps) {
  const container = useRef<HTMLDivElement>(null);
  const assets = useMemo(() => ({ jobId, runId: model.runId }), [jobId, model.runId]);
  const selection = useMemo(
    () => ({ model, selectedBlockId, onSelectBlock }),
    [model, selectedBlockId, onSelectBlock],
  );
  useEffect(() => {
    if (!scrollRequest) return;
    container.current
      ?.querySelector(`[data-segment="${scrollRequest.segmentIndex}"]`)
      ?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [scrollRequest, mode]);
  if (!model.segments.length)
    return <p className="text-muted-foreground p-4 text-sm">표시할 MD 내용이 없습니다.</p>;
  if (mode === "text")
    return (
      <div ref={container} className="p-3">
        <pre
          aria-label="Markdown 원문"
          className="bg-muted/50 m-0 whitespace-pre-wrap break-words rounded-md border p-3 font-mono text-xs leading-6"
        >
          {model.markdown.slice(0, model.segments[0]?.start ?? 0)}
          {model.segments.map((segment, index) => (
            <span
              key={segment.index}
              data-segment={segment.index}
              className={
                selectedBlockId && segment.blockIds.includes(selectedBlockId)
                  ? "bg-primary/10"
                  : undefined
              }
            >
              {model.markdown.slice(
                segment.start,
                model.segments[index + 1]?.start ?? model.markdown.length,
              )}
            </span>
          ))}
        </pre>
      </div>
    );
  return (
    <AssetContext.Provider value={assets}>
      <SelectionContext.Provider value={selection}>
        <div
          ref={container}
          className="[&_pre]:bg-muted [&_a]:text-primary space-y-1 p-3 [&_a]:underline [&_blockquote]:border-l-2 [&_blockquote]:pl-3 [&_code]:font-mono [&_h1]:text-xl [&_h1]:font-semibold [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:text-base [&_h3]:font-semibold [&_img]:max-w-full [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-x-auto [&_pre]:rounded [&_pre]:p-3 [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:p-2 [&_th]:border [&_th]:p-2 [&_ul]:list-disc [&_ul]:pl-5"
        >
          <MarkdownDocument markdown={model.markdown} segments={model.segments} />
        </div>
      </SelectionContext.Provider>
    </AssetContext.Provider>
  );
}
