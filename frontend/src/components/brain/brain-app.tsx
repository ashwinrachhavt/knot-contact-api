"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useBrainWS } from "@/hooks/use-brain-ws";
import { IngestPanel } from "@/components/brain/ingest-panel";
import { AskPanel } from "@/components/brain/ask-panel";
import { LintPanel } from "@/components/brain/lint-panel";
import { NewsletterPanel } from "@/components/brain/newsletter-panel";
import { VaultPanel } from "@/components/brain/vault-panel";
import {
  SourceReader,
  type SourceReaderTarget,
} from "@/components/brain/source-reader";
import { Button } from "@/components/ui/button";

type BrainTab = "ingest" | "ask" | "lint" | "inbox" | "vault";

const TABS: Array<{ id: BrainTab; label: string }> = [
  { id: "ingest", label: "Ingest" },
  { id: "ask", label: "Ask" },
  { id: "lint", label: "Lint" },
  { id: "inbox", label: "Newsletter inbox" },
  { id: "vault", label: "Vault" },
];

export function BrainApp() {
  const queryClient = useQueryClient();
  useBrainWS(queryClient);
  const [tab, setTab] = useState<BrainTab>("ingest");
  const [selectedPageId, setSelectedPageId] = useState<number | undefined>();
  const [readerTarget, setReaderTarget] = useState<SourceReaderTarget | null>(null);

  const openPage = (pageId: number) => {
    setSelectedPageId(pageId);
    setTab("vault");
  };

  const openSource = (target: SourceReaderTarget) => {
    setReaderTarget(target);
  };

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-10">
      <header className="space-y-2">
        <h1 className="text-3xl font-semibold">Second Brain</h1>
        <p className="text-muted-foreground">
          Your LLM Wiki: raw sources stay read-only, every claim names its source, pages link with
          [[wikilinks]], and lint keeps the vault honest. Newsletters from Gmail can be recorded
          through Composio.
        </p>
      </header>
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Second brain sections">
        {TABS.map((item) => (
          <Button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={tab === item.id}
            size="sm"
            variant={tab === item.id ? "default" : "outline"}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </Button>
        ))}
      </div>
      {tab === "ingest" && <IngestPanel onOpenPage={openPage} />}
      {tab === "ask" && <AskPanel onOpenPage={openPage} onOpenSource={openSource} />}
      {tab === "lint" && <LintPanel onOpenPage={openPage} onOpenSource={openSource} />}
      {tab === "inbox" && <NewsletterPanel onOpenPage={openPage} />}
      {tab === "vault" && (
        <VaultPanel
          selectedPageId={selectedPageId}
          onSelectPage={setSelectedPageId}
          onOpenSource={openSource}
        />
      )}
      {readerTarget && (
        <SourceReader
          key={`${readerTarget.sourceId}-${readerTarget.highlight ?? ""}`}
          target={readerTarget}
          onClose={() => setReaderTarget(null)}
          onOpenPage={(pageId) => {
            setReaderTarget(null);
            openPage(pageId);
          }}
        />
      )}
    </div>
  );
}
