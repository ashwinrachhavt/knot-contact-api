"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { BrainApi } from "@/lib/api/brain";
import { errorDetail } from "@/components/brain/helpers";
import type { SourceReaderTarget } from "@/components/brain/source-reader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

interface AskPanelProps {
  onOpenPage: (pageId: number) => void;
  onOpenSource: (target: SourceReaderTarget) => void;
}

export function AskPanel({ onOpenPage, onOpenSource }: AskPanelProps) {
  const [question, setQuestion] = useState("");

  const ask = useMutation({
    mutationFn: () => BrainApi.ask(question),
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to search the wiki."));
    },
  });

  const result = ask.data;

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>Ask the wiki</CardTitle>
          <CardDescription>
            The index is searched first, then the pages. Answers only cite claims that exist in the
            vault; when the wiki cannot answer, it says what is missing instead of filling the gap
            from memory.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-4"
            onSubmit={(event) => {
              event.preventDefault();
              ask.mutate();
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="ask-question">Question</Label>
              <Textarea
                id="ask-question"
                placeholder="What is Redis used for?"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                required
              />
            </div>
            <Button type="submit" disabled={ask.isPending}>
              {ask.isPending ? "Searching…" : "Ask"}
            </Button>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Answer</CardTitle>
          <CardDescription>
            {result
              ? `Question: ${result.question} · confidence: ${result.confidence}`
              : "Ask a question to see cited claims and their raw sources."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          {result && result.missing && (
            <div className="rounded-lg border border-dashed p-3">
              <p className="font-medium">Gap in the wiki</p>
              <p className="mt-1 text-muted-foreground">{result.missing}</p>
            </div>
          )}
          {result && result.answer && (
            <pre className="whitespace-pre-wrap rounded-lg bg-secondary p-3 font-sans">
              {result.answer}
            </pre>
          )}
          {result && result.citations.length > 0 && (
            <div className="space-y-2">
              <p className="font-medium">Citations</p>
              {result.citations.map((citation) => (
                <div key={citation.claim_id} className="rounded-lg border p-3">
                  <p>{citation.claim}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    source: raw/{citation.source_slug} · page: {citation.page_title}
                    {citation.status === "contested" ? " · contested" : ""}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        onOpenSource({
                          sourceId: citation.source_id,
                          highlight: citation.claim,
                          pageId: citation.page_id,
                          pageTitle: citation.page_title,
                        })
                      }
                    >
                      Read source raw/{citation.source_slug}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => onOpenPage(citation.page_id)}
                    >
                      Open {citation.page_title}
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
          {!result && (
            <p className="text-muted-foreground">
              Every claim in an answer links back to its page and raw source file.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
