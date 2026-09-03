/* eslint-disable @typescript-eslint/no-explicit-any */

import { CheckCircle2, TriangleAlert } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

import { JobStepOutputs } from "./job-step-outputs";
import {
  ExtractResources,
  PackageResources,
  RelationResources,
  SemanticResources,
} from "./job-step-resource-cards";

function CollectResources({ connections }: { connections: any[] }) {
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between space-y-0">
        <CardTitle>Connections</CardTitle>
        <span className="text-muted-foreground text-xs">
          {connections.length} Connections · {connections.length + 1} Sources
        </span>
      </CardHeader>
      <CardContent className="space-y-3">
        {connections.map((connection) => (
          <div
            key={connection.name}
            className="grid gap-3 rounded-lg border p-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center"
          >
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="text-status-success size-4" />
                <strong className="text-sm">{connection.name}</strong>
                <Badge variant="outline">{connection.type}</Badge>
              </div>
              <p className="text-muted-foreground mt-1 truncate pl-6 text-xs">
                {connection.target}
              </p>
            </div>
            <div className="flex gap-5 text-right text-xs">
              <span>
                <b className="block text-sm">{connection.total}</b>대상
              </span>
              <span className="text-status-success">
                <b className="block text-sm">{connection.success}</b>수집
              </span>
              <span className={connection.failed ? "text-status-error" : "text-muted-foreground"}>
                <b className="block text-sm">{connection.failed}</b>실패
              </span>
              <span className="text-muted-foreground">
                <b className="block text-sm">{connection.excluded}</b>제외
              </span>
            </div>
          </div>
        ))}
        <div className="bg-status-error-subtle text-status-error flex items-center gap-2 rounded-md px-3 py-2 text-xs">
          <TriangleAlert className="size-4" />
          상담 NAS에서 2개 파일을 수집하지 못했습니다.
        </div>
      </CardContent>
    </Card>
  );
}

function StepSpecificResources({
  stepId,
  connections,
}: {
  stepId: string;
  connections: any[];
}) {
  switch (stepId) {
    case "collect":
      return <CollectResources connections={connections} />;
    case "extract":
      return <ExtractResources />;
    case "semantic":
      return <SemanticResources />;
    case "relation":
      return <RelationResources />;
    case "package":
      return <PackageResources />;
    default:
      return null;
  }
}

export function JobResources({
  connections,
  jobId,
  stepId,
}: {
  connections: any[];
  jobId: string;
  stepId: string;
}) {
  const stepResources = (
    <StepSpecificResources stepId={stepId} connections={connections} />
  );

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,2fr)_minmax(340px,1fr)]">
      {stepResources}
      <JobStepOutputs key={stepId} jobId={jobId} stepId={stepId} />
    </div>
  );
}
