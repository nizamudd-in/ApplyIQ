import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/AppLayout";
import { AISettingsPage } from "@/pages/AISettingsPage";
import { AnswersPage } from "@/pages/AnswersPage";
import { FindJobsPage } from "@/pages/FindJobsPage";
import { JobAnalyzerPage } from "@/pages/JobAnalyzerPage";
import { JobTrackerPage } from "@/pages/JobTrackerPage";
import { LoginPage } from "@/pages/LoginPage";
import { MasterResumePage } from "@/pages/MasterResumePage";
import { OverviewPage } from "@/pages/OverviewPage";
import { ProfilePage } from "@/pages/ProfilePage";
import { RegisterPage } from "@/pages/RegisterPage";
import { ResumeStudioPage } from "@/pages/ResumeStudioPage";
import { OutreachDashboardPage } from "@/pages/outreach/OutreachDashboardPage";
import { DiscoverCompaniesPage } from "@/pages/outreach/DiscoverCompaniesPage";
import { FindContactsPage } from "@/pages/outreach/FindContactsPage";
import { EmailFinderPage, EmailVerificationPage } from "@/pages/outreach/EmailFinderPage";
import { EmailStudioPage } from "@/pages/outreach/EmailStudioPage";
import { CampaignsPage } from "@/pages/outreach/CampaignsPage";
import { OutreachInboxPage } from "@/pages/outreach/OutreachInboxPage";
import {
  GmailCallbackPage,
  OutreachAnalyticsPage,
  OutreachCrmPage,
} from "@/pages/outreach/OutreachCrmPage";
import { useAuthStore } from "@/store/authStore";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const accessToken = useAuthStore((s) => s.accessToken);
  if (!accessToken) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/overview" replace />} />
            <Route path="overview" element={<OverviewPage />} />
            <Route path="profile" element={<ProfilePage />} />
            <Route path="master-resume" element={<MasterResumePage />} />
            <Route path="resume-studio" element={<ResumeStudioPage />} />
            <Route path="find-jobs" element={<FindJobsPage />} />
            <Route path="job-analyzer" element={<JobAnalyzerPage />} />
            <Route path="answers" element={<AnswersPage />} />
            <Route path="tracker" element={<JobTrackerPage />} />
            <Route path="settings" element={<AISettingsPage />} />
            <Route path="outreach/dashboard" element={<OutreachDashboardPage />} />
            <Route path="outreach/companies" element={<DiscoverCompaniesPage />} />
            <Route path="outreach/contacts" element={<FindContactsPage />} />
            <Route path="outreach/email-finder" element={<EmailFinderPage />} />
            <Route path="outreach/verification" element={<EmailVerificationPage />} />
            <Route path="outreach/studio" element={<EmailStudioPage />} />
            <Route path="outreach/campaigns" element={<CampaignsPage />} />
            <Route path="outreach/inbox" element={<OutreachInboxPage />} />
            <Route path="outreach/crm" element={<OutreachCrmPage />} />
            <Route path="outreach/analytics" element={<OutreachAnalyticsPage />} />
            <Route path="outreach/gmail/callback" element={<GmailCallbackPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/overview" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
