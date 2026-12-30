"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  Briefcase,
  ExternalLink,
  Plus,
  Search,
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
  Skeleton,
  Textarea,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type { JobRecord, PaginatedResponse } from "@/lib/types";
import { formatDate } from "@/lib/utils";

export default function JobsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [workMode, setWorkMode] = useState("all");
  const [bookmarkedOnly, setBookmarkedOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [showAdd, setShowAdd] = useState(false);

  const [companyName, setCompanyName] = useState("");
  const [title, setTitle] = useState("");
  const [officialUrl, setOfficialUrl] = useState("");
  const [rawDescription, setRawDescription] = useState("");
  const [deadline, setDeadline] = useState("");

  const params = new URLSearchParams({
    page: String(page),
    page_size: "12",
  });
  if (search.trim()) params.set("search", search.trim());
  if (workMode !== "all") params.set("work_mode", workMode);
  if (bookmarkedOnly) params.set("bookmarked", "true");

  const jobsQuery = useQuery({
    queryKey: ["jobs", search, workMode, bookmarkedOnly, page],
    queryFn: () => apiFetch<PaginatedResponse<JobRecord>>(`/v1/jobs?${params.toString()}`),
  });

  const createJob = useMutation({
    mutationFn: () =>
      apiFetch<JobRecord>("/v1/jobs", {
        method: "POST",
        body: JSON.stringify({
          raw_description: rawDescription,
          official_url: officialUrl.trim() || null,
          company_name: companyName.trim() || null,
          title: title.trim() || null,
          application_deadline: deadline || null,
        }),
      }),
    onSuccess: () => {
      toast.success("Job parsed and saved. Unverified fields are marked Unknown.");
      setShowAdd(false);
      setCompanyName("");
      setTitle("");
      setOfficialUrl("");
      setRawDescription("");
      setDeadline("");
      void qc.invalidateQueries({ queryKey: ["jobs"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not add job."),
  });

  const bookmarkMutation = useMutation({
    mutationFn: (id: string) => apiFetch<JobRecord>(`/v1/jobs/${id}/bookmark`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["jobs"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/jobs/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Job removed.");
      void qc.invalidateQueries({ queryKey: ["jobs"] });
    },
  });

  const trackMutation = useMutation({
    mutationFn: (jobId: string) =>
      apiFetch("/v1/applications", {
        method: "POST",
        body: JSON.stringify({ job_id: jobId, status: "saved" }),
      }),
    onSuccess: () => toast.success("Added to Application Tracker."),
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not track job."),
  });

  return (
    <AppShell
      title="Job Management"
      subtitle="Save postings with official URLs, extract requirements, detect duplicates, and flag unknown metadata."
      actions={
        <Button size="sm" onClick={() => setShowAdd((s) => !s)}>
          <Plus className="h-3.5 w-3.5" /> Add Job
        </Button>
      }
    >
      <div className="space-y-5">
        {showAdd && (
          <Card>
            <CardHeader>
              <CardTitle>Paste Job Description</CardTitle>
              <CardDescription>
                Missing fields (compensation, deadline, work mode) are explicitly marked Unknown — never guessed.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid gap-3 md:grid-cols-2">
                <div className="space-y-1">
                  <Label>Company (optional override)</Label>
                  <Input value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="Auto-extracted if blank" />
                </div>
                <div className="space-y-1">
                  <Label>Role Title (optional override)</Label>
                  <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-extracted if blank" />
                </div>
                <div className="space-y-1">
                  <Label>Official Application URL</Label>
                  <Input value={officialUrl} onChange={(e) => setOfficialUrl(e.target.value)} placeholder="https://careers.company.com/..." />
                </div>
                <div className="space-y-1">
                  <Label>Deadline (optional)</Label>
                  <Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
                </div>
              </div>
              <div className="space-y-1">
                <Label>Job Description</Label>
                <Textarea
                  rows={6}
                  value={rawDescription}
                  onChange={(e) => setRawDescription(e.target.value)}
                  placeholder="Paste full job description including required & preferred skills..."
                />
              </div>
              <div className="flex justify-end gap-2">
                <Button variant="outline" size="sm" onClick={() => setShowAdd(false)}>
                  Cancel
                </Button>
                <Button
                  size="sm"
                  onClick={() => createJob.mutate()}
                  disabled={createJob.isPending || rawDescription.trim().length < 30}
                >
                  {createJob.isPending ? "Extracting..." : "Extract & Save Job"}
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        {/* Filters */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[var(--muted-foreground)]" />
            <Input
              className="pl-9"
              placeholder="Search company, role, location, or skills..."
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          <Select
            className="w-40"
            value={workMode}
            onChange={(e) => {
              setWorkMode(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">All modes</option>
            <option value="remote">Remote</option>
            <option value="hybrid">Hybrid</option>
            <option value="onsite">Onsite</option>
            <option value="unknown">Unknown</option>
          </Select>
          <Button
            variant={bookmarkedOnly ? "default" : "outline"}
            size="sm"
            onClick={() => {
              setBookmarkedOnly((b) => !b);
              setPage(1);
            }}
          >
            <Bookmark className="h-3.5 w-3.5" /> Bookmarked
          </Button>
        </div>

        {/* Job Cards */}
        {jobsQuery.isLoading ? (
          <div className="grid gap-4 md:grid-cols-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-52 w-full" />
            ))}
          </div>
        ) : (jobsQuery.data?.items.length ?? 0) === 0 ? (
          <EmptyState
            title="No jobs found"
            description="Paste a job description and official URL to extract structured requirements and evaluate your fit."
            action={
              <Button size="sm" onClick={() => setShowAdd(true)}>
                <Plus className="h-3.5 w-3.5" /> Add first job
              </Button>
            }
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {jobsQuery.data?.items.map((job) => (
              <Card key={job.id} className="flex flex-col">
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <CardTitle className="truncate text-sm">{job.title}</CardTitle>
                      <CardDescription className="truncate">{job.company_name}</CardDescription>
                    </div>
                    <div className="flex items-center gap-1">
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7"
                        onClick={() => bookmarkMutation.mutate(job.id)}
                        aria-label="Toggle bookmark"
                      >
                        <Bookmark
                          className={`h-3.5 w-3.5 ${
                            job.is_bookmarked ? "fill-amber-400 text-amber-500" : "text-[var(--muted-foreground)]"
                          }`}
                        />
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7"
                        onClick={() => deleteMutation.mutate(job.id)}
                        aria-label="Delete job"
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-500" />
                      </Button>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col space-y-3 text-xs">
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant="outline">{job.location}</Badge>
                    <Badge variant="outline">{job.work_mode}</Badge>
                    <Badge variant="outline">{job.experience_level}</Badge>
                    <Badge variant="warning">Unverified Posting</Badge>
                    {job.is_demo && <Badge variant="info">DEMO</Badge>}
                  </div>
                  <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[11px] text-[var(--muted-foreground)]">
                    <span>Comp: {job.compensation_text}</span>
                    <span>Deadline: {formatDate(job.application_deadline)}</span>
                    <span className="col-span-2 truncate">Eligibility: {job.graduation_eligibility}</span>
                  </div>
                  <div>
                    <p className="mb-1 text-[11px] font-medium text-[var(--muted-foreground)]">
                      Required Skills ({job.required_skills.length})
                    </p>
                    <div className="flex flex-wrap gap-1">
                      {job.required_skills.slice(0, 7).map((sk) => (
                        <Badge key={sk} variant="default">
                          {sk}
                        </Badge>
                      ))}
                      {job.required_skills.length === 0 && (
                        <span className="text-[11px] text-[var(--muted-foreground)]">Unknown</span>
                      )}
                    </div>
                  </div>
                  <div className="mt-auto flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-3">
                    <div className="flex gap-1.5">
                      <Link href={`/matches?jobId=${job.id}`}>
                        <Button size="sm" variant="default">
                          Match
                        </Button>
                      </Link>
                      <Button size="sm" variant="outline" onClick={() => trackMutation.mutate(job.id)}>
                        <Briefcase className="h-3 w-3" /> Track
                      </Button>
                    </div>
                    {job.official_url && (
                      <a
                        href={job.official_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--primary)] hover:underline"
                      >
                        Official URL <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}

        {jobsQuery.data && jobsQuery.data.total_pages > 1 && (
          <div className="flex items-center justify-between text-xs text-[var(--muted-foreground)]">
            <span>
              Page {jobsQuery.data.page} of {jobsQuery.data.total_pages} ({jobsQuery.data.total} jobs)
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <Button
                size="sm"
                variant="outline"
                disabled={page >= jobsQuery.data.total_pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
