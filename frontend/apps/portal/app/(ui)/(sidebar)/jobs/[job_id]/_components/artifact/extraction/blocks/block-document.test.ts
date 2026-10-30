import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ComponentProps, type ComponentType, type MouseEvent } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { BlockView } from "../model";
import { BlockDocument } from "./block-document";

const { buttons } = vi.hoisted(() => ({ buttons: [] as ComponentProps<"button">[] }));

vi.mock("@/components/ui/button", async (importOriginal) => {
  const actual = await importOriginal<{ Button: ComponentType<ComponentProps<"button">> }>();
  return {
    ...actual,
    Button: (props: ComponentProps<"button">) => {
      buttons.push(props);
      return createElement(actual.Button, props);
    },
  };
});

beforeEach(() => {
  buttons.length = 0;
});

function render(
  text: string,
  client = new QueryClient(),
  overrides: Partial<BlockView> = {},
  actions: Partial<
    Pick<
      ComponentProps<typeof BlockDocument>,
      "onSelectBlock" | "onOpenDetail" | "onStartEdit" | "selectedBlockId"
    >
  > = {},
) {
  const block: BlockView = {
    id: "block-0001",
    order: 0,
    type: "paragraph",
    text,
    generated: false,
    confidence: 1,
    source: { parser: null, model: null },
    location: [],
    bbox: null,
    table: null,
    auto: { status: "green", basis: "recorded" },
    reasons: [],
    target: false,
    segmentIndex: null,
    ...overrides,
  };
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(
        TooltipProvider,
        null,
        createElement(BlockDocument, {
          jobId: 178,
          runId: "extraction-run",
          blocks: [block],
          mode: "rendered",
          selectedBlockId: null,
          detailBlockId: null,
          onSelectBlock: () => {},
          onOpenDetail: () => {},
          onStartEdit: () => {},
          onApplyText: () => {},
          ...actions,
        }),
      ),
    ),
  );
}

describe("block types", () => {
  it.each([1, 2, 3, 4, 5, 6])("renders heading level %i", (level) => {
    const html = render("Title", undefined, { type: "heading", level });
    expect(html).toContain(`<h${level}>Title</h${level}>`);
  });

  it("uses h2 for a heading without a level", () => {
    expect(render("Title", undefined, { type: "heading" })).toContain("<h2>Title</h2>");
  });

  it("does not duplicate existing heading markers", () => {
    expect(render("## Title", undefined, { type: "heading", level: 1 })).toContain(
      "<h1>Title</h1>",
    );
  });

  it("keeps ordinary paragraphs as paragraphs", () => {
    expect(render("Body")).toContain("<p>Body</p>");
  });
});

describe("block markdown images", () => {
  it.each(["![image]()", "![image](javascript:alert)"])(
    "keeps alt text without an image element for %s",
    (markdown) => {
      const html = render(markdown);
      expect(html).not.toContain("<img");
      expect(html).toContain("<span>image</span>");
    },
  );

  it("renders images with a valid URL", () => {
    const html = render("![image](https://example.com/image.png)");
    expect(html).toContain('src="https://example.com/image.png"');
    expect(html).toContain('alt="image"');
  });

  it("resolves relative images against the extraction run instead of the page URL", () => {
    const client = new QueryClient();
    const html = render("![image](./images/a%20b.png)", client);
    expect(html).not.toContain("<img");
    expect(
      client.getQueryCache().find({
        queryKey: ["run-file-url", 178, "extraction-run", "images/a b.png"],
        exact: true,
      }),
    ).toBeDefined();
    client.clear();
  });

  it("preserves S3 image references for the storage download loader", () => {
    const client = new QueryClient();
    const html = render("![image](s3://ardp/job/178/3/source-run/files/a%20b.png)", client);
    expect(html).not.toContain("<img");
    expect(
      client.getQueryCache().find({
        queryKey: ["storage-file-url", "s3://ardp/job/178/3/source-run/files/a b.png"],
        exact: true,
      }),
    ).toBeDefined();
    client.clear();
  });
});

describe("block actions", () => {
  it("keeps the selected identifier and grouped detail/edit controls accessible", () => {
    const html = render("Block content", undefined, {}, { selectedBlockId: "block-0001" });
    const controls = html.slice(html.indexOf('aria-label="block-0001 작업"')).split("</div>")[0];

    expect(html).toContain('aria-pressed="true" aria-label="block-0001 블록 선택"');
    expect(controls).toContain("상세 정보");
    expect(controls).toContain('aria-haspopup="dialog"');
    expect(controls).toContain('aria-label="block-0001 내용 수정"');
    expect(html).toContain("<p>Block content</p>");
  });

  it("keeps detail and edit actions bound to their block without selecting the row", () => {
    const onSelectBlock = vi.fn();
    const onOpenDetail = vi.fn();
    const onStartEdit = vi.fn();
    render(
      "Block content",
      undefined,
      { id: "block-0042" },
      {
        onSelectBlock,
        onOpenDetail,
        onStartEdit,
      },
    );
    const details = buttons.find((button) => button["aria-label"]?.includes("상세 정보"));
    const edit = buttons.find((button) => button["aria-label"] === "block-0042 내용 수정");

    expect(details?.onClick).toBeTypeOf("function");
    expect(edit?.disabled).toBe(false);
    details!.onClick!({} as MouseEvent<HTMLButtonElement>);
    edit!.onClick!({ currentTarget: {} } as MouseEvent<HTMLButtonElement>);

    expect(onOpenDetail).toHaveBeenCalledOnce();
    expect(onOpenDetail).toHaveBeenCalledWith("block-0042");
    expect(onStartEdit).toHaveBeenCalledOnce();
    expect(onStartEdit).toHaveBeenCalledWith("block-0042");
    expect(onSelectBlock).not.toHaveBeenCalled();
  });

  it("leaves generated content inspectable while preventing edit callbacks", () => {
    const onOpenDetail = vi.fn();
    const onStartEdit = vi.fn();
    render("Generated content", undefined, { generated: true }, { onOpenDetail, onStartEdit });
    const details = buttons.find((button) => button["aria-label"]?.includes("상세 정보"));
    const edit = buttons.find((button) => button["aria-label"] === "block-0001 내용 수정");

    expect(edit?.disabled).toBe(true);
    details!.onClick!({} as MouseEvent<HTMLButtonElement>);
    edit!.onClick!({ currentTarget: {} } as MouseEvent<HTMLButtonElement>);

    expect(onOpenDetail).toHaveBeenCalledOnce();
    expect(onOpenDetail).toHaveBeenCalledWith("block-0001");
    expect(onStartEdit).not.toHaveBeenCalled();
  });
});
