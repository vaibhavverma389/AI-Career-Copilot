"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Download,
  FileText,
  FileUp,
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
  ScoreBar,
  Skeleton,
  Textarea,
} from "@/components/ui/primitives";
import { apiFetch, downloadAuthenticatedFile } from "@/lib/api";
import type { ResumeDetail, ResumeSummary } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function ResumesPage() {
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [mode, setMode] = useState<"text" | "pdf">("text");
  const [title, setTitle] = useState("");
  const [rawText, setRawText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [editingSkills, setEditingSkills] = useState<string | null>(null);
  const [editingSummary, setEditingSummary] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["resumes"],
    queryFn: () => apiFetch<ResumeSummary[]>("/v1/resumes"),
  });

  const activeId = selectedId ?? listQuery.data?.[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["resume", activeId],
    queryFn: () => apiFetch<ResumeDetail>(`/v1/resumes/${activeId}`),
    enabled: Boolean(activeId),
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      if (mode === "pdf") {
        if (!pdfFile) throw new Error("Choose a PDF file first.");
        const form = new FormData();
        form.append("file", pdfFile);
        form.append("title", title.trim() || pdfFile.name.replace(/\.pdf$/i, ""));
        form.append("is_primary", "false");
        return apiFetch<ResumeDetail>("/v1/resumes/upload", { method: "POST", body: form });
      }
      return apiFetch<ResumeDetail>("/v1/resumes", {
        method: "POST",
        body: JSON.stringify({ title: title.trim() || "Untitled Résumé", raw_text: rawText }),
      });
    },
    onSuccess: (created) => {
      toast.success("Résumé parsed and indexed. Review and confirm extracted facts.");
      setTitle("");
      setRawText("");
      setPdfFile(null);
      setSelectedId(created.id);
      void qc.invalidateQueries({ queryKey: ["resumes"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Upload failed."),
  });

  const verifyMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<ResumeDetail>(`/v1/resumes/${id}/verify`, {
        method: "POST",
        body: JSON.stringify({ confirm_all: true }),
      }),
    onSuccess: () => {
      toast.success("Extracted résumé facts verified and chunks re-indexed.");
      void qc.invalidateQueries({ queryKey: ["resumes"] });
      void qc.invalidateQueries({ queryKey: ["resume", activeId] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Verification failed."),
  });

  const saveEditsMutation = useMutation({
    mutationFn: async (resume: ResumeDetail) => {
      const updatedSkills = (editingSkills ?? resume.parsed_data.technical_skills.join(", "))
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const updatedSummary = editingSummary ?? resume.parsed_data.summary;
      return apiFetch<ResumeDetail>(`/v1/resumes/${resume.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          parsed_data: {
            ...resume.parsed_data,
            summary: updatedSummary,
            technical_skills: updatedSkills,
          },
        }),
      });
    },
    onSuccess: () => {
      setEditingSkills(null);
      setEditingSummary(null);
      toast.success("Structured résumé facts saved.");
      void qc.invalidateQueries({ queryKey: ["resumes"] });
      void qc.invalidateQueries({ queryKey: ["resume", activeId] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Save failed."),
  });

  const cloneMutation = useMutation({
    mutationFn: (id: string) =>
      apiFetch<ResumeDetail>(`/v1/resumes/${id}/versions`, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: (created) => {
      toast.success(`Created version v${created.version}.`);
      setSelectedId(created.id);
      void qc.invalidateQueries({ queryKey: ["resumes"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/resumes/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Résumé deleted.");
      setSelectedId(null);
      void qc.invalidateQueries({ queryKey: ["resumes"] });
    },
  });

  const detail = detailQuery.data;

  return (
    <AppShell
      title="AI Résumé Analyzer"
      subtitle="Upload PDFs or paste text, inspect quality diagnostics, edit extracted facts, and verify evidence."
    >
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left column: Upload & List */}
        <div className="space-y-4 lg:col-span-4">
          <Card>
            <CardHeader>
              <CardTitle>Add Résumé</CardTitle>
              <CardDescription>PDF files up to 5 MB (magic-byte verified) or pasted text</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid grid-cols-2 gap-1 rounded-lg bg-[var(--muted)] p-1">
                <button
                  type="button"
                  onClick={() => setMode("text")}
                  className={`rounded-md py-1.5 text-xs font-medium transition ${
                    mode === "text" ? "bg-[var(--card)] shadow-xs" : "text-[var(--muted-foreground)]"
                  }`}
                >
                  Paste Text
                </button>
                <button
                  type="button"
                  onClick={() => setMode("pdf")}
                  className={`rounded-md py-1.5 text-xs font-medium transition ${
                    mode === "pdf" ? "bg-[var(--card)] shadow-xs" : "text-[var(--muted-foreground)]"
                  }`}
                >
                  Upload PDF
                </button>
              </div>
              <div className="space-y-1">
                <Label htmlFor="resume-title">Title</Label>
                <Input
                  id="resume-title"
                  placeholder="e.g., Backend SDE v1"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>
              {mode === "text" ? (
                <div className="space-y-1">
                  <Label htmlFor="resume-text">Résumé text</Label>
                  <Textarea
                    id="resume-text"
                    rows={7}
                    placeholder="Paste sections: Summary, Skills, Education, Experience, Projects..."
                    value={rawText}
                    onChange={(e) => setRawText(e.target.value)}
                  />
                </div>
              ) : (
                <div className="space-y-1">
                  <Label htmlFor="resume-pdf">PDF file</Label>
                  <Input
                    id="resume-pdf"
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={(e) => setPdfFile(e.target.files?.[0] ?? null)}
                  />
                </div>
              )}
              <Button
                className="w-full"
                onClick={() => createMutation.mutate()}
                disabled={
                  createMutation.isPending ||
                  (mode === "text" ? rawText.trim().length < 30 : !pdfFile)
                }
              >
                <FileUp className="h-4 w-4" />
                {createMutation.isPending ? "Parsing & indexing..." : "Analyze Résumé"}
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Saved Versions</CardTitle>
              <CardDescription>{listQuery.data?.length ?? 0} résumé record(s)</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {listQuery.isLoading ? (
                <Skeleton className="h-20 w-full" />
              ) : (listQuery.data?.length ?? 0) === 0 ? (
                <p className="text-xs text-[var(--muted-foreground)]">No résumés added yet.</p>
              ) : (
                listQuery.data?.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => {
                      setSelectedId(r.id);
                      setEditingSkills(null);
                      setEditingSummary(null);
                    }}
                    className={`w-full rounded-lg border p-3 text-left transition ${
                      r.id === activeId
                        ? "border-[var(--primary)] bg-[var(--secondary)]/50"
                        : "border-[var(--border)] hover:bg-[var(--muted)]/60"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="truncate text-xs font-semibold">{r.title}</p>
                      <Badge variant={r.is_verified ? "success" : "warning"}>
                        {r.is_verified ? "Verified" : "Review"}
                      </Badge>
                    </div>
                    <div className="mt-1.5 flex items-center gap-2 text-[11px] text-[var(--muted-foreground)]">
                      <span>v{r.version}</span>
                      <span>·</span>
                      <span>Score {r.quality_score}/100</span>
                      <span>·</span>
                      <span>{r.skill_count} skills</span>
                    </div>
                  </button>
                ))
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right column: Detail View */}
        <div className="space-y-4 lg:col-span-8">
          {!activeId ? (
            <EmptyState
              title="Select or add a résumé"
              description="Upload a PDF or paste plain text to extract structured skills, projects, quality scores, and RAG evidence chunks."
            />
          ) : detailQuery.isLoading || !detail ? (
            <Skeleton className="h-96 w-full" />
          ) : (
            <>
              <Card>
                <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <CardTitle className="text-base">{detail.title}</CardTitle>
                      <Badge variant="outline">v{detail.version}</Badge>
                      <Badge variant={detail.is_verified ? "success" : "warning"}>
                        {detail.is_verified ? "Facts Verified" : "Pending Verification"}
                      </Badge>
                    </div>
                    <CardDescription className="mt-1">
                      Updated {formatDate(detail.updated_at)} · Model: {detail.model_version ?? "unknown"} ·{" "}
                      {detail.chunks.length} evidence chunk(s)
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {!detail.is_verified && (
                      <Button
                        size="sm"
                        onClick={() => verifyMutation.mutate(detail.id)}
                        disabled={verifyMutation.isPending}
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Confirm &amp; Verify Facts
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => cloneMutation.mutate(detail.id)}
                    >
                      <Copy className="h-3.5 w-3.5" /> New Version
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        void downloadAuthenticatedFile(
                          `/v1/resumes/${detail.id}/export-pdf`,
                          `resume-v${detail.version}.pdf`,
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => deleteMutation.mutate(detail.id)}
                      aria-label="Delete résumé"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-rose-600" />
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  {detail.prompt_injection_flags.length > 0 && (
                    <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                      <div>
                        <p className="font-semibold">Prompt-injection patterns neutralized</p>
                        <p className="mt-0.5">
                          Untrusted instructions detected and isolated: {detail.prompt_injection_flags.join(", ")}
                        </p>
                      </div>
                    </div>
                  )}

                  {/* Quality Breakdown */}
                  <div className="grid gap-4 rounded-lg border border-[var(--border)] bg-[var(--background)]/60 p-4 sm:grid-cols-2">
                    <ScoreBar label="Overall Quality" value={detail.quality_report.overall_score} />
                    <ScoreBar label="Completeness" value={detail.quality_report.completeness_score} colorClass="bg-emerald-600" />
                    <ScoreBar label="Impact & Metrics" value={detail.quality_report.impact_score} colorClass="bg-violet-600" />
                    <ScoreBar label="ATS Formatting" value={detail.quality_report.formatting_score} colorClass="bg-sky-600" />
                  </div>

                  {(detail.quality_report.missing_sections.length > 0 ||
                    detail.quality_report.formatting_recommendations.length > 0) && (
                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="rounded-lg border border-[var(--border)] p-3">
                        <p className="text-xs font-semibold">Missing Information &amp; Keywords</p>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {detail.quality_report.missing_sections.map((s) => (
                            <Badge key={s} variant="danger">
                              Missing: {s}
                            </Badge>
                          ))}
                          {detail.quality_report.keyword_suggestions.map((kw) => (
                            <Badge key={kw} variant="warning">
                              Consider: {kw}
                            </Badge>
                          ))}
                        </div>
                      </div>
                      <div className="rounded-lg border border-[var(--border)] p-3">
                        <p className="text-xs font-semibold">Recommendations</p>
                        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs text-[var(--muted-foreground)]">
                          {detail.quality_report.formatting_recommendations.slice(0, 4).map((rec) => (
                            <li key={rec}>{rec}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Editable Extracted Facts */}
              <Card>
                <CardHeader className="flex-row items-center justify-between">
                  <div>
                    <CardTitle>Editable Extracted Information</CardTitle>
                    <CardDescription>
                      Edit skills or summary to correct extraction before confirming facts.
                    </CardDescription>
                  </div>
                  <Button
                    size="sm"
                    onClick={() => saveEditsMutation.mutate(detail)}
                    disabled={saveEditsMutation.isPending || (editingSkills === null && editingSummary === null)}
                  >
                    <Save className="h-3.5 w-3.5" /> Save Changes
                  </Button>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-1">
                    <Label>Summary</Label>
                    <Textarea
                      rows={3}
                      value={editingSummary ?? detail.parsed_data.summary}
                      onChange={(e) => setEditingSummary(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Technical Skills (comma-separated)</Label>
                    <Textarea
                      rows={2}
                      value={editingSkills ?? detail.parsed_data.technical_skills.join(", ")}
                      onChange={(e) => setEditingSkills(e.target.value)}
                    />
                  </div>

                  {/* Skill Categorization */}
                  {detail.parsed_data.skill_categories.length > 0 && (
                    <div className="grid gap-2 sm:grid-cols-2">
                      {detail.parsed_data.skill_categories.map((grp) => (
                        <div key={grp.category} className="rounded-lg border border-[var(--border)] p-2.5">
                          <p className="text-[11px] font-semibold uppercase text-[var(--muted-foreground)]">
                            {grp.category}
                          </p>
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {grp.skills.map((sk) => (
                              <Badge key={sk} variant="default">
                                {sk}
                              </Badge>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Projects & Experience */}
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="space-y-2">
                      <p className="text-xs font-semibold">Projects ({detail.parsed_data.projects.length})</p>
                      {detail.parsed_data.projects.map((p, i) => (
                        <div key={`${p.name}-${i}`} className="rounded-lg border border-[var(--border)] p-3 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold">{p.name}</span>
                            {p.verified && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />}
                          </div>
                          {p.bullets[0] && (
                            <p className="mt-1 text-[var(--muted-foreground)]">{p.bullets[0]}</p>
                          )}
                        </div>
                      ))}
                    </div>
                    <div className="space-y-2">
                      <p className="text-xs font-semibold">
                        Experience &amp; Internships ({detail.parsed_data.work_experience.length + detail.parsed_data.internships.length})
                      </p>
                      {[...detail.parsed_data.work_experience, ...detail.parsed_data.internships].map((exp, i) => (
                        <div key={`${exp.company}-${i}`} className="rounded-lg border border-[var(--border)] p-3 text-xs">
                          <p className="font-semibold">
                            {exp.role} {exp.company ? `— ${exp.company}` : ""}
                          </p>
                          <p className="text-[11px] text-[var(--muted-foreground)]">
                            {exp.employment_type} · {exp.start_date || "Dates unspecified"}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </CardContent>
              </Card>

              {/* Evidence Chunks */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-1.5">
                    <FileText className="h-4 w-4 text-[var(--muted-foreground)]" />
                    RAG Evidence Chunks ({detail.chunks.length})
                  </CardTitle>
                  <CardDescription>
                    Embedding model: {detail.embedding_model ?? "none"} ({detail.embedding_dim ?? 0} dims)
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2">
                  {detail.chunks.slice(0, 8).map((c) => (
                    <div key={c.id} className="rounded-lg border border-[var(--border)] p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">{c.title}</span>
                        <div className="flex items-center gap-1.5">
                          <Badge variant="outline">{c.chunk_type}</Badge>
                          <Badge variant={c.is_verified ? "success" : "warning"}>
                            {c.is_verified ? "verified" : "unverified"}
                          </Badge>
                        </div>
                      </div>
                      <p className="mt-1 line-clamp-2 text-[var(--muted-foreground)]">{c.content}</p>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </>
          )}
        </div>
      </div>
    </AppShell>
  );
}
