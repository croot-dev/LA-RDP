import { StatusBadge } from "@/components/ardp/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { JobScan, JobScanHeadline } from "@/lib/api/job-list";

/** {@link JobScanSummary} 의 props. */
export interface JobScanSummaryProps {
  /** 목록 summary 의 스캔 현황. 접힌 카드도 이것만으로 그려진다 */
  headline: JobScanHeadline;
  /** 펼친 카드에만 전달. Connection 내역과 파일 유형 분포 추가 */
  scan?: JobScan;
  /** 펼쳤고 상세가 아직 오는 중인가. 타일이 들어올 자리를 미리 잡아 둔다 */
  pending?: boolean;
}

/**
 * 스캔 중 카드의 본문. 접힘·펼침을 같은 영역의 정보 범위 차이로 표현.
 *
 * @remarks
 * 진행률 미사용. 전체 대상 수를 모르는 단계라 분모가 없고, 임의의 퍼센트는 남은 시간에
 * 대한 오해를 부른다. 발견 수와 경과 시간으로 진행 중임을 표시.
 *
 * 머리줄과 진행 막대는 양쪽 공통. 상세가 도착하면 그 사이에 타일이 끼어들 뿐 이미 있던
 * 요소가 다시 그려지지 않는다.
 */
export function JobScanSummary({ headline, scan, pending = false }: JobScanSummaryProps) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex flex-wrap items-baseline gap-2 text-sm">
          <span className="text-muted-foreground">발견</span>
          <span className="text-xl font-semibold tabular-nums">
            {headline.discovered.toLocaleString()}
          </span>
          <span className="text-muted-foreground text-xs">
            경과 {headline.elapsed_minutes}분
          </span>
        </p>
        {scan?.healthy ? <StatusBadge tone="running">정상 진행 중</StatusBadge> : null}
      </div>

      {!scan && pending ? (
        // 타일이 들어올 자리. 도착한 뒤에 높이가 늘어나면 아래 막대가 밀린다.
        <div className="grid gap-3 md:grid-cols-3">
          {Array.from({ length: 3 }, (_, index) => (
            <div key={index} className="bg-card space-y-2 rounded-md border p-3">
              <Skeleton className="h-2.5 w-16" />
              <Skeleton className="h-6 w-24" />
            </div>
          ))}
        </div>
      ) : null}

      {scan ? (
        <div className="grid gap-3 md:grid-cols-3">
          <Tile label="CONNECTION">
            <p className="flex flex-wrap items-center gap-2">
              <span className="text-xl font-semibold">{scan.connections.total}</span>
              <span className="text-muted-foreground text-xs">개</span>
              <StatusBadge tone="success">완료 {scan.connections.done}</StatusBadge>
              <StatusBadge tone="running">진행 {scan.connections.running}</StatusBadge>
            </p>
          </Tile>

          <Tile label="발견 파일">
            <p className="flex items-baseline gap-1">
              <span className="text-xl font-semibold">{scan.discovered.toLocaleString()}</span>
              <span className="text-muted-foreground text-[0.625rem]">FILE</span>
            </p>
            <p className="text-muted-foreground mt-1 text-xs">탐색 중 계속 증가합니다</p>
          </Tile>

          <Tile label="파일 유형">
            <div className="flex flex-wrap items-center gap-1.5">
              {scan.file_types.map((type) => (
                <span
                  key={type.ext}
                  className="bg-card flex items-baseline gap-1.5 rounded border px-2 py-1"
                >
                  <span className="text-[0.625rem] font-semibold">{type.ext}</span>
                  <span className="text-xs tabular-nums">{type.count.toLocaleString()}</span>
                </span>
              ))}
              {scan.more_types > 0 ? (
                <span className="bg-secondary rounded px-2 py-1 text-[0.625rem] font-semibold">
                  +{scan.more_types} 유형
                </span>
              ) : null}
            </div>
            <p className="text-muted-foreground mt-1 text-xs">
              상위 {scan.file_types.length}개 유형
            </p>
          </Tile>
        </div>
      ) : null}

      <div className="space-y-1.5">
        <div
          aria-label="대상을 탐색하는 중"
          className="bg-border h-1.5 overflow-hidden rounded-full"
        >
          <span className="ardp-scan-sweep bg-status-running block h-full w-1/3 rounded-full" />
        </div>
        {scan ? (
          <p className="text-muted-foreground text-xs">
            전체 대상 수를 확인하는 중이므로 진행률은 표시하지 않습니다.
          </p>
        ) : null}
      </div>
    </div>
  );
}

interface TileProps {
  label: string;
  children: React.ReactNode;
}

function Tile({ label, children }: TileProps) {
  return (
    <div className="bg-card rounded-md border p-3">
      <p className="text-muted-foreground text-[0.625rem] font-semibold tracking-[0.04em]">
        {label}
      </p>
      <div className="mt-1.5">{children}</div>
    </div>
  );
}
