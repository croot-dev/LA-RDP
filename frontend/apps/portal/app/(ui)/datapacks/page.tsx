import Link from "next/link";

import { ClassificationBadge } from "@/components/ardp/classification-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { loadDataPacks } from "@/features/datapacks/load";
import { ardpTypography } from "@/lib/ardp-design-tokens";

export const dynamic = "force-dynamic";

export default async function DataPacksPage() {
  const packs = await loadDataPacks();

  return (
    <>
      <h1 className={ardpTypography.pageTitle}>데이터팩</h1>
      <Card>
        <CardHeader>
          <CardTitle>발행 목록</CardTitle>
        </CardHeader>
        <CardContent>
          {packs.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              아직 생성된 데이터팩이 없다. 수집을 먼저 실행한다.
            </p>
          ) : (
            <div className="overflow-hidden rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted/70 hover:bg-muted/70">
                    <TableHead>생성</TableHead>
                    <TableHead>실행</TableHead>
                    <TableHead>파티션</TableHead>
                    <TableHead className="text-right">레코드</TableHead>
                    <TableHead>등급</TableHead>
                    <TableHead>계보</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {packs.map((pack) => (
                    <TableRow key={pack.uri}>
                      <TableCell>{pack.created_at}</TableCell>
                      <TableCell className="font-mono text-xs">{pack.run_id}</TableCell>
                      <TableCell>{pack.partition ?? "-"}</TableCell>
                      <TableCell className="text-right">{pack.record_count}</TableCell>
                      <TableCell>
                        <ClassificationBadge value={pack.classification} />
                      </TableCell>
                      <TableCell>
                        <Link
                          className="font-medium text-primary hover:underline"
                          href={`/lineage?uri=${encodeURIComponent(pack.uri)}`}
                        >
                          보기
                        </Link>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </>
  );
}
