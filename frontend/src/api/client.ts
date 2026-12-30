import { useAuthStore, type AuthUser } from "@/store/authStore";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: AuthUser;
}

export type VerificationStatus = "UNVERIFIED" | "VERIFIED" | "REJECTED";
export type SourceType = "USER_ENTERED" | "MASTER_RESUME" | "OTHER";

export interface CandidateProfile {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  phone: string;
  location: string;
  professional_summary: string;
  links_json: Record<string, string>;
  preferences_json: Record<string, string>;
  languages_json: unknown[];
}

export interface EducationItem {
  id: string;
  institution: string;
  degree: string;
  field_of_study: string;
  start_date: string;
  end_date: string;
  graduation_date: string;
  source_type: SourceType;
  verification_status: VerificationStatus;
  source_fact_ids: string[];
}

export interface SkillItem {
  id: string;
  name: string;
  proficiency: string | null;
  source_type: SourceType;
  verification_status: VerificationStatus;
  source_fact_ids: string[];
}

export interface ExperienceItem {
  id: string;
  organization: string;
  role: string;
  employment_type: string;
  start_date: string;
  end_date: string;
  description: string;
  source_type: SourceType;
  verification_status: VerificationStatus;
  source_fact_ids: string[];
}

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  technologies: string[];
  links: string[];
  source_type: SourceType;
  verification_status: VerificationStatus;
  source_fact_ids: string[];
}

export interface CertificationItem {
  id: string;
  name: string;
  issuer: string;
  issue_date: string;
  expiry_date: string;
  source_type: SourceType;
  verification_status: VerificationStatus;
  source_fact_ids: string[];
}

export interface MasterResumeItem {
  id: string;
  user_id: string;
  original_filename: string;
  mime_type: string;
  file_size: number;
  has_parsed_text: boolean;
  created_at: string;
}

export interface MasterResumeDetail extends MasterResumeItem {
  parsed_text: string;
}

export interface ExtractedSuggestion {
  fact_id: string;
  category: string;
  value_json: Record<string, unknown>;
  source_type: SourceType;
  source_reference: string;
  verification_status: VerificationStatus;
}

export interface ExtractResumeResponse {
  resume_id: string;
  parsed_text_length: number;
  suggestions: ExtractedSuggestion[];
}

export interface JobItem {
  id: string;
  user_id: string;
  normalized_url: string;
  job_url: string;
  application_url: string;
  title: string;
  company: string;
  location: string;
  employment_type: string;
  description: string;
  extraction_source: string;
  extraction_confidence: number;
  created_at: string;
}

export interface RequirementMatch {
  type: string;
  requirement: string;
  classification: "SUPPORTED" | "UNVERIFIED" | "MISSING" | "NOT_APPLICABLE";
  supporting_fact_ids: string[];
  explanation: string;
}

export interface JobAnalysisItem {
  id: string;
  job_id: string;
  required_skills_json: string[];
  preferred_skills_json: string[];
  responsibilities_json: string[];
  requirements_json: RequirementMatch[];
  matches_json: RequirementMatch[];
  missing_json: RequirementMatch[];
  unverified_json: RequirementMatch[];
  keyword_coverage: number;
  created_at: string;
}

export interface AISettingItem {
  task:
    | "extraction"
    | "analysis"
    | "resume"
    | "answer"
    | "mapping"
    | "contact_research"
    | "company_research"
    | "email_personalization"
    | "reply_classification"
    | "followup_generation";
  model: string;
  temperature: number;
  max_tokens: number;
  is_custom: boolean;
  is_zero_cost_allowed?: boolean;
}

export interface AIModelsResponse {
  openrouter_configured: boolean;
  zero_cost_mode?: boolean;
  approved_free_models?: string[];
  tasks: AISettingItem[];
}

export interface AIUsageLogItem {
  id: string;
  task: string;
  model: string;
  configured_model?: string;
  actual_model?: string;
  http_status?: number | null;
  provider_error_code?: string;
  provider_error_message?: string;
  prompt_tokens: number;
  completion_tokens: number;
  latency_ms: number;
  retry_count?: number;
  fallback_used?: boolean;
  error_category?: string;
  estimated_cost?: number;
  status: string;
  created_at: string;
}

export type ApplicationStatus =
  | "SAVED"
  | "PREPARING"
  | "APPLIED"
  | "ASSESSMENT"
  | "INTERVIEW"
  | "OFFER"
  | "REJECTED"
  | "WITHDRAWN";

export interface ApplicationItem {
  id: string;
  user_id: string;
  job_id: string;
  tailored_resume_id: string | null;
  status: ApplicationStatus;
  applied_at: string | null;
  notes: string;
  job_title: string;
  job_company: string;
  job_url: string;
  created_at: string;
  updated_at: string;
}

export interface ApplicationAnswerItem {
  id: string;
  user_id: string;
  job_id: string | null;
  question: string;
  answer: string;
  source_type: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "NEEDS_USER_INPUT";
  confidence: number;
  supporting_fact_ids: string[];
  missing_information: string[];
  requires_user_confirmation: boolean;
  created_at: string;
  updated_at: string;
}

export interface ResumeLayoutConfig {
  paper_size: "a4" | "letter";
  font_size_pt: 10 | 11 | 12;
  font_family: "serif" | "sans" | "palatino";
  margin_in: number;
  line_spacing: number;
  section_order: string[];
  hidden_sections: string[];
}

export interface ATSAnalysisReport {
  disclaimer: string;
  ats_score?: number;
  ats_ready_90_plus?: boolean;
  ats_recommendations?: string[];
  keyword_match_percent: number;
  matched_keywords: Array<{ keyword: string; evidence_sections: string[] }>;
  missing_keywords: string[];
  required_skills_matched: string[];
  required_skills_missing: string[];
  preferred_skills_matched: string[];
  preferred_skills_missing: string[];
  present_headings: string[];
  contact_ok: boolean;
  dates_ok: boolean;
  date_issues: string[];
  pdf_checks: {
    pdf_available?: boolean;
    pdf_valid?: boolean;
    ats_text_extractable?: boolean;
    fonts_embedded?: boolean;
    fonts?: string[];
    page_count?: number;
    page_size?: string;
    page_overflow?: boolean;
    reading_order_ok?: boolean;
  };
  checks: Array<{ name: string; passed: boolean; detail: string }>;
}

export interface TailoredResumeContentJson {
  header?: {
    full_name?: string;
    email?: string;
    phone?: string;
    location?: string;
    linkedin?: string;
    github?: string;
    website?: string;
  };
  layout?: ResumeLayoutConfig;
  summary?: string;
  summary_fact_ids?: string[];
  skills?: Array<{ name: string; source_fact_ids: string[] }>;
  experiences?: Array<{
    organization: string;
    role: string;
    start_date?: string;
    end_date?: string;
    bullets: Array<{ text: string; source_fact_ids: string[]; edit_reason?: string }>;
  }>;
  projects?: Array<{
    name: string;
    description?: string;
    technologies?: string[];
    bullets: Array<{ text: string; source_fact_ids: string[]; edit_reason?: string }>;
  }>;
  education?: Array<{
    institution: string;
    degree?: string;
    field_of_study?: string;
    graduation_date?: string;
    source_fact_ids: string[];
  }>;
  certifications?: Array<{
    name: string;
    issuer?: string;
    issue_date?: string;
    source_fact_ids: string[];
  }>;
  unsupported_requirements?: string[];
  baseline?: Omit<TailoredResumeContentJson, "baseline" | "layout" | "header">;
}

export interface TailoredResumeItem {
  id: string;
  user_id: string;
  job_id: string | null;
  job_title?: string;
  company?: string;
  master_resume_id: string | null;
  version: number;
  template: string;
  content_json: TailoredResumeContentJson;
  has_tex: boolean;
  has_docx: boolean;
  has_pdf: boolean;
  validation_report_json: {
    valid?: boolean;
    ungrounded_claims_stripped?: Array<{ section: string; claim: string }>;
    claims_needing_review?: Array<{ section: string; text: string }>;
    pdf_available?: boolean;
    latex_error?: string;
    layout_validation?: {
      pdf_valid?: boolean;
      page_count?: number;
      page_size?: string;
      fonts_embedded?: boolean;
      page_overflow?: boolean;
      ats_text_extractable?: boolean;
      compiler?: string;
    };
    ats_analysis?: ATSAnalysisReport;
  };
  created_at: string;
}

export interface FullProfileResponse {
  profile: CandidateProfile;
  education: EducationItem[];
  skills: SkillItem[];
  experiences: ExperienceItem[];
  projects: ProjectItem[];
  certifications: CertificationItem[];
  facts: Array<{
    id: string;
    category: string;
    source_type: SourceType;
    verification_status: VerificationStatus;
  }>;
}

class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const { accessToken, refreshToken, setSession, clearSession } = useAuthStore.getState();

  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (res.status === 401 && retryOn401 && refreshToken) {
    const refreshRes = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (refreshRes.ok) {
      const data = (await refreshRes.json()) as TokenResponse;
      setSession(data.access_token, data.refresh_token, data.user);
      return request<T>(path, options, false);
    }
    clearSession();
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errData = (await res.json()) as { detail?: string };
      if (errData.detail) detail = errData.detail;
    } catch {
      // ignore non-JSON error
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return (await res.json()) as T;
}

export const api = {
  health: () => request<{ status: string; database: string }>("/health"),
  register: (body: { email: string; password: string; full_name: string }) =>
    request<TokenResponse>("/auth/register", { method: "POST", body: JSON.stringify(body) }, false),
  login: (body: { email: string; password: string }) =>
    request<TokenResponse>("/auth/login", { method: "POST", body: JSON.stringify(body) }, false),
  logout: (refreshToken: string | null) =>
    request<void>("/auth/logout", {
      method: "POST",
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),
  getProfile: () => request<FullProfileResponse>("/profile"),
  updateProfile: (body: Partial<CandidateProfile>) =>
    request<CandidateProfile>("/profile", { method: "PUT", body: JSON.stringify(body) }),
  verifyEntity: (body: {
    entity_type: "education" | "skill" | "experience" | "project" | "certification" | "fact";
    entity_id: string;
    status: VerificationStatus;
  }) => request("/profile/verify", { method: "POST", body: JSON.stringify(body) }),
  exportProfile: () => request<FullProfileResponse>("/profile/export"),
  importJsonResume: (body: { data: Record<string, unknown>; mark_verified: boolean }) =>
    request<{
      updated_profile: boolean;
      skills_added: number;
      education_added: number;
      experiences_added: number;
      projects_added: number;
      certifications_added: number;
      verification_status: VerificationStatus;
    }>("/profile/import-json", { method: "POST", body: JSON.stringify(body) }),

  addEducation: (body: Omit<EducationItem, "id" | "source_type" | "verification_status" | "source_fact_ids">) =>
    request<EducationItem>("/profile/education", { method: "POST", body: JSON.stringify(body) }),
  deleteEducation: (id: string) =>
    request<void>(`/profile/education/${id}`, { method: "DELETE" }),

  addSkill: (body: { name: string; proficiency?: string | null }) =>
    request<SkillItem>("/profile/skills", { method: "POST", body: JSON.stringify(body) }),
  deleteSkill: (id: string) =>
    request<void>(`/profile/skills/${id}`, { method: "DELETE" }),

  addExperience: (body: Omit<ExperienceItem, "id" | "source_type" | "verification_status" | "source_fact_ids">) =>
    request<ExperienceItem>("/profile/experiences", { method: "POST", body: JSON.stringify(body) }),
  deleteExperience: (id: string) =>
    request<void>(`/profile/experiences/${id}`, { method: "DELETE" }),

  addProject: (body: Omit<ProjectItem, "id" | "source_type" | "verification_status" | "source_fact_ids">) =>
    request<ProjectItem>("/profile/projects", { method: "POST", body: JSON.stringify(body) }),
  deleteProject: (id: string) =>
    request<void>(`/profile/projects/${id}`, { method: "DELETE" }),

  addCertification: (body: Omit<CertificationItem, "id" | "source_type" | "verification_status" | "source_fact_ids">) =>
    request<CertificationItem>("/profile/certifications", { method: "POST", body: JSON.stringify(body) }),
  deleteCertification: (id: string) =>
    request<void>(`/profile/certifications/${id}`, { method: "DELETE" }),

  listMasterResumes: () => request<MasterResumeItem[]>("/resumes"),
  getMasterResume: (id: string) => request<MasterResumeDetail>(`/resumes/${id}`),
  uploadMasterResume: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<MasterResumeItem>("/resumes/upload", {
      method: "POST",
      body: formData,
    });
  },
  extractMasterResume: (resumeId: string) =>
    request<ExtractResumeResponse>("/resumes/extract", {
      method: "POST",
      body: JSON.stringify({ resume_id: resumeId }),
    }),
  deleteMasterResume: (id: string) =>
    request<void>(`/resumes/${id}`, { method: "DELETE" }),

  listJobs: () => request<JobItem[]>("/jobs"),
  createJob: (body: {
    job_url?: string;
    title: string;
    company?: string;
    location?: string;
    employment_type?: string;
    description: string;
  }) => request<JobItem>("/jobs", { method: "POST", body: JSON.stringify(body) }),
  deleteJob: (id: string) => request<void>(`/jobs/${id}`, { method: "DELETE" }),
  analyzeJob: (jobId: string) =>
    request<JobAnalysisItem>("/ai/analyze-job", {
      method: "POST",
      body: JSON.stringify({ job_id: jobId }),
    }),
  getAIModels: () => request<AIModelsResponse>("/ai/models"),
  updateAISetting: (body: {
    task: AISettingItem["task"];
    model: string;
    temperature: number;
    max_tokens: number;
  }) => request<AISettingItem>("/ai/settings", { method: "PUT", body: JSON.stringify(body) }),
  getAIUsage: () => request<AIUsageLogItem[]>("/ai/usage"),

  listTailoredResumes: () => request<TailoredResumeItem[]>("/resumes/generated"),
  tailorResume: (body: {
    job_id?: string | null;
    job_description?: string;
    job_title?: string;
    company?: string;
    master_resume_id?: string | null;
    template?: string;
    layout?: ResumeLayoutConfig;
  }) =>
    request<TailoredResumeItem>("/resumes/generate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateGeneratedResume: (
    id: string,
    body: {
      template?: string;
      content_json: TailoredResumeContentJson;
      save_as_new_version?: boolean;
      job_description?: string;
    }
  ) =>
    request<TailoredResumeItem>(`/resumes/generated/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  analyzeGeneratedResumeATS: (
    id: string,
    body: { job_description?: string; required_skills?: string[]; preferred_skills?: string[] }
  ) =>
    request<ATSAnalysisReport>(`/resumes/generated/${id}/ats-analyze`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  fetchTailoredResumePdfBlobUrl: async (id: string): Promise<string> => {
    const { accessToken } = useAuthStore.getState();
    const res = await fetch(`${API_BASE}/resumes/generated/${id}/download?format=pdf`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) {
      throw new Error(`PDF preview unavailable (${res.status})`);
    }
    const blob = await res.blob();
    return URL.createObjectURL(blob);
  },
  getGeneratedResumeSource: (id: string) =>
    request<{ id: string; version: number; template: string; tex_source: string }>(
      `/resumes/generated/${id}/source`
    ),
  deleteGeneratedResume: (id: string) =>
    request<void>(`/resumes/generated/${id}`, { method: "DELETE" }),
  regenerateTailoredResume: (id: string) =>
    request<TailoredResumeItem>(`/tailored-resumes/${id}/regenerate`, { method: "POST" }),
  downloadTailoredResume: async (
    id: string,
    format: "docx" | "pdf" | "tex",
    filename: string
  ) => {
    const { accessToken } = useAuthStore.getState();
    const res = await fetch(`${API_BASE}/resumes/generated/${id}/download?format=${format}`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) {
      throw new Error(`Download failed (${res.status})`);
    }
    const cd = res.headers.get("content-disposition") || "";
    const match = cd.match(/filename="?([^";]+)"?/i);
    const resolvedName = match?.[1] || filename;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = resolvedName;
    a.click();
    URL.revokeObjectURL(url);
  },

  listAnswers: () => request<ApplicationAnswerItem[]>("/answers"),
  generateAnswer: (body: { question: string; job_id?: string | null }) =>
    request<ApplicationAnswerItem>("/ai/generate-answer", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateAnswer: (id: string, body: { answer?: string; status?: ApplicationAnswerItem["status"] }) =>
    request<ApplicationAnswerItem>(`/answers/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  deleteAnswer: (id: string) => request<void>(`/answers/${id}`, { method: "DELETE" }),

  listApplications: () => request<ApplicationItem[]>("/applications"),
  createApplication: (body: {
    job_id: string;
    tailored_resume_id?: string | null;
    status?: ApplicationStatus;
    notes?: string;
  }) => request<ApplicationItem>("/applications", { method: "POST", body: JSON.stringify(body) }),
  updateApplication: (
    id: string,
    body: { status?: ApplicationStatus; notes?: string }
  ) =>
    request<ApplicationItem>(`/applications/${id}`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  deleteApplication: (id: string) =>
    request<void>(`/applications/${id}`, { method: "DELETE" }),

  getDiscoveryPreferences: () =>
    request<JobSearchPreference>("/discovery/preferences"),
  updateDiscoveryPreferences: (body: JobSearchPreferencePayload) =>
    request<JobSearchPreference>("/discovery/preferences", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  expandDiscoveryQueries: (body: {
    primary_role: string;
    experience_level: ExperienceLevel;
    employment_type: EmploymentType;
    work_mode: WorkMode;
    excluded_terms: string[];
    custom_terms: string[];
  }) =>
    request<QueryExpansionResponse>("/discovery/expand-queries", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  searchDiscoveryJobs: (body: DiscoverySearchRequest) =>
    request<DiscoverySearchResponse>("/discovery/search", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getLatestDiscoveryResults: () =>
    request<DiscoverySearchResponse>("/discovery/latest"),
  getDiscoveryHistory: () =>
    request<DiscoveryHistoryResponse>("/discovery/history"),
  saveDiscoveredJob: (body: {
    title: string;
    company: string;
    location: string;
    employment_type: string;
    description: string;
    source_url: string;
    providers: DiscoveryProviderName[];
  }) =>
    request<JobItem>("/discovery/save", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // Career Outreach
  outreachDashboard: () => request<OutreachDashboard>("/outreach/dashboard"),
  outreachListCompanies: () => request<OutreachCompany[]>("/outreach/companies"),
  outreachCreateCompany: (body: { name: string; website_url?: string; normalized_domain?: string; location?: string }) =>
    request<OutreachCompany>("/outreach/companies", { method: "POST", body: JSON.stringify(body) }),
  outreachDiscoverCompanies: (body: { role: string; location?: string; limit?: number }) =>
    request<{ companies: OutreachCompany[]; provider_reports: Record<string, unknown> }>(
      "/outreach/companies/discover",
      { method: "POST", body: JSON.stringify(body) }
    ),
  outreachFindJobContacts: (jobId: string, body: { domain?: string; roles?: string[]; limit?: number } = {}) =>
    request<{
      contacts: OutreachContact[];
      resolved_domain?: string;
      providers_checked?: string[];
      provider_errors: string[];
      status_message?: string;
    }>(
      `/outreach/jobs/${jobId}/find-contacts`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  outreachDiscoverContacts: (body: { company_id?: string; company_name?: string; domain?: string; roles?: string[]; limit?: number }) =>
    request<{
      contacts: OutreachContact[];
      resolved_domain?: string;
      providers_checked?: string[];
      provider_errors: string[];
      status_message?: string;
    }>(
      "/outreach/contacts/discover",
      { method: "POST", body: JSON.stringify(body) }
    ),
  outreachListContacts: (params?: { companyId?: string; jobId?: string }) => {
    const qs = new URLSearchParams();
    if (params?.companyId) qs.set("company_id", params.companyId);
    if (params?.jobId) qs.set("job_id", params.jobId);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<OutreachContact[]>(`/outreach/contacts${suffix}`);
  },
  outreachFindEmails: (body: { contact_id?: string; full_name?: string; domain?: string; company_name?: string }) =>
    request<{ emails: ProfessionalEmail[]; provider_errors: string[] }>(
      "/outreach/emails/find",
      { method: "POST", body: JSON.stringify(body) }
    ),
  outreachVerifyEmail: (body: { email: string; professional_email_id?: string }) =>
    request<EmailVerification>("/outreach/emails/verify", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachResearchCompany: (body: { company_id: string; force_refresh?: boolean }) =>
    request<CompanyResearch>("/outreach/research/company", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachListDrafts: () => request<OutreachEmailDraft[]>("/outreach/drafts"),
  outreachGenerateDraft: (body: {
    contact_id: string;
    job_id?: string;
    campaign_id?: string;
    purpose: string;
    tone: string;
  }) =>
    request<OutreachEmailDraft>("/outreach/drafts/generate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachUpdateDraft: (draftId: string, body: { subject?: string; body?: string; approved?: boolean }) =>
    request<OutreachEmailDraft>(`/outreach/drafts/${draftId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  outreachCreateGmailDraft: (draftId: string, recipientEmail = "") =>
    request<OutreachEmailDraft>(
      `/outreach/drafts/${draftId}/gmail-draft${recipientEmail ? `?recipient_email=${encodeURIComponent(recipientEmail)}` : ""}`,
      { method: "POST" }
    ),
  outreachQueueDraft: (draftId: string, body: { recipient_email?: string } = {}) =>
    request<OutreachMessage>(`/outreach/drafts/${draftId}/queue`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachSendMessage: (messageId: string) =>
    request<OutreachMessage>(`/outreach/messages/${messageId}/send`, { method: "POST" }),
  outreachListCampaigns: () => request<OutreachCampaign[]>("/outreach/campaigns"),
  outreachCreateCampaign: (body: {
    name: string;
    target_role?: string;
    target_location?: string;
    contact_ids?: string[];
    daily_limit?: number;
    followup_delays_days?: number[];
  }) =>
    request<OutreachCampaign>("/outreach/campaigns", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachPreviewCampaign: (campaignId: string) =>
    request<CampaignPreview>(`/outreach/campaigns/${campaignId}/preview`),
  outreachApproveCampaign: (campaignId: string) =>
    request<OutreachCampaign>(`/outreach/campaigns/${campaignId}/approve`, { method: "POST" }),
  outreachPauseCampaign: (campaignId: string) =>
    request<OutreachCampaign>(`/outreach/campaigns/${campaignId}/pause`, { method: "POST" }),
  outreachResumeCampaign: (campaignId: string) =>
    request<OutreachCampaign>(`/outreach/campaigns/${campaignId}/resume`, { method: "POST" }),
  outreachScheduleFollowups: (campaignId: string) =>
    request<{ scheduled_count: number }>(`/outreach/campaigns/${campaignId}/schedule-followups`, {
      method: "POST",
    }),
  outreachProcessFollowups: () =>
    request<{ drafts_created: number; cancelled: number }>("/outreach/followups/process", {
      method: "POST",
    }),
  outreachGmailStatus: () => request<GmailStatus>("/outreach/gmail/status"),
  outreachGmailAuthUrl: (includeReplyScope = false) =>
    request<{ auth_url: string }>(`/outreach/gmail/auth-url?include_reply_scope=${includeReplyScope}`),
  outreachGmailConnect: (body: { code: string; include_reply_scope?: boolean }) =>
    request<GmailStatus>("/outreach/gmail/connect", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachGmailDisconnect: () =>
    request<GmailStatus>("/outreach/gmail/disconnect", { method: "POST" }),
  outreachListInbox: () => request<OutreachThread[]>("/outreach/inbox"),
  outreachSyncInbox: () =>
    request<{ new_replies: OutreachReply[] }>("/outreach/inbox/sync", { method: "POST" }),
  outreachClassifyReply: (replyId: string) =>
    request<OutreachReply>(`/outreach/replies/${replyId}/classify`, { method: "POST" }),
  outreachAddSuppression: (body: { email: string; reason?: string }) =>
    request<{ id: string; email: string; reason: string }>("/outreach/suppressions", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  outreachAnalytics: () => request<OutreachAnalytics>("/outreach/analytics"),
  outreachGetAutoSettings: () =>
    request<{ auto_outreach_on_apply: boolean; auto_send_on_apply: boolean; daily_limit: number }>(
      "/outreach/auto-settings"
    ),
  outreachUpdateAutoSettings: (body: {
    auto_outreach_on_apply?: boolean;
    auto_send_on_apply?: boolean;
    daily_limit?: number;
  }) =>
    request<{ auto_outreach_on_apply: boolean; auto_send_on_apply: boolean; daily_limit: number }>(
      "/outreach/auto-settings",
      { method: "PUT", body: JSON.stringify(body) }
    ),
};

export interface OutreachDashboard {
  companies_count: number;
  contacts_count: number;
  verified_emails_count: number;
  drafts_count: number;
  campaigns_count: number;
  sent_messages_count: number;
  replies_count: number;
  gmail_connected: boolean;
}

export interface OutreachCompany {
  id: string;
  name: string;
  normalized_domain: string;
  website_url: string;
  careers_url: string;
  industry: string;
  location: string;
  description: string;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface OutreachContact {
  id: string;
  company_id: string | null;
  job_id: string | null;
  full_name: string;
  designation: string;
  company_name: string;
  department: string;
  role_priority_tier: number;
  linkedin_url: string;
  is_current_employee: boolean;
  confidence_score: number;
  verification_status: string;
  created_at: string;
  updated_at: string;
}

export interface ProfessionalEmail {
  id: string;
  contact_id: string | null;
  company_id: string | null;
  email: string;
  origin: string;
  status: string;
  confidence_score: number;
  provider: string;
  source_url: string;
  created_at: string;
}

export interface EmailVerification {
  id: string;
  professional_email_id: string | null;
  email: string;
  provider: string;
  result: string;
  confidence_score: number;
  provider_metadata_json: Record<string, unknown>;
  verified_at: string;
}

export interface CompanyResearch {
  id: string;
  company_id: string;
  industry: string;
  summary: string;
  products_json: string[];
  technologies_json: string[];
  open_roles_json: string[];
  announcements_json: string[];
  source_urls_json: string[];
  prompt_version: string;
  created_at: string;
}

export interface OutreachEmailDraft {
  id: string;
  campaign_id: string | null;
  contact_id: string | null;
  job_id: string | null;
  purpose: string;
  tone: string;
  subject: string;
  body: string;
  alternatives_json: Array<{ label: string; subject: string; body: string }>;
  personalization_explanation: string;
  used_fact_ids_json: string[];
  source_urls_json: string[];
  gmail_draft_id: string;
  approved: boolean;
  approved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface OutreachMessage {
  id: string;
  thread_id: string | null;
  campaign_id: string | null;
  contact_id: string | null;
  draft_id: string | null;
  recipient_email: string;
  purpose: string;
  subject: string;
  status: string;
  gmail_message_id: string;
  gmail_thread_id: string;
  scheduled_for: string | null;
  sent_at: string | null;
  created_at: string;
}

export interface OutreachCampaign {
  id: string;
  name: string;
  target_role: string;
  target_location: string;
  status: string;
  approval_mode: string;
  daily_limit: number;
  send_window_start: string;
  send_window_end: string;
  followup_config_json: Record<string, unknown>;
  is_globally_paused: boolean;
  created_at: string;
  updated_at: string;
}

export interface CampaignPreview {
  campaign_id: string;
  status: string;
  is_globally_paused: boolean;
  eligible_count: number;
  total_contacts: number;
  contacts: Array<{
    contact_id: string;
    full_name: string;
    email: string;
    state: string;
    eligible: boolean;
    reasons: string[];
  }>;
}

export interface GmailStatus {
  connected: boolean;
  google_email: string;
  scopes: string[];
  oauth_configured: boolean;
}

export interface OutreachThread {
  id: string;
  campaign_id: string | null;
  contact_id: string | null;
  job_id: string | null;
  gmail_thread_id: string;
  subject: string;
  is_closed: boolean;
  last_message_at: string;
}

export interface OutreachReply {
  id: string;
  thread_id: string | null;
  contact_id: string | null;
  sender_email: string;
  subject: string;
  snippet: string;
  classification: string;
  suggested_reply: string;
  received_at: string;
}

export interface OutreachAnalytics {
  total_sent: number;
  total_replies: number;
  positive_replies: number;
  reply_rate_percent: number;
  pending_followups: number;
  suppressed_count: number;
}

export type ExperienceLevel = "any" | "internship" | "entry" | "mid" | "senior";
export type EmploymentType = "any" | "full_time" | "part_time" | "contract" | "internship";
export type WorkMode = "any" | "remote" | "hybrid" | "onsite";
export type DiscoveryProviderName = "jobspy" | "firecrawl";

export interface JobSearchPreferencePayload {
  primary_role: string;
  location: string;
  experience_level: ExperienceLevel;
  employment_type: EmploymentType;
  work_mode: WorkMode;
  excluded_terms: string[];
  custom_terms: string[];
  enabled_providers: DiscoveryProviderName[];
  jobspy_sites: string[];
  results_per_provider: number;
}

export interface JobSearchPreference extends JobSearchPreferencePayload {
  id: string | null;
  updated_at: string | null;
}

export interface QueryExpansionResponse {
  primary_role: string;
  generated_terms: string[];
  active_terms: string[];
  excluded_terms: string[];
}

export interface DiscoverySearchRequest extends JobSearchPreferencePayload {
  save_preferences?: boolean;
  force_refresh?: boolean;
  hours_old?: number;
  page?: number;
}

export interface DiscoveredJobItem {
  fingerprint: string;
  external_job_id: string;
  title: string;
  company: string;
  location: string;
  employment_type: string;
  work_mode: string;
  experience_level: string;
  description: string;
  source_url: string;
  canonical_url: string;
  posted_at: string;
  providers: DiscoveryProviderName[];
  source_labels: string[];
  provider_metadata: Record<string, unknown>;
  saved_job_id?: string | null;
}

export interface ProviderExecutionReport {
  provider: DiscoveryProviderName;
  status: "success" | "failed" | "skipped" | "cached";
  result_count: number;
  queries_executed: string[];
  cached: boolean;
  duration_ms: number;
  error: string | null;
  metadata: Record<string, unknown>;
}

export interface DiscoverySearchResponse {
  primary_role: string;
  expanded_queries: string[];
  total_results: number;
  duplicates_removed: number;
  saved_count?: number;
  jobs: DiscoveredJobItem[];
  provider_reports: Record<string, ProviderExecutionReport>;
}

export interface PersistedJobHistoryItem {
  job_id: string;
  title: string;
  company: string;
  location: string;
  employment_type: string;
  description: string;
  source_url: string;
  application_url: string;
  extraction_source: string;
  application_id: string | null;
  lifecycle_status: string;
  searched_at: string;
  applied_at: string | null;
  updated_at: string | null;
}

export interface DiscoveryHistoryResponse {
  total_count: number;
  jobs: PersistedJobHistoryItem[];
}
