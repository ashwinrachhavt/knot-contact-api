"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { BrainApi, type IngestResult } from "@/lib/api/brain";
import { errorDetail, formatDate, splitList } from "@/components/brain/helpers";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

interface IngestPanelProps {
  onOpenPage: (pageId: number) => void;
}

export function IngestPanel({ onOpenPage }: IngestPanelProps) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [tags, setTags] = useState("");
  const [entities, setEntities] = useState("");
  const [lastResult, setLastResult] = useState<IngestResult | null>(null);

  const sourcesQuery = useQuery({
    queryKey: ["brain", "sources"],
    queryFn: () => BrainApi.sources(),
  });

  const ingest = useMutation({
    mutationFn: () =>
      BrainApi.ingest({
        title,
        text,
        url: url.trim() || undefined,
        tags: splitList(tags),
        entities: splitList(entities),
      }),
    onSuccess: (result) => {
      setLastResult(result);
      setTitle("");
      setUrl("");
      setText("");
      setTags("");
      setEntities("");
      toast.success("Source stored in raw/ and ingested into the wiki.");
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to ingest this source."));
    },
  });

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Ingest a source</CardTitle>
          <CardDescription>
            Raw sources are written to raw/ once and stay read-only. The ingest returns three main
            points, finds existing pages before creating new ones, and records claims with provenance.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              ingest.mutate();
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="ingest-title">Title</Label>
              <Input
                id="ingest-title"
                placeholder="Redis in production"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                required
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ingest-url">Source URL (optional)</Label>
              <Input
                id="ingest-url"
                type="url"
                placeholder="https://example.com/article"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="ingest-text">Content</Label>
              <Textarea
                id="ingest-text"
                className="min-h-48"
                placeholder="Paste the article, transcript or note…"
                value={text}
                onChange={(event) => setText(event.target.value)}
                required
              />
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="ingest-tags">Tags (comma separated)</Label>
                <Input
                  id="ingest-tags"
                  placeholder="research, tool"
                  value={tags}
                  onChange={(event) => setTags(event.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="ingest-entities">Pages to touch (optional)</Label>
                <Input
                  id="ingest-entities"
                  placeholder="Redis, Celery"
                  value={entities}
                  onChange={(event) => setEntities(event.target.value)}
                />
              </div>
            </div>
            <Button type="submit" disabled={ingest.isPending}>
              {ingest.isPending ? "Ingesting…" : "Ingest source"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <div className="space-y-6">
        {lastResult && (
          <Card>
            <CardHeader>
              <CardTitle>Ingested: {lastResult.source.title}</CardTitle>
              <CardDescription>{lastResult.summary}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <div>
                <p className="mb-2 font-medium">Three main points</p>
                <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
                  {lastResult.key_points.map((point, index) => (
                    <li key={index}>{point}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="mb-2 font-medium">Pages touched</p>
                <div className="flex flex-wrap gap-2">
                  {lastResult.pages.map((entry) => (
                    <Button
                      key={`${entry.page.id}-${entry.created ? "new" : "old"}`}
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() => onOpenPage(entry.page.id)}
                    >
                      {entry.page.title} {entry.created ? "(new)" : "(updated)"}
                    </Button>
                  ))}
                </div>
              </div>
              <p className="text-muted-foreground">
                {lastResult.claims_created} claim(s) with provenance · {lastResult.links_created}{" "}
                reciprocal link(s) · raw/{lastResult.source.slug}.md
              </p>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Raw sources</CardTitle>
            <CardDescription>Immutable raw/ files, newest first.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {sourcesQuery.isLoading && <p className="text-muted-foreground">Loading sources…</p>}
            {sourcesQuery.isError && (
              <p className="text-destructive">Unable to load raw sources.</p>
            )}
            {sourcesQuery.data && sourcesQuery.data.length === 0 && (
              <p className="text-muted-foreground">
                No raw sources yet. Ingest one above or record a newsletter from the inbox.
              </p>
            )}
            {sourcesQuery.data?.map((source) => (
              <div key={source.id} className="rounded-lg border p-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{source.title}</p>
                    <p className="text-xs text-muted-foreground">
                      raw/{source.slug}.md · {source.kind} · {formatDate(source.captured_at)}
                    </p>
                  </div>
                  <span className="rounded-full bg-secondary px-2 py-0.5 text-xs">
                    {source.claim_count} claim(s)
                  </span>
                </div>
                {source.key_points.length > 0 && (
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-muted-foreground">
                    {source.key_points.slice(0, 3).map((point, index) => (
                      <li key={index}>{point}</li>
                    ))}
                  </ul>
                )}
                {source.tags.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {source.tags.map((tag) => (
                      <span key={tag} className="rounded-full border px-2 py-0.5 text-xs">
                        #{tag}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
