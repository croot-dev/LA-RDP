import Link from "next/link";

import { Badge, Empty, Panel } from "@ardp/ui";

import { loadDataPacks } from "@/features/datapacks/load";

export const dynamic = "force-dynamic";

export default async function DataPacksPage() {
  const packs = await loadDataPacks();

  return (
    <>
      <h1>데이터팩</h1>
      <Panel title="발행 목록">
        {packs.length === 0 ? (
          <Empty message="아직 생성된 데이터팩이 없다. 수집을 먼저 실행한다." />
        ) : (
          <table>
            <thead>
              <tr>
                <th>생성</th>
                <th>실행</th>
                <th>파티션</th>
                <th>레코드</th>
                <th>등급</th>
                <th>계보</th>
              </tr>
            </thead>
            <tbody>
              {packs.map((pack) => (
                <tr key={pack.uri}>
                  <td>{pack.created_at}</td>
                  <td>
                    <code>{pack.run_id}</code>
                  </td>
                  <td>{pack.partition ?? "-"}</td>
                  <td>{pack.record_count}</td>
                  <td>
                    <Badge tone={pack.classification}>{pack.classification}</Badge>
                  </td>
                  <td>
                    <Link href={`/lineage?uri=${encodeURIComponent(pack.uri)}`}>보기</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Panel>
    </>
  );
}
