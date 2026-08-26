import { ClassificationBadge } from "@/components/ardp/classification-badge";
import { ListPageContainer } from "@/components/ardp/list-page-container";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { typography } from "@/lib/ui-presets";

// 정책 계약(/api/v1/policies)이 아직 없어 화면 형태만 먼저 잡는다.
// 계약이 생기면 이 상수는 lib/api/policies.ts 의 load 함수로 교체한다.
const POLICIES = [
  {
    id: "PL-001",
    name: "개인정보 컬럼 마스킹",
    classification: "restricted",
    scope: "수집 → 정제",
    owner: "데이터거버넌스팀",
    status: { label: "적용 중", tone: "success" },
  },
  {
    id: "PL-002",
    name: "외부 반출 승인",
    classification: "confidential",
    scope: "발행",
    owner: "보안팀",
    status: { label: "검토 필요", tone: "review" },
  },
  {
    id: "PL-003",
    name: "보존 기간 3년",
    classification: "internal",
    scope: "전체",
    owner: "데이터거버넌스팀",
    status: { label: "적용 중", tone: "success" },
  },
] as const;

export default function GovernancePoliciesPage() {
  return (
    <ListPageContainer
      title="데이터 정책"
      description="컴포넌트가 자기 일을 하기 전에 묻는 판정 기준이다. 규칙을 바꾸는 것은 domainAgent 하나뿐이다."
      path={[{ label: "Governance" }, { label: "데이터 정책" }]}
    >
      <Card>
        <CardHeader>
          <CardTitle>정책 목록</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="overflow-hidden rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/70 hover:bg-muted/70">
                  <TableHead>정책</TableHead>
                  <TableHead>이름</TableHead>
                  <TableHead>대상 등급</TableHead>
                  <TableHead>적용 범위</TableHead>
                  <TableHead>담당</TableHead>
                  <TableHead>상태</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {POLICIES.map((policy) => (
                  <TableRow key={policy.id}>
                    <TableCell className="font-mono text-xs">{policy.id}</TableCell>
                    <TableCell>{policy.name}</TableCell>
                    <TableCell>
                      <ClassificationBadge value={policy.classification} />
                    </TableCell>
                    <TableCell>{policy.scope}</TableCell>
                    <TableCell>{policy.owner}</TableCell>
                    <TableCell>
                      <StatusBadge tone={policy.status.tone}>{policy.status.label}</StatusBadge>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>
    </ListPageContainer>
  );
}
