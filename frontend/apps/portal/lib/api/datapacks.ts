import { apiClient } from "@/lib/api/client";

// 앱 내부에서는 생성 패키지를 직접 참조하지 않고 이 도메인 API 모듈을 경유한다.
// 타입 이름은 계약과 동일하게 유지해 API 응답과 UI 모델을 혼동하지 않는다.
export type { DataPackView } from "@ardp/api-client";

// 화면은 API door 만 부른다 (ADR 0004). BFF 경유가 아니다.
export async function loadDataPacks() {
  try {
    const { data, error } = await apiClient.GET("/api/v1/datapacks");
    return error ? [] : data;
  } catch {
    return [];
  }
}
