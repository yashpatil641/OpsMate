export interface User {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  created_at: string;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  role: string;
  created_at: string;
}

export interface Project {
  id: string;
  organization_id: string;
  organization_name: string | null;
  name: string;
  slug: string;
  description: string | null;
  role: string | null;
  created_at: string;
}

export interface Service {
  id: string;
  project_id: string;
  name: string;
  slug: string;
  description: string | null;
  health_check_url: string | null;
  health_check_enabled: boolean;
  last_health_status: "healthy" | "degraded" | "unhealthy" | "unknown";
  last_health_checked_at: string | null;
  last_health_latency_ms: number | null;
  last_health_summary: string | null;
  created_at: string;
  updated_at: string;
}

export interface HealthCheckResult {
  service_id: string;
  service_slug: string;
  service_name: string;
  status: string;
  latency_ms: number | null;
  summary: string;
  checked_at: string;
}

export interface LogRecord {
  id: string;
  project_id: string;
  service_id: string | null;
  service_name: string;
  timestamp: string;
  level: string;
  message: string;
  trace_id: string | null;
  attributes: Record<string, unknown>;
  source_name: string;
  ingested_at: string;
}

export interface LogListResponse {
  items: LogRecord[];
  total: number;
  limit: number;
  offset: number;
}

export interface LogIngestResponse {
  accepted: number;
  rejected: number;
  errors: { index: number; error: string }[];
  warnings: string[];
}

export interface DocumentItem {
  id: string;
  project_id: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  status: "pending" | "processing" | "ready" | "failed";
  error_message: string | null;
  chunk_count: number;
  created_at: string;
  updated_at: string;
}

export interface EvidenceItem {
  type: "log" | "document_chunk" | "health_check" | "service_list" | string;
  id: string;
  label: string;
  summary: string;
  timestamp?: string | null;
  service?: string | null;
  document_id?: string | null;
  document_name?: string | null;
  page_number?: number | null;
  chunk_index?: number | null;
  details: Record<string, unknown>;
}

export interface ToolExecutionSummary {
  id: string;
  tool_name: string;
  purpose: string;
  input_summary: Record<string, unknown>;
  status: "success" | "error" | "timeout";
  result_summary: Record<string, unknown>;
  duration_ms: number;
  created_at: string;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  metadata: {
    evidence?: EvidenceItem[];
    tool_execution_ids?: string[];
    tool_calls_count?: number;
  };
  created_at: string;
}

export interface Conversation {
  id: string;
  project_id: string;
  user_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: MessageItem[];
  tool_executions: ToolExecutionSummary[];
}

export interface SendMessageResponse {
  user_message: MessageItem;
  assistant_message: MessageItem;
  tool_executions: ToolExecutionSummary[];
  evidence: EvidenceItem[];
}

export interface IngestionKey {
  id: string;
  project_id: string;
  name: string;
  key_prefix: string;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface IngestionKeyCreated extends IngestionKey {
  raw_key: string;
}

export interface McpToken {
  id: string;
  project_id: string;
  name: string;
  token_prefix: string;
  scopes: string[];
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
}

export interface McpTokenCreated extends McpToken {
  raw_token: string;
}

export interface ProjectOverview {
  project_id: string;
  project_name: string;
  project_slug: string;
  logs_last_24h: number;
  error_logs_last_24h: number;
  service_count: number;
  health_summary: {
    healthy: number;
    degraded: number;
    unhealthy: number;
    unknown: number;
  };
  indexed_documents_count: number;
  ready_documents_count: number;
  recent_conversations: { id: string; title: string; updated_at: string }[];
  llm_configured: boolean;
  llm_provider: string;
  llm_model: string;
}
