"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  BrainApi,
  type NewsletterRule,
  type NewsletterRuleAction,
  type NewsletterRuleKind,
} from "@/lib/api/brain";
import { errorDetail } from "@/components/brain/helpers";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const SELECT_CLASS =
  "border-input h-9 w-full rounded-md border bg-transparent px-3 text-sm";

export function NewsletterRules() {
  const queryClient = useQueryClient();
  const [kind, setKind] = useState<NewsletterRuleKind>("sender");
  const [pattern, setPattern] = useState("");
  const [action, setAction] = useState<NewsletterRuleAction>("record");

  const rulesQuery = useQuery({
    queryKey: ["brain", "newsletter-rules"],
    queryFn: () => BrainApi.newsletterRules(),
  });

  const createRule = useMutation({
    mutationFn: () => BrainApi.createNewsletterRule({ kind, pattern, action }),
    onSuccess: () => {
      toast.success("Rule saved. It applies on the next Composio fetch.");
      setPattern("");
      queryClient.invalidateQueries({ queryKey: ["brain", "newsletter-rules"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to save this rule."));
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Curation rules</CardTitle>
        <CardDescription>
          Rules run automatically right after a Composio fetch. Sender rules match the sender name
          or address; keyword rules match the subject and content. Sender rules win over keyword
          rules, and the oldest matching rule wins.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <form
          className="grid gap-3 md:grid-cols-[120px_1fr_170px_auto] md:items-end"
          onSubmit={(event) => {
            event.preventDefault();
            createRule.mutate();
          }}
        >
          <div className="space-y-2">
            <Label htmlFor="rule-kind">Match</Label>
            <select
              id="rule-kind"
              className={SELECT_CLASS}
              value={kind}
              onChange={(event) => setKind(event.target.value as NewsletterRuleKind)}
            >
              <option value="sender">Sender</option>
              <option value="keyword">Keyword</option>
            </select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="rule-pattern">Pattern</Label>
            <Input
              id="rule-pattern"
              placeholder={kind === "sender" ? "Daily Dose" : "webinar invite"}
              value={pattern}
              onChange={(event) => setPattern(event.target.value)}
              required
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="rule-action">Action</Label>
            <select
              id="rule-action"
              className={SELECT_CLASS}
              value={action}
              onChange={(event) => setAction(event.target.value as NewsletterRuleAction)}
            >
              <option value="record">Record into wiki</option>
              <option value="dismiss">Dismiss</option>
            </select>
          </div>
          <Button type="submit" disabled={createRule.isPending}>
            {createRule.isPending ? "Saving…" : "Add rule"}
          </Button>
        </form>

        {rulesQuery.isLoading && (
          <p className="text-muted-foreground">Loading rules…</p>
        )}
        {rulesQuery.isError && (
          <p className="text-destructive">Unable to load rules.</p>
        )}
        {rulesQuery.data && rulesQuery.data.length === 0 && (
          <p className="text-muted-foreground">
            No rules yet. Add one to record good senders automatically or dismiss noise.
          </p>
        )}
        <div className="space-y-2">
          {rulesQuery.data?.map((rule) => (
            <RuleRow key={rule.id} rule={rule} />
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function RuleRow({ rule }: { rule: NewsletterRule }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [draftPattern, setDraftPattern] = useState(rule.pattern);
  const [draftAction, setDraftAction] = useState<NewsletterRuleAction>(rule.action);

  const updateRule = useMutation({
    mutationFn: (
      body: Partial<Pick<NewsletterRule, "pattern" | "action" | "enabled">>,
    ) => BrainApi.updateNewsletterRule(rule.id, body),
    onSuccess: () => {
      toast.success("Rule updated.");
      setEditing(false);
      queryClient.invalidateQueries({ queryKey: ["brain", "newsletter-rules"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to update this rule."));
    },
  });

  const removeRule = useMutation({
    mutationFn: () => BrainApi.removeNewsletterRule(rule.id),
    onSuccess: () => {
      toast.success("Rule deleted.");
      queryClient.invalidateQueries({ queryKey: ["brain", "newsletter-rules"] });
    },
    onError: (error: unknown) => {
      toast.error(errorDetail(error, "Unable to delete this rule."));
    },
  });

  return (
    <div className="rounded-lg border p-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full border px-2 py-0.5 text-xs capitalize">
            {rule.kind}
          </span>
          {editing ? (
            <form
              className="flex flex-wrap items-center gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                updateRule.mutate({ pattern: draftPattern, action: draftAction });
              }}
            >
              <Input
                aria-label={`Pattern for ${rule.kind} rule`}
                className="h-8 w-56"
                value={draftPattern}
                onChange={(event) => setDraftPattern(event.target.value)}
                required
              />
              <select
                aria-label="Rule action"
                className="border-input h-8 rounded-md border bg-transparent px-2 text-sm"
                value={draftAction}
                onChange={(event) =>
                  setDraftAction(event.target.value as NewsletterRuleAction)
                }
              >
                <option value="record">Record into wiki</option>
                <option value="dismiss">Dismiss</option>
              </select>
              <Button type="submit" size="sm" disabled={updateRule.isPending}>
                {updateRule.isPending ? "Saving…" : "Save"}
              </Button>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => {
                  setDraftPattern(rule.pattern);
                  setDraftAction(rule.action);
                  setEditing(false);
                }}
              >
                Cancel
              </Button>
            </form>
          ) : (
            <>
              <span className="font-medium">{rule.pattern}</span>
              <span className="text-muted-foreground">
                → {rule.action === "record" ? "record into wiki" : "dismiss"}
              </span>
            </>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1 text-xs">
            <input
              type="checkbox"
              checked={rule.enabled}
              aria-label={`Enable ${rule.kind} rule for ${rule.pattern}`}
              disabled={updateRule.isPending}
              onChange={(event) =>
                updateRule.mutate({ enabled: event.target.checked })
              }
            />
            Enabled
          </label>
          {!editing && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setEditing(true)}
            >
              Edit
            </Button>
          )}
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={removeRule.isPending}
            onClick={() => removeRule.mutate()}
          >
            Delete
          </Button>
        </div>
      </div>
    </div>
  );
}
