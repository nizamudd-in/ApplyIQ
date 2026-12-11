import { MemoryRouter } from "react-router-dom";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FindJobsPage } from "./FindJobsPage";
import { api, type DiscoverySearchResponse } from "@/api/client";

vi.mock("@/api/client", async () => {
  const actual = await vi.importActual<typeof import("@/api/client")>("@/api/client");
  return {
    ...actual,
    api: {
      ...actual.api,
      getDiscoveryPreferences: vi.fn(),
      updateDiscoveryPreferences: vi.fn(),
      expandDiscoveryQueries: vi.fn(),
      searchDiscoveryJobs: vi.fn(),
      saveDiscoveredJob: vi.fn(),
    },
  };
});

describe("FindJobsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getDiscoveryPreferences).mockResolvedValue({
      id: null,
      primary_role: "AI Engineer",
      location: "Hyderabad",
      experience_level: "entry",
      employment_type: "full_time",
      work_mode: "hybrid",
      excluded_terms: [],
      custom_terms: [],
      enabled_providers: ["jobspy", "firecrawl"],
      jobspy_sites: ["indeed", "linkedin", "google"],
      results_per_provider: 15,
      updated_at: null,
    });
    vi.mocked(api.updateDiscoveryPreferences).mockResolvedValue({
      id: "pref-1",
      primary_role: "AI Engineer",
      location: "Hyderabad",
      experience_level: "entry",
      employment_type: "full_time",
      work_mode: "hybrid",
      excluded_terms: [],
      custom_terms: [],
      enabled_providers: ["jobspy", "firecrawl"],
      jobspy_sites: ["indeed", "linkedin", "google"],
      results_per_provider: 15,
      updated_at: null,
    });
    vi.mocked(api.expandDiscoveryQueries).mockResolvedValue({
      primary_role: "AI Engineer",
      generated_terms: ["AI Engineer", "AI/ML Engineer", "Machine Learning Engineer"],
      active_terms: ["AI Engineer", "AI/ML Engineer", "Machine Learning Engineer"],
      excluded_terms: [],
    });
  });

  it("runs providers independently, preserves partial results on failure, and filters by provider", async () => {
    vi.mocked(api.searchDiscoveryJobs).mockImplementation(
      async (req): Promise<DiscoverySearchResponse> => {
      if (req.enabled_providers.includes("jobspy")) {
        return {
          primary_role: "AI Engineer",
          expanded_queries: ["AI Engineer", "AI/ML Engineer"],
          total_results: 1,
          duplicates_removed: 0,
          jobs: [
            {
              fingerprint: "fp-1",
              external_job_id: "js-1",
              title: "AI Engineer",
              company: "Acme AI",
              location: "Hyderabad",
              employment_type: "full_time",
              work_mode: "hybrid",
              experience_level: "entry",
              description: "Build Python AI APIs.",
              source_url: "https://indeed.com/viewjob?jk=1",
              canonical_url: "https://indeed.com/viewjob?jk=1",
              posted_at: "2026-12-10",
              providers: ["jobspy"],
              source_labels: ["JobSpy (Indeed)"],
              provider_metadata: {},
            },
          ],
          provider_reports: {
            jobspy: {
              provider: "jobspy",
              status: "success",
              result_count: 1,
              queries_executed: ["AI Engineer"],
              cached: false,
              duration_ms: 120,
              error: null,
              metadata: {},
            },
          },
        };
      }

      return {
        primary_role: "AI Engineer",
        expanded_queries: ["AI Engineer"],
        total_results: 0,
        duplicates_removed: 0,
        jobs: [],
        provider_reports: {
          firecrawl: {
            provider: "firecrawl",
            status: "failed",
            result_count: 0,
            queries_executed: [],
            cached: false,
            duration_ms: 10,
            error: "FIRECRAWL_API_KEY is not configured on the backend.",
            metadata: {},
          },
        },
      };
    });

    render(
      <MemoryRouter>
        <FindJobsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("AI/ML Engineer")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Search Jobs/i }));

    await waitFor(() => {
      expect(screen.getByText("Acme AI · Hyderabad")).toBeInTheDocument();
    });

    expect(
      screen.getByText("FIRECRAWL_API_KEY is not configured on the backend.")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Firecrawl (0)" }));
    expect(screen.queryByText("Acme AI · Hyderabad")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "JobSpy (1)" }));
    expect(screen.getByText("Acme AI · Hyderabad")).toBeInTheDocument();
  });
});
