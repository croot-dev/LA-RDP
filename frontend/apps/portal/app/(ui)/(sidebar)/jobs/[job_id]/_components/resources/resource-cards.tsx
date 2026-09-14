import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

function ResourcePlaceholder({ title }: { title: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="text-muted-foreground flex min-h-48 items-center justify-center rounded-lg border border-dashed text-sm">
          STEP 전용 정보를 추가할 영역입니다.
        </div>
      </CardContent>
    </Card>
  );
}

export function ExtractResources() {
  return <ResourcePlaceholder title="추출 정보" />;
}

export function SemanticResources() {
  return <ResourcePlaceholder title="의미분석 정보" />;
}

export function RelationResources() {
  return <ResourcePlaceholder title="관계분석 정보" />;
}

export function PackageResources() {
  return <ResourcePlaceholder title="패키징 정보" />;
}
