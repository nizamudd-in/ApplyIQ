import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { OutreachDashboardPage } from "./OutreachDashboardPage";
import { CampaignsPage } from "./CampaignsPage";
import { EmailStudioPage } from "./EmailStudioPage";

vi.mock("@/api/client", () => ({
  api: {
    outreachDashboard: vi.fn().mockResolvedValue({
      companies_count: 2,
      contacts_count: 5,
      verified_emails_count: 3,
      drafts_count: 1,
      campaigns_count: 1,
      sent_messages_count: 1,
      replies_count: 0,
      gmail_connected: false,
    }),
    outreachGmailStatus: vi.fn().mockResolvedValue({
      connected: false,
      google_email: "",
      scopes: [],
      oauth_configured: true,
    }),
    outreachGetAutoSettings: vi.fn().mockResolvedValue({
      auto_outreach_on_apply: true,
      auto_send_on_apply: false,
      daily_limit: 10,
    }),
    outreachListCampaigns: vi.fn().mockResolvedValue([]),
    outreachListContacts: vi.fn().mockResolvedValue([]),
    outreachListDrafts: vi.fn().mockResolvedValue([]),
  },
}));

function renderWithProviders(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("Career Outreach pages", () => {
  it("renders OutreachDashboardPage with Gmail integration card", async () => {
    renderWithProviders(<OutreachDashboardPage />);
    expect(await screen.findByText("Career Outreach")).toBeInTheDocument();
    expect(await screen.findByText("Gmail Integration")).toBeInTheDocument();
    expect(await screen.findByText("Connect Gmail (Send Only)")).toBeInTheDocument();
  });

  it("renders CampaignsPage and EmailStudioPage", async () => {
    renderWithProviders(<CampaignsPage />);
    expect(await screen.findByText("Outreach Campaigns")).toBeInTheDocument();

    renderWithProviders(<EmailStudioPage />);
    expect(await screen.findByText("AI Email Studio")).toBeInTheDocument();
  });
});
