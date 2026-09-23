"use client";

import { Plus } from "lucide-react";
import { useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";

import { ConnectionCreateSheet } from "./create/create-sheet";

/**
 * 헤더의 Connection 생성 버튼과 그 드로어.
 *
 * @remarks
 * Job 은 `/jobs/new` 로 이동해 페이지가 링크만 두면 되지만, Connection 은 드로어를
 * 열어 열림 상태가 필요하다. 목록 페이지는 서버 컴포넌트라 그 상태를 들 수 없어
 * 버튼과 드로어를 이 클라이언트 컴포넌트가 함께 보유한다.
 *
 * 생성 결과는 목록이 질의 무효화로 받으므로 여기서 따로 전달하지 않는다.
 */
export function ConnectionCreateButton() {
  const { toast } = useToast();
  const [creating, setCreating] = useState(false);

  return (
    <>
      <Button type="button" onClick={() => setCreating(true)}>
        <Plus />
        Connection 생성
      </Button>

      <ConnectionCreateSheet
        open={creating}
        onClose={() => setCreating(false)}
        onSaved={(connection) => {
          toast({
            type: "success",
            title: "Connection을 생성했습니다.",
            description: connection.name,
          });
        }}
      />
    </>
  );
}
