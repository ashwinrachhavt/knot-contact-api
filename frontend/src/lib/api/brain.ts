import { api, openSocket } from "./client";

export type BrainFolder = "entities" | "concepts" | "comparisons";

export type BrainSource = {
  id: number;
  slug: string;
  title: string;
  url: string;
  kind: string;
  raw_text: string;
  key_points: string[];
  tags: string[];
  captured_at: string;
  created_at: string;
  claim_count: number;
};

export type BrainClaim = {
  id: number;
  text: string;
  status: "active" | "contested";
  created_at: string;
  source: { id: number; slug: string; title: string };
};

export type BrainPageRef = {
  id: number;
  slug: string;
  title: string;
  folder: BrainFolder;
};

export type BrainOutgoingLink = {
  id: number;
  to_title: string;
  origin: string;
  broken: boolean;
  to_page: BrainPageRef | null;
};

export type BrainIncomingLink = {
  id: number;
  origin: string;
  from_page: BrainPageRef;
};

export type BrainPage = {
  id: number;
  slug: string;
  title: string;
  folder: BrainFolder;
  summary: string;
  body: string;
  aliases: string[];
  tags: string[];
  created_at: string;
  updated_at: string;
  claims: BrainClaim[];
  outgoing_links: BrainOutgoingLink[];
  incoming_links: BrainIncomingLink[];
  claim_count: number;
};

export type BrainRevision = {
  id: number;
  page: number;
  title: string;
  folder: BrainFolder;
  summary: string;
  body: string;
  tags: string[];
  edited_at: string;
  edited_reason: string;
};

export type BrainLogEntry = {
  id: number;
  action: string;
  subject: string;
  detail: string;
  files: string[];
  created_at: string;
};

export type BrainIndex = {
  folders: Record<string, Array<{
    id: number;
    slug: string;
    title: string;
    folder: BrainFolder;
    summary: string;
    tags: string[];
    claim_count: number;
    updated_at: string;
  }>>;
  tags: string[];
  stats: {
    pages: number;
    sources: number;
    claims: number;
    links: number;
    log_entries: number;
    newsletters: number;
    recorded_newsletters: number;
  };
  recent_log: BrainLogEntry[];
};

export type BrainGraph = {
  nodes: Array<{
    id: number;
    slug: string;
    title: string;
    folder: BrainFolder;
    claim_count: number;
    link_count: number;
  }>;
  edges: Array<{ source: string; target: string }>;
};

export type IngestResult = {
  source: BrainSource;
  key_points: string[];
  pages: Array<{ page: BrainPageRef; created: boolean }>;
  claims_created: number;
  links_created: number;
  summary: string;
};

export type AskCitation = {
  claim_id: number;
  claim: string;
  status: string;
  page_id: number;
  page_slug: string;
  page_title: string;
  source_id: number;
  source_slug: string;
  source_title: string;
};

export type AskResult = {
  question: string;
  answer: string;
  citations: AskCitation[];
  missing: string;
  confidence: string;
};

export type LintFinding = {
  kind: string;
  severity: string;
  page_id: number | null;
  page_title: string | null;
  message: string;
  suggested_fix: string;
  claims?: Array<{
    claim_id: number;
    text: string;
    source_id: number;
    source_slug: string;
    page_id: number;
    page_title: string;
  }>;
  keep_page_id?: number;
  keep_page_title?: string;
  duplicate_page_id?: number;
  duplicate_page_title?: string;
};

export type MergeResult = {
  keep: BrainPageRef;
  duplicate: { id: number; slug: string; title: string };
  moved_claims: number;
  deduped_claims: number;
  rewritten_links: number;
  tags: string[];
  aliases: string[];
  revision_id: number;
};

export type LintResult = {
  summary: { errors: number; warnings: number; findings: number; pages_checked: number };
  items: LintFinding[];
};

export type BrainNewsletter = {
  id: number;
  external_id: string | null;
  sender: string;
  subject: string;
  received_at: string | null;
  snippet: string;
  body: string;
  url: string;
  status: "candidate" | "recorded" | "dismissed";
  source: { id: number; slug: string; title: string } | null;
  created_at: string;
};

export type NewsletterRecordResult = {
  newsletter: BrainNewsletter;
  ingest: IngestResult;
};

export type NewsletterFetchResult = {
  fetched: number;
  created: number;
  skipped: number;
  recorded: number;
  rule_recorded: number;
  rule_dismissed: number;
  items: BrainNewsletter[];
};

export type NewsletterRuleKind = "sender" | "keyword";
export type NewsletterRuleAction = "record" | "dismiss";

export type NewsletterRule = {
  id: number;
  kind: NewsletterRuleKind;
  pattern: string;
  action: NewsletterRuleAction;
  enabled: boolean;
  created_at: string;
  updated_at: string;
};

export type NewsletterSyncRun = {
  id: number;
  ran_at: string;
  trigger: string;
  fetched: number;
  created: number;
  recorded: number;
  rule_recorded: number;
  rule_dismissed: number;
  digest: { id: number; slug: string; title: string } | null;
};

export type NewsletterSyncStatus = {
  token_configured: boolean;
  last_sync: NewsletterSyncRun | null;
};

export type ComposioStatus = {
  configured: boolean;
  api_key_set: boolean;
  base_url: string;
  user_id: string;
  tool_slug: string;
  dashboard_url: string;
};

type PaginatedResponse<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export const BrainApi = {
  sources: () =>
    api
      .get<PaginatedResponse<BrainSource>>("/brain/sources/")
      .then((response) => response.data.results),
  source: (id: number) =>
    api.get<BrainSource>(`/brain/sources/${id}/`).then((response) => response.data),
  ingest: (body: {
    title: string;
    text: string;
    url?: string;
    tags?: string[];
    entities?: string[];
    kind?: string;
  }) => api.post<IngestResult>("/brain/ingest/", body).then((response) => response.data),
  pages: (params?: { search?: string; folder?: string }) =>
    api
      .get<PaginatedResponse<BrainPage>>("/brain/pages/", { params })
      .then((response) => response.data.results),
  page: (id: number) => api.get<BrainPage>(`/brain/pages/${id}/`).then((response) => response.data),
  createPage: (body: {
    title: string;
    folder?: BrainFolder;
    summary?: string;
    body?: string;
    tags?: string[];
  }) => api.post<BrainPage>("/brain/pages/", body).then((response) => response.data),
  updatePage: (
    id: number,
    body: Partial<Pick<BrainPage, "title" | "folder" | "summary" | "body" | "tags" | "aliases">>,
  ) => api.patch<BrainPage>(`/brain/pages/${id}/`, body).then((response) => response.data),
  removePage: (id: number) => api.delete(`/brain/pages/${id}/`).then((response) => response.data),
  mergePage: (keepId: number, duplicateId: number) =>
    api
      .post<MergeResult>(`/brain/pages/${keepId}/merge/`, { duplicate_id: duplicateId })
      .then((response) => response.data),
  history: (id: number) =>
    api.get<BrainRevision[]>(`/brain/pages/${id}/history/`).then((response) => response.data),
  ask: (question: string) =>
    api.post<AskResult>("/brain/ask/", { question }).then((response) => response.data),
  lint: () => api.post<LintResult>("/brain/lint/").then((response) => response.data),
  graph: () => api.get<BrainGraph>("/brain/graph/").then((response) => response.data),
  index: () => api.get<BrainIndex>("/brain/index/").then((response) => response.data),
  log: () =>
    api
      .get<PaginatedResponse<BrainLogEntry>>("/brain/log/")
      .then((response) => response.data.results),
  newsletters: (params?: { status?: string }) =>
    api
      .get<PaginatedResponse<BrainNewsletter>>("/brain/newsletters/", { params })
      .then((response) => response.data.results),
  createNewsletter: (body: {
    subject: string;
    sender?: string;
    body: string;
    url?: string;
    record?: boolean;
    tags?: string[];
    entities?: string[];
  }) =>
    api
      .post<BrainNewsletter | NewsletterRecordResult>("/brain/newsletters/", body)
      .then((response) => response.data),
  recordNewsletter: (id: number) =>
    api
      .post<NewsletterRecordResult>(`/brain/newsletters/${id}/record/`)
      .then((response) => response.data),
  dismissNewsletter: (id: number) =>
    api
      .post<BrainNewsletter>(`/brain/newsletters/${id}/dismiss/`)
      .then((response) => response.data),
  fetchNewsletters: (body: { query?: string; max_results?: number; auto_record?: boolean }) =>
    api
      .post<NewsletterFetchResult>("/brain/newsletters/fetch/", body)
      .then((response) => response.data),
  newsletterRules: () =>
    api
      .get<PaginatedResponse<NewsletterRule>>("/brain/newsletter-rules/")
      .then((response) => response.data.results),
  createNewsletterRule: (body: {
    kind: NewsletterRuleKind;
    pattern: string;
    action: NewsletterRuleAction;
    enabled?: boolean;
  }) =>
    api
      .post<NewsletterRule>("/brain/newsletter-rules/", body)
      .then((response) => response.data),
  updateNewsletterRule: (
    id: number,
    body: Partial<Pick<NewsletterRule, "kind" | "pattern" | "action" | "enabled">>,
  ) =>
    api
      .patch<NewsletterRule>(`/brain/newsletter-rules/${id}/`, body)
      .then((response) => response.data),
  removeNewsletterRule: (id: number) =>
    api.delete(`/brain/newsletter-rules/${id}/`).then((response) => response.data),
  newsletterSyncStatus: () =>
    api
      .get<NewsletterSyncStatus>("/brain/newsletters/sync/")
      .then((response) => response.data),
  composioStatus: () =>
    api
      .get<{ composio: ComposioStatus }>("/brain/integrations/")
      .then((response) => response.data.composio),
  exportUrl: () => `${api.defaults.baseURL ?? ""}/brain/export/`,
};

export const openBrainSocket = () => openSocket("/ws/brain/");
