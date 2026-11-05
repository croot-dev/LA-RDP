import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

import { formatCount } from "../_lib/format";

/** 정책 검토와 판정 대기 현황. */
export interface GovernanceSnapshot {
  candidatesPending: number;
  openConflicts: number;
  /** 현재 정책에 아직 반영되지 않은 변경 건수 */
  pendingChanges: number;
  policyVersion: string;
}

/** {@link GovernanceOverview} 의 props. */
export interface GovernanceOverviewProps {
  governance: GovernanceSnapshot;
  className?: string;
}

/** 후보 개념 · 열린 충돌 검토 대기와 정책 최신성. */
export function GovernanceOverview({ governance, className }: GovernanceOverviewProps) {
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle className="text-lg">Governance 요약</CardTitle>
        <CardDescription>정책 검토와 판정 상태입니다.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3.5">
        <ReviewBox
          label="후보 개념 검토 대기"
          count={governance.candidatesPending}
          href="/governance/candidates"
        />
        {/* 충돌 검토 화면 미구현. 이동 경로가 생기면 href 지정. */}
        <ReviewBox label="열린 충돌 (사람 판단 필요)" count={governance.openConflicts} />
        <div className="flex items-center justify-between gap-3 pt-1">
          <span className="text-muted-foreground text-xs">
            정책 최신성 · 미처리 변경 {formatCount(governance.pendingChanges)}건
          </span>
          <Badge variant="secondary">{governance.policyVersion}</Badge>
        </div>
      </CardContent>
    </Card>
  );
}

/** 검토 대기 건수 한 칸. `href` 미지정 시 검토 버튼 비활성. */
function ReviewBox({ label, count, href }: { label: string; count: number; href?: string }) {
  return (
    <div className="bg-muted flex items-center justify-between gap-3 rounded-lg p-4">
      <div className="min-w-0">
        <p className="text-muted-foreground text-xs">{label}</p>
        <p className="mt-1 text-xl font-semibold tabular-nums">{formatCount(count)}건</p>
      </div>
      {href ? (
        <Button variant="outline" size="sm" asChild>
          <Link href={href}>검토</Link>
        </Button>
      ) : (
        <Button variant="outline" size="sm" disabled>
          검토
        </Button>
      )}
    </div>
  );
}
