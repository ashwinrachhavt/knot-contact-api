"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useBrainWS } from "@/hooks/use-brain-ws";
import { IngestPanel } from "@/components/brain/ingest-panel";
import { AskPanel } from "@/components/brain/ask-panel";
import { LintPanel } from "@/components/brain/lint-panel";
import { NewsletterPanel } from "@/components/brain/newsletter-panel";
import { VaultPanel } from "@/components/brain/vault-panel";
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

  const openPage = (pageId: number) => {
    setSelectedPageId(pageId);
    setTab("vault");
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
      {tab === "ask" && <AskPanel onOpenPage={openPage} />}
      {tab === "lint" && <LintPanel onOpenPage={openPage} />}
      {tab === "inbox" && <NewsletterPanel />}
      {tab === "vault" && (
        <VaultPanel selectedPageId={selectedPageId} onSelectPage={setSelectedPageId} />
      )}
    </div>
  );
}
