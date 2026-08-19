import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { loadDataPacks } from "@/lib/api/datapacks";
import { typography } from "@/lib/ui-presets";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const packs = await loadDataPacks();

  return (
    <>
      <h1 className={typography.pageTitle}>데이터팩 개요</h1>
      <Card>
        <CardHeader>
          <CardTitle>산출물</CardTitle>
        </CardHeader>
        <CardContent>
          <p>{packs.length}개의 데이터팩이 발행되었다.</p>
        </CardContent>
      </Card>
    </>
  );
}
