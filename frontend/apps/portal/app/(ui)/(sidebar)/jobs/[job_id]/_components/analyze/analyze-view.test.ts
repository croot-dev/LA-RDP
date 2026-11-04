import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, expect, it, vi } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import { getRunFileResponse } from "@/lib/api/artifacts";
import type { LineageRun } from "@/lib/api/lineage";
import { AnalyzeView } from "./analyze-view";
import { analysisQueryOptions, itemsQueryOptions, relationsQueryOptions } from "./data/queries";
import type { AnalysisData, AnalysisGraph } from "./data/types";
import { useAnalysisController } from "./workspace/use-analysis-controller";

const navigation = vi.hoisted(() => ({ search: "tab=analyze", replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: navigation.replace }),
  usePathname: () => "/jobs/264",
  useSearchParams: () => new URLSearchParams(navigation.search),
}));
vi.mock("@/lib/api/artifacts", () => ({ getRunFileResponse: vi.fn() }));
vi.mock("./graph/semantic-graph", () => ({
  SemanticGraph: ({ graph }: { graph: AnalysisGraph }) =>
    createElement(
      "div",
      { "aria-label": graph.scope === "documents" ? "문서 관계 그래프" : "의미 분석 그래프" },
      graph.nodes.map((node) => node.id).join(","),
    ),
}));
vi.mock("./lineage/lineage-canvas", () => ({
  LineageCanvas: () => createElement("div", { "aria-label": "처리 흐름 그래프" }),
}));

const run = (id: string, stage: string): LineageRun => ({
  run_id: id,
  stage_id: stage,
  sequence_no: stage === "semantic" ? 5 : 6,
  attempt_seq: 1,
  status: "COMPLETED",
  requested_at: "2026-11-04T00:00:00Z",
  completed_at: "2026-11-04T00:01:00Z",
  component_nm: "domain-agent",
  component_version: "0.1.10",
  module_nm: stage,
  run_type: "1-file",
  input_uri: "",
  output_uri: null,
  dispatch_engine_run_id: null,
  status_msg: null,
});
function setup(relationStatus: LineageRun["status"] | null = "COMPLETED") {
  const client = new QueryClient({ defaultOptions: { queries: { retryOnMount: false } } });
  const semantic = run("semantic", "semantic");
  const relation: LineageRun = {
    ...run("relation", "relation"),
    status: relationStatus ?? "COMPLETED",
  };
  const data: AnalysisData = {
    total: 1,
    warnings: [],
    documents: [
      {
        id: "document",
        name: "테스트 문서",
        semanticRun: semantic,
        lineage: {
          source_id: "document",
          source_name: "테스트 문서",
          source_path: "/test.pdf",
          source_hash: null,
          byte_size: null,
          job_connection_id: null,
          lineage_coverage: "EXPLICIT",
          status: "COMPLETED",
          last_stage_id: relationStatus ? "relation" : "semantic",
          chain: [semantic, ...(relationStatus ? [relation] : [])],
        },
      },
    ],
  };
  client.setQueryData(analysisQueryOptions(264).queryKey, data);
  client.setQueryData(relationsQueryOptions(264, "relation", 1).queryKey, {
    relations: [],
    rejected: 0,
    sections: 0,
  });
  return client;
}
const render = (client: QueryClient) =>
  renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(TooltipProvider, null, createElement(AnalyzeView, { jobId: 264 })),
    ),
  );
function controller(client: QueryClient) {
  let result!: ReturnType<typeof useAnalysisController>;
  function Probe() {
    result = useAnalysisController(264, "", false);
    return null;
  }
  renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(Probe)));
  return result;
}
beforeEach(() => {
  navigation.search = "tab=analyze";
  vi.clearAllMocks();
});

it("opens a completed relation overview without the inspector, item downloads, or manifest queries", () => {
  const client = setup();
  const html = render(client);
  expect(html).toContain("문서 간 관계");
  expect(html).not.toContain('aria-label="Inspector"');
  expect(html).not.toContain('role="tablist"');
  const model = controller(client);
  expect(model.analysis.isOverview).toBe(true);
  expect(model.panels.inspectorAvailable).toBe(false);
  expect(model.analysis.items.isFetching).toBe(false);
  expect(
    client
      .getQueryCache()
      .getAll()
      .some((query) => query.queryKey.includes("analysis-info")),
  ).toBe(false);
  expect(getRunFileResponse).not.toHaveBeenCalled();
});

it.each([null, "RUNNING", "FAILED"] as const)(
  "keeps the existing document-selection screen for relation status %s",
  (status) => {
    const client = setup(status);
    const html = render(client);
    expect(html).toContain('aria-label="Inspector"');
    expect(html).not.toContain("문서 간 관계");
    expect(controller(client).analysis.relations.isFetching).toBe(false);
  },
);

it("opens a document from the overview and keeps detail tabs inside the inspector", () => {
  const client = setup();
  controller(client).actions.selectNode("document");
  const url = navigation.replace.mock.calls.at(-1)![0] as string;
  expect(url).toContain("doc=document");
  navigation.search = url.split("?")[1];
  const model = controller(client);
  expect(model.analysis.isOverview).toBe(false);
  expect(model.route.mode).toBe("relation");
  expect(model.panels.inspectorOpen).toBe(true);
  expect(model.analysis.items.isFetching).toBe(false);
  const html = render(client);
  expect(html.indexOf('role="tablist"')).toBeGreaterThan(html.indexOf('aria-label="Inspector"'));
  expect(html.indexOf('role="tab"', html.indexOf('role="tablist"'))).toBeLessThan(
    html.indexOf(">관계 분석</button>"),
  );
  expect(html).toContain('data-state="active"');
  expect(html.indexOf(">관계 분석</button>")).toBeLessThan(html.indexOf(">의미 분석</button>"));
  expect(html).toContain("이 문서에 표시할 문서 간 관계가 없습니다.");
  expect(html).toContain("전체 문서");
  model.actions.selectDocument(null);
  const overviewUrl = navigation.replace.mock.calls.at(-1)![0] as string;
  expect(overviewUrl).not.toContain("doc=");
  navigation.search = overviewUrl.split("?")[1];
  expect(render(client)).not.toContain('aria-label="Inspector"');
});

it("puts the Lineage graph in the central canvas and run details in the inspector", () => {
  const client = setup();
  navigation.search = "tab=analyze&doc=document&view=lineage&run=semantic";
  client.setQueryData(itemsQueryOptions(264, "semantic").queryKey, { items: [], rejected: 0 });
  const html = render(client);
  expect(html).toContain('aria-label="의미 분석 그래프"');
  expect(html).toContain('aria-label="처리 흐름 그래프"');
  expect(html).toContain('class="h-full hidden" aria-hidden="true"');
  expect(html.indexOf('aria-label="처리 흐름 그래프"')).toBeLessThan(
    html.indexOf('aria-label="Inspector"'),
  );
  const model = controller(client);
  expect(model.analysis.isOverview).toBe(false);
  expect(model.analysis.selectedRun?.runId).toBe("semantic");
  expect(model.analysis.items.isFetching).toBe(false);
  expect(html.slice(html.indexOf('aria-label="Inspector"'))).toContain("컴포넌트명");
  expect(html.slice(html.indexOf('aria-label="Inspector"'))).not.toContain(
    'aria-label="처리 흐름 그래프"',
  );
  model.actions.selectDocument(null);
  const url = navigation.replace.mock.calls.at(-1)![0] as string;
  expect(url).not.toContain("run=");
  expect(url).toContain("view=relation");
});

it("loads meaning items only on the semantic tab and preserves explicit semantic deep links", () => {
  const client = setup();
  navigation.search = "tab=analyze&doc=document";
  const initial = controller(client);
  expect(initial.route.mode).toBe("relation");
  expect(initial.analysis.items.isFetching).toBe(false);
  initial.actions.changeMode("semantic");
  navigation.search = (navigation.replace.mock.calls.at(-1)![0] as string).split("?")[1];
  const semantic = controller(client);
  expect(semantic.route.docId).toBe("document");
  expect(semantic.route.mode).toBe("semantic");
  expect(semantic.analysis.graph.scope).toBeUndefined();
  expect(semantic.analysis.items.isFetching).toBe(true);
  expect(
    client
      .getQueryCache()
      .getAll()
      .some((query) => query.queryKey.includes("analysis-info")),
  ).toBe(false);
});

it("keeps semantic analysis as the document default when no relation result is available", () => {
  const client = setup(null);
  controller(client).actions.selectDocument("document");
  navigation.search = (navigation.replace.mock.calls.at(-1)![0] as string).split("?")[1];
  const model = controller(client);
  expect(model.route.mode).toBe("semantic");
  expect(model.analysis.items.isFetching).toBe(true);
  expect(render(client)).not.toContain(">관계 분석</button>");
  navigation.search = "tab=analyze&doc=document&view=relation";
  expect(controller(client).route.mode).toBe("semantic");
});

it("shows the selected document's relationships in both the canvas and the first detail tab", () => {
  const client = setup();
  const data = client.getQueryData<AnalysisData>(analysisQueryOptions(264).queryKey)!;
  client.setQueryData(analysisQueryOptions(264).queryKey, {
    ...data,
    total: 3,
    documents: [
      data.documents[0],
      ...["neighbor", "unrelated"].map((id) => ({ ...data.documents[0], id, name: id })),
    ],
  });
  client.setQueryData(relationsQueryOptions(264, "relation", 1).queryKey, {
    relations: [
      {
        id: "related",
        source: "document",
        target: "neighbor",
        predicate: "supports",
        reason: "선택 문서의 판정 이유",
        evidence: [],
      },
      {
        id: "other",
        source: "neighbor",
        target: "unrelated",
        predicate: "supports",
        reason: "다른 관계 판정",
        evidence: [],
      },
    ],
    rejected: 0,
    sections: 0,
  });
  navigation.search = "tab=analyze&doc=document&view=relation";
  const model = controller(client);
  expect(model.analysis.graph.nodes.map((node) => node.id)).toEqual(["document", "neighbor"]);
  expect(model.analysis.documentRelations.map((relation) => relation.id)).toEqual(["related"]);
  expect(model.analysis.items.isFetching).toBe(false);
  const html = render(client);
  expect(html).toContain("선택 문서의 판정 이유");
  expect(html).not.toContain("다른 관계 판정");
  model.actions.selectNode("neighbor");
  const url = navigation.replace.mock.calls.at(-1)![0] as string;
  expect(url).toContain("doc=neighbor");
  expect(url).toContain("view=relation");
});

it("reports a relation download failure without requesting semantic manifests", async () => {
  const client = setup();
  client.removeQueries({ queryKey: relationsQueryOptions(264, "relation", 1).queryKey });
  vi.mocked(getRunFileResponse).mockRejectedValue(new Error("관계 결과 조회 실패"));
  await expect(client.fetchQuery(relationsQueryOptions(264, "relation", 1))).rejects.toThrow(
    "관계 결과 조회 실패",
  );
  const html = render(client);
  expect(html).toContain("관계 결과 조회 실패");
  expect(html).toContain("다시 시도");
  expect(html).not.toContain('aria-label="Inspector"');
  expect(getRunFileResponse).toHaveBeenCalledTimes(1);
  expect(vi.mocked(getRunFileResponse).mock.calls[0][2]).toBe("relations.jsonl");
});
