import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "Unknown";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function humanizeStatus(status: string): string {
  return status
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export const APPLICATION_STATUS_META = [
  { key: "saved", label: "Saved", color: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300" },
  { key: "drafted", label: "Drafted", color: "bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300" },
  { key: "applied", label: "Applied", color: "bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300" },
  { key: "assessment", label: "Assessment", color: "bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300" },
  { key: "interview", label: "Interview", color: "bg-violet-50 text-violet-700 dark:bg-violet-950/60 dark:text-violet-300" },
  { key: "offered", label: "Offered", color: "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300" },
  { key: "rejected", label: "Rejected", color: "bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300" },
  { key: "withdrawn", label: "Withdrawn", color: "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400" },
] as const;

export function statusBadgeClass(status: string): string {
  return (
    APPLICATION_STATUS_META.find((m) => m.key === status)?.color ??
    "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
  );
}
