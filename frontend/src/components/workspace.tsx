"use client";

import { useState } from "react";
import { ContactsApp } from "@/components/contacts-app";
import { BrainApp } from "@/components/brain/brain-app";
import { Button } from "@/components/ui/button";

type WorkspaceTab = "brain" | "contacts";

export function Workspace() {
  const [tab, setTab] = useState<WorkspaceTab>("brain");

  return (
    <div className="min-h-screen">
      <nav className="sticky top-0 z-20 border-b bg-background/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-3">
          <Button
            type="button"
            size="sm"
            variant={tab === "brain" ? "default" : "ghost"}
            onClick={() => setTab("brain")}
          >
            Second Brain
          </Button>
          <Button
            type="button"
            size="sm"
            variant={tab === "contacts" ? "default" : "ghost"}
            onClick={() => setTab("contacts")}
          >
            Contacts
          </Button>
        </div>
      </nav>
      {tab === "brain" ? <BrainApp /> : <ContactsApp />}
    </div>
  );
}
