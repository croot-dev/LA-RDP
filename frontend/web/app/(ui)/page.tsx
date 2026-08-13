import { Panel } from "@ardp/ui";

import { loadDataPacks } from "@/features/datapacks/load";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const packs = await loadDataPacks();

  return (
    <>
      <h1>데이터팩 개요</h1>
      <Panel title="산출물">
        <p>{packs.length}개의 데이터팩이 발행되었다.</p>
      </Panel>
    </>
  );
}
