import { Panel } from "@ardp/ui";

import { loadDataPacks } from "@/features/datapacks/load";
import { loadProduct } from "@/features/product/load";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const [product, packs] = await Promise.all([loadProduct(), loadDataPacks()]);
  const term = (key: string, fallback: string) => product.terms[key] ?? fallback;

  return (
    <>
      <h1>{term("datapack", "데이터팩")} 개요</h1>
      <Panel title="제품">
        <p>
          <code>
            {product.name}:{product.version}
          </code>{" "}
          / 고객 <code>{product.customer}</code>
        </p>
      </Panel>
      <Panel title="산출물">
        <p>
          {packs.length}개의 {term("datapack", "데이터팩")}이 발행되었다.
        </p>
      </Panel>
    </>
  );
}
