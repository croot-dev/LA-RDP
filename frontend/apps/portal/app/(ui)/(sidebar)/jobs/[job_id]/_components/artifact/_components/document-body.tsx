"use client";

import ReactMarkdown, { type Components, type UrlTransform } from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";
import { documentMarkdownClassName } from "./document-item";
import type { DocumentMode } from "./document-mode-toggle";

/** Shared read-only content; callers retain their own asset resolution and block semantics. */
export function DocumentBody({
  text,
  markdown = text,
  mode,
  components,
  urlTransform,
  className,
}: {
  text: string;
  markdown?: string;
  mode: DocumentMode;
  components?: Components;
  urlTransform?: UrlTransform;
  className?: string;
}) {
  if (mode === "text")
    return (
      <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-6 [overflow-wrap:anywhere]">
        {text}
      </pre>
    );
  return (
    <div className={cn(documentMarkdownClassName, className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={components}
        urlTransform={urlTransform}
        disallowedElements={["a"]}
        unwrapDisallowed
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}
