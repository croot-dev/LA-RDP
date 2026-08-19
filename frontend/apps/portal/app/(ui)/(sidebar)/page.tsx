import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { typography } from "@/lib/ui-presets";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  return (
    <>
      <h1 className={typography.pageTitle}>데이터팩 개요</h1>
      <Card>
        <CardHeader>
          <CardTitle>산출물</CardTitle>
        </CardHeader>
        <CardContent>
          <p>HI!s</p>
        </CardContent>
      </Card>
    </>
  );
}
