import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { diffWords } from "@/components/studio/wordDiff";
import { ResumeStudioPage } from "./ResumeStudioPage";

vi.mock("@/api/client", () => ({
  api: {
    listJobs: vi.fn().mockResolvedValue([]),
    listTailoredResumes: vi.fn().mockResolvedValue([
      {
        id: "res-1",
        user_id: "user-1",
        job_id: null,
        master_resume_id: null,
        version: 1,
        template: "jakes_resume",
        content_json: {
          header: { full_name: "Alex Rivera", email: "alex@example.com", phone: "+1-555-0100" },
          summary: "Backend engineer with FastAPI experience.",
          summary_fact_ids: ["fact-1"],
          skills: [{ name: "Python", source_fact_ids: ["fact-1"] }],
          experiences: [
            {
              organization: "Acme",
              role: "Backend Engineer",
              start_date: "2023",
              end_date: "Present",
              bullets: [
                {
                  text: "Engineered FastAPI services.",
                  source_fact_ids: ["fact-1"],
                  edit_reason: "Tailored for backend role",
                },
              ],
            },
          ],
          projects: [],
          education: [],
          certifications: [],
          baseline: {
            summary: "Backend engineer.",
            summary_fact_ids: ["fact-1"],
            skills: [{ name: "Python", source_fact_ids: ["fact-1"] }],
            experiences: [
              {
                organization: "Acme",
                role: "Backend Engineer",
                start_date: "2023",
                end_date: "Present",
                bullets: [{ text: "Built FastAPI services.", source_fact_ids: ["fact-1"] }],
              },
            ],
          },
        },
        has_tex: true,
        has_docx: true,
        has_pdf: false,
        validation_report_json: {
          valid: true,
          ats_analysis: {
            disclaimer:
              "Deterministic local ATS checks only — does not predict or guarantee any specific employer's proprietary ATS decision.",
            keyword_match_percent: 85,
            matched_keywords: [{ keyword: "python", evidence_sections: ["skills"] }],
            missing_keywords: ["docker"],
            required_skills_matched: ["Python"],
            required_skills_missing: ["Docker"],
            preferred_skills_matched: [],
            preferred_skills_missing: [],
            present_headings: ["Summary", "Experience", "Technical Skills"],
            contact_ok: true,
            dates_ok: true,
            date_issues: [],
            pdf_checks: {},
            checks: [
              { name: "Standard section headings", passed: true, detail: "Found 3 standard sections" },
            ],
          },
        },
        created_at: "2026-12-16T00:00:00Z",
      },
    ]),
    tailorResume: vi.fn(),
    updateGeneratedResume: vi.fn(),
    analyzeGeneratedResumeATS: vi.fn(),
    regenerateTailoredResume: vi.fn(),
    deleteGeneratedResume: vi.fn(),
    getGeneratedResumeSource: vi.fn(),
    downloadTailoredResume: vi.fn(),
    fetchTailoredResumePdfBlobUrl: vi.fn(),
  },
}));

describe("ATS Resume Studio", () => {
  it("computes word-level diff accurately", () => {
    const segs = diffWords("Built FastAPI services.", "Engineered FastAPI services.");
    expect(segs.some((s) => s.type === "removed" && s.text === "Built")).toBe(true);
    expect(segs.some((s) => s.type === "added" && s.text === "Engineered")).toBe(true);
    expect(segs.some((s) => s.type === "same" && s.text === "FastAPI")).toBe(true);
  });

  it("renders Structured Editor, Layout & Typography, ATS Checks, and Review & Diff tabs", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ResumeStudioPage />
      </QueryClientProvider>
    );

    expect(await screen.findByText("Resume v1")).toBeInTheDocument();
    expect(screen.getByText("ATS Score: 85%")).toBeInTheDocument();

    // Switch to Layout & Typography
    fireEvent.click(screen.getByRole("button", { name: "Layout & Typography" }));
    expect(screen.getByText("Section Ordering & Visibility")).toBeInTheDocument();

    // Switch to ATS Checks
    fireEvent.click(screen.getByRole("button", { name: "ATS Checks" }));
    expect(screen.getByText(/Deterministic local ATS checks only/i)).toBeInTheDocument();
    expect(screen.getByText("Missing: Docker")).toBeInTheDocument();

    // Switch to Review & Diff
    fireEvent.click(screen.getByRole("button", { name: "Review & Diff" }));
    expect(screen.getByText("Summary Diff")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Approve Changes/i })).toBeInTheDocument();
  });
});
