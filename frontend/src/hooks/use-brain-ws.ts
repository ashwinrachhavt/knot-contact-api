"use client";

import { useEffect } from "react";
import type { QueryClient } from "@tanstack/react-query";
import { openBrainSocket } from "@/lib/api/brain";

type BrainEvent = { type: string; payload?: Record<string, unknown> };

export function useBrainWS(queryClient: QueryClient) {
  useEffect(() => {
    const ws = openBrainSocket();

    ws.onmessage = (event: MessageEvent<string>) => {
      try {
        const payload = JSON.parse(event.data) as BrainEvent;
        if (typeof payload.type === "string" && payload.type.startsWith("brain.")) {
          queryClient.invalidateQueries({ queryKey: ["brain"] });
        }
      } catch (error) {
        console.error("Failed to parse brain websocket payload", error);
      }
    };

    return () => {
      ws.close();
    };
  }, [queryClient]);
}
