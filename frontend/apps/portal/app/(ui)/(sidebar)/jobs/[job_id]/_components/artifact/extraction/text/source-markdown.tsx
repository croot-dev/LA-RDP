"use client";

import { createContext, memo, useContext, useEffect, useMemo, useRef } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import type { PluggableList } from "unified";
import { cn } from "@/lib/utils";
import { documentMarkdownClassName } from "../../_components/document-item";
import {
  MarkdownImage,
  MarkdownLink,
  sourceMarkdownUrlTransform,
} from "../markdown/markdown-assets";
import { rehypeSourceMapping } from "./markdown-source-mapping";
import {
  scrollToSourceElement,
  type SourceDocumentProps,
  type SourceSelection,
} from "./source-document";
import type { SourceTextRange } from "./text-source";

const SourceContext = createContext({ jobId: 0, runId: "", sourceUri: "" });
const SelectionContext = createContext<Omit<SourceSelection, "selectionVersion">>({
  selectedBlockId: null,
  onSelectBlock: () => undefined,
});

const RenderMappedText: NonNullable<Components["span"]> = ({ node, children, ...props }) => {
  const { selectedBlockId, onSelectBlock } = useContext(SelectionContext);
  const id = node?.properties["data-source-block"];
  if (typeof id !== "string") return <span {...props}>{children}</span>;
  const actionable = node?.properties["data-source-action"] === true;
  const selected = id === selectedBlockId;
  return (
    <span
      data-source-block={id}
      data-source-selected={selected || undefined}
      role={actionable ? "button" : undefined}
      tabIndex={actionable ? 0 : undefined}
      aria-description={actionable ? "추출 결과의 해당 블록으로 이동" : undefined}
      aria-pressed={actionable ? selected : undefined}
      onClick={actionable ? () => onSelectBlock(id) : undefined}
      onKeyDown={
        actionable
          ? (event) => {
              if (
                event.target === event.currentTarget &&
                (event.key === "Enter" || event.key === " ")
              ) {
                event.preventDefault();
                onSelectBlock(id);
              }
            }
          : undefined
      }
      className={cn(
        actionable &&
          "hover:bg-primary/5 focus-visible:outline-ring cursor-pointer focus-visible:outline-2",
        selected && "bg-primary/15",
      )}
    >
      {children}
    </span>
  );
};
const RenderImage: NonNullable<Components["img"]> = ({ src, alt, title }) => {
  const context = useContext(SourceContext);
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
  const context = useContext(SourceContext);
  return (
    <MarkdownLink {...context} href={href} title={title}>
      {children}
    </MarkdownLink>
  );
};
const COMPONENTS: Components = { img: RenderImage, a: RenderLink, span: RenderMappedText };
const REMARK_PLUGINS = [remarkGfm, remarkBreaks];
const MarkdownContent = memo(function MarkdownContent({
  text,
  ranges,
}: {
  text: string;
  ranges: readonly SourceTextRange[];
}) {
  const plugins = useMemo<PluggableList>(
    () => [[rehypeSourceMapping, { text, ranges }]],
    [text, ranges],
  );
  return (
    <ReactMarkdown
      remarkPlugins={REMARK_PLUGINS}
      rehypePlugins={plugins}
      components={COMPONENTS}
      urlTransform={sourceMarkdownUrlTransform}
      skipHtml
    >
      {text}
    </ReactMarkdown>
  );
});

export function SourceMarkdown({
  jobId,
  runId,
  sourceUri,
  text,
  mapping,
  selectedBlockId,
  selectionVersion,
  onSelectBlock,
}: SourceDocumentProps & {
  jobId: number;
  runId: string;
  sourceUri: string;
  text: string;
}) {
  const source = useMemo(() => ({ jobId, runId, sourceUri }), [jobId, runId, sourceUri]);
  const { ranges } = mapping;
  const selection = useMemo(
    () => ({ selectedBlockId, onSelectBlock }),
    [selectedBlockId, onSelectBlock],
  );
  const container = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (selectedBlockId)
      scrollToSourceElement(
        container.current,
        `[data-source-block="${CSS.escape(selectedBlockId)}"]`,
      );
  }, [ranges, selectedBlockId, selectionVersion]);
  return (
    <SourceContext.Provider value={source}>
      <SelectionContext.Provider value={selection}>
        <div
          ref={container}
          aria-label="Markdown 원본 문서"
          className="min-h-0 flex-1 overflow-auto p-3"
        >
          <div className={documentMarkdownClassName}>
            <MarkdownContent text={text} ranges={ranges} />
          </div>
        </div>
      </SelectionContext.Provider>
    </SourceContext.Provider>
  );
}
