import { StatusBadge } from "@/components/ardp/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

/*
 * 임시 — 테마 색 토큰 확인용 색상표. 대시보드 기획이 들어오면 이 파일째 교체한다.
 * 클래스명을 문자열로 적어 둔 이유는 Tailwind 가 소스를 문자열로 스캔하기 때문.
 * `bg-${name}` 처럼 조립하면 CSS 가 생성되지 않아 색이 나오지 않는다.
 */

/** 배경과 글자가 짝인 토큰. 실제 조합으로 보여야 대비를 판정할 수 있다. */
const pairs = [
  { name: "background / foreground", cls: "bg-background text-foreground", note: "페이지 바탕" },
  { name: "card / card-foreground", cls: "bg-card text-card-foreground", note: "카드 바탕" },
  { name: "popover / popover-foreground", cls: "bg-popover text-popover-foreground", note: "" },
  { name: "primary / primary-foreground", cls: "bg-primary text-primary-foreground", note: "" },
  {
    name: "secondary / secondary-foreground",
    cls: "bg-secondary text-secondary-foreground",
    note: "",
  },
  { name: "muted / muted-foreground", cls: "bg-muted text-muted-foreground", note: "" },
  { name: "accent / accent-foreground", cls: "bg-accent text-accent-foreground", note: "" },
  {
    name: "destructive / destructive-foreground",
    cls: "bg-destructive text-destructive-foreground",
    note: "위험 동작",
  },
  { name: "brand / brand-foreground", cls: "bg-brand text-brand-foreground", note: "ARDP 브랜드" },
];

/** 선과 테두리에만 쓰는 토큰. 면으로 칠하면 의미가 드러나지 않아 굵은 띠로 본다. */
const lines = [
  { name: "border", cls: "bg-border" },
  { name: "input", cls: "bg-input" },
  { name: "ring", cls: "bg-ring" },
];

const surfaces = [
  { name: "surface", cls: "bg-surface" },
  { name: "surface-raised", cls: "bg-surface-raised" },
  { name: "surface-subtle", cls: "bg-surface-subtle" },
];

const statusTones = [
  {
    tone: "success",
    label: "완료",
    solid: "bg-status-success-solid",
    text: "text-status-success",
    subtle: "bg-status-success-subtle border-status-success-border text-status-success",
  },
  {
    tone: "running",
    label: "진행 중",
    solid: "bg-status-running-solid",
    text: "text-status-running",
    subtle: "bg-status-running-subtle border-status-running-border text-status-running",
  },
  {
    tone: "review",
    label: "검토 필요",
    solid: "bg-status-review-solid",
    text: "text-status-review",
    subtle: "bg-status-review-subtle border-status-review-border text-status-review",
  },
  {
    tone: "error",
    label: "실패",
    solid: "bg-status-error-solid",
    text: "text-status-error",
    subtle: "bg-status-error-subtle border-status-error-border text-status-error",
  },
  {
    tone: "waiting",
    label: "대기",
    solid: "bg-status-waiting-solid",
    text: "text-status-waiting",
    subtle: "bg-status-waiting-subtle border-status-waiting-border text-status-waiting",
  },
] as const;

const charts = [
  { name: "chart-1", cls: "bg-chart-1" },
  { name: "chart-2", cls: "bg-chart-2" },
  { name: "chart-3", cls: "bg-chart-3" },
  { name: "chart-4", cls: "bg-chart-4" },
  { name: "chart-5", cls: "bg-chart-5" },
];

/** 사이드바는 두 테마 모두 어둡다. 자기 배경 위에 얹어야 실제로 보이는 대로 나온다. */
const sidebarTokens = [
  { name: "sidebar-primary", cls: "bg-sidebar-primary text-sidebar-primary-foreground" },
  { name: "sidebar-accent", cls: "bg-sidebar-accent text-sidebar-accent-foreground" },
  { name: "sidebar-border", cls: "bg-sidebar-border text-sidebar-foreground" },
  { name: "sidebar-ring", cls: "bg-sidebar-ring text-sidebar" },
];

export default function DashboardPage() {
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>시맨틱 색</CardTitle>
          <CardDescription>
            배경과 글자가 짝인 토큰. 조합한 상태로 두어야 대비가 충분한지 볼 수 있다.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {pairs.map((item) => (
              <div key={item.name} className={cn("rounded-lg border p-3", item.cls)}>
                <p className="text-sm font-semibold">{item.name.split(" / ")[0]}</p>
                <p className="text-xs opacity-80">
                  {item.note || `${item.name.split(" / ")[1]} 글자`}
                </p>
              </div>
            ))}
          </div>

          <div>
            <p className="ardp-data-label mb-2">선 · 테두리</p>
            <div className="space-y-2">
              {lines.map((item) => (
                <div key={item.name} className="flex items-center gap-3">
                  <span className="text-muted-foreground w-16 shrink-0 text-xs">{item.name}</span>
                  <span aria-hidden="true" className={cn("h-3 flex-1 rounded", item.cls)} />
                </div>
              ))}
            </div>
          </div>

          <div>
            <p className="ardp-data-label mb-2">surface</p>
            <div className="flex flex-wrap gap-3">
              {surfaces.map((item) => (
                <div key={item.name} className="flex items-center gap-2">
                  <span
                    aria-hidden="true"
                    className={cn("size-8 shrink-0 rounded border", item.cls)}
                  />
                  <span className="text-xs font-medium">{item.name}</span>
                </div>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>상태 색</CardTitle>
          <CardDescription>
            상태마다 네 갈래를 쓴다. 글자에는 원색, 면에는 solid, 배경과 테두리에는 subtle 과 border
            를 쓴다. solid 가 원색보다 진하면서 brand 의 채도를 넘지 않아야 한다.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/70 hover:bg-muted/70">
                  <TableHead className="w-28">상태</TableHead>
                  <TableHead>배지</TableHead>
                  <TableHead>solid — 면</TableHead>
                  <TableHead>원색 — 글자</TableHead>
                  <TableHead>subtle · border</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {statusTones.map((item) => (
                  <TableRow key={item.tone}>
                    <TableCell className="font-medium">{item.label}</TableCell>
                    <TableCell>
                      <StatusBadge tone={item.tone}>{item.label}</StatusBadge>
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <span
                          aria-hidden="true"
                          className={cn("h-6 w-16 shrink-0 rounded", item.solid)}
                        />
                        <span
                          aria-hidden="true"
                          className={cn("h-2 w-20 shrink-0 rounded-full", item.solid)}
                        />
                      </div>
                    </TableCell>
                    <TableCell>
                      <span className={cn("text-sm font-semibold", item.text)}>
                        {item.label} 텍스트
                      </span>
                    </TableCell>
                    <TableCell>
                      <span
                        className={cn(
                          "inline-flex items-center rounded border px-2 py-1 text-xs",
                          item.subtle,
                        )}
                      >
                        subtle 배경
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          <div>
            <p className="ardp-data-label mb-2">진행 막대 — solid 를 면으로 칠한 모양</p>
            <div className="space-y-3">
              {statusTones.map((item, index) => (
                <div key={item.tone} className="flex items-center gap-3">
                  <span className="w-16 shrink-0 text-xs font-medium">{item.label}</span>
                  <span className="w-10 shrink-0 text-sm font-semibold tabular-nums">
                    {[100, 62, 45, 28, 0][index]}%
                  </span>
                  <div className="bg-muted relative h-2 flex-1 overflow-hidden rounded-full">
                    <div
                      className={cn("h-full rounded-full", item.solid)}
                      style={{ width: `${[100, 62, 45, 28, 0][index]}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>차트 색</CardTitle>
          <CardDescription>
            관계 그래프와 실행 요약에 쓴다. 면으로 칠하는 색이라 상태색 solid 의 채도 기준이기도
            하다.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-4">
            {charts.map((item) => (
              <div key={item.name} className="flex items-center gap-2">
                <span aria-hidden="true" className={cn("size-8 shrink-0 rounded", item.cls)} />
                <span className="text-xs font-medium">{item.name}</span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>사이드바 색</CardTitle>
          <CardDescription>
            사이드바는 두 테마 모두 어둡다. 자기 배경 위에 얹어 실제로 보이는 대로 확인한다.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="bg-sidebar border-sidebar-border space-y-3 rounded-lg border p-4">
            <p className="text-sidebar-foreground text-xs font-medium">
              sidebar / sidebar-foreground
            </p>
            <div className="grid gap-2 sm:grid-cols-2">
              {sidebarTokens.map((item) => (
                <div key={item.name} className={cn("rounded-md px-3 py-2 text-xs", item.cls)}>
                  {item.name}
                </div>
              ))}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
