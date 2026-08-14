import {
  AlertTriangle,
  Check,
  ChevronRight,
  CircleDashed,
  Play,
  RotateCcw,
  Search,
  X,
} from "lucide-react";

import { ArdpShell } from "@/components/ardp/ardp-shell";
import { StatusBadge } from "@/components/ardp/status-badge";
import { StepProgress } from "@/components/ardp/step-progress";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

const steps = [
  { id: "collect", label: "수집", description: "24 파일", state: "completed" },
  { id: "extract", label: "추출", description: "24 파일", state: "completed" },
  {
    id: "semantic",
    label: "의미분석",
    description: "18 / 24",
    state: "current",
  },
  {
    id: "relation",
    label: "관계분석",
    description: "선행 단계 대기",
    state: "waiting",
  },
  { id: "package", label: "패키징", description: "대기", state: "waiting" },
] as const;

export default function DesignSystemPage() {
  return (
    <ArdpShell activePath="/jobs/new">
      <div className="ardp-page-container space-y-6">
        <section className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="mb-2 flex items-center gap-2 text-xs text-muted-foreground">
              <span>Job</span>
              <ChevronRight className="size-3.5" />
              <span>JOB-2026-0812</span>
            </div>
            <div className="flex items-center gap-3">
              <h1 className="text-[1.6875rem] font-semibold tracking-[-0.02em]">
                고객 상담 데이터 분석
              </h1>
              <StatusBadge tone="running">진행 중</StatusBadge>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              현재 Run의 처리 상태와 Step별 산출물을 확인합니다.
            </p>
          </div>
          <div className="flex gap-2">
            <Button variant="outline">
              <RotateCcw className="size-4" />
              재실행
            </Button>
            <Button>
              <Play className="size-4" />
              실행
            </Button>
          </div>
        </section>

        <Tabs defaultValue="status">
          <TabsList className="h-10 w-full justify-start rounded-none border-b bg-transparent p-0">
            <TabsTrigger
              value="status"
              className="h-10 rounded-none border-b-2 border-transparent px-5 data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:shadow-none"
            >
              실행 현황
            </TabsTrigger>
            <TabsTrigger
              value="analyze"
              className="h-10 rounded-none border-b-2 border-transparent px-5 data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:shadow-none"
            >
              Analyze
            </TabsTrigger>
            <TabsTrigger
              value="review"
              className="h-10 rounded-none border-b-2 border-transparent px-5 data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:shadow-none"
            >
              Review
              <Badge variant="secondary" className="ml-1.5 h-5 px-1.5 text-[0.625rem]">
                3
              </Badge>
            </TabsTrigger>
            <TabsTrigger
              value="output"
              className="h-10 rounded-none border-b-2 border-transparent px-5 data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:shadow-none"
            >
              Output
            </TabsTrigger>
          </TabsList>
        </Tabs>

        <Card>
          <CardContent className="px-8 py-7">
            <StepProgress steps={[...steps]} />
          </CardContent>
        </Card>

        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_27rem]">
          <div className="space-y-5">
            <Card>
              <CardHeader className="flex-row items-start justify-between space-y-0">
                <div>
                  <CardTitle>의미분석</CardTitle>
                  <CardDescription className="mt-1">
                    요약·키워드·엔티티·표준화 결과를 생성하고 있습니다.
                  </CardDescription>
                </div>
                <StatusBadge tone="running">진행 중</StatusBadge>
              </CardHeader>
              <CardContent className="space-y-5">
                <div className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border lg:grid-cols-4">
                  {[
                    ["대상", "24 파일"],
                    ["완료", "18 파일"],
                    ["검토 후보", "3건"],
                    ["표준화", "137개"],
                  ].map(([label, value]) => (
                    <div key={label} className="bg-card px-5 py-4">
                      <p className="ardp-data-label">{label}</p>
                      <p className="mt-1 text-xl font-semibold">{value}</p>
                    </div>
                  ))}
                </div>

                <div>
                  <div className="mb-2 flex justify-between text-xs">
                    <span className="font-medium">전체 진행률</span>
                    <span className="text-muted-foreground">75%</span>
                  </div>
                  <Progress value={75} className="h-1.5" />
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <CardTitle>Step 산출물</CardTitle>
                    <CardDescription className="mt-1">
                      완료된 파일만 미리보기 또는 다운로드할 수 있습니다.
                    </CardDescription>
                  </div>
                  <div className="relative w-64">
                    <Search className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
                    <Input className="pl-9" placeholder="산출물 검색" />
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                <div className="overflow-hidden rounded-lg border">
                  <Table>
                    <TableHeader>
                      <TableRow className="bg-muted/70 hover:bg-muted/70">
                        <TableHead>파일명</TableHead>
                        <TableHead>형식</TableHead>
                        <TableHead>생성 시각</TableHead>
                        <TableHead className="text-right">상태</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {[
                        ["curated_data.md", "Markdown", "14:32:18"],
                        ["metadata.json", "JSON", "14:32:19"],
                        ["lineage.json", "JSON", "14:32:21"],
                      ].map(([name, type, time]) => (
                        <TableRow key={name}>
                          <TableCell className="font-medium text-primary">{name}</TableCell>
                          <TableCell className="text-muted-foreground">{type}</TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {time}
                          </TableCell>
                          <TableCell className="text-right">
                            <StatusBadge tone="success">생성 완료</StatusBadge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="space-y-5">
            <Card>
              <CardHeader>
                <CardTitle>상태 토큰</CardTitle>
                <CardDescription>
                  색만으로 구분하지 않고 라벨과 아이콘을 함께 사용합니다.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                <StatusBadge tone="success">완료</StatusBadge>
                <StatusBadge tone="running">진행 중</StatusBadge>
                <StatusBadge tone="review">검토 필요</StatusBadge>
                <StatusBadge tone="error">실패</StatusBadge>
                <StatusBadge tone="waiting">대기</StatusBadge>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>액션 우선순위</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <Button className="w-full">
                  <Check className="size-4" />
                  기본 액션
                </Button>
                <Button variant="outline" className="w-full">
                  <CircleDashed className="size-4" />
                  보조 액션
                </Button>
                <Button variant="destructive" className="w-full">
                  <X className="size-4" />
                  위험 액션
                </Button>
              </CardContent>
            </Card>

            <Card className="border-status-review-border bg-status-review-subtle">
              <CardHeader>
                <div className="flex items-start gap-3">
                  <span className="grid size-8 shrink-0 place-items-center rounded-full bg-status-review/10 text-status-review">
                    <AlertTriangle className="size-4" />
                  </span>
                  <div>
                    <CardTitle className="text-status-review">Governance 후보 3건</CardTitle>
                    <CardDescription className="mt-1 text-status-review/80">
                      검토는 파이프라인 진행을 차단하지 않습니다.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent>
                <Separator className="mb-4 bg-status-review-border" />
                <Button
                  variant="outline"
                  className="w-full border-status-review-border bg-card text-status-review hover:bg-card/70"
                >
                  Review 탭에서 확인
                </Button>
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </ArdpShell>
  );
}
