import { ClassificationBadge } from "@/components/ardp/classification-badge";
import { LineageChain } from "@/components/lineage-chain";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { loadLineage } from "@/features/lineage/load";
import { ardpTypography } from "@/lib/ardp-design-tokens";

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
        <h1 className={ardpTypography.pageTitle}>계보</h1>
        <p className="text-sm text-muted-foreground">데이터팩 목록에서 팩을 하나 고른다.</p>
      </>
    );
  }

  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className={ardpTypography.pageTitle}>
          계보 <code className="font-mono">{view.pack_id}</code>
        </h1>
        <ClassificationBadge value={view.classification} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>원본 (provenance)</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableBody>
              {view.provenance.map((p) => (
                <TableRow key={p.source_id}>
                  <TableCell>{p.source_id}</TableCell>
                  <TableCell className="font-mono text-xs">{p.source_hash.slice(0, 19)}…</TableCell>
                  <TableCell>{p.producer}</TableCell>
                  <TableCell>{p.collected_at}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>처리 (lineage)</CardTitle>
        </CardHeader>
        <CardContent>
          <LineageChain steps={view.lineage} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>실행 (execution)</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow className="bg-muted/70 hover:bg-muted/70">
                <TableHead>단계</TableHead>
                <TableHead>연산 버전</TableHead>
                <TableHead>엔진</TableHead>
                <TableHead>모델</TableHead>
                <TableHead>프롬프트</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {view.execution.map((e) => (
                <TableRow key={e.operation_id}>
                  <TableCell>{e.step}</TableCell>
                  <TableCell>{e.operation_version}</TableCell>
                  <TableCell className="font-mono text-xs">{e.engine_digest}</TableCell>
                  <TableCell>{e.model_version ?? "-"}</TableCell>
                  <TableCell>{e.prompt_version ?? "-"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </>
  );
}
