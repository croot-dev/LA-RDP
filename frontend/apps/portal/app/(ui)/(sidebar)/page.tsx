import { PageHeader } from "@/components/ardp/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  return (
    <>
      <PageHeader title="데이터팩 개요" path={[{ label: "Dashboard" }]} />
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
