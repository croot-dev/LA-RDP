"use client";

import { createContext, memo, useContext, useEffect, useMemo, useRef } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import type { PluggableList } from "unified";
import { cn } from "@/lib/utils";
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
const REMARK_PLUGINS = [remarkGfm];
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
          <div className="[&_a]:text-primary [&_pre]:bg-muted space-y-2 break-words text-sm leading-6 [&_a]:underline [&_blockquote]:border-l-2 [&_blockquote]:pl-3 [&_code]:font-mono [&_h1]:text-xl [&_h1]:font-semibold [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:text-base [&_h3]:font-semibold [&_h4]:font-semibold [&_h5]:font-medium [&_h6]:text-xs [&_img]:max-w-full [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-x-auto [&_pre]:rounded [&_pre]:p-3 [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:p-2 [&_th]:border [&_th]:p-2 [&_ul]:list-disc [&_ul]:pl-5">
            <MarkdownContent text={text} ranges={ranges} />
          </div>
        </div>
      </SelectionContext.Provider>
    </SourceContext.Provider>
  );
}
