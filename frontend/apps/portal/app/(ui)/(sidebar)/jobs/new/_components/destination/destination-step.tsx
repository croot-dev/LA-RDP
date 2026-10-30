"use client";

import { HardDriveDownload, Plus } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import type { ConnectionRow } from "@/lib/api/connections";

import { ConnectionAddDialog } from "../connection-add-dialog";
import { ConnectionSummary } from "../connection-summary";
import { WizardEmptyState, WizardFooter, WizardPanel, WizardSection } from "../wizard-section";

/** 산출물을 저장할 Connection을 선택하고 패키징 기본값을 확인한다. */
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
      <form className="space-y-4" onSubmit={submit} aria-label="Destination 설정">
        <WizardPanel>
          <WizardSection
            title="Destination 설정"
            description="산출물을 저장할 Connection을 선택합니다."
            required
            action={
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
            }
          >
            {destination ? (
              <ConnectionSummary
                name={destination.name}
                connectionType={destination.connection_type}
                config={destination.config}
              />
            ) : (
              <WizardEmptyState
                icon={<HardDriveDownload className="size-7" strokeWidth={1.5} />}
                title="지정된 Destination이 없습니다"
                description="산출물을 저장할 Connection을 추가해 주세요."
              />
            )}
          </WizardSection>

          <WizardSection title="패키징 옵션" description="기본값으로 적용되는 산출물 구성입니다.">
            <div className="flex flex-wrap items-center gap-x-8 gap-y-4">
              <div className="flex items-center gap-2.5">
                <Switch id="destination-include-original" checked={false} disabled />
                <Label htmlFor="destination-include-original">원본파일 포함</Label>
              </div>
              <div className="flex items-center gap-2.5">
                <Switch id="destination-compress" checked disabled />
                <Label htmlFor="destination-compress">압축</Label>
              </div>
              <dl className="flex items-center gap-3 text-sm">
                <dt className="text-muted-foreground">압축 형식</dt>
                <dd className="font-mono text-xs">tar.gz</dd>
              </dl>
            </div>
          </WizardSection>
        </WizardPanel>

        <WizardFooter onBack={onBack} submitDisabled={!destination} />
      </form>

      {/* 내부 대화상자의 submit이 바깥 form으로 전파되지 않도록 form 밖에 둔다. */}
      <ConnectionAddDialog
        direction="destination"
        open={adding}
        onOpenChange={setAdding}
        onAdd={onChange}
        title={destination ? "Destination 변경" : "Destination 추가"}
        description="산출물을 저장할 Connection을 선택해 주세요."
      />
    </>
  );
}
