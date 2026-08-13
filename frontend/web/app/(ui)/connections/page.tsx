import Link from "next/link";

import { ConnectionPanel } from "@/features/connections/connection-panel";

export const dynamic = "force-dynamic";

export default function ConnectionsPage() {
  return (
    <>
      <h1>원천 연결</h1>
      <p>
        고객 원천을 등록하고 상태를 확인한다. 수집할 파일을 고르는 것은{" "}
        <Link href="/jobs/new">Job 생성</Link>에서 한다.
      </p>
      <ConnectionPanel />
    </>
  );
}
