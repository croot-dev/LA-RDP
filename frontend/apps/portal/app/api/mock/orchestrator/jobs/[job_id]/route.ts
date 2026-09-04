/* eslint-disable @typescript-eslint/no-explicit-any */

import { NextResponse } from "next/server";

export async function GET(_request: Request, { params }: { params: Promise<{ job_id: string }> }) {
  const { job_id: jobId } = await params;

  // 상세 API 계약 확정 전까지 사용하는 단순 mock payload.
  const payload: any = {
    job: {
      id: jobId,
      name: "고객 상담 데이터 분석",
      status: "완료",
      run: 12,
      startedAt: "2026.07.28 20:48",
      endedAt: "21:42",
      reviewCount: 3,
    },
    steps: [
      {
        id: "collect",
        label: "수집",
        status: "완료",
        total: 150,
        pipelineStatuses: [
          { id: "REGISTERED", label: "등록", value: 0, role: "progress" },
          { id: "REQUESTED", label: "요청", value: 0, role: "progress" },
          { id: "RUNNING", label: "처리 중", value: 0, role: "progress" },
          { id: "COMPLETED", label: "완료", value: 128, role: "result" },
          { id: "FAILED", label: "실패", value: 2, role: "result" },
          { id: "ABORTED", label: "중단", value: 20, role: "result" },
        ],
      },
      {
        id: "extract",
        label: "추출",
        status: "완료",
        total: 128,
        inputFileTypes: [
          { type: "PDF", count: 48 },
          { type: "DOCX", count: 30 },
          { type: "PPTX", count: 18 },
          { type: "EXCEL", count: 20 },
          { type: "TEXT", count: 12 },
        ],
        pipelineStatuses: [
          { id: "REGISTERED", label: "등록", value: 0, role: "progress" },
          { id: "REQUESTED", label: "요청", value: 0, role: "progress" },
          { id: "RUNNING", label: "처리 중", value: 0, role: "progress" },
          { id: "COMPLETED", label: "완료", value: 122, role: "result" },
          { id: "FAILED", label: "실패", value: 2, role: "result" },
          { id: "ABORTED", label: "중단", value: 4, role: "result" },
        ],
      },
      {
        id: "semantic",
        label: "의미분석",
        status: "완료",
        total: 3180,
        pipelineStatuses: [
          { id: "REGISTERED", label: "등록", value: 0, role: "progress" },
          { id: "REQUESTED", label: "요청", value: 0, role: "progress" },
          { id: "RUNNING", label: "처리 중", value: 0, role: "progress" },
          { id: "COMPLETED", label: "완료", value: 3112, role: "result" },
          { id: "FAILED", label: "실패", value: 18, role: "result" },
          { id: "ABORTED", label: "중단", value: 50, role: "result" },
        ],
      },
      {
        id: "relation",
        label: "관계분석",
        status: "완료",
        total: 3112,
        pipelineStatuses: [
          { id: "REGISTERED", label: "등록", value: 0, role: "progress" },
          { id: "REQUESTED", label: "요청", value: 0, role: "progress" },
          { id: "RUNNING", label: "처리 중", value: 0, role: "progress" },
          { id: "COMPLETED", label: "완료", value: 3098, role: "result" },
          { id: "FAILED", label: "실패", value: 8, role: "result" },
          { id: "ABORTED", label: "중단", value: 6, role: "result" },
        ],
      },
      {
        id: "package",
        label: "패키징",
        status: "완료",
        total: 3112,
        pipelineStatuses: [
          { id: "REGISTERED", label: "등록", value: 0, role: "progress" },
          { id: "REQUESTED", label: "요청", value: 0, role: "progress" },
          { id: "RUNNING", label: "처리 중", value: 0, role: "progress" },
          { id: "COMPLETED", label: "완료", value: 3098, role: "result" },
          { id: "FAILED", label: "실패", value: 3, role: "result" },
          { id: "ABORTED", label: "중단", value: 11, role: "result" },
        ],
      },
    ],
    connections: [
      {
        name: "상담 NAS",
        type: "NAS · SMB",
        target: "nas.company.internal/ardp",
        total: 86,
        success: 70,
        failed: 2,
        excluded: 14,
      },
      {
        name: "VOC PostgreSQL",
        type: "PostgreSQL",
        target: "10.240.1.10:5432/voc",
        total: 42,
        success: 38,
        failed: 0,
        excluded: 4,
      },
      {
        name: "상담 녹취 S3",
        type: "S3",
        target: "s3://contact-center/voice",
        total: 22,
        success: 20,
        failed: 0,
        excluded: 2,
      },
    ],
  };

  return NextResponse.json(payload);
}
