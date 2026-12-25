"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  BrainApi,
  type BrainFolder,
  type BrainGraph,
  type BrainPage,
} from "@/lib/api/brain";
import { errorDetail, formatDate, splitList } from "@/components/brain/helpers";
import type { SourceReaderTarget } from "@/components/brain/source-reader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

interface VaultPanelProps {
  selectedPageId?: number;
  onSelectPage: (pageId: number | undefined) => void;
  onOpenSource: (target: SourceReaderTarget) => void;
}

export function VaultPanel({ selectedPageId, onSelectPage, onOpenSource }: VaultPanelProps) {
  const [search, setSearch] = useState("");

  const indexQuery = useQuery({
    queryKey: ["brain", "index"],
    queryFn: () => BrainApi.index(),
  });
  const pagesQuery = useQuery({
    queryKey: ["brain", "pages", search],
    queryFn: () => BrainApi.pages({ search: search.trim() || undefined }),
  });
  const graphQuery = useQuery({
    queryKey: ["brain", "graph"],
    queryFn: () => BrainApi.graph(),
  });
  const pageQuery = useQuery({
    queryKey: ["brain", "page", selectedPageId],
    queryFn: () => BrainApi.page(selectedPageId as number),
    enabled: Boolean(selectedPageId),
  });

  const stats = indexQuery.data?.stats;
  const recentLog = indexQuery.data?.recent_log ?? [];

  return (
    <div className="space-y-6">
      {stats && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-6">
          <StatCard label="Pages" value={stats.pages} />
          <StatCard label="Raw sources" value={stats.sources} />
          <StatCard label="Claims" value={stats.claims} />
          <StatCard label="Links" value={stats.links} />
          <StatCard label="Newsletters" value={stats.newsletters} />
          <StatCard label="Recorded" value={stats.recorded_newsletters} />
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Wiki pages</CardTitle>
            <CardDescription>
              Folders: entities/, concepts/ and comparisons/. Search the index first so one thing
              never becomes two pages.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <Input
              placeholder="Search pages…"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              aria-label="Search wiki pages"
            />
            {pagesQuery.isLoading && <p className="text-muted-foreground">Loading pages…</p>}
            {pagesQuery.isError && <p className="text-destructive">Unable to load pages.</p>}
            {pagesQuery.data && pagesQuery.data.length === 0 && (
              <p className="text-muted-foreground">
                No pages match yet. Ingest a source or record a newsletter to build the vault.
              </p>
            )}
            <div className="space-y-2">
              {pagesQuery.data?.map((page) => (
                <button
                  key={page.id}
                  type="button"
                  onClick={() => onSelectPage(page.id)}
                  className={`w-full rounded-lg border p-3 text-left transition-colors hover:bg-secondary ${
                    selectedPageId === page.id ? "border-ring" : ""
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{page.title}</span>
                    <span className="rounded-full bg-secondary px-2 py-0.5 text-xs">
                      {page.folder}/
                    </span>
                  </div>
                  {page.summary && (
                    <p className="mt-1 line-clamp-2 text-muted-foreground">{page.summary}</p>
                  )}
                  <p className="mt-1 text-xs text-muted-foreground">
                    {page.claim_count} claim(s) · updated {formatDate(page.updated_at)}
                  </p>
                </button>
              ))}
            </div>
          </CardContent>
        </Card>

        <div className="space-y-6">
          {selectedPageId && pageQuery.data ? (
            <PageDetail
              key={`${pageQuery.data.id}-${pageQuery.data.updated_at}`}
              page={pageQuery.data}
              onSelectPage={onSelectPage}
              onOpenSource={onOpenSource}
            />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Page</CardTitle>
                <CardDescription>Select a page to read claims, links and backlinks.</CardDescription>
              </CardHeader>
              <CardContent className="text-sm text-muted-foreground">
                Corrections live in wiki pages, never in raw sources.
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Graph</CardTitle>
            <CardDescription>
              Every claim names its raw file; every page links to others and they link back.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {graphQuery.isLoading && (
              <p className="text-sm text-muted-foreground">Loading graph…</p>
            )}
            {graphQuery.isError && (
              <p className="text-sm text-destructive">Unable to load the graph.</p>
            )}
            {graphQuery.data && (
              <GraphView graph={graphQuery.data} onSelectPage={onSelectPage} />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3">
            <div>
              <CardTitle>Log</CardTitle>
              <CardDescription>
                Every action appends an entry with date, action, subject and files.
              </CardDescription>
            </div>
            <Button asChild size="sm" variant="outline">
              <a href={BrainApi.exportUrl()} download>
                Export Obsidian vault
              </a>
            </Button>
          </CardHeader>
          <CardContent className="max-h-96 space-y-2 overflow-y-auto text-sm">
            {recentLog.length === 0 && (
              <p className="text-muted-foreground">No actions logged yet.</p>
            )}
            {recentLog.map((entry) => (
              <div key={entry.id} className="rounded-lg border p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium capitalize">
                    {entry.action.replaceAll("_", " ")}
                  </span>
                  <time className="text-xs text-muted-foreground">
                    {formatDate(entry.created_at)}
                  </time>
                </div>
                <p className="mt-1">{entry.subject}</p>
                {entry.detail && (
                  <p className="mt-1 text-xs text-muted-foreground">{entry.detail}</p>
                )}
                {entry.files.length > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    files: {entry.files.join(", ")}
                  </p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <Card className="py-4">
      <CardContent className="px-4">
        <p className="text-xs uppercase text-muted-foreground">{label}</p>
        <p className="text-2xl font-semibold">{value}</p>
      </CardContent>
    </Card>
  );
}

function formatRevisionReason(reason: string): string {
  if (reason.startsWith("merged:")) {
    return `Merged from ${reason.slice("merged:".length)}`;
  }
  return reason.replaceAll("_", " ");
}

function GraphView({
  graph,
  onSelectPage,
}: {
  graph: BrainGraph;
  onSelectPage: (pageId: number | undefined) => void;
}) {
  const nodes = graph.nodes;
  if (nodes.length === 0) {
    return <p className="text-sm text-muted-foreground">No pages in the graph yet.</p>;
  }

  const width = 480;
  const height = 340;
  const cx = width / 2;
  const cy = height / 2;
  const radiusX = width / 2 - 70;
  const radiusY = height / 2 - 60;
  const positions = new Map<string, { x: number; y: number }>();
  nodes.forEach((node, index) => {
    const angle = (2 * Math.PI * index) / nodes.length - Math.PI / 2;
    positions.set(node.slug, {
      x: cx + radiusX * Math.cos(angle),
      y: cy + radiusY * Math.sin(angle),
    });
  });

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Wiki link graph"
      className="h-auto w-full"
    >
      {graph.edges.map((edge, index) => {
        const from = positions.get(edge.source);
        const to = positions.get(edge.target);
        if (!from || !to) {
          return null;
        }
        return (
          <line
            key={index}
            x1={from.x}
            y1={from.y}
            x2={to.x}
            y2={to.y}
            style={{ stroke: "var(--border)" }}
            strokeWidth={1.2}
          />
        );
      })}
      {nodes.map((node) => {
        const point = positions.get(node.slug);
        if (!point) {
          return null;
        }
        return (
          <g
            key={node.id}
            className="cursor-pointer"
            onClick={() => onSelectPage(node.id)}
          >
            <circle
              cx={point.x}
              cy={point.y}
              r={9 + Math.min(node.claim_count, 6)}
              style={{ fill: "var(--primary)", fillOpacity: 0.18, stroke: "var(--primary)" }}
              strokeWidth={1.5}
            />
            <text
              x={point.x}
              y={point.y + 24}
              textAnchor="middle"
              style={{ fill: "var(--foreground)", fontSize: 9 }}
            >
              {node.title.slice(0, 18)}
            </text>
            <title>{`${node.title} · ${node.claim_count} claim(s)`}</title>
          </g>
        );
      })}
    </svg>
  );
}

function PageDetail({
  page,
  onSelectPage,
  onOpenSource,
}: {
  page: BrainPage;
  onSelectPage: (pageId: number | undefined) => void;
  onOpenSource: (target: SourceReaderTarget) => void;
}) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [draft, setDraft] = useState({
    title: page.title,
    folder: page.folder as BrainFolder,
    summary: page.summary,
    body: page.body,
    tags: page.tags.join(", "),
  });

  const historyQuery = useQuery({
    queryKey: ["brain", "history", page.id],
    queryFn: () => BrainApi.history(page.id),
    enabled: showHistory,
  });

  const savePage = useMutation({
    mutationFn: () =>
      BrainApi.updatePage(page.id, {
        title: draft.title,
        folder: draft.folder,
        summary: draft.summary,
        body: draft.body,
        tags: splitList(draft.tags),
      }),
    onSuccess: () => {
      toast.success("Page saved. A revision was recorded.");
      setEditing(false);
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to save the page."));
    },
  });

  const removePage = useMutation({
    mutationFn: () => BrainApi.removePage(page.id),
    onSuccess: () => {
      toast.success("Page deleted and logged.");
      onSelectPage(undefined);
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to delete the page."));
    },
  });

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle>{page.title}</CardTitle>
            <CardDescription>
              {page.folder}/{page.slug}.md · updated {formatDate(page.updated_at)}
            </CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="button" size="sm" variant="outline" onClick={() => setEditing((v) => !v)}>
              {editing ? "Close editor" : "Edit"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setShowHistory((v) => !v)}
            >
              {showHistory ? "Hide history" : "History"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={removePage.isPending}
              onClick={() => {
                if (window.confirm(`Delete "${page.title}"? The action is logged.`)) {
                  removePage.mutate();
                }
              }}
            >
              Delete
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        {page.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {page.tags.map((tag) => (
              <span key={tag} className="rounded-full border px-2 py-0.5 text-xs">
                #{tag}
              </span>
            ))}
          </div>
        )}

        {page.aliases.length > 0 && (
          <div>
            <p className="text-xs uppercase text-muted-foreground">Aliases</p>
            <div className="mt-1 flex flex-wrap gap-1">
              {page.aliases.map((alias) => (
                <span key={alias} className="rounded-full bg-secondary px-2 py-0.5 text-xs">
                  {alias}
                </span>
              ))}
            </div>
          </div>
        )}

        {editing ? (
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              savePage.mutate();
            }}
          >
            <div className="space-y-2">
              <Label htmlFor={`page-title-${page.id}`}>Title</Label>
              <Input
                id={`page-title-${page.id}`}
                value={draft.title}
                onChange={(event) => setDraft({ ...draft, title: event.target.value })}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor={`page-folder-${page.id}`}>Folder</Label>
              <select
                id={`page-folder-${page.id}`}
                className="border-input h-9 w-full rounded-md border bg-transparent px-3 text-sm"
                value={draft.folder}
                onChange={(event) =>
                  setDraft({ ...draft, folder: event.target.value as BrainFolder })
                }
              >
                <option value="entities">entities</option>
                <option value="concepts">concepts</option>
                <option value="comparisons">comparisons</option>
              </select>
            </div>
            <div className="space-y-2">
              <Label htmlFor={`page-summary-${page.id}`}>Summary</Label>
              <Textarea
                id={`page-summary-${page.id}`}
                value={draft.summary}
                onChange={(event) => setDraft({ ...draft, summary: event.target.value })}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor={`page-body-${page.id}`}>Body (markdown, [[wikilinks]])</Label>
              <Textarea
                id={`page-body-${page.id}`}
                className="min-h-32"
                value={draft.body}
                onChange={(event) => setDraft({ ...draft, body: event.target.value })}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor={`page-tags-${page.id}`}>Tags (comma separated)</Label>
              <Input
                id={`page-tags-${page.id}`}
                value={draft.tags}
                onChange={(event) => setDraft({ ...draft, tags: event.target.value })}
              />
            </div>
            <Button type="submit" disabled={savePage.isPending}>
              {savePage.isPending ? "Saving…" : "Save page"}
            </Button>
          </form>
        ) : (
          <>
            {page.summary && <p className="text-muted-foreground">{page.summary}</p>}
            {page.body && (
              <pre className="whitespace-pre-wrap rounded-lg bg-secondary p-3 font-sans">
                {page.body}
              </pre>
            )}
          </>
        )}

        <div className="space-y-2">
          <p className="font-medium">Claims ({page.claims.length})</p>
          {page.claims.length === 0 && (
            <p className="text-muted-foreground">No claims yet — ingest a source.</p>
          )}
          {page.claims.map((claim) => (
            <div key={claim.id} className="rounded-lg border p-3">
              <p>{claim.text}</p>
              <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted-foreground">
                  source: raw/{claim.source.slug}
                  {claim.status === "contested" ? " · contested" : ""}
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    onOpenSource({
                      sourceId: claim.source.id,
                      highlight: claim.text,
                      pageId: page.id,
                      pageTitle: page.title,
                    })
                  }
                >
                  Read source
                </Button>
              </div>
            </div>
          ))}
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-2">
            <p className="font-medium">Links</p>
            {page.outgoing_links.length === 0 && (
              <p className="text-muted-foreground">No outgoing links yet.</p>
            )}
            {page.outgoing_links.map((link) => (
              <div key={link.id} className="flex items-center justify-between gap-2 rounded-lg border p-2">
                <span>
                  [[{link.to_title}]] {link.broken ? "· broken" : ""}
                </span>
                {link.to_page && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => onSelectPage(link.to_page?.id)}
                  >
                    Open
                  </Button>
                )}
              </div>
            ))}
          </div>
          <div className="space-y-2">
            <p className="font-medium">Backlinks</p>
            {page.incoming_links.length === 0 && (
              <p className="text-muted-foreground">No backlinks yet.</p>
            )}
            {page.incoming_links.map((link) => (
              <div key={link.id} className="flex items-center justify-between gap-2 rounded-lg border p-2">
                <span>[[{link.from_page.title}]]</span>
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => onSelectPage(link.from_page.id)}
                >
                  Open
                </Button>
              </div>
            ))}
          </div>
        </div>

        {showHistory && (
          <div className="space-y-2">
            <p className="font-medium">History</p>
            {historyQuery.isLoading && (
              <p className="text-muted-foreground">Loading history…</p>
            )}
            {historyQuery.data?.map((revision) => (
              <div key={revision.id} className="rounded-lg border p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium capitalize">
                    {formatRevisionReason(revision.edited_reason)}
                  </span>
                  <time className="text-xs text-muted-foreground">
                    {formatDate(revision.edited_at)}
                  </time>
                </div>
                {revision.summary && (
                  <p className="mt-1 text-muted-foreground">{revision.summary}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
