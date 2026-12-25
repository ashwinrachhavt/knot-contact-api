"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { BrainApi } from "@/lib/api/brain";
import { formatDate } from "@/components/brain/helpers";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export type SourceReaderTarget = {
  sourceId: number;
  highlight?: string;
  pageId?: number;
  pageTitle?: string;
};

interface SourceReaderProps {
  target: SourceReaderTarget;
  onClose: () => void;
  onOpenPage: (pageId: number) => void;
}

export function SourceReader({ target, onClose, onOpenPage }: SourceReaderProps) {
  const sourceQuery = useQuery({
    queryKey: ["brain", "source", target.sourceId],
    queryFn: () => BrainApi.source(target.sourceId),
  });

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  const source = sourceQuery.data;
  const rawText = source?.raw_text ?? "";
  const range = findHighlightRange(rawText, target.highlight);
  const pageId = target.pageId;

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Raw source reader"
    >
      <Card className="my-8 w-full max-w-3xl">
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <p className="text-xs uppercase text-muted-foreground">
                {source ? `raw/${source.slug}.md` : "Raw source"}
              </p>
              <CardTitle>{source?.title ?? "Loading source…"}</CardTitle>
            </div>
            <div className="flex flex-wrap gap-2">
              {pageId !== undefined && (
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => onOpenPage(pageId)}
                >
                  Back to {target.pageTitle ?? "claim page"}
                </Button>
              )}
              <Button type="button" size="sm" variant="outline" onClick={onClose}>
                Close
              </Button>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {sourceQuery.isLoading && (
            <p className="text-muted-foreground">Loading raw source…</p>
          )}
          {sourceQuery.isError && (
            <p className="text-destructive">Unable to load this raw source.</p>
          )}
          {source && (
            <>
              <dl className="grid gap-2 md:grid-cols-2">
                <div>
                  <dt className="text-xs uppercase text-muted-foreground">URL</dt>
                  <dd className="break-all">
                    {source.url ? (
                      <a
                        className="underline"
                        href={source.url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {source.url}
                      </a>
                    ) : (
                      <span className="text-muted-foreground">No URL recorded</span>
                    )}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs uppercase text-muted-foreground">Captured</dt>
                  <dd>{formatDate(source.captured_at)}</dd>
                </div>
                {source.tags.length > 0 && (
                  <div className="md:col-span-2">
                    <dt className="text-xs uppercase text-muted-foreground">Tags</dt>
                    <dd className="mt-1 flex flex-wrap gap-1">
                      {source.tags.map((tag) => (
                        <span key={tag} className="rounded-full border px-2 py-0.5 text-xs">
                          #{tag}
                        </span>
                      ))}
                    </dd>
                  </div>
                )}
              </dl>

              {target.highlight && (
                <div className="rounded-lg border p-3">
                  <p className="text-xs uppercase text-muted-foreground">Cited claim</p>
                  <p className="mt-1">{target.highlight}</p>
                </div>
              )}

              <div>
                <p className="mb-2 text-xs uppercase text-muted-foreground">
                  Raw text (read-only)
                </p>
                <pre className="whitespace-pre-wrap rounded-lg bg-secondary p-3 font-sans">
                  {range ? (
                    <>
                      {rawText.slice(0, range[0])}
                      <mark className="rounded bg-yellow-200 px-0.5 text-black dark:bg-yellow-400/70">
                        {rawText.slice(range[0], range[1])}
                      </mark>
                      {rawText.slice(range[1])}
                    </>
                  ) : (
                    rawText
                  )}
                </pre>
                {target.highlight && !range && (
                  <p className="mt-2 text-xs text-muted-foreground">
                    The cited sentence was not found verbatim in the raw text.
                  </p>
                )}
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function findHighlightRange(rawText: string, target?: string): [number, number] | null {
  if (!rawText || !target) {
    return null;
  }
  const trimmed = target.trim();
  if (!trimmed) {
    return null;
  }
  const direct = rawText.indexOf(trimmed);
  if (direct >= 0) {
    return [direct, direct + trimmed.length];
  }
  const relaxed = trimmed.split(/\s+/).map(escapeRegExp).join("\\s+");
  const match = new RegExp(relaxed, "i").exec(rawText);
  if (!match) {
    return null;
  }
  return [match.index, match.index + match[0].length];
}
