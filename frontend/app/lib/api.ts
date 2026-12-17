export interface ChatRequest {
  userId: string;
  message: string;
  sessionId?: string;
  model?: string;
}

export interface ChatResponse {
  reply: string;
  sessionId: string;
  toolCallCount: number;
  recommendedNames: string[];
}

export interface ToolInvocation {
  session_id: string;
  agent_name: string;
  tool_name: string;
  input: string;
  output: string;
  latency_ms: number;
  timestamp: string;
  error?: string;
}

export interface AdkEvent {
  event_id?: string;
  author?: string;
  timestamp?: number;
  text?: string;
}

export interface TraceResponse {
  session: Record<string, unknown>;
  recommendedNames: string[];
  agentState: Record<string, unknown>;
  toolInvocations: ToolInvocation[];
  adkEvents: AdkEvent[];
  products: Record<string, unknown>[];
}

export interface AgentSkill {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
  outputDescription: string;
}

export interface AgentCard {
  name: string;
  description: string;
  version: string;
  endpoint: string;
  skills: AgentSkill[];
}

export type StorageBackend = "aurora" | "mongodb";

export async function getStorageBackend(): Promise<StorageBackend> {
  const res = await fetch("/api/storage", { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load storage backend.");
  const { backend } = await res.json();
  if (backend !== "aurora" && backend !== "mongodb") throw new Error("Unknown storage backend.");
  return backend;
}

export async function getChatModels(): Promise<Record<string, string>> {
  const res = await fetch("/api/chat/models", { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load model choices.");
  return res.json();
}

export async function sendChat(req: ChatRequest): Promise<ChatResponse> {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  if (res.status === 400 || res.status === 409) {
    throw new Error("This chat cannot use the selected model. Start a new chat.");
  }
  if (!res.ok) throw new Error(`Chat failed: ${res.status}`);
  return res.json();
}

export async function getTrace(sessionId: string): Promise<TraceResponse> {
  const res = await fetch(`/api/trace/${sessionId}`);
  if (!res.ok) throw new Error(`Trace failed: ${res.status}`);
  return res.json();
}

export async function getAgents(): Promise<AgentCard[]> {
  const res = await fetch("/api/agents");
  if (!res.ok) throw new Error(`Agents fetch failed: ${res.status}`);
  return res.json();
}

export interface ProfileResponse {
  user: Record<string, unknown>;
  memory: Record<string, unknown>;
}

export async function getProfile(userId: string, signal?: AbortSignal): Promise<ProfileResponse> {
  const res = await fetch(`/api/profile/${encodeURIComponent(userId)}`, { signal });
  if (!res.ok) throw new Error(`Profile fetch failed: ${res.status}`);
  return res.json();
}

export async function resetMemory(userId: string): Promise<void> {
  const res = await fetch(`/api/profile/${encodeURIComponent(userId)}/memory`, { method: "DELETE" });
  if (!res.ok) throw new Error(`Reset failed: ${res.status}`);
}

export interface SessionSummary {
  sessionId: string;
  preview: string;
  messageCount: number;
  createdAt: string;
  updatedAt: string;
  starred: boolean;
}

export async function listSessions(userId: string): Promise<SessionSummary[]> {
  const res = await fetch(`/api/sessions/user/${encodeURIComponent(userId)}`);
  if (!res.ok) throw new Error(`Sessions fetch failed: ${res.status}`);
  return res.json();
}

export async function setSessionStar(sessionId: string, starred: boolean): Promise<void> {
  const res = await fetch(`/api/sessions/${encodeURIComponent(sessionId)}/star?starred=${starred}`, { method: "PUT" });
  if (!res.ok) throw new Error(`Star update failed: ${res.status}`);
}

export interface Product {
  category: string;
  name: string;
  brand: string;
  price: number;
  description: string;
  size_options: string[];
  attributes: { eco_friendly: boolean; waterproof: boolean };
  rating: number;
  reviews_count: number;
}

export async function getProducts(): Promise<Product[]> {
  const res = await fetch("/api/products");
  if (!res.ok) throw new Error("Catalog unavailable");
  return res.json();
}
