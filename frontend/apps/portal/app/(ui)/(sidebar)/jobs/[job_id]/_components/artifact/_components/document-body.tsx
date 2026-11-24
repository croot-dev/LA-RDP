"use client";

import ReactMarkdown, { type Components, type UrlTransform } from "react-markdown";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import { MarkdownPre } from "@/components/ardp/markdown-pre";
import { cn } from "@/lib/utils";
import { documentFixedTableClassName, documentMarkdownClassName } from "./document-item";
import type { DocumentMode } from "./document-mode-toggle";

/** 숫자 셀 판별. 부호 · 통화 기호 · 천 단위 쉼표 · 소수 · `%` · 괄호 음수 허용. */
const NUMERIC = /^[-+]?\(?[₩$€¥]?\s?\d[\d,]*(\.\d+)?\s?%?\)?$/;

type HastNode = { type: string; value?: string; children?: HastNode[] };

function textOf(node: HastNode | undefined): string {
  if (!node) return "";
  if (node.type === "text") return node.value ?? "";
  return (node.children ?? []).map(textOf).join("");
}

/** 숫자 셀을 우측 정렬 대상으로 표시하는 표 셀. */
const TableCell: NonNullable<Components["td"]> = ({ node, children, ...props }) => (
  <td {...props} data-numeric={NUMERIC.test(textOf(node).trim()) || undefined}>
    {children}
  </td>
);

/**
 * Shared read-only content; callers retain their own asset resolution and block semantics.
 *
 * @remarks
 * 잘린 표 셀의 내용 상자는 패널 단위 `TableCellPeek` 이 담당. 블록마다 두면 한 패널에 상자가 여러 개 열림.
 */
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
      <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-6 [overflow-wrap:anywhere]">
        {text}
      </pre>
    );
  return (
    <div className={cn(documentMarkdownClassName, documentFixedTableClassName, className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkBreaks]}
        components={{ pre: MarkdownPre, td: TableCell, ...components }}
        urlTransform={urlTransform}
        disallowedElements={["a"]}
        unwrapDisallowed
      >
        {markdown}
      </ReactMarkdown>
    </div>
  );
}
