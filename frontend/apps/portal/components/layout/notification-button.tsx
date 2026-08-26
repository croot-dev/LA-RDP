"use client";

import { Bell } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Separator } from "@/components/ui/separator";
import { formatWhen } from "@/lib/format";

// 알림은 아직 door 에서 오지 않는다. 목록의 «모양»만 잡아두고 내용은 한 줄이다.
// 계약이 생기면 이 상수를 lib/api/notifications.ts 의 load 함수로 교체한다.
type Notification = {
  id: string;
  message: string;
  occurredAt: string;
  read: boolean;
};

const NOTIFICATIONS: Notification[] = [
  {
    id: "n-1",
    message: "수집 작업이 완료되었습니다.",
    occurredAt: "2026-08-20T01:20:00Z",
    read: false,
  },
];

export function NotificationButton() {
  const unread = NOTIFICATIONS.filter((notification) => !notification.read).length;

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative size-10"
          aria-label={unread > 0 ? `알림 — 읽지 않음 ${unread}건` : "알림"}
        >
          <Bell aria-hidden="true" className="size-5" />
          {/* 점은 «읽지 않은 것이 있다»만 말한다. 개수는 목록을 열면 보인다. */}
          {unread > 0 ? (
            <span
              aria-hidden="true"
              className="bg-destructive ring-card absolute right-2 top-2 size-2 rounded-full ring-2"
            />
          ) : null}
        </Button>
      </PopoverTrigger>

      <PopoverContent align="end" className="w-80 p-0">
        <div className="flex items-baseline justify-between gap-4 p-4">
          <p className="text-sm font-medium">알림</p>
          <p className="text-muted-foreground text-xs">읽지 않음 {unread}건</p>
        </div>

        <Separator />

        {NOTIFICATIONS.length === 0 ? (
          <p className="text-muted-foreground p-4 text-sm">새 알림이 없습니다.</p>
        ) : (
          <ul className="max-h-80 divide-y overflow-y-auto">
            {NOTIFICATIONS.map((notification) => (
              <li key={notification.id} className="flex gap-3 p-4">
                <span
                  aria-hidden="true"
                  className={
                    notification.read
                      ? "mt-1.5 size-2 shrink-0 rounded-full bg-transparent"
                      : "bg-destructive mt-1.5 size-2 shrink-0 rounded-full"
                  }
                />
                <div className="min-w-0">
                  <p className="text-sm">{notification.message}</p>
                  <p className="text-muted-foreground mt-1 text-xs">
                    {formatWhen(notification.occurredAt)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
