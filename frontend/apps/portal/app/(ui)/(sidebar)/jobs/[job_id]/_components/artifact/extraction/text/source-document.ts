import type { SourceTextMapping } from "./text-source";

export interface SourceSelection {
  selectedBlockId: string | null;
  /** 같은 블록을 다시 눌렀을 때도 원본 위치로 이동한다. */
  selectionVersion: number;
  onSelectBlock: (id: string) => void;
}

export interface SourceDocumentProps extends SourceSelection {
  mapping: SourceTextMapping;
}

/** 이미 보이는 원문은 그대로 두고, 화면 밖의 선택 위치만 안으로 이동한다. */
export function scrollToSourceElement(container: HTMLElement | null, selector: string) {
  const target = container?.querySelector<HTMLElement>(selector);
  if (!container || !target) return;
  const bounds = target.getBoundingClientRect();
  const top = bounds.top - container.getBoundingClientRect().top;
  if (top < 0 || top + bounds.height > container.clientHeight) {
    container.scrollTo({
      top: container.scrollTop + top - container.clientHeight / 3,
      behavior: "instant",
    });
  }
}
