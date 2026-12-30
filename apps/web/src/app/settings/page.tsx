"use client";

import React, { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { ShieldAlert, Save, Trash2 } from "lucide-react";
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
  Input,
  Label,
  Select,
} from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

export default function SettingsPage() {
  const { user, refreshProfile, logout } = useAuth();
  const { setTheme } = useTheme();

  const [fullName, setFullName] = useState("");
  const [headline, setHeadline] = useState("");
  const [university, setUniversity] = useState("");
  const [degree, setDegree] = useState("");
  const [gradYear, setGradYear] = useState("");
  const [githubUrl, setGithubUrl] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [targetRoles, setTargetRoles] = useState("");
  const [preferredLocations, setPreferredLocations] = useState("");
  const [expectedMin, setExpectedMin] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [workModes, setWorkModes] = useState<Array<"remote" | "hybrid" | "onsite">>(["remote", "hybrid"]);
  const [deleteConfirm, setDeleteConfirm] = useState("");

  useEffect(() => {
    if (!user) return;
    setFullName(user.full_name);
    setHeadline(user.headline);
    setUniversity(user.university);
    setDegree(user.degree);
    setGradYear(user.graduation_year ? String(user.graduation_year) : "");
    setGithubUrl(user.github_url ?? "");
    setLinkedinUrl(user.linkedin_url ?? "");
    setTargetRoles(user.preferences.target_roles.join(", "));
    setPreferredLocations(user.preferences.preferred_locations.join(", "));
    setExpectedMin(user.preferences.expected_compensation_min ? String(user.preferences.expected_compensation_min) : "");
    setCurrency(user.preferences.compensation_currency);
    setWorkModes(user.preferences.work_modes);
  }, [user]);

  const saveProfile = useMutation({
    mutationFn: () =>
      apiFetch("/v1/profile", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName,
          headline,
          university,
          degree,
          graduation_year: gradYear ? Number(gradYear) : null,
          github_url: githubUrl.trim() || null,
          linkedin_url: linkedinUrl.trim() || null,
        }),
      }),
    onSuccess: async () => {
      await refreshProfile();
      toast.success("Profile updated.");
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not save profile."),
  });

  const savePrefs = useMutation({
    mutationFn: () =>
      apiFetch("/v1/profile/preferences", {
        method: "PUT",
        body: JSON.stringify({
          target_roles: targetRoles.split(",").map((s) => s.trim()).filter(Boolean),
          preferred_locations: preferredLocations.split(",").map((s) => s.trim()).filter(Boolean),
          work_modes: workModes,
          expected_compensation_min: expectedMin ? Number(expectedMin) : null,
          compensation_currency: currency,
          theme: "system",
        }),
      }),
    onSuccess: async () => {
      await refreshProfile();
      toast.success("Career preferences updated.");
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Could not save preferences."),
  });

  const consentMutation = useMutation({
    mutationFn: (granted: boolean) =>
      apiFetch("/v1/profile/consent", {
        method: "POST",
        body: JSON.stringify({ ai_consent_granted: granted }),
      }),
    onSuccess: async () => {
      await refreshProfile();
      toast.success("AI processing consent updated.");
    },
  });

  const deleteAccount = useMutation({
    mutationFn: () => apiFetch("/v1/profile", { method: "DELETE" }),
    onSuccess: () => {
      toast.success("Account and all associated data permanently deleted.");
      logout();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "Deletion failed."),
  });

  function toggleWorkMode(mode: "remote" | "hybrid" | "onsite") {
    setWorkModes((prev) =>
      prev.includes(mode) ? prev.filter((m) => m !== mode) : [...prev, mode],
    );
  }

  return (
    <AppShell
      title="Settings & Privacy"
      subtitle="Manage your profile, career preferences, AI processing consent, and data deletion controls."
    >
      <div className="grid max-w-4xl gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Candidate Profile</CardTitle>
            <CardDescription>Used for résumé exports and eligibility evaluation.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-2">
            <div className="space-y-1">
              <Label>Full Name</Label>
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Headline</Label>
              <Input value={headline} onChange={(e) => setHeadline(e.target.value)} placeholder="CS Student · Backend Engineering" />
            </div>
            <div className="space-y-1">
              <Label>University</Label>
              <Input value={university} onChange={(e) => setUniversity(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Degree</Label>
              <Input value={degree} onChange={(e) => setDegree(e.target.value)} />
            </div>
            <div className="space-y-1">
              <Label>Graduation Year</Label>
              <Input type="number" value={gradYear} onChange={(e) => setGradYear(e.target.value)} placeholder="2027" />
            </div>
            <div className="space-y-1">
              <Label>GitHub URL</Label>
              <Input value={githubUrl} onChange={(e) => setGithubUrl(e.target.value)} placeholder="https://github.com/username" />
            </div>
            <div className="space-y-1 md:col-span-2">
              <Label>LinkedIn URL</Label>
              <Input value={linkedinUrl} onChange={(e) => setLinkedinUrl(e.target.value)} placeholder="https://linkedin.com/in/username" />
            </div>
            <div className="md:col-span-2">
              <Button size="sm" onClick={() => saveProfile.mutate()} disabled={saveProfile.isPending}>
                <Save className="h-3.5 w-3.5" /> Save Profile
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Career Preferences</CardTitle>
            <CardDescription>Drives hard eligibility evaluation separately from match scores.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid gap-3 md:grid-cols-2">
              <div className="space-y-1">
                <Label>Target Roles (comma-separated)</Label>
                <Input value={targetRoles} onChange={(e) => setTargetRoles(e.target.value)} placeholder="Backend Intern, SDE I" />
              </div>
              <div className="space-y-1">
                <Label>Preferred Locations (comma-separated)</Label>
                <Input value={preferredLocations} onChange={(e) => setPreferredLocations(e.target.value)} placeholder="Bengaluru, Remote" />
              </div>
              <div className="space-y-1">
                <Label>Expected Min Compensation</Label>
                <Input type="number" value={expectedMin} onChange={(e) => setExpectedMin(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label>Currency</Label>
                <Select value={currency} onChange={(e) => setCurrency(e.target.value)}>
                  <option value="USD">USD</option>
                  <option value="INR">INR</option>
                  <option value="EUR">EUR</option>
                  <option value="GBP">GBP</option>
                </Select>
              </div>
            </div>
            <div className="space-y-1">
              <Label>Preferred Work Modes</Label>
              <div className="flex flex-wrap gap-2">
                {(["remote", "hybrid", "onsite"] as const).map((m) => (
                  <Button
                    key={m}
                    size="sm"
                    variant={workModes.includes(m) ? "default" : "outline"}
                    onClick={() => toggleWorkMode(m)}
                  >
                    {m}
                  </Button>
                ))}
              </div>
            </div>
            <Button size="sm" onClick={() => savePrefs.mutate()} disabled={savePrefs.isPending}>
              <Save className="h-3.5 w-3.5" /> Save Preferences
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span>External AI Consent &amp; Appearance</span>
              <Badge variant={user?.ai_consent_granted ? "success" : "warning"}>
                {user?.ai_consent_granted ? "Gemini Enabled (when key set)" : "Offline Deterministic Mode"}
              </Badge>
            </CardTitle>
            <CardDescription>
              Résumés and job descriptions are only sent to the external Gemini API after your explicit consent.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center justify-between gap-3">
            <Button
              size="sm"
              variant={user?.ai_consent_granted ? "outline" : "default"}
              onClick={() => consentMutation.mutate(!user?.ai_consent_granted)}
            >
              {user?.ai_consent_granted ? "Revoke External AI Consent" : "Grant External AI Consent"}
            </Button>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => setTheme("light")}>
                Light
              </Button>
              <Button size="sm" variant="outline" onClick={() => setTheme("dark")}>
                Dark
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="border-rose-200 dark:border-rose-900/60">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-rose-700 dark:text-rose-400">
              <ShieldAlert className="h-4 w-4" /> Danger Zone — Account &amp; Data Deletion
            </CardTitle>
            <CardDescription>
              Permanently deletes your profile, uploaded PDFs, résumés, jobs, matches, drafts, and application history.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-3">
            <Input
              className="max-w-xs"
              placeholder='Type "DELETE" to confirm'
              value={deleteConfirm}
              onChange={(e) => setDeleteConfirm(e.target.value)}
            />
            <Button
              variant="destructive"
              size="sm"
              disabled={deleteConfirm !== "DELETE" || deleteAccount.isPending}
              onClick={() => deleteAccount.mutate()}
            >
              <Trash2 className="h-3.5 w-3.5" /> Permanently Delete Account
            </Button>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
