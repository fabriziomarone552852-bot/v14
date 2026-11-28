// src/types/timeCapsule.ts

export interface TimeCapsuleResponse {
  id: number;
  user_id: number;
  title: string | null;
  content: string;
  created_at: string;
  unlock_at: string;
  unlock_notified_at: string | null;
  read_at: string | null;
}

export interface TimeCapsuleOverviewResponse {
  sealed_count: number;
  unlocked: TimeCapsuleResponse[];
}

export interface TimeCapsuleCreatePayload {
  title?: string | null;
  content: string;
  unlock_at: string;
}

export interface TimeCapsuleSealReceiptResponse {
  id: number;
  created_at: string;
  unlock_at: string;
  sealed_count: number;
}
