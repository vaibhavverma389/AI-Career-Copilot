"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowUpRight,
  Award,
  Briefcase,
  CalendarClock,
  Clock,
  Target,
  TrendingUp,
  XCircle,
} from "lucide-react";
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
  ErrorState,
  Skeleton,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import type { AnalyticsSummary } from "@/lib/types";
import { formatDate, humanizeStatus, statusBadgeClass } from "@/lib/utils";

export default function DashboardPage() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["analytics"],
    queryFn: () => apiFetch<AnalyticsSummary>("/v1/analytics"),
  });

  const kpis = data
    ? [
        { label: "Total Applications", value: data.total_applications, icon: Briefcase, hint: `${data.total_jobs_saved} jobs saved` },
        { label: "Pending Pipeline", value: data.pending_applications, icon: Clock, hint: "Saved through assessment" },
        { label: "Interviews", value: data.interviews, icon: TrendingUp, hint: "Active interview rounds" },
        { label: "Offers", value: data.offers, icon: Award, hint: `${data.rejections} rejections recorded` },
        {
          label: "Avg Match Score",
          value: data.average_match_score !== null ? `${data.average_match_score.toFixed(1)}%` : "—",
          icon: Target,
          hint: "Not a hiring probability",
        },
      ]
    : [];

  return (
    <AppShell
      title="Dashboard"
      subtitle="Live database metrics across your résumés, saved jobs, matches, and applications."
      actions={
        <Link href="/matches">
          <Button size="sm">
            Run match <ArrowUpRight className="h-3.5 w-3.5" />
          </Button>
        </Link>
      }
    >
      {isLoading ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-24 w-full" />
            ))}
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-72 w-full" />
            <Skeleton className="h-72 w-full" />
          </div>
        </div>
      ) : error ? (
        <ErrorState
          message={error instanceof Error ? error.message : "Failed to load analytics."}
          onRetry={() => void refetch()}
        />
      ) : !data ? null : (
        <div className="space-y-6">
          {/* KPI Cards */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {kpis.map((item) => {
              const Icon = item.icon;
              return (
                <Card key={item.label}>
                  <CardContent className="p-4">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-medium text-[var(--muted-foreground)]">{item.label}</p>
                      <Icon className="h-4 w-4 text-[var(--muted-foreground)]" />
                    </div>
                    <p className="mt-2 text-2xl font-semibold tabular-nums tracking-tight">
                      {item.value}
                    </p>
                    <p className="mt-0.5 text-[11px] text-[var(--muted-foreground)]">{item.hint}</p>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          {data.total_resumes === 0 && data.total_jobs_saved === 0 ? (
            <EmptyState
              title="Start building your career workspace"
              description="Upload or paste your first résumé, add a target job description, and run an explainable hybrid match."
              action={
                <div className="flex gap-2">
                  <Link href="/resumes">
                    <Button size="sm">Add Résumé</Button>
                  </Link>
                  <Link href="/jobs">
                    <Button size="sm" variant="outline">
                      Add Job
                    </Button>
                  </Link>
                </div>
              }
            />
          ) : (
            <>
              <div className="grid gap-4 lg:grid-cols-2">
                {/* Weekly Application Trends */}
                <Card>
                  <CardHeader>
                    <CardTitle>Application Trends</CardTitle>
                    <CardDescription>Last 6 weeks from actual tracked application records</CardDescription>
                  </CardHeader>
                  <CardContent className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={data.application_trends}>
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                        <XAxis dataKey="period" tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} />
                        <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "var(--card)",
                            borderColor: "var(--border)",
                            borderRadius: 8,
                            fontSize: 12,
                          }}
                        />
                        <Bar dataKey="applications" name="Applications" fill="#3652d9" radius={[4, 4, 0, 0]} />
                        <Bar dataKey="interviews" name="Interviews/Offers" fill="#10b981" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </CardContent>
                </Card>

                {/* Most Requested Skills */}
                <Card>
                  <CardHeader>
                    <CardTitle>Most Requested Skills</CardTitle>
                    <CardDescription>Frequency across your saved job descriptions</CardDescription>
                  </CardHeader>
                  <CardContent className="h-64">
                    {data.most_requested_skills.length === 0 ? (
                      <div className="flex h-full items-center justify-center text-xs text-[var(--muted-foreground)]">
                        Save job descriptions to aggregate skill demand.
                      </div>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={data.most_requested_skills.slice(0, 7)} layout="vertical">
                          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
                          <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: "var(--muted-foreground)" }} />
                          <YAxis
                            type="category"
                            dataKey="skill"
                            width={100}
                            tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                          />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "var(--card)",
                              borderColor: "var(--border)",
                              borderRadius: 8,
                              fontSize: 12,
                            }}
                          />
                          <Bar dataKey="count" name="Jobs requesting" fill="#5b7cfa" radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    )}
                  </CardContent>
                </Card>
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                {/* Skill Gaps */}
                <Card>
                  <CardHeader>
                    <CardTitle>Top Skill Gaps</CardTitle>
                    <CardDescription>Missing skills across computed matches</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {data.skill_gaps.length === 0 ? (
                      <p className="text-xs text-[var(--muted-foreground)]">
                        Run job matches to identify recurring skill gaps.
                      </p>
                    ) : (
                      <ul className="space-y-2.5">
                        {data.skill_gaps.slice(0, 6).map((gap) => (
                          <li key={gap.skill} className="flex items-center justify-between text-sm">
                            <span>{gap.skill}</span>
                            <Badge variant="warning">{gap.count} job(s)</Badge>
                          </li>
                        ))}
                      </ul>
                    )}
                  </CardContent>
                </Card>

                {/* Status Breakdown */}
                <Card>
                  <CardHeader>
                    <CardTitle>Pipeline Breakdown</CardTitle>
                    <CardDescription>Current count across all 8 statuses</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-2 gap-2.5">
                      {data.status_breakdown.map((s) => (
                        <div
                          key={s.status}
                          className="flex items-center justify-between rounded-lg border border-[var(--border)] px-3 py-2"
                        >
                          <span className="text-xs text-[var(--muted-foreground)]">
                            {humanizeStatus(s.status)}
                          </span>
                          <span className="text-sm font-semibold tabular-nums">{s.count}</span>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                {/* Upcoming Deadlines */}
                <Card>
                  <CardHeader>
                    <CardTitle className="flex items-center gap-1.5">
                      <CalendarClock className="h-4 w-4 text-[var(--muted-foreground)]" />
                      Upcoming Deadlines
                    </CardTitle>
                    <CardDescription>Tracked applications and saved roles</CardDescription>
                  </CardHeader>
                  <CardContent>
                    {data.upcoming_deadlines.length === 0 ? (
                      <p className="text-xs text-[var(--muted-foreground)]">No upcoming deadlines recorded.</p>
                    ) : (
                      <ul className="space-y-2.5">
                        {data.upcoming_deadlines.slice(0, 5).map((dl) => (
                          <li
                            key={dl.id}
                            className="flex items-start justify-between gap-2 rounded-lg border border-[var(--border)] p-2.5"
                          >
                            <div className="min-w-0">
                              <p className="truncate text-xs font-medium">{dl.role_title}</p>
                              <p className="truncate text-[11px] text-[var(--muted-foreground)]">
                                {dl.company_name}
                              </p>
                            </div>
                            <div className="shrink-0 text-right">
                              <p className="text-[11px] font-medium tabular-nums">
                                {formatDate(dl.deadline_date)}
                              </p>
                              <span
                                className={`mt-0.5 inline-flex rounded px-1.5 py-0.5 text-[10px] font-medium ${statusBadgeClass(dl.status)}`}
                              >
                                {humanizeStatus(dl.status)}
                              </span>
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </CardContent>
                </Card>
              </div>
              <div className="flex items-center gap-2 text-[11px] text-[var(--muted-foreground)]">
                <XCircle className="h-3.5 w-3.5" />
                <span>
                  Rejections ({data.rejections}) and match averages are computed strictly from live
                  database records.
                </span>
              </div>
            </>
          )}
        </div>
      )}
    </AppShell>
  );
}
