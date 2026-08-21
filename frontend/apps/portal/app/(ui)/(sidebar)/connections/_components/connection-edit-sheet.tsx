"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { updateConnection, type ConnectionRow, type ConnectionType } from "@/lib/api/connections";

import { TYPE_GROUPS, TYPE_LABEL } from "./connection-ui";

const PATH_PLACEHOLDER: Record<ConnectionType, string> = {
  postgresql: "예: sales",
  oracle: "예: CONTRACT",
  mysql: "예: access",
  ftp: "예: /audit/2026",
  s3: "예: ardp-archive/consulting",
};

const PATH_LABEL: Record<ConnectionType, string> = {
  postgresql: "데이터베이스",
  oracle: "서비스명",
  mysql: "데이터베이스",
  ftp: "시작 경로",
  s3: "버킷 · 프리픽스",
};

/** 표에서 행을 고르면 열리는 수정 서랍. `row` 가 `null` 이면 닫힌다. */
export function ConnectionEditSheet({
  row,
  onClose,
  onSaved,
}: {
  row: ConnectionRow | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState("");
  const [type, setType] = useState<ConnectionType>("postgresql");
  const [host, setHost] = useState("");
  const [port, setPort] = useState("");
  const [username, setUsername] = useState("");
  const [defaultPath, setDefaultPath] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!row) return;
    setName(row.connection_name);
    setType(row.connection_type);
    setHost(row.host);
    setPort(row.port === null ? "" : String(row.port));
    setUsername(row.username);
    setDefaultPath(row.default_path);
    setError("");
  }, [row]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!row) return;

    setBusy(true);
    setError("");
    try {
      await updateConnection(row.connection_id, {
        connection_name: name,
        connection_type: type,
        host,
        // 비워 두면 「포트를 쓰지 않는다」는 뜻이다. 0 으로 보내면 유효한 포트가 된다.
        port: port.trim() === "" ? null : Number(port),
        username,
        default_path: defaultPath,
        // config 는 유형마다 모양이 달라 이 폼에서 다루지 않는다. 서버 값을 그대로 넘긴다.
        config: row.config,
      });
      onSaved();
      onClose();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet
      open={row !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <SheetContent className="w-full sm:max-w-md">
        <form onSubmit={(event) => void submit(event)} className="flex h-full flex-col">
          <SheetHeader>
            <SheetTitle>Connection 수정</SheetTitle>
            <SheetDescription>
              접속 지점을 바꾸면 상태가 «미확인»으로 돌아갑니다. 바뀐 주소는 다시 확인해야 합니다.
            </SheetDescription>
          </SheetHeader>

          <div className="flex-1 space-y-4 overflow-y-auto px-4">
            <div className="space-y-1.5">
              <Label htmlFor="connection-name">Connection 명</Label>
              <Input
                id="connection-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="connection-type">유형</Label>
              <Select value={type} onValueChange={(value) => setType(value as ConnectionType)}>
                <SelectTrigger id="connection-type" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {TYPE_GROUPS.map((group) => (
                    <SelectGroup key={group.key}>
                      <SelectLabel>{group.label}</SelectLabel>
                      {group.types.map((value) => (
                        <SelectItem key={value} value={value}>
                          {TYPE_LABEL[value]}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="flex gap-3">
              <div className="flex-1 space-y-1.5">
                <Label htmlFor="connection-host">호스트</Label>
                <Input
                  id="connection-host"
                  value={host}
                  onChange={(event) => setHost(event.target.value)}
                  className="font-mono text-xs"
                  required
                />
              </div>
              <div className="w-28 space-y-1.5">
                <Label htmlFor="connection-port">포트</Label>
                <Input
                  id="connection-port"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  max={65535}
                  value={port}
                  onChange={(event) => setPort(event.target.value)}
                  className="font-mono text-xs"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="connection-username">사용자</Label>
              <Input
                id="connection-username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                className="font-mono text-xs"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="connection-path">{PATH_LABEL[type]}</Label>
              <Input
                id="connection-path"
                value={defaultPath}
                onChange={(event) => setDefaultPath(event.target.value)}
                placeholder={PATH_PLACEHOLDER[type]}
                className="font-mono text-xs"
              />
            </div>

            {error ? (
              <p role="alert" className="text-status-error text-sm">
                {error}
              </p>
            ) : null}
          </div>

          <SheetFooter>
            <Button type="submit" disabled={busy}>
              {busy ? "저장 중…" : "저장"}
            </Button>
            <Button type="button" variant="outline" onClick={onClose}>
              취소
            </Button>
          </SheetFooter>
        </form>
      </SheetContent>
    </Sheet>
  );
}
