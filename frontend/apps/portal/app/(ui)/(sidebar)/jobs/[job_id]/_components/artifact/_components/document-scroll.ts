/** Scroll only the owning pane, after its selected group has been revealed. */
export function scrollDocumentItem(
  container: HTMLElement | null,
  selector: string,
  alignment: "start" | "center" = "start",
  padding = 8,
) {
  const item = container?.querySelector<HTMLElement>(selector);
  if (!container || !item) return;
  const bounds = item.getBoundingClientRect();
  const top = bounds.top - container.getBoundingClientRect().top - container.clientTop;
  if (top >= padding && top + bounds.height <= container.clientHeight - padding) return;
  const inset =
    alignment === "center" && bounds.height <= container.clientHeight - padding * 2
      ? (container.clientHeight - bounds.height) / 2
      : padding;
  container.scrollTo({ top: container.scrollTop + top - inset, behavior: "instant" });
}
