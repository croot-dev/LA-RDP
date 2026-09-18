"use client";

import { HardDriveDownload, Plus } from "lucide-react";
import { useState } from "react";

import { ConnectionInfo } from "@/components/ardp/connection-info";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { ConnectionRow } from "@/lib/api/connections";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { cn } from "@/lib/utils";

import { ConnectionAddDialog } from "./connection-add-dialog";

/**
 * Job 생성 2단계. 산출물을 저장할 Connection 지정.
 *
 * @remarks
 * 접속 정보를 여기서 입력받지 않고 등록된 Connection 하나를 고른다. 연결 확인은 추가
 * 대화상자가 하므로 이 화면에는 결과만 표시.
 */
export function DestinationStep({
  destination,
  onChange,
  onBack,
  onNext,
}: {
  destination: ConnectionRow | null;
  onChange: (connection: ConnectionRow) => void;
  onBack: () => void;
  onNext: () => void;
}) {
  const [adding, setAdding] = useState(false);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (destination) onNext();
  }

  return (
    <>
      <form className="space-y-6" onSubmit={submit}>
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <Card>
            <CardContent className="space-y-4 p-6">
              <header className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-sm font-semibold">
                    <span className="text-status-error">*</span> Destination 설정
                  </h2>
                  <p className="text-muted-foreground mt-1 text-xs">
                    산출물을 저장할 Connection 을 지정합니다. 추가할 때 연결을 확인합니다.
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="shrink-0"
                  onClick={() => setAdding(true)}
                >
                  <Plus className="size-4" />
                  {destination ? "변경" : "추가"}
                </Button>
              </header>

              {destination ? (
                <ConnectionInfo
                  connection={destination}
                  badge={<StatusBadge tone="success">연결 확인 완료</StatusBadge>}
                  jsonClassName="max-h-56"
                />
              ) : (
                <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-6 py-12 text-center">
                  <HardDriveDownload
                    className="text-muted-foreground/40 size-10"
                    strokeWidth={1.5}
                  />
                  <div className="space-y-1">
                    <p className="text-sm font-medium">지정된 Destination 이 없습니다</p>
                    <p className="text-muted-foreground text-sm">
                      산출물을 저장할 Connection 을 추가해 주세요.
                    </p>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardContent className="space-y-4 p-6">
              <div>
                <h2 className="text-sm font-semibold">패키징 옵션</h2>
                <p className="text-muted-foreground mt-1 text-xs">
                  기본값이 적용되며 변경할 수 없습니다.
                </p>
              </div>
              <div className="space-y-5">
                <ReadonlyOption
                  checked={false}
                  label="원본파일 포함"
                  description="수집 원본을 산출물에 포함"
                />
                <ReadonlyOption checked label="압축" description="산출물을 tar 패키지로 압축" />
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="flex justify-end gap-3">
          <Button type="button" variant="outline" onClick={onBack}>
            이전
          </Button>
          <Button type="submit" disabled={!destination}>
            다음
          </Button>
        </div>
      </form>

      {/* form 밖에 둔다. 안에 있으면 대화상자의 submit 이 바깥 form 까지 전파. */}
      <ConnectionAddDialog
        direction="destination"
        open={adding}
        onOpenChange={setAdding}
        onAdd={onChange}
        title={destination ? "Destination 변경" : "Destination 추가"}
        description="산출물을 저장할 Connection 을 선택해 주세요."
      />
    </>
  );
}

function ReadonlyOption({
  checked,
  label,
  description,
}: {
  checked: boolean;
  label: string;
  description: string;
}) {
  return (
    <div className="flex items-center gap-3" aria-disabled="true">
      <span
        role="switch"
        aria-checked={checked}
        aria-readonly="true"
        className={cn(
          "relative h-6 w-11 shrink-0 rounded-full",
          checked ? "bg-primary" : "bg-muted",
        )}
      >
        <span
          className={cn(
            "bg-card absolute top-1 size-4 rounded-full shadow-sm",
            checked ? "left-6" : "left-1",
          )}
        />
      </span>
      <span>
        <span className="block text-sm font-medium">{label}</span>
        <span className="text-muted-foreground block text-xs">{description}</span>
      </span>
    </div>
  );
}
