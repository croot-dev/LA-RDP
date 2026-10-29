"use client";

import { useQuery } from "@tanstack/react-query";
import { NetworkIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useConfirm } from "@/hooks/use-confirm";
import type { RuleStatus } from "@/lib/api/rules";
import { getDomainLabel } from "@/lib/domains";
import { formatWhen } from "@/lib/format";
import { domainsQueryOptions } from "@/lib/queries/domains";
import { ruleQueryOptions, useRuleActions } from "@/lib/queries/rules";
import { typography } from "@/lib/ui-presets";
import { RuleEvidence, RuleHistory } from "./rule-records";
import { Retry, RuleBadge } from "./rule-ui";

// `CANDIDATE` 의 승인·반려는 후보 관리 화면의 역할이라 미포함.
const actions: Partial<Record<RuleStatus, { label: string; status: RuleStatus }[]>> = {
  ACTIVE: [{ label: "비활성화", status: "INACTIVE" }],
  INACTIVE: [{ label: "활성화", status: "ACTIVE" }],
  REJECTED: [{ label: "재승인", status: "ACTIVE" }],
};

export function RuleDetail({ id, onClose }: { id: number; onClose: () => void }) {
  const router = useRouter();
  const query = useQuery(ruleQueryOptions(id));
  // 목록이 이미 받아 둔 코드표를 같은 키로 함께 쓴다.
  const domains = useQuery(domainsQueryOptions);
  const { change, remove } = useRuleActions();
  const [action, setAction] = useState<{ label: string; status: RuleStatus } | null>(null);
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [tab, setTab] = useState("details");
  const confirm = useConfirm();
  const { toast } = useToast();
  const data = query.data;
  const busy = change.isPending || remove.isPending;
  const required = action?.status === "REJECTED" || action?.status === "INACTIVE";
  const close = async () => {
    if (
      comment.trim() &&
      !(await confirm({ title: "작성 중인 의견을 버리시겠습니까?", confirmLabel: "닫기" }))
    )
      return;
    onClose();
  };
  const submit = async () => {
    if (!action || (required && !comment.trim())) return;
    setError("");
    try {
      await change.mutateAsync({ id, status: action.status, comment: comment.trim() });
      setAction(null);
      setComment("");
      toast({ type: "success", title: "규칙 상태를 변경했습니다." });
    } catch (e) {
      setError(e instanceof Error ? e.message : "상태를 변경하지 못했습니다.");
    }
  };
  const destroy = async () => {
    if (
      !data ||
      !(await confirm({
        title: "규칙을 삭제하시겠습니까?",
        description: `“${data.rule_nm}”과 연결된 발견 근거가 함께 삭제되며 복구할 수 없습니다.`,
        confirmLabel: "삭제",
        tone: "destructive",
      }))
    )
      return;
    try {
      await remove.mutateAsync(id);
      toast({ type: "success", title: "규칙을 삭제했습니다." });
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "삭제하지 못했습니다.");
    }
  };
  return (
    <DetailPageContainer
      open
      onClose={() => void close()}
      title="규칙 상세"
      busy={busy}
      footerStart={
        data && !action ? (
          <div>
            <Button
              variant="ghost"
              className="text-destructive"
              disabled={data.status === "ACTIVE"}
              onClick={() => void destroy()}
            >
              삭제
            </Button>
            {data.status === "ACTIVE" && (
              <p className="text-muted-foreground text-xs">
                활성 규칙은 비활성화 후 삭제할 수 있습니다.
              </p>
            )}
          </div>
        ) : undefined
      }
      footer={
        <>
          {data && !query.isError && data.status !== "CANDIDATE" && (
            <Button
              type="button"
              variant="outline"
              disabled={busy || action !== null}
              onClick={() => {
                router.push(`/governance/relations?focus=${encodeURIComponent(`rule:${id}`)}`);
                onClose();
              }}
            >
              <NetworkIcon className="size-4" />
              관계 보기
            </Button>
          )}
          {data &&
            !query.isError &&
            (action ? (
              <Button
                disabled={busy || (required && !comment.trim())}
                onClick={() => void submit()}
              >
                {busy ? "처리 중…" : `${action.label} 확정`}
              </Button>
            ) : (
              (actions[data.status] ?? []).map((item) => (
                <Button
                  key={item.status}
                  variant={item.status === "ACTIVE" ? "default" : "outline"}
                  onClick={() => {
                    setTab("details");
                    setAction(item);
                    setError("");
                  }}
                >
                  {item.label}
                </Button>
              ))
            ))}
          {/* 닫기·취소가 마지막인 이유는 진행 동작이 먼저 읽혀야 하기 때문. 되돌리는
              동작은 오른쪽 끝에 둔다 */}
          <Button
            variant="outline"
            onClick={() => {
              if (action) {
                setAction(null);
                setComment("");
                setError("");
              } else void close();
            }}
          >
            {action ? "취소" : "닫기"}
          </Button>
        </>
      }
    >
      {query.isPending ? (
        <Skeleton className="h-56" />
      ) : query.isError ? (
        <Retry error={query.error} retry={() => void query.refetch()} />
      ) : (
        data && (
          <Tabs value={tab} onValueChange={setTab} className="gap-5">
            <TabsList aria-label="규칙 상세 탭">
              <TabsTrigger value="details">상세 정보</TabsTrigger>
              <TabsTrigger value="history" disabled={!!action || busy}>
                변경 이력
              </TabsTrigger>
            </TabsList>
            <TabsContent value="details" className="space-y-6">
              <section className="space-y-4" aria-label="기본 정보">
                <h3 className={typography.cardTitle}>기본 정보</h3>
                <section className="space-y-2" aria-label="규칙 및 설명">
                  <h3 className={`${typography.sectionTitle} break-words [overflow-wrap:anywhere]`}>
                    {data.rule_nm}
                  </h3>
                  <p
                    className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
                  >
                    {data.description?.trim() ? data.description : "등록된 설명이 없습니다."}
                  </p>
                </section>
                <dl className="bg-muted/40 grid gap-x-8 gap-y-3 rounded-lg border p-4 sm:grid-cols-[auto_1fr_auto_1fr]">
                  <dt className={typography.dataLabel}>Domain</dt>
                  <dd className={typography.body}>
                    {getDomainLabel(domains.data, data.domain_cd)}
                  </dd>
                  <dt className={typography.dataLabel}>상태</dt>
                  <dd>
                    <RuleBadge status={data.status} />
                  </dd>
                  <dt className={typography.dataLabel}>정책 분류</dt>
                  <dd className={typography.body}>{data.rule_policy}</dd>
                  <dt className={typography.dataLabel}>유형</dt>
                  <dd className={typography.body}>{data.rule_type}</dd>
                  <dt className={typography.dataLabel}>대상 용어</dt>
                  <dd className={`${typography.body} break-words [overflow-wrap:anywhere]`}>
                    {data.term_nm} (#{data.term_id})
                  </dd>
                  <dt className={typography.dataLabel}>출처</dt>
                  <dd className={typography.body}>{data.origin}</dd>
                  <dt className={typography.dataLabel}>수정자</dt>
                  <dd className={typography.body}>{data.updated_by}</dd>
                  <dt className={typography.dataLabel}>수정일</dt>
                  <dd className={`${typography.body}`}>{formatWhen(data.updated_at)}</dd>
                </dl>
              </section>

              <section className="space-y-2" aria-label="검사식">
                <div className="flex items-center justify-between">
                  <h3 className={typography.cardTitle}>검사식</h3>
                  {data.pattern && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        void navigator.clipboard.writeText(data.pattern!).then(
                          () => setCopied(true),
                          () => setError("검사식을 복사하지 못했습니다."),
                        );
                      }}
                    >
                      {copied ? "복사됨" : "복사"}
                    </Button>
                  )}
                </div>
                {/* 검사식의 문법은 rule_type 이 정한다. 화면이 해석하지 않고 그대로 보인다 */}
                {data.pattern ? (
                  <pre
                    className={`${typography.mono} bg-muted/40 max-h-48 overflow-auto whitespace-pre-wrap break-all rounded-lg border p-4`}
                  >
                    {data.pattern}
                  </pre>
                ) : (
                  <p className="text-muted-foreground rounded-lg border p-4 text-sm">검사식 없음</p>
                )}
              </section>

              <RuleEvidence id={id} />

              <section className="space-y-2" aria-label="검토 정보">
                <h3 className={typography.cardTitle}>검토 정보</h3>
                {data.review_comment?.trim() || data.reviewed_by || data.reviewed_at ? (
                  <dl className="bg-muted/40 grid gap-x-4 gap-y-3 rounded-lg border p-4 sm:grid-cols-[auto_minmax(0,1fr)]">
                    <dt className={typography.dataLabel}>검토자</dt>
                    <dd className={typography.body}>{data.reviewed_by || "미기록"}</dd>
                    <dt className={typography.dataLabel}>검토일</dt>
                    <dd className={typography.body}>
                      {formatWhen(data.reviewed_at, { fallback: "미기록" })}
                    </dd>
                    <dt className={typography.dataLabel}>검토 의견</dt>
                    <dd
                      className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
                    >
                      {data.review_comment?.trim()
                        ? data.review_comment
                        : "등록된 검토 의견이 없습니다."}
                    </dd>
                    <dt className={typography.dataLabel}>출처 참조</dt>
                    <dd className={`${typography.body} break-all`}>
                      {data.source_ref || "미기록"}
                    </dd>
                  </dl>
                ) : (
                  <p className="text-muted-foreground rounded-lg border p-4 text-sm">
                    등록된 검토 정보가 없습니다.
                  </p>
                )}
              </section>

              {action && (
                <section className="space-y-2" aria-label="상태 변경">
                  <h3 className={typography.cardTitle}>{action.label}</h3>
                  <div className="bg-muted/40 space-y-2 rounded-lg border p-4">
                    <Label htmlFor="rule-comment">검토 의견 {required ? "(필수)" : "(선택)"}</Label>
                    <Textarea
                      id="rule-comment"
                      autoFocus
                      value={comment}
                      onChange={(e) => setComment(e.target.value)}
                      required={required}
                      placeholder={required ? "사유를 입력하세요." : "검토 의견을 입력하세요."}
                    />
                  </div>
                </section>
              )}
            </TabsContent>
            <TabsContent value="history">
              <RuleHistory ruleId={id} />
            </TabsContent>
          </Tabs>
        )
      )}
      {error && (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
    </DetailPageContainer>
  );
}
