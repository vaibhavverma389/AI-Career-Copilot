"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Clock,
  Kanban,
  Plus,
  Search,
  Table2,
  Trash2,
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
  Input,
  Label,
  Select,
  Skeleton,
  Textarea,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type {
  ApplicationRecord,
  ApplicationStatus,
  JobRecord,
  PaginatedResponse,
} from "@/lib/types";
import {
  APPLICATION_STATUS_META,
  formatDate,
  humanizeStatus,
  statusBadgeClass,
} from "@/lib/utils";

export default function ApplicationsPage() {
  const qc = useQueryClient();
  const [view, setView] = useState<"kanban" | "table">("kanban");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [showAdd, setShowAdd] = useState(false);
  const [newJobId, setNewJobId] = useState("");
  const [newStatus, setNewStatus] = useState<ApplicationStatus>("saved");
  const [newNotes, setNewNotes] = useState("");
  const [selectedApp, setSelectedApp] = useState<ApplicationRecord | null>(null);
  const [draggedId, setDraggedId] = useState<string | null>(null);

  const params = new URLSearchParams({ page_size: "200" });
  if (search.trim()) params.set("search", search.trim());
  if (statusFilter !== "all") params.set("status", statusFilter);

  const appsQuery = useQuery({
    queryKey: ["applications", search, statusFilter],
    queryFn: () => apiFetch<PaginatedResponse<ApplicationRecord>>(`/v1/applications?${params.toString()}`),
  });

  const jobsQuery = useQuery({
    queryKey: ["jobs-all"],
    queryFn: () => apiFetch<PaginatedResponse<JobRecord>>("/v1/jobs?page_size=100"),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      apiFetch<ApplicationRecord>("/v1/applications", {
        method: "POST",
        body: JSON.stringify({
          job_id: newJobId || jobsQuery.data?.items[0]?.id,
          status: newStatus,
          notes: newNotes,
        }),
      }),
    onSuccess: () => {
      toast.success("Application added to tracker.");
      setShowAdd(false);
      setNewNotes("");
      void qc.invalidateQueries({ queryKey: ["applications"] });
      void qc.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not add application."),
  });

  const updateStatusMutation = useMutation({
    mutationFn: ({ id, status, status_note }: { id: string; status: ApplicationStatus; status_note?: string }) =>
      apiFetch<ApplicationRecord>(`/v1/applications/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, status_note }),
      }),
    onSuccess: (updated) => {
      toast.success(`Moved to ${humanizeStatus(updated.status)}.`);
      setSelectedApp(updated);
      void qc.invalidateQueries({ queryKey: ["applications"] });
      void qc.invalidateQueries({ queryKey: ["analytics"] });
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Update failed."),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiFetch(`/v1/applications/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Application deleted.");
      setSelectedApp(null);
      void qc.invalidateQueries({ queryKey: ["applications"] });
      void qc.invalidateQueries({ queryKey: ["analytics"] });
    },
  });

  const apps = appsQuery.data?.items ?? [];

  return (
    <AppShell
      title="Application Tracker"
      subtitle="Manage all 8 pipeline stages with Kanban drag-and-drop, table filters, and status audit history."
      actions={
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg bg-[var(--muted)] p-0.5">
            <button
              type="button"
              onClick={() => setView("kanban")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium ${
                view === "kanban" ? "bg-[var(--card)] shadow-xs" : "text-[var(--muted-foreground)]"
              }`}
            >
              <Kanban className="h-3.5 w-3.5" /> Kanban
            </button>
            <button
              type="button"
              onClick={() => setView("table")}
              className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs font-medium ${
                view === "table" ? "bg-[var(--card)] shadow-xs" : "text-[var(--muted-foreground)]"
              }`}
            >
              <Table2 className="h-3.5 w-3.5" /> Table
            </button>
          </div>
          <Button size="sm" onClick={() => setShowAdd((s) => !s)}>
            <Plus className="h-3.5 w-3.5" /> Track Job
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        {showAdd && (
          <Card>
            <CardContent className="grid gap-3 p-4 md:grid-cols-12 md:items-end">
              <div className="space-y-1 md:col-span-5">
                <Label>Saved Job</Label>
                <Select value={newJobId || jobsQuery.data?.items[0]?.id || ""} onChange={(e) => setNewJobId(e.target.value)}>
                  {jobsQuery.data?.items.map((j) => (
                    <option key={j.id} value={j.id}>
                      {j.title} — {j.company_name}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1 md:col-span-3">
                <Label>Initial Status</Label>
                <Select value={newStatus} onChange={(e) => setNewStatus(e.target.value as ApplicationStatus)}>
                  {APPLICATION_STATUS_META.map((st) => (
                    <option key={st.key} value={st.key}>
                      {st.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="space-y-1 md:col-span-3">
                <Label>Notes</Label>
                <Input value={newNotes} onChange={(e) => setNewNotes(e.target.value)} placeholder="Optional note..." />
              </div>
              <div className="md:col-span-1">
                <Button
                  className="w-full"
                  size="sm"
                  onClick={() => createMutation.mutate()}
                  disabled={createMutation.isPending || !jobsQuery.data?.items.length}
                >
                  Add
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[var(--muted-foreground)]" />
            <Input
              className="pl-9"
              placeholder="Filter by company, role, or notes..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <Select className="w-44" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All statuses</option>
            {APPLICATION_STATUS_META.map((st) => (
              <option key={st.key} value={st.key}>
                {st.label}
              </option>
            ))}
          </Select>
        </div>

        {appsQuery.isLoading ? (
          <Skeleton className="h-96 w-full" />
        ) : apps.length === 0 ? (
          <EmptyState
            title="No tracked applications"
            description="Track any saved job to manage statuses, deadlines, follow-ups, notes, and transition history."
            action={
              <Button size="sm" onClick={() => setShowAdd(true)}>
                <Plus className="h-3.5 w-3.5" /> Track first application
              </Button>
            }
          />
        ) : view === "kanban" ? (
          <div className="flex gap-3 overflow-x-auto pb-4">
            {APPLICATION_STATUS_META.map((col) => {
              const colApps = apps.filter((a) => a.status === col.key);
              return (
                <div
                  key={col.key}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={() => {
                    if (draggedId) {
                      updateStatusMutation.mutate({ id: draggedId, status: col.key });
                      setDraggedId(null);
                    }
                  }}
                  className="w-64 shrink-0 rounded-xl border border-[var(--border)] bg-[var(--muted)]/40 p-2.5"
                >
                  <div className="mb-2.5 flex items-center justify-between px-1">
                    <span className="text-xs font-semibold">{col.label}</span>
                    <Badge variant="outline">{colApps.length}</Badge>
                  </div>
                  <div className="space-y-2">
                    {colApps.map((app) => (
                      <div
                        key={app.id}
                        draggable
                        onDragStart={() => setDraggedId(app.id)}
                        onClick={() => setSelectedApp(app)}
                        className="cursor-pointer rounded-lg border border-[var(--border)] bg-[var(--card)] p-3 shadow-xs transition hover:border-[var(--primary)]"
                      >
                        <p className="text-xs font-semibold leading-snug">{app.role_title}</p>
                        <p className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">
                          {app.company_name}
                        </p>
                        <div className="mt-2 flex flex-wrap items-center justify-between gap-1 text-[10px] text-[var(--muted-foreground)]">
                          {app.match_score !== null ? (
                            <Badge variant="info">{app.match_score.toFixed(0)}% match</Badge>
                          ) : (
                            <span>No match yet</span>
                          )}
                          {app.deadline_date && <span>Due {formatDate(app.deadline_date)}</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <Card className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-[var(--border)] bg-[var(--muted)]/50 text-[var(--muted-foreground)]">
                <tr>
                  <th className="p-3 font-medium">Company</th>
                  <th className="p-3 font-medium">Role</th>
                  <th className="p-3 font-medium">Status</th>
                  <th className="p-3 font-medium">Match</th>
                  <th className="p-3 font-medium">Deadline</th>
                  <th className="p-3 font-medium">Follow-up</th>
                  <th className="p-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {apps.map((app) => (
                  <tr key={app.id} className="border-b border-[var(--border)] last:border-0 hover:bg-[var(--muted)]/30">
                    <td className="p-3 font-medium">{app.company_name}</td>
                    <td className="p-3">{app.role_title}</td>
                    <td className="p-3">
                      <span className={`inline-flex rounded px-2 py-0.5 text-[11px] font-medium ${statusBadgeClass(app.status)}`}>
                        {humanizeStatus(app.status)}
                      </span>
                    </td>
                    <td className="p-3 tabular-nums">
                      {app.match_score !== null ? `${app.match_score.toFixed(1)}%` : "—"}
                    </td>
                    <td className="p-3 tabular-nums">{formatDate(app.deadline_date)}</td>
                    <td className="p-3 tabular-nums">{formatDate(app.follow_up_date)}</td>
                    <td className="p-3 text-right">
                      <Button size="sm" variant="outline" onClick={() => setSelectedApp(app)}>
                        History
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}

        {/* Details & Status History Drawer */}
        {selectedApp && (
          <div className="fixed inset-0 z-50 flex justify-end">
            <div className="fixed inset-0 bg-black/40" onClick={() => setSelectedApp(null)} />
            <div className="relative z-10 flex h-full w-full max-w-md flex-col border-l border-[var(--border)] bg-[var(--card)] p-5 shadow-2xl overflow-y-auto">
              <div className="flex items-start justify-between gap-2 border-b border-[var(--border)] pb-3">
                <div>
                  <h2 className="text-base font-semibold">{selectedApp.role_title}</h2>
                  <p className="text-xs text-[var(--muted-foreground)]">{selectedApp.company_name}</p>
                </div>
                <Button size="icon" variant="ghost" onClick={() => setSelectedApp(null)}>
                  <X className="h-4 w-4" />
                </Button>
              </div>

              <div className="mt-4 space-y-4 text-xs">
                <div className="space-y-1">
                  <Label>Move Status</Label>
                  <Select
                    value={selectedApp.status}
                    onChange={(e) =>
                      updateStatusMutation.mutate({
                        id: selectedApp.id,
                        status: e.target.value as ApplicationStatus,
                      })
                    }
                  >
                    {APPLICATION_STATUS_META.map((st) => (
                      <option key={st.key} value={st.key}>
                        {st.label}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="space-y-1">
                  <Label>Notes</Label>
                  <Textarea rows={3} defaultValue={selectedApp.notes} readOnly />
                </div>

                <div className="space-y-2 border-t border-[var(--border)] pt-3">
                  <p className="flex items-center gap-1.5 font-semibold">
                    <Clock className="h-3.5 w-3.5" /> Status History ({selectedApp.events.length})
                  </p>
                  <ul className="space-y-2">
                    {selectedApp.events.map((evt) => (
                      <li key={evt.id} className="rounded-lg border border-[var(--border)] p-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium">
                            {evt.from_status ? `${humanizeStatus(evt.from_status)} → ` : ""}
                            {humanizeStatus(evt.to_status)}
                          </span>
                          <span className="text-[10px] text-[var(--muted-foreground)]">
                            {formatDate(evt.created_at)}
                          </span>
                        </div>
                        {evt.note && (
                          <p className="mt-1 text-[11px] text-[var(--muted-foreground)]">{evt.note}</p>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>

                <Button
                  variant="destructive"
                  size="sm"
                  className="w-full"
                  onClick={() => deleteMutation.mutate(selectedApp.id)}
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete Application
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
