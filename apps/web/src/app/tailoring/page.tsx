"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  Download,
  FileCheck2,
  ShieldCheck,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { AppShell } from "@/components/app-shell";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Label,
  Select,
} from "@/components/ui/primitives";
import { apiFetch, downloadAuthenticatedFile } from "@/lib/api";
import type { DraftRecord, JobRecord, PaginatedResponse, ResumeSummary } from "@/lib/types";

export default function TailoringPage() {
  const qc = useQueryClient();
  const [resumeId, setResumeId] = useState("");
  const [jobId, setJobId] = useState("");
  const [activeDraftId, setActiveDraftId] = useState<string | null>(null);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: () => apiFetch<ResumeSummary[]>("/v1/resumes"),
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs-all"],
    queryFn: () => apiFetch<PaginatedResponse<JobRecord>>("/v1/jobs?page_size=100"),
  });
  const draftsQuery = useQuery({
    queryKey: ["drafts", "tailored_resume"],
    queryFn: () => apiFetch<DraftRecord[]>("/v1/drafts?draft_type=tailored_resume"),
  });

  const effectiveResumeId = resumeId || resumesQuery.data?.[0]?.id || "";
  const effectiveJobId = jobId || jobsQuery.data?.items[0]?.id || "";

  const generateMutation = useMutation({
    mutationFn: () =>
      apiFetch<DraftRecord>("/v1/drafts", {
        method: "POST",
        body: JSON.stringify({
          draft_type: "tailored_resume",
          resume_id: effectiveResumeId,
          job_id: effectiveJobId,
        }),
      }),
    onSuccess: (d) => {
      toast.success("Tailoring suggestions generated with evidence citations.");
      setActiveDraftId(d.id);
      void qc.invalidateQueries({ queryKey: ["drafts", "tailored_resume"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Generation failed."),
  });

  const decideMutation = useMutation({
    mutationFn: ({ draftId, changeId, status }: { draftId: string; changeId: string; status: "accepted" | "rejected" }) =>
      apiFetch<DraftRecord>(`/v1/drafts/${draftId}`, {
        method: "PATCH",
        body: JSON.stringify({ change_decisions: [{ change_id: changeId, status }] }),
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["drafts", "tailored_resume"] }),
  });

  const approveMutation = useMutation({
    mutationFn: (draftId: string) =>
      apiFetch<DraftRecord>(`/v1/drafts/${draftId}/approve`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Draft approved. You may now export the tailored PDF.");
      void qc.invalidateQueries({ queryKey: ["drafts", "tailored_resume"] });
    },
  });

  const activeDraft =
    draftsQuery.data?.find((d) => d.id === activeDraftId) ?? draftsQuery.data?.[0] ?? null;

  return (
    <AppShell
      title="AI Résumé Tailoring Studio"
      subtitle="RAG-powered side-by-side comparison preserving factual résumé evidence. Accept or reject every edit manually."
    >
      <div className="space-y-6">
        <Card>
          <CardContent className="grid gap-4 p-4 md:grid-cols-12 md:items-end">
            <div className="space-y-1 md:col-span-5">
              <Label>Source Résumé</Label>
              <Select value={effectiveResumeId} onChange={(e) => setResumeId(e.target.value)}>
                {resumesQuery.data?.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.title} (v{r.version})
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1 md:col-span-5">
              <Label>Target Job</Label>
              <Select value={effectiveJobId} onChange={(e) => setJobId(e.target.value)}>
                {jobsQuery.data?.items.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.title} — {j.company_name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-2">
              <Button
                className="w-full"
                onClick={() => generateMutation.mutate()}
                disabled={generateMutation.isPending || !effectiveResumeId || !effectiveJobId}
              >
                <FileCheck2 className="h-4 w-4" />
                {generateMutation.isPending ? "Generating..." : "Generate"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {!activeDraft ? (
          <EmptyState
            title="No tailoring drafts yet"
            description="Generate a RAG tailoring draft to inspect side-by-side suggestions grounded in your verified evidence chunks."
          />
        ) : (
          <div className="space-y-4">
            <Card>
              <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
                <div>
                  <CardTitle className="text-base">{activeDraft.title}</CardTitle>
                  <CardDescription>
                    Model: {activeDraft.model_version} · Status: {activeDraft.approval_status.replace("_", " ")}
                  </CardDescription>
                </div>
                <div className="flex flex-wrap gap-2">
                  {activeDraft.approval_status !== "approved" && (
                    <Button size="sm" onClick={() => approveMutation.mutate(activeDraft.id)}>
                      <ShieldCheck className="h-3.5 w-3.5" /> Approve for Export
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={activeDraft.approval_status !== "approved"}
                    onClick={() =>
                      void downloadAuthenticatedFile(
                        `/v1/drafts/${activeDraft.id}/export?format=pdf`,
                        "tailored-resume.pdf",
                      )
                    }
                  >
                    <Download className="h-3.5 w-3.5" /> Export PDF
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {(activeDraft.structured_payload.fact_check_warnings?.length ?? 0) > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="h-4 w-4" /> Fact-Check Review Notices
                    </div>
                    <ul className="mt-1 list-disc pl-4">
                      {activeDraft.structured_payload.fact_check_warnings?.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="font-medium text-[var(--muted-foreground)]">
                    Keywords absent from source résumé (add only if genuinely known):
                  </span>
                  {(activeDraft.structured_payload.keyword_recommendations ?? []).map((kw) => (
                    <Badge key={kw} variant="warning">
                      {kw}
                    </Badge>
                  ))}
                </div>
              </CardContent>
            </Card>

            {/* Side-by-side Diff Cards */}
            {(activeDraft.structured_payload.changes ?? []).map((ch) => (
              <Card key={ch.id}>
                <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 pb-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">{ch.section}</Badge>
                    <CardTitle className="text-sm">{ch.target_name}</CardTitle>
                    <Badge
                      variant={
                        ch.status === "accepted"
                          ? "success"
                          : ch.status === "rejected"
                            ? "danger"
                            : "warning"
                      }
                    >
                      {ch.status}
                    </Badge>
                  </div>
                  <div className="flex gap-1.5">
                    <Button
                      size="sm"
                      variant={ch.status === "accepted" ? "default" : "outline"}
                      onClick={() =>
                        decideMutation.mutate({
                          draftId: activeDraft.id,
                          changeId: ch.id,
                          status: "accepted",
                        })
                      }
                    >
                      <Check className="h-3.5 w-3.5" /> Accept
                    </Button>
                    <Button
                      size="sm"
                      variant={ch.status === "rejected" ? "destructive" : "outline"}
                      onClick={() =>
                        decideMutation.mutate({
                          draftId: activeDraft.id,
                          changeId: ch.id,
                          status: "rejected",
                        })
                      }
                    >
                      <X className="h-3.5 w-3.5" /> Reject
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-lg border border-[var(--border)] bg-[var(--muted)]/40 p-3">
                      <p className="mb-1 text-[10px] font-semibold uppercase text-[var(--muted-foreground)]">
                        Original
                      </p>
                      <p className="leading-relaxed">{ch.original_text}</p>
                    </div>
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 dark:border-emerald-900/60 dark:bg-emerald-950/20">
                      <p className="mb-1 text-[10px] font-semibold uppercase text-emerald-700 dark:text-emerald-300">
                        Suggested Revision
                      </p>
                      <p className="leading-relaxed">{ch.suggested_text}</p>
                    </div>
                  </div>
                  <div className="text-[11px] text-[var(--muted-foreground)]">
                    <span className="font-medium">Rationale:</span> {ch.rationale}
                    {ch.evidence_excerpt ? (
                      <span className="block mt-1">
                        <span className="font-medium">Cited Evidence:</span> “{ch.evidence_excerpt}”
                      </span>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
