"use client";

import { CircleAlert, Eye, EyeOff, LockKeyhole, UserRound } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useFormSubmit } from "@/hooks/use-form-submit";
import { IS_DEV } from "@/lib/api/client";
import { DEMO_CREDENTIAL, verifyCredential, writeSession } from "@/lib/auth";

const FIELD_HEIGHT = "h-[3.375rem]";

export function SignInForm() {
  const router = useRouter();
  const [passwordVisible, setPasswordVisible] = useState(false);

  const { submitting, error, handleSubmit } = useFormSubmit(async (form) => {
    const userId = String(form.get("userId") ?? "").trim();
    const password = String(form.get("password") ?? "");

    if (!verifyCredential(userId, password)) {
      throw new Error("아이디 또는 비밀번호가 올바르지 않습니다.");
    }

    writeSession(userId);
    router.replace("/");
  });

  return (
    <div className="w-full max-w-[33rem]">
      <Card className="gap-0 border-t-4 border-[#d8e2e7] border-t-[#2f7184] bg-white py-0 shadow-[8px_10px_0_rgba(20,63,91,0.08)]">
        <CardHeader className="px-8 pb-9 pt-11 sm:px-[3.75rem]">
          <CardTitle className="text-[2rem] tracking-[-0.025em]">로그인</CardTitle>
          <CardDescription className="mt-1 text-sm">
            ARDP 서비스를 이용하려면 계정 정보를 입력하세요.
          </CardDescription>
        </CardHeader>

        <CardContent className="px-8 pb-7 sm:px-[3.75rem]">
          <form className="space-y-6" onSubmit={handleSubmit}>
            <div className="space-y-2">
              {/* TODO : userId 노출 제거 */}
              <Label htmlFor="user-id">아이디{IS_DEV && `- ${DEMO_CREDENTIAL.userId}`}</Label>
              <div className="relative">
                <UserRound
                  aria-hidden="true"
                  className="text-muted-foreground pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2"
                />
                <Input
                  id="user-id"
                  name="userId"
                  type="text"
                  autoComplete="username"
                  placeholder="아이디를 입력하세요"
                  required
                  className={`${FIELD_HEIGHT} bg-white pl-12 pr-4 shadow-none`}
                />
              </div>
            </div>

            <div className="space-y-2">
              {/* TODO : password 노출 제거 */}
              <Label htmlFor="password">비밀번호{IS_DEV && `- ${DEMO_CREDENTIAL.password}`}</Label>
              <div className="relative">
                <LockKeyhole
                  aria-hidden="true"
                  className="text-muted-foreground pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2"
                />
                <Input
                  id="password"
                  name="password"
                  type={passwordVisible ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="비밀번호를 입력하세요"
                  required
                  className={`${FIELD_HEIGHT} bg-white pl-12 pr-14 shadow-none`}
                />
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={passwordVisible ? "비밀번호 숨기기" : "비밀번호 보기"}
                  aria-pressed={passwordVisible}
                  aria-controls="password"
                  onClick={() => setPasswordVisible((visible) => !visible)}
                  className="text-muted-foreground hover:text-foreground absolute right-2 top-1/2 -translate-y-1/2 hover:bg-transparent"
                >
                  {passwordVisible ? (
                    <EyeOff aria-hidden="true" className="size-5" />
                  ) : (
                    <Eye aria-hidden="true" className="size-5" />
                  )}
                </Button>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <Checkbox id="remember-user-id" name="rememberUserId" />
              <Label htmlFor="remember-user-id" className="text-muted-foreground font-normal">
                아이디 저장
              </Label>
            </div>

            {error ? (
              <p role="alert" className="text-destructive flex items-center gap-2 text-sm">
                <CircleAlert aria-hidden="true" className="size-4 shrink-0" />
                {error}
              </p>
            ) : null}

            <Button
              type="submit"
              size="lg"
              disabled={submitting}
              className={`${FIELD_HEIGHT} w-full text-base`}
            >
              {submitting ? "확인 중…" : "로그인"}
            </Button>
          </form>

          <div className="text-muted-foreground mt-9 flex items-center gap-2 border-t pt-4 text-xs">
            <CircleAlert aria-hidden="true" className="size-4 text-[#79aac9]" />
            계정 문의는 시스템 관리자에게 요청하세요.
          </div>
        </CardContent>
      </Card>

      <p className="text-muted-foreground mt-12 text-center text-xs">
        © 2026 LIG. All rights reserved.
      </p>
    </div>
  );
}
