"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { BrainApi } from "@/lib/api/brain";
import { errorDetail, formatDate } from "@/components/brain/helpers";
import { NewsletterRules } from "@/components/brain/newsletter-rules";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const DEFAULT_QUERY =
  "category:promotions OR label:newsletters OR has:list-unsubscribe newer_than:14d";

const STATUS_FILTERS: Array<{ id: string; label: string }> = [
  { id: "", label: "All" },
  { id: "candidate", label: "Candidates" },
  { id: "recorded", label: "Recorded" },
  { id: "dismissed", label: "Dismissed" },
];

interface NewsletterPanelProps {
  onOpenPage: (pageId: number) => void;
}

export function NewsletterPanel({ onOpenPage }: NewsletterPanelProps) {
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [query, setQuery] = useState(DEFAULT_QUERY);
  const [maxResults, setMaxResults] = useState("10");
  const [autoRecord, setAutoRecord] = useState(false);
  const [subject, setSubject] = useState("");
  const [sender, setSender] = useState("");
  const [body, setBody] = useState("");

  const composioQuery = useQuery({
    queryKey: ["brain", "composio"],
    queryFn: () => BrainApi.composioStatus(),
  });
  const syncQuery = useQuery({
    queryKey: ["brain", "newsletter-sync"],
    queryFn: () => BrainApi.newsletterSyncStatus(),
  });
  const newslettersQuery = useQuery({
    queryKey: ["brain", "newsletters", statusFilter],
    queryFn: () => BrainApi.newsletters(statusFilter ? { status: statusFilter } : undefined),
  });

  const fetchNewsletters = useMutation({
    mutationFn: () =>
      BrainApi.fetchNewsletters({
        query,
        max_results: Number.parseInt(maxResults, 10) || 10,
        auto_record: autoRecord,
      }),
    onSuccess: (result) => {
      toast.success(
        `Fetched ${result.fetched}: ${result.created} new, ${result.skipped} already saved, ${result.recorded} recorded, ${result.rule_dismissed} dismissed by rules.`,
      );
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to fetch newsletters via Composio."));
    },
  });

  const recordNewsletter = useMutation({
    mutationFn: (id: number) => BrainApi.recordNewsletter(id),
    onSuccess: () => {
      toast.success("Good newsletter recorded as raw/ and ingested into the wiki.");
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to record this newsletter."));
    },
  });

  const dismissNewsletter = useMutation({
    mutationFn: (id: number) => BrainApi.dismissNewsletter(id),
    onSuccess: () => {
      toast.success("Newsletter dismissed.");
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to dismiss this newsletter."));
    },
  });

  const manualRecord = useMutation({
    mutationFn: () =>
      BrainApi.createNewsletter({
        subject,
        sender,
        body,
        record: true,
      }),
    onSuccess: () => {
      toast.success("Newsletter recorded into raw/ and the wiki.");
      setSubject("");
      setSender("");
      setBody("");
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to record this newsletter."));
    },
  });

  const composio = composioQuery.data;
  const lastSync = syncQuery.data?.last_sync ?? null;
  const digest = lastSync?.digest ?? null;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Daily sync</CardTitle>
          <CardDescription>
            Runs the Composio fetch once a day, records matching issues, and writes a dated digest
            page linking every newly recorded newsletter with its key points.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 text-sm">
          <div className="space-y-1">
            {syncQuery.isLoading && (
              <p className="text-muted-foreground">Checking sync status…</p>
            )}
            {syncQuery.isError && (
              <p className="text-destructive">Unable to load sync status.</p>
            )}
            {syncQuery.data && !lastSync && (
              <p className="text-muted-foreground">No daily sync has run yet.</p>
            )}
            {lastSync && (
              <p>
                Last sync: <span className="font-medium">{formatDate(lastSync.ran_at)}</span> ·{" "}
                {lastSync.fetched} fetched · {lastSync.recorded} recorded ·{" "}
                {lastSync.rule_dismissed} dismissed by rules
              </p>
            )}
            {syncQuery.data && !syncQuery.data.token_configured && (
              <p className="text-xs text-muted-foreground">
                Set <code>NEWSLETTER_SYNC_TOKEN</code> on the backend and schedule{" "}
                <code>POST /api/brain/newsletters/sync/</code> or the{" "}
                <code>sync_newsletters</code> management command once a day.
              </p>
            )}
          </div>
          {digest && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => onOpenPage(digest.id)}
            >
              Open {digest.title}
            </Button>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Composio → Gmail newsletters</CardTitle>
          <CardDescription>
            Pull newsletter issues from the connected Gmail account with Composio, then record each
            good one into raw/ and the wiki. Nothing is recorded unless you ask for it.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {composioQuery.isLoading && (
            <p className="text-muted-foreground">Checking Composio configuration…</p>
          )}
          {composio && !composio.configured && (
            <div className="space-y-2 rounded-lg border border-dashed p-3">
              <p className="font-medium">Composio is not configured yet</p>
              <ol className="list-decimal space-y-1 pl-5 text-muted-foreground">
                <li>
                  Create a Composio project API key at{" "}
                  <a
                    className="underline"
                    href={composio.dashboard_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {composio.dashboard_url}
                  </a>
                  .
                </li>
                <li>
                  Set <code>COMPOSIO_API_KEY</code> in the backend environment (and optionally{" "}
                  <code>COMPOSIO_USER_ID</code>, default <code>{composio.user_id}</code>).
                </li>
                <li>Connect the Gmail account in Composio&apos;s Connected Accounts.</li>
                <li>Restart the backend, then fetch newsletters below.</li>
              </ol>
            </div>
          )}
          {composio && composio.configured && (
            <p className="text-muted-foreground">
              Composio ready · tool <code>{composio.tool_slug}</code> · user{" "}
              <code>{composio.user_id}</code>
            </p>
          )}

          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              fetchNewsletters.mutate();
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="newsletter-query">Gmail query</Label>
              <Input
                id="newsletter-query"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
            <div className="flex flex-wrap items-end gap-4">
              <div className="w-32 space-y-2">
                <Label htmlFor="newsletter-max">Max results</Label>
                <Input
                  id="newsletter-max"
                  type="number"
                  min={1}
                  max={50}
                  value={maxResults}
                  onChange={(event) => setMaxResults(event.target.value)}
                />
              </div>
              <label className="flex items-center gap-2 pb-2">
                <input
                  type="checkbox"
                  checked={autoRecord}
                  onChange={(event) => setAutoRecord(event.target.checked)}
                />
                Record every fetched newsletter automatically
              </label>
              <Button type="submit" disabled={fetchNewsletters.isPending}>
                {fetchNewsletters.isPending ? "Fetching…" : "Fetch with Composio"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <NewsletterRules />

      <Card>
        <CardHeader>
          <CardTitle>Paste a newsletter</CardTitle>
          <CardDescription>
            No Composio key? Paste the subject and content of a good newsletter to record it
            straight away.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              manualRecord.mutate();
            }}
          >
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="manual-subject">Subject</Label>
                <Input
                  id="manual-subject"
                  placeholder="Daily Dose #12"
                  value={subject}
                  onChange={(event) => setSubject(event.target.value)}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="manual-sender">Sender</Label>
                <Input
                  id="manual-sender"
                  placeholder="Daily Dose of DS"
                  value={sender}
                  onChange={(event) => setSender(event.target.value)}
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="manual-body">Content</Label>
              <Textarea
                id="manual-body"
                className="min-h-32"
                placeholder="Paste the newsletter content…"
                value={body}
                onChange={(event) => setBody(event.target.value)}
                required
              />
            </div>
            <Button type="submit" disabled={manualRecord.isPending}>
              {manualRecord.isPending ? "Recording…" : "Record good newsletter"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Newsletter inbox</CardTitle>
          <CardDescription>
            Record every good issue into the wiki; dismiss the rest.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-sm">
          <div className="flex flex-wrap gap-2">
            {STATUS_FILTERS.map((filter) => (
              <Button
                key={filter.id || "all"}
                type="button"
                size="sm"
                variant={statusFilter === filter.id ? "default" : "outline"}
                onClick={() => setStatusFilter(filter.id)}
              >
                {filter.label}
              </Button>
            ))}
          </div>
          {newslettersQuery.isLoading && (
            <p className="text-muted-foreground">Loading newsletters…</p>
          )}
          {newslettersQuery.isError && (
            <p className="text-destructive">Unable to load newsletters.</p>
          )}
          {newslettersQuery.data && newslettersQuery.data.length === 0 && (
            <p className="text-muted-foreground">
              No newsletters in this view yet. Fetch them from Gmail or paste one above.
            </p>
          )}
          {newslettersQuery.data?.map((item) => (
            <div key={item.id} className="rounded-lg border p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="font-medium">{item.subject}</p>
                  <p className="text-xs text-muted-foreground">
                    {item.sender || "unknown sender"} · {formatDate(item.received_at)}
                  </p>
                </div>
                <span className="rounded-full bg-secondary px-2 py-0.5 text-xs capitalize">
                  {item.status}
                </span>
              </div>
              {item.snippet && <p className="mt-2 text-muted-foreground">{item.snippet}</p>}
              {item.body && item.body !== item.snippet && (
                <details className="mt-2">
                  <summary className="cursor-pointer text-xs text-muted-foreground">
                    Show full content
                  </summary>
                  <pre className="mt-2 whitespace-pre-wrap rounded-lg bg-secondary p-3 font-sans">
                    {item.body}
                  </pre>
                </details>
              )}
              <div className="mt-3 flex flex-wrap items-center gap-2">
                {item.status === "candidate" && (
                  <>
                    <Button
                      type="button"
                      size="sm"
                      disabled={recordNewsletter.isPending}
                      onClick={() => recordNewsletter.mutate(item.id)}
                    >
                      Record good newsletter
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={dismissNewsletter.isPending}
                      onClick={() => dismissNewsletter.mutate(item.id)}
                    >
                      Dismiss
                    </Button>
                  </>
                )}
                {item.status === "recorded" && item.source && (
                  <span className="text-xs text-muted-foreground">
                    Stored as raw/{item.source.slug}.md — searchable from Ask.
                  </span>
                )}
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
