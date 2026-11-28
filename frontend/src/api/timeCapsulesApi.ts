// src/api/timeCapsulesApi.ts
import { api } from '@/api/apiService';
import type {
  TimeCapsuleCreatePayload,
  TimeCapsuleOverviewResponse,
  TimeCapsuleResponse,
  TimeCapsuleSealReceiptResponse,
} from '@/types/timeCapsule';

export const timeCapsulesApi = {
  getOverview: () => api.get<TimeCapsuleOverviewResponse>('/api/v1/time-capsules'),

  create: (payload: TimeCapsuleCreatePayload) =>
    api.post<TimeCapsuleSealReceiptResponse, TimeCapsuleCreatePayload>('/api/v1/time-capsules', payload),

  getById: (capsuleId: number) =>
    api.get<TimeCapsuleResponse>(`/api/v1/time-capsules/${capsuleId}`),

  markAsRead: (capsuleId: number) =>
    api.patch<TimeCapsuleResponse, Record<string, never>>(`/api/v1/time-capsules/${capsuleId}/read`, {}),

  remove: (capsuleId: number) =>
    api.delete<void>(`/api/v1/time-capsules/${capsuleId}`),
};
