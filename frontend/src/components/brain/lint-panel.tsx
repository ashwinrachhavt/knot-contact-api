"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { BrainApi, type LintFinding } from "@/lib/api/brain";
import { errorDetail } from "@/components/brain/helpers";
import type { SourceReaderTarget } from "@/components/brain/source-reader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface LintPanelProps {
  onOpenPage: (pageId: number) => void;
  onOpenSource: (target: SourceReaderTarget) => void;
}

const SEVERITY_STYLES: Record<string, string> = {
  error: "bg-destructive/10 text-destructive",
  warn: "bg-secondary text-secondary-foreground",
  info: "bg-muted text-muted-foreground",
};

export function LintPanel({ onOpenPage, onOpenSource }: LintPanelProps) {
  const queryClient = useQueryClient();

  const lint = useMutation({
    mutationFn: () => BrainApi.lint(),
    onSuccess: (result) => {
      toast.success(
        `Lint finished: ${result.summary.findings} finding(s), nothing changed automatically.`,
      );
      queryClient.invalidateQueries({ queryKey: ["brain"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to lint the wiki."));
    },
  });

  const mergePage = useMutation({
    mutationFn: ({ keepId, duplicateId }: { keepId: number; duplicateId: number }) =>
      BrainApi.mergePage(keepId, duplicateId),
    onSuccess: (result) => {
      toast.success(`Merged ${result.duplicate.title} into ${result.keep.title}.`);
      queryClient.invalidateQueries({ queryKey: ["brain"] });
      lint.mutate();
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to merge the pages."));
    },
  });

  const result = lint.data;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Lint the wiki</CardTitle>
          <CardDescription>
            Finds broken links, orphan pages, underlinked pages, one-way links, contested claims and
            tags outside the schema. Proposed fixes only — nothing is changed until you edit a page.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-3">
          <Button type="button" onClick={() => lint.mutate()} disabled={lint.isPending}>
            {lint.isPending ? "Checking…" : "Run lint"}
          </Button>
          {result && (
            <p className="text-sm text-muted-foreground">
              {result.summary.pages_checked} page(s) checked · {result.summary.errors} error(s) ·{" "}
              {result.summary.warnings} warning(s)
            </p>
          )}
        </CardContent>
      </Card>

      {result && result.items.length === 0 && (
        <Card>
          <CardContent className="pt-6 text-sm text-muted-foreground">
            The vault is clean: no findings.
          </CardContent>
        </Card>
      )}

      {result && result.items.length > 0 && (
        <div className="grid gap-3">
          {result.items.map((finding, index) => (
            <FindingCard
              key={`${finding.kind}-${finding.page_id ?? "none"}-${index}`}
              finding={finding}
              onOpenPage={onOpenPage}
              onOpenSource={onOpenSource}
              onMerge={(keepId, duplicateId) => mergePage.mutate({ keepId, duplicateId })}
              isMerging={mergePage.isPending}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function FindingCard({
  finding,
  onOpenPage,
  onOpenSource,
  onMerge,
  isMerging,
}: {
  finding: LintFinding;
  onOpenPage: (pageId: number) => void;
  onOpenSource: (target: SourceReaderTarget) => void;
  onMerge: (keepId: number, duplicateId: number) => void;
  isMerging: boolean;
}) {
  const claims = finding.claims ?? [];
  const keepPageId = finding.keep_page_id;
  const duplicatePageId = finding.duplicate_page_id;
  const canMerge =
    finding.kind === "duplicate_page" &&
    keepPageId !== undefined &&
    duplicatePageId !== undefined;

  return (
    <Card>
      <CardContent className="space-y-2 pt-6 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`rounded-full px-2 py-0.5 text-xs uppercase ${
              SEVERITY_STYLES[finding.severity] ?? SEVERITY_STYLES.info
            }`}
          >
            {finding.severity}
          </span>
          <span className="rounded-full border px-2 py-0.5 text-xs">{finding.kind}</span>
          {finding.page_title && <span className="font-medium">{finding.page_title}</span>}
        </div>
        <p>{finding.message}</p>
        <p className="text-muted-foreground">Fix: {finding.suggested_fix}</p>
        {canMerge && (
          <Button
            type="button"
            size="sm"
            disabled={isMerging}
            onClick={() => onMerge(keepPageId, duplicatePageId)}
          >
            {isMerging
              ? "Merging…"
              : `Merge ${finding.duplicate_page_title ?? finding.page_title} into ${
                  finding.keep_page_title ?? "kept page"
                }`}
          </Button>
        )}
        {claims.length > 0 && (
          <div className="space-y-2">
            {claims.map((claim) => (
              <div key={claim.claim_id} className="rounded-lg border p-2">
                <p>{claim.text}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  source: raw/{claim.source_slug}
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="secondary"
                  className="mt-2"
                  onClick={() =>
                    onOpenSource({
                      sourceId: claim.source_id,
                      highlight: claim.text,
                      pageId: claim.page_id,
                      pageTitle: claim.page_title,
                    })
                  }
                >
                  Read source raw/{claim.source_slug}
                </Button>
              </div>
            ))}
          </div>
        )}
        {finding.page_id !== null && (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={() => onOpenPage(finding.page_id as number)}
          >
            Open page
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
