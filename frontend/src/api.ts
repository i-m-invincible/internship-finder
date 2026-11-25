import type { EventType, Listing, PublicConfig, TurnReply, TurnRequest } from './types';

export class RequestError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

export async function request<T>(path: string, init?: RequestInit, token?: string): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body) headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(path, { ...init, headers, cache: 'no-store' });
  if (!response.ok) {
    const details = await response.json().catch(() => null) as { detail?: unknown } | null;
    const message = typeof details?.detail === 'string' ? details.detail : 'The service is temporarily unavailable.';
    throw new RequestError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return await response.json() as T;
}

export const readConfig = () => request<PublicConfig>('/api/config');
export const startBrowserSession = () => request<{ student_id: string }>('/api/browser-session', { method: 'POST' });
export const endBrowserSession = () => request<void>('/api/browser-session', { method: 'DELETE' });

export const sendTurn = (token: string | undefined, turn: TurnRequest) =>
  request<TurnReply>('/api/chat', { method: 'POST', body: JSON.stringify(turn) }, token);

export const getSaved = (token: string | undefined) =>
  request<{ listings: Listing[] }>('/api/internships/saved', undefined, token);

export const recordEvent = (token: string | undefined, internshipId: string, event: EventType) =>
  request<{ applied: true }>('/api/interactions', {
    method: 'POST',
    keepalive: event === 'click',
    body: JSON.stringify({ internship_id: internshipId, event_type: event }),
  }, token);
