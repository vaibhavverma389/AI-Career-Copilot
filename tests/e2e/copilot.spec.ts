import { expect, test } from "@playwright/test";

test.describe("AI Career Copilot End-to-End Flows", () => {
  test("launches synthetic demo mode, inspects dashboard, jobs, matches, tailoring, drafts, and tracker", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: /Evidence-grounded job matching/i })).toBeVisible();

    await page.getByRole("button", { name: /Try Synthetic Demo Mode/i }).click();
    await page.waitForURL("**/dashboard");
    await expect(page.getByText(/Synthetic Demo Mode/i)).toBeVisible();
    await expect(page.getByText("Total Applications")).toBeVisible();

    // Resumes view
    await page.getByRole("link", { name: "Résumés" }).click();
    await page.waitForURL("**/resumes");
    await expect(page.getByText(/Facts Verified/i)).toBeVisible();

    // Jobs view
    await page.getByRole("link", { name: "Jobs" }).click();
    await page.waitForURL("**/jobs");
    await expect(page.getByText(/Meridian Systems/i)).toBeVisible();

    // Matches view with disclaimer
    await page.getByRole("link", { name: "Matching" }).click();
    await page.waitForURL("**/matches");
    await expect(page.getByText(/NOT a probability of being hired/i)).toBeVisible();
    await expect(page.getByText(/Hard Eligibility Evaluation/i)).toBeVisible();

    // Tailoring studio
    await page.getByRole("link", { name: "Tailoring Studio" }).click();
    await page.waitForURL("**/tailoring");
    await page.getByRole("button", { name: "Generate" }).click();
    await expect(page.getByText(/Original/i)).toBeVisible();
    await expect(page.getByText(/Suggested Revision/i)).toBeVisible();

    // Assistant draft human approval gate
    await page.getByRole("link", { name: "Assistant Drafts" }).click();
    await page.waitForURL("**/assistant");
    await page.getByRole("button", { name: "Create Draft" }).click();
    await expect(page.getByRole("button", { name: "Approve Draft" })).toBeVisible();
    await page.getByRole("button", { name: "Approve Draft" }).click();
    await expect(page.getByRole("button", { name: "Export" })).toBeEnabled();

    // Application tracker Kanban + Table
    await page.getByRole("link", { name: "Tracker" }).click();
    await page.waitForURL("**/applications");
    await expect(page.getByText("Saved")).toBeVisible();
    await page.getByRole("button", { name: "Table" }).click();
    await expect(page.getByRole("columnheader", { name: "Company" })).toBeVisible();
  });
});
