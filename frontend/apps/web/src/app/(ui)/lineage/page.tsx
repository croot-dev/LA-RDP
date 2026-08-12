import { LineageChain } from "@ardp/charts";
import { Badge, Empty, Panel } from "@ardp/ui";

import { loadLineage } from "@/features/lineage/load";

export const dynamic = "force-dynamic";

// 「원본까지 돌아갈 수 있어?」를 화면으로 답하는 곳.
// 팩 하나를 열면 출처·계보·실행기록이 한 페이지에 있어야 감사에 낼 수 있다.
export default async function LineagePage({
  searchParams,
}: {
  searchParams: Promise<{ uri?: string }>;
}) {
  const { uri } = await searchParams;
  const view = uri ? await loadLineage(uri) : null;

  if (!view) {
    return (
      <>
        <h1>계보</h1>
        <Empty message="데이터팩 목록에서 팩을 하나 고른다." />
      </>
    );
  }

  return (
    <>
      <h1>
        계보 <code>{view.pack_id}</code>{" "}
        <Badge tone={view.classification}>{view.classification}</Badge>
      </h1>

      <Panel title="원본 (provenance)">
        <table>
          <tbody>
            {view.provenance.map((p) => (
              <tr key={p.source_id}>
                <td>{p.source_id}</td>
                <td>
                  <code>{p.source_hash.slice(0, 19)}…</code>
                </td>
                <td>{p.producer}</td>
                <td>{p.collected_at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      <Panel title="처리 (lineage)">
        <LineageChain steps={view.lineage} />
      </Panel>

      <Panel title="실행 (execution)">
        <table>
          <thead>
            <tr>
              <th>단계</th>
              <th>연산 버전</th>
              <th>엔진</th>
              <th>모델</th>
              <th>프롬프트</th>
            </tr>
          </thead>
          <tbody>
            {view.execution.map((e) => (
              <tr key={e.operation_id}>
                <td>{e.step}</td>
                <td>{e.operation_version}</td>
                <td>
                  <code>{e.engine_digest}</code>
                </td>
                <td>{e.model_version ?? "-"}</td>
                <td>{e.prompt_version ?? "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </>
  );
}
