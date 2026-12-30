"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Copy,
  Download,
  MessageSquareText,
  Save,
  ShieldCheck,
  Trash2,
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
  Input,
  Label,
  Select,
  Textarea,
} from "@/components/ui/primitives";
import { apiFetch, downloadAuthenticatedFile } from "@/lib/api";
import type { DraftRecord, DraftType, JobRecord, PaginatedResponse, ResumeSummary } from "@/lib/types";

const DRAFT_TYPES: Array<{ value: Exclude<DraftType, "tailored_resume">; label: string }> = [
  { value: "cover_letter", label: "Cover Letter" },
  { value: "internship_email", label: "Internship Application Email" },
  { value: "recruiter_message", label: "Recruiter Message" },
  { value: "linkedin_outreach", label: "LinkedIn Outreach Message" },
  { value: "interview_followup", label: "Interview Follow-Up Email" },
  { value: "hr_inquiry", label: "HR Inquiry Draft" },
];

export default function AssistantPage() {
  const qc = useQueryClient();
  const [draftType, setDraftType] = useState<Exclude<DraftType, "tailored_resume">>("cover_letter");
  const [resumeId, setResumeId] = useState("");
  const [jobId, setJobId] = useState("");
  const [recipientName, setRecipientName] = useState("");
  const [tone, setTone] = useState<"professional" | "concise" | "enthusiastic">("professional");
  const [customContext, setCustomContext] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editedText, setEditedText] = useState<string | null>(null);

  const resumesQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: () => apiFetch<ResumeSummary[]>("/v1/resumes"),
  });
  const jobsQuery = useQuery({
    queryKey: ["jobs-all"],
    queryFn: () => apiFetch<PaginatedResponse<JobRecord>>("/v1/jobs?page_size=100"),
  });
  const draftsQuery = useQuery({
    queryKey: ["assistant-drafts"],
    queryFn: async () => {
      const all = await apiFetch<DraftRecord[]>("/v1/drafts");
      return all.filter((d) => d.draft_type !== "tailored_resume");
    },
  });

  const effectiveResumeId = resumeId || resumesQuery.data?.[0]?.id || "";
  const effectiveJobId = jobId || jobsQuery.data?.items[0]?.id || "";

  const generateMutation = useMutation({
    mutationFn: () =>
      apiFetch<DraftRecord>("/v1/drafts", {
        method: "POST",
        body: JSON.stringify({
          draft_type: draftType,
          resume_id: effectiveResumeId,
          job_id: effectiveJobId,
          recipient_name: recipientName.trim() || null,
          custom_context: customContext.trim() || null,
          tone,
        }),
      }),
    onSuccess: (created) => {
      setSelectedId(created.id);
      setEditedText(null);
      toast.success("Draft generated for review. Human approval is required before export.");
      void qc.invalidateQueries({ queryKey: ["assistant-drafts"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not generate draft."),
  });

  const saveMutation = useMutation({
    mutationFn: ({ id, content }: { id: string; content: string }) =>
      apiFetch<DraftRecord>(`/v1/drafts/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ content }),
      }),
    onSuccess: () => {
      setEditedText(null);
      toast.success("Draft edits saved.");
      void qc.invalidateQueries({ queryKey: ["assistant-drafts"] });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (id: string) => apiFetch<DraftRecord>(`/v1/drafts/${id}/approve`, { method: "POST" }),
    onSuccess: () => {
      toast.success("Draft approved. Copy and export unlocked.");
      void qc.invalidateQueries({ queryKey: ["assistant-drafts"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/drafts/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelectedId(null);
      toast.success("Draft deleted.");
      void qc.invalidateQueries({ queryKey: ["assistant-drafts"] });
    },
  });

  const active = draftsQuery.data?.find((d) => d.id === selectedId) ?? draftsQuery.data?.[0] ?? null;

  return (
    <AppShell
      title="AI Application Assistant"
      subtitle="Generate personalized drafts grounded in verified résumé evidence. Never auto-sends emails."
    >
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-4">
          <Card>
            <CardHeader>
              <CardTitle>Generate Draft</CardTitle>
              <CardDescription>All drafts start pending human review</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="space-y-1">
                <Label>Draft Type</Label>
                <Select
                  value={draftType}
                  onChange={(e) => setDraftType(e.target.value as Exclude<DraftType, "tailored_resume">)}
                >
                  {DRAFT_TYPES.map((dt) => (
                    <option key={dt.value} value={dt.value}>
                      {dt.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Résumé</Label>
                <Select value={effectiveResumeId} onChange={(e) => setResumeId(e.target.value)}>
                  {resumesQuery.data?.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.title}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1">
                <Label>Job</Label>
                <Select value={effectiveJobId} onChange={(e) => setJobId(e.target.value)}>
                  {jobsQuery.data?.items.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.title} — {j.company_name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <Label>Recipient</Label>
                  <Input value={recipientName} onChange={(e) => setRecipientName(e.target.value)} placeholder="Hiring Team" />
                </div>
                <div className="space-y-1">
                  <Label>Tone</Label>
                  <Select value={tone} onChange={(e) => setTone(e.target.value as typeof tone)}>
                    <option value="professional">Professional</option>
                    <option value="concise">Concise</option>
                    <option value="enthusiastic">Enthusiastic</option>
                  </Select>
                </div>
              </div>
              <div className="space-y-1">
                <Label>Optional context</Label>
                <Textarea
                  rows={2}
                  value={customContext}
                  onChange={(e) => setCustomContext(e.target.value)}
                  placeholder="Mention interview date, referral name, or specific interest..."
                />
              </div>
              <Button
                className="w-full"
                onClick={() => generateMutation.mutate()}
                disabled={generateMutation.isPending || !effectiveResumeId || !effectiveJobId}
              >
                <MessageSquareText className="h-4 w-4" />
                {generateMutation.isPending ? "Drafting..." : "Create Draft"}
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Draft History ({draftsQuery.data?.length ?? 0})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {draftsQuery.data?.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(d.id);
                    setEditedText(null);
                  }}
                  className={`w-full rounded-lg border p-2.5 text-left text-xs transition ${
                    d.id === active?.id
                      ? "border-[var(--primary)] bg-[var(--secondary)]/50"
                      : "border-[var(--border)] hover:bg-[var(--muted)]/60"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-semibold">{d.title}</span>
                    <Badge variant={d.approval_status === "approved" ? "success" : "warning"}>
                      {d.approval_status === "approved" ? "Approved" : "Review"}
                    </Badge>
                  </div>
                </button>
              ))}
            </CardContent>
          </Card>
        </div>

        <div className="lg:col-span-8">
          {!active ? (
            <EmptyState
              title="No outreach drafts yet"
              description="Generate a cover letter, internship email, recruiter message, LinkedIn outreach, interview follow-up, or HR inquiry."
            />
          ) : (
            <Card>
              <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
                <div>
                  <CardTitle className="text-base">{active.title}</CardTitle>
                  <CardDescription>{active.human_review_notice}</CardDescription>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={editedText === null}
                    onClick={() =>
                      saveMutation.mutate({ id: active.id, content: editedText ?? active.content })
                    }
                  >
                    <Save className="h-3.5 w-3.5" /> Save
                  </Button>
                  {active.approval_status !== "approved" && (
                    <Button size="sm" onClick={() => approveMutation.mutate(active.id)}>
                      <ShieldCheck className="h-3.5 w-3.5" /> Approve Draft
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={active.approval_status !== "approved"}
                    onClick={() => {
                      void navigator.clipboard.writeText(editedText ?? active.content);
                      toast.success("Copied approved draft.");
                    }}
                  >
                    <Copy className="h-3.5 w-3.5" /> Copy
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={active.approval_status !== "approved"}
                    onClick={() =>
                      void downloadAuthenticatedFile(
                        `/v1/drafts/${active.id}/export?format=txt`,
                        `${active.draft_type}.txt`,
                      )
                    }
                  >
                    <Download className="h-3.5 w-3.5" /> Export
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => deleteMutation.mutate(active.id)}
                    aria-label="Delete draft"
                  >
                    <Trash2 className="h-3.5 w-3.5 text-rose-600" />
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {(active.structured_payload.fact_check_warnings?.length ?? 0) > 0 && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                    <div className="flex items-center gap-1.5 font-semibold">
                      <AlertTriangle className="h-4 w-4" /> Unverified Claims Detected
                    </div>
                    <ul className="mt-1 list-disc pl-4">
                      {active.structured_payload.fact_check_warnings?.map((w) => (
                        <li key={w}>{w}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <Textarea
                  rows={14}
                  className="font-mono text-xs leading-relaxed"
                  value={editedText ?? active.content}
                  onChange={(e) => setEditedText(e.target.value)}
                />

                {active.citations.length > 0 && (
                  <div className="space-y-2 border-t border-[var(--border)] pt-3">
                    <p className="text-xs font-semibold">Cited Résumé Evidence</p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {active.citations.slice(0, 4).map((c) => (
                        <div key={c.chunk_id} className="rounded-lg border border-[var(--border)] p-2 text-[11px]">
                          <p className="font-semibold">{c.title}</p>
                          <p className="mt-0.5 line-clamp-2 text-[var(--muted-foreground)]">{c.excerpt}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </AppShell>
  );
}
