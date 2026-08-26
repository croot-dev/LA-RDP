"use client";

import { ChevronDown, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Separator } from "@/components/ui/separator";
import { useConfirm } from "@/hooks/use-confirm";
import { clearSession, readSession, type Session } from "@/lib/auth";
import { formatWhen } from "@/lib/format";

export function UserMenu() {
  const router = useRouter();
  const confirm = useConfirm();
  const [session, setSession] = useState<Session | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    setSession(readSession());
  }, []);

  async function signOut() {
    setMenuOpen(false);

    const agreed = await confirm({
      title: "로그아웃",
      description: "현재 계정에서 로그아웃 하시겠습니까?",
      confirmLabel: "로그아웃",
    });
    if (!agreed) return;

    clearSession();
    router.replace("/auth/signin");
  }

  if (!session) return null;

  const initials = session.userId.slice(0, 2).toUpperCase();

  return (
    <Popover open={menuOpen} onOpenChange={setMenuOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" className="h-12 gap-2.5 px-2">
          <Avatar>
            <AvatarFallback>{initials}</AvatarFallback>
          </Avatar>
          <span className="hidden text-left leading-tight sm:block">
            <span className="block text-sm font-medium">{session.userId}</span>
            <span className="text-muted-foreground block text-xs">{session.role}</span>
          </span>
          <ChevronDown aria-hidden="true" className="text-muted-foreground size-4" />
        </Button>
      </PopoverTrigger>

      <PopoverContent align="end" className="w-64 p-0">
        <div className="flex items-center gap-3 p-4">
          <Avatar className="size-10">
            <AvatarFallback>{initials}</AvatarFallback>
          </Avatar>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{session.userId}</p>
            <p className="text-muted-foreground text-xs">{session.role}</p>
          </div>
        </div>

        <Separator />

        <dl className="space-y-2 p-4 text-xs">
          <div className="flex items-baseline justify-between gap-4">
            <dt className="text-muted-foreground">아이디</dt>
            <dd className="truncate">{session.userId}</dd>
          </div>
          <div className="flex items-baseline justify-between gap-4">
            <dt className="text-muted-foreground">권한</dt>
            <dd>{session.role}</dd>
          </div>
          <div className="flex items-baseline justify-between gap-4">
            <dt className="text-muted-foreground">최근 로그인</dt>
            <dd>{formatWhen(session.signedInAt)}</dd>
          </div>
        </dl>

        <Separator />

        <div className="p-2">
          <Button
            variant="ghost"
            className="w-full justify-start gap-2"
            onClick={() => void signOut()}
          >
            <LogOut aria-hidden="true" className="size-4" />
            로그아웃
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
