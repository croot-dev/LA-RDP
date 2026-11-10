"use client";

import type { Components } from "react-markdown";
import { MermaidViewer } from "./mermaid-viewer";

/** Replace the whole fenced block so diagrams are not nested inside a pre element. */
export const MarkdownPre: NonNullable<Components["pre"]> = ({ node, children, ...props }) => {
  const code = node?.children[0];
  if (
    code?.type === "element" &&
    code.tagName === "code" &&
    Array.isArray(code.properties.className) &&
    code.properties.className.includes("language-mermaid")
  ) {
    const source = code.children
      .map((child) => (child.type === "text" ? child.value : ""))
      .join("");
    return <MermaidViewer key={source} code={source} />;
  }
  return <pre {...props}>{children}</pre>;
};
