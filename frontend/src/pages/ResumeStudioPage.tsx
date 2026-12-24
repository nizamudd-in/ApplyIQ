import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  Code2,
  CopyPlus,
  Download,
  Eye,
  EyeOff,
  FilePenLine,
  Plus,
  RefreshCw,
  Save,
  Trash2,
} from "lucide-react";
import {
  api,
  type ResumeLayoutConfig,
  type TailoredResumeContentJson,
  type TailoredResumeItem,
} from "@/api/client";
import { ATSAnalysisPanel } from "@/components/studio/ATSAnalysisPanel";
import { ResumePreviewPane } from "@/components/studio/ResumePreviewPane";
import { ReviewDiffPanel } from "@/components/studio/ReviewDiffPanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type StudioTab = "editor" | "layout" | "ats" | "review";
type PreviewMode = "pdf" | "html" | "tex";

const DEFAULT_LAYOUT: ResumeLayoutConfig = {
  paper_size: "a4",
  font_size_pt: 11,
  font_family: "serif",
  margin_in: 0.5,
  line_spacing: 1.0,
  section_order: [
    "summary",
    "education",
    "experience",
    "projects",
    "skills",
    "certifications",
  ],
  hidden_sections: [],
};

function buildResumeFilename(
  company: string | undefined,
  jobTitle: string | undefined,
  version: number,
  ext: "pdf" | "tex" | "docx"
): string {
  const slug = (s: string) =>
    s
      .trim()
      .replace(/[^A-Za-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 40)
      .replace(/^_+|_+$/g, "");
  const comp = slug(company || "");
  const post = slug(jobTitle || "");
  const base =
    comp && post ? `${comp}_${post}` : post ? post : comp ? `${comp}_Resume` : "Resume";
  return `${base}_v${version}.${ext}`;
}

function mergeLayout(raw?: ResumeLayoutConfig): ResumeLayoutConfig {
  return {
    ...DEFAULT_LAYOUT,
    ...(raw ?? {}),
    section_order:
      raw?.section_order && raw.section_order.length > 0
        ? raw.section_order
        : DEFAULT_LAYOUT.section_order,
    hidden_sections: raw?.hidden_sections ?? [],
  };
}

export function ResumeStudioPage() {
  const queryClient = useQueryClient();
  const [selectedJobId, setSelectedJobId] = useState("");
  const [customJd, setCustomJd] = useState("");
  const [template, setTemplate] = useState("clean_a4");
  const [selectedResume, setSelectedResume] = useState<TailoredResumeItem | null>(null);
  const [draftContent, setDraftContent] = useState<TailoredResumeContentJson | null>(null);
  const [draftTemplate, setDraftTemplate] = useState("clean_a4");
  const [studioTab, setStudioTab] = useState<StudioTab>("editor");
  const [previewMode, setPreviewMode] = useState<PreviewMode>("pdf");
  const [pdfBlobUrl, setPdfBlobUrl] = useState<string | null>(null);
  const [texSource, setTexSource] = useState<string | null>(null);
  const [approvedExport, setApprovedExport] = useState(false);
  const [newSkillName, setNewSkillName] = useState("");
  const [error, setError] = useState<string | null>(null);

  const { data: jobs = [] } = useQuery({
    queryKey: ["jobs"],
    queryFn: api.listJobs,
  });

  const { data: tailoredList = [] } = useQuery({
    queryKey: ["tailored-resumes"],
    queryFn: api.listTailoredResumes,
  });

  const active = selectedResume ?? tailoredList[0] ?? null;

  useEffect(() => {
    if (!active) {
      setDraftContent(null);
      return;
    }
    setDraftContent({
      ...active.content_json,
      layout: mergeLayout(active.content_json?.layout),
    });
    setDraftTemplate(active.template);
    setApprovedExport(false);
    setTexSource(null);
  }, [active?.id, active?.version]);

  useEffect(() => {
    let revoked = false;
    let currentUrl: string | null = null;
    if (!active?.has_pdf) {
      setPdfBlobUrl(null);
      setPreviewMode((m) => (m === "pdf" ? "html" : m));
      return;
    }
    api
      .fetchTailoredResumePdfBlobUrl(active.id)
      .then((url) => {
        if (revoked) {
          URL.revokeObjectURL(url);
          return;
        }
        currentUrl = url;
        setPdfBlobUrl(url);
      })
      .catch(() => {
        if (!revoked) setPdfBlobUrl(null);
      });
    return () => {
      revoked = true;
      if (currentUrl) URL.revokeObjectURL(currentUrl);
    };
  }, [active?.id, active?.has_pdf, active?.validation_report_json?.layout_validation?.page_count]);

  const generateMutation = useMutation({
    mutationFn: () =>
      api.tailorResume({
        job_id: selectedJobId || null,
        job_description: selectedJobId ? "" : customJd,
        template,
        layout: DEFAULT_LAYOUT,
      }),
    onSuccess: (created) => {
      setError(null);
      setSelectedResume(created);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Generation failed."),
  });

  const saveMutation = useMutation({
    mutationFn: (saveAsNewVersion: boolean) => {
      if (!active || !draftContent) throw new Error("No active resume to save.");
      return api.updateGeneratedResume(active.id, {
        template: draftTemplate,
        content_json: draftContent,
        save_as_new_version: saveAsNewVersion,
        job_description: customJd,
      });
    },
    onSuccess: (updated) => {
      setError(null);
      setSelectedResume(updated);
      setTexSource(null);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Save failed."),
  });

  const regenMutation = useMutation({
    mutationFn: api.regenerateTailoredResume,
    onSuccess: (created) => {
      setError(null);
      setSelectedResume(created);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Regeneration failed."),
  });

  const atsMutation = useMutation({
    mutationFn: () => {
      if (!active) throw new Error("No active resume.");
      return api.analyzeGeneratedResumeATS(active.id, { job_description: customJd });
    },
    onSuccess: () => {
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "ATS analysis failed."),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteGeneratedResume,
    onSuccess: (_, id) => {
      if (selectedResume?.id === id) {
        setSelectedResume(null);
        setTexSource(null);
      }
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
  });

  async function handleInspectTex(id: string) {
    if (previewMode === "tex" && texSource !== null) {
      setPreviewMode(active?.has_pdf ? "pdf" : "html");
      return;
    }
    const res = await api.getGeneratedResumeSource(id);
    setTexSource(res.tex_source);
    setPreviewMode("tex");
  }

  function updateLayout(patch: Partial<ResumeLayoutConfig>) {
    setDraftContent((prev) =>
      prev ? { ...prev, layout: { ...mergeLayout(prev.layout), ...patch } } : prev
    );
  }

  function moveSection(index: number, delta: -1 | 1) {
    if (!draftContent) return;
    const order = [...mergeLayout(draftContent.layout).section_order];
    const target = index + delta;
    if (target < 0 || target >= order.length) return;
    [order[index], order[target]] = [order[target], order[index]];
    updateLayout({ section_order: order });
  }

  function toggleSectionVisibility(sec: string) {
    if (!draftContent) return;
    const hidden = new Set(mergeLayout(draftContent.layout).hidden_sections);
    if (hidden.has(sec)) hidden.delete(sec);
    else hidden.add(sec);
    updateLayout({ hidden_sections: Array.from(hidden) });
  }

  const layout = mergeLayout(draftContent?.layout);

  return (
    <div className="space-y-6">
      <div className="border-b border-[#E6DDD3] pb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-[#2C1E16]">
          ATS Resume Studio
        </h1>
        <p className="text-sm text-[#5C4D44] mt-1">
          Edit every section, customize typography and layout, run deterministic ATS checks, review
          diffs against your verified master resume, and compile isolated LaTeX PDFs.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-[#E6DDD3] bg-[#FCE8E7] px-4 py-3 text-sm text-[#2C1E16]"
        >
          {error}
        </div>
      )}

      {/* Top Generation Bar */}
      <section className="rounded-[24px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-5 space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Select saved job"
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
            className="h-9 flex-1 min-w-[220px] rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-3 text-sm text-[#2C1E16]"
          >
            <option value="">General-purpose (or paste JD below)...</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title} {j.company ? `— ${j.company}` : ""}
              </option>
            ))}
          </select>

          <select
            aria-label="Select resume template"
            value={template}
            onChange={(e) => setTemplate(e.target.value)}
            className="h-9 rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] px-3 text-sm text-[#2C1E16]"
          >
            <option value="clean_a4">Clean A4 Compact (LaTeX PDF)</option>
            <option value="jakes_resume">Jake&apos;s Resume (LaTeX PDF)</option>
            <option value="modern_ats">Modern ATS (LaTeX PDF)</option>
            <option value="classic_executive">Classic Executive (LaTeX PDF)</option>
            <option value="ats_single_column">ATS Single Column (DOCX)</option>
          </select>

          <Button disabled={generateMutation.isPending} onClick={() => generateMutation.mutate()}>
            <FilePenLine className="h-4 w-4" />
            {generateMutation.isPending ? "Compiling…" : "Generate Resume"}
          </Button>
        </div>

        {!selectedJobId && (
          <textarea
            rows={2}
            placeholder="Optional: paste a job description here to tailor & run keyword ATS checks..."
            value={customJd}
            onChange={(e) => setCustomJd(e.target.value)}
            className="w-full rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 text-xs text-[#2C1E16] placeholder:text-[#5C4D44]"
          />
        )}
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        {/* Left: Saved Versions */}
        <section className="xl:col-span-3 rounded-[24px] border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-3 h-fit">
          <h2 className="text-sm font-semibold text-[#2C1E16]">
            Saved Versions ({tailoredList.length})
          </h2>
          <div className="divide-y divide-[#E6DDD3] max-h-[520px] overflow-y-auto">
            {tailoredList.map((item) => {
              const isSelected = active?.id === item.id;
              return (
                <div
                  key={item.id}
                  className={`py-2 flex items-center justify-between gap-2 rounded-lg px-1.5 ${
                    isSelected ? "bg-[#F3ECE4]" : ""
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setSelectedResume(item)}
                    className="flex-1 text-left cursor-pointer min-w-0"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-xs font-semibold text-[#2C1E16] truncate">
                        v{item.version} · {item.template}
                      </span>
                      <Badge variant={item.has_pdf ? "verified" : "unverified"}>
                        {item.has_pdf ? "PDF" : "DOCX"}
                      </Badge>
                    </div>
                    <div className="text-[11px] text-[#5C4D44] truncate mt-0.5">
                      {item.company || item.job_title
                        ? [item.company, item.job_title].filter(Boolean).join(" — ")
                        : item.job_id
                          ? `Job: ${item.job_id.slice(0, 8)}…`
                          : "General-purpose"}
                    </div>
                  </button>
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label="Delete resume version"
                    onClick={() => deleteMutation.mutate(item.id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-[#5C4D44]" />
                  </Button>
                </div>
              );
            })}
          </div>
        </section>

        {/* Center/Right: Studio Workspace */}
        <section className="xl:col-span-9 rounded-[24px] border border-[#E6DDD3] bg-[#FFFFFF] p-5 space-y-5">
          {!active || !draftContent ? (
            <div className="text-sm text-[#5C4D44] py-12 text-center">
              Click &ldquo;Generate Resume&rdquo; above to open the ATS Resume Studio.
            </div>
          ) : (
            <>
              {/* Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6DDD3] pb-4">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-semibold text-[#2C1E16]">
                    Resume v{active.version}
                  </h2>
                  <Badge variant="verified">
                    <CheckCircle2 className="h-3 w-3" /> Fact Grounded
                  </Badge>
                  {active.validation_report_json?.ats_analysis && (
                    <Badge
                      variant={
                        (active.validation_report_json.ats_analysis.ats_score ??
                          active.validation_report_json.ats_analysis.keyword_match_percent) >= 90
                          ? "verified"
                          : "neutral"
                      }
                    >
                      ATS Score:{" "}
                      {active.validation_report_json.ats_analysis.ats_score ??
                        active.validation_report_json.ats_analysis.keyword_match_percent}
                      %
                    </Badge>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saveMutation.isPending}
                    onClick={() => saveMutation.mutate(false)}
                  >
                    <Save className="h-3.5 w-3.5" />
                    {saveMutation.isPending ? "Saving…" : "Save & Recompile"}
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={saveMutation.isPending}
                    onClick={() => saveMutation.mutate(true)}
                  >
                    <CopyPlus className="h-3.5 w-3.5" /> Save as New Version
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={regenMutation.isPending}
                    onClick={() => regenMutation.mutate(active.id)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Regenerate
                  </Button>
                  {active.has_pdf && (
                    <Button
                      size="sm"
                      onClick={() =>
                        api.downloadTailoredResume(
                          active.id,
                          "pdf",
                          buildResumeFilename(active.company, active.job_title, active.version, "pdf")
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
                    </Button>
                  )}
                  {active.has_tex && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        api.downloadTailoredResume(
                          active.id,
                          "tex",
                          buildResumeFilename(active.company, active.job_title, active.version, "tex")
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> .tex
                    </Button>
                  )}
                  {active.has_docx && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        api.downloadTailoredResume(
                          active.id,
                          "docx",
                          buildResumeFilename(active.company, active.job_title, active.version, "docx")
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> DOCX
                    </Button>
                  )}
                </div>
              </div>

              {active.validation_report_json?.latex_error && (
                <div className="rounded-xl border border-[#E6DDD3] bg-[#FDF0DC] p-3 text-xs text-[#2C1E16]">
                  LaTeX notice: {active.validation_report_json.latex_error}
                </div>
              )}

              {/* Split Workspace: Editor Tabs (Left) + Live A4 Preview (Right) */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Left Column: Studio Tabs */}
                <div className="space-y-4">
                  <div className="flex flex-wrap gap-1.5 border-b border-[#E6DDD3] pb-2">
                    {(
                      [
                        ["editor", "Structured Editor"],
                        ["layout", "Layout & Typography"],
                        ["ats", "ATS Checks"],
                        ["review", "Review & Diff"],
                      ] as const
                    ).map(([key, label]) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setStudioTab(key)}
                        className={`rounded-full px-3 py-1.5 text-xs font-medium cursor-pointer transition ${
                          studioTab === key
                            ? "bg-[#2C1E16] text-[#FBF9F6]"
                            : "bg-[#FAF7F2] text-[#5C4D44] hover:bg-[#F3ECE4]"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>

                  {studioTab === "editor" && (
                    <div className="space-y-4 max-h-[720px] overflow-y-auto pr-1">
                      {/* Header */}
                      <div className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 space-y-2">
                        <h3 className="text-xs font-semibold text-[#2C1E16]">Contact Header</h3>
                        <div className="grid grid-cols-2 gap-2">
                          <Input
                            placeholder="Full Name"
                            value={draftContent.header?.full_name || ""}
                            onChange={(e) =>
                              setDraftContent({
                                ...draftContent,
                                header: { ...draftContent.header, full_name: e.target.value },
                              })
                            }
                          />
                          <Input
                            placeholder="Email"
                            value={draftContent.header?.email || ""}
                            onChange={(e) =>
                              setDraftContent({
                                ...draftContent,
                                header: { ...draftContent.header, email: e.target.value },
                              })
                            }
                          />
                          <Input
                            placeholder="Phone"
                            value={draftContent.header?.phone || ""}
                            onChange={(e) =>
                              setDraftContent({
                                ...draftContent,
                                header: { ...draftContent.header, phone: e.target.value },
                              })
                            }
                          />
                          <Input
                            placeholder="Location"
                            value={draftContent.header?.location || ""}
                            onChange={(e) =>
                              setDraftContent({
                                ...draftContent,
                                header: { ...draftContent.header, location: e.target.value },
                              })
                            }
                          />
                          <Input
                            placeholder="LinkedIn URL"
                            value={draftContent.header?.linkedin || ""}
                            onChange={(e) =>
                              setDraftContent({
                                ...draftContent,
                                header: { ...draftContent.header, linkedin: e.target.value },
                              })
                            }
                          />
                          <Input
                            placeholder="GitHub URL"
                            value={draftContent.header?.github || ""}
                            onChange={(e) =>
                              setDraftContent({
                                ...draftContent,
                                header: { ...draftContent.header, github: e.target.value },
                              })
                            }
                          />
                        </div>
                      </div>

                      {/* Summary */}
                      <div className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 space-y-1.5">
                        <h3 className="text-xs font-semibold text-[#2C1E16]">
                          Professional Summary
                        </h3>
                        <textarea
                          rows={3}
                          value={draftContent.summary || ""}
                          onChange={(e) =>
                            setDraftContent({ ...draftContent, summary: e.target.value })
                          }
                          className="w-full rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] p-2.5 text-xs text-[#2C1E16]"
                        />
                      </div>

                      {/* Skills */}
                      <div className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 space-y-2">
                        <h3 className="text-xs font-semibold text-[#2C1E16]">Skills</h3>
                        <div className="flex flex-wrap gap-1.5">
                          {(draftContent.skills || []).map((sk, idx) => (
                            <span
                              key={`${sk.name}-${idx}`}
                              className="inline-flex items-center gap-1 rounded-full border border-[#E6DDD3] bg-[#FFFFFF] px-2.5 py-1 text-xs"
                            >
                              {sk.name}
                              <button
                                type="button"
                                aria-label={`Remove ${sk.name}`}
                                onClick={() =>
                                  setDraftContent({
                                    ...draftContent,
                                    skills: (draftContent.skills || []).filter((_, i) => i !== idx),
                                  })
                                }
                                className="text-[#9E2A27] cursor-pointer ml-1"
                              >
                                ×
                              </button>
                            </span>
                          ))}
                        </div>
                        <div className="flex gap-2">
                          <Input
                            placeholder="Add skill..."
                            value={newSkillName}
                            onChange={(e) => setNewSkillName(e.target.value)}
                          />
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              const trimmed = newSkillName.trim();
                              if (!trimmed) return;
                              setDraftContent({
                                ...draftContent,
                                skills: [
                                  ...(draftContent.skills || []),
                                  { name: trimmed, source_fact_ids: [] },
                                ],
                              });
                              setNewSkillName("");
                            }}
                          >
                            <Plus className="h-3.5 w-3.5" /> Add
                          </Button>
                        </div>
                      </div>

                      {/* Experience */}
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold text-[#2C1E16]">Experience</h3>
                        {(draftContent.experiences || []).map((exp, expIdx) => (
                          <div
                            key={expIdx}
                            className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 space-y-2"
                          >
                            <div className="grid grid-cols-2 gap-2">
                              <Input
                                value={exp.role}
                                placeholder="Role"
                                onChange={(e) => {
                                  const next = [...(draftContent.experiences || [])];
                                  next[expIdx] = { ...exp, role: e.target.value };
                                  setDraftContent({ ...draftContent, experiences: next });
                                }}
                              />
                              <Input
                                value={exp.organization}
                                placeholder="Organization"
                                onChange={(e) => {
                                  const next = [...(draftContent.experiences || [])];
                                  next[expIdx] = { ...exp, organization: e.target.value };
                                  setDraftContent({ ...draftContent, experiences: next });
                                }}
                              />
                              <Input
                                value={exp.start_date || ""}
                                placeholder="Start Date"
                                onChange={(e) => {
                                  const next = [...(draftContent.experiences || [])];
                                  next[expIdx] = { ...exp, start_date: e.target.value };
                                  setDraftContent({ ...draftContent, experiences: next });
                                }}
                              />
                              <Input
                                value={exp.end_date || ""}
                                placeholder="End Date"
                                onChange={(e) => {
                                  const next = [...(draftContent.experiences || [])];
                                  next[expIdx] = { ...exp, end_date: e.target.value };
                                  setDraftContent({ ...draftContent, experiences: next });
                                }}
                              />
                            </div>
                            {exp.bullets.map((b, bIdx) => (
                              <div key={bIdx} className="flex gap-1.5 items-start">
                                <textarea
                                  rows={2}
                                  value={b.text}
                                  onChange={(e) => {
                                    const next = [...(draftContent.experiences || [])];
                                    const bullets = [...exp.bullets];
                                    bullets[bIdx] = { ...b, text: e.target.value };
                                    next[expIdx] = { ...exp, bullets };
                                    setDraftContent({ ...draftContent, experiences: next });
                                  }}
                                  className="flex-1 rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] p-2 text-xs text-[#2C1E16]"
                                />
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  aria-label="Remove bullet"
                                  onClick={() => {
                                    const next = [...(draftContent.experiences || [])];
                                    next[expIdx] = {
                                      ...exp,
                                      bullets: exp.bullets.filter((_, i) => i !== bIdx),
                                    };
                                    setDraftContent({ ...draftContent, experiences: next });
                                  }}
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </Button>
                              </div>
                            ))}
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => {
                                const next = [...(draftContent.experiences || [])];
                                next[expIdx] = {
                                  ...exp,
                                  bullets: [
                                    ...exp.bullets,
                                    { text: "", source_fact_ids: [], edit_reason: "Manual" },
                                  ],
                                };
                                setDraftContent({ ...draftContent, experiences: next });
                              }}
                            >
                              <Plus className="h-3.5 w-3.5" /> Add Bullet
                            </Button>
                          </div>
                        ))}
                      </div>

                      {/* Projects */}
                      {(draftContent.projects || []).length > 0 && (
                        <div className="space-y-2">
                          <h3 className="text-xs font-semibold text-[#2C1E16]">Projects</h3>
                          {(draftContent.projects || []).map((proj, pIdx) => (
                            <div
                              key={pIdx}
                              className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 space-y-2"
                            >
                              <Input
                                value={proj.name}
                                placeholder="Project Name"
                                onChange={(e) => {
                                  const next = [...(draftContent.projects || [])];
                                  next[pIdx] = { ...proj, name: e.target.value };
                                  setDraftContent({ ...draftContent, projects: next });
                                }}
                              />
                              {proj.bullets.map((b, bIdx) => (
                                <textarea
                                  key={bIdx}
                                  rows={2}
                                  value={b.text}
                                  onChange={(e) => {
                                    const next = [...(draftContent.projects || [])];
                                    const bullets = [...proj.bullets];
                                    bullets[bIdx] = { ...b, text: e.target.value };
                                    next[pIdx] = { ...proj, bullets };
                                    setDraftContent({ ...draftContent, projects: next });
                                  }}
                                  className="w-full rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] p-2 text-xs text-[#2C1E16]"
                                />
                              ))}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Education */}
                      {(draftContent.education || []).length > 0 && (
                        <div className="space-y-2">
                          <h3 className="text-xs font-semibold text-[#2C1E16]">Education</h3>
                          {(draftContent.education || []).map((ed, edIdx) => (
                            <div
                              key={edIdx}
                              className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 grid grid-cols-2 gap-2"
                            >
                              <Input
                                value={ed.institution}
                                placeholder="Institution"
                                onChange={(e) => {
                                  const next = [...(draftContent.education || [])];
                                  next[edIdx] = { ...ed, institution: e.target.value };
                                  setDraftContent({ ...draftContent, education: next });
                                }}
                              />
                              <Input
                                value={ed.degree || ""}
                                placeholder="Degree"
                                onChange={(e) => {
                                  const next = [...(draftContent.education || [])];
                                  next[edIdx] = { ...ed, degree: e.target.value };
                                  setDraftContent({ ...draftContent, education: next });
                                }}
                              />
                              <Input
                                value={ed.field_of_study || ""}
                                placeholder="Field of Study"
                                onChange={(e) => {
                                  const next = [...(draftContent.education || [])];
                                  next[edIdx] = { ...ed, field_of_study: e.target.value };
                                  setDraftContent({ ...draftContent, education: next });
                                }}
                              />
                              <Input
                                value={ed.graduation_date || ""}
                                placeholder="Graduation Date"
                                onChange={(e) => {
                                  const next = [...(draftContent.education || [])];
                                  next[edIdx] = { ...ed, graduation_date: e.target.value };
                                  setDraftContent({ ...draftContent, education: next });
                                }}
                              />
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {studioTab === "layout" && (
                    <div className="space-y-4">
                      <div className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-4 space-y-3">
                        <h3 className="text-xs font-semibold text-[#2C1E16]">
                          Template &amp; Typography
                        </h3>
                        <div className="grid grid-cols-2 gap-3 text-xs">
                          <label className="space-y-1">
                            <span className="text-[#5C4D44]">Template</span>
                            <select
                              value={draftTemplate}
                              onChange={(e) => setDraftTemplate(e.target.value)}
                              className="w-full h-9 rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] px-2.5"
                            >
                              <option value="clean_a4">Clean A4 Compact</option>
                              <option value="jakes_resume">Jake&apos;s Resume</option>
                              <option value="modern_ats">Modern ATS</option>
                              <option value="classic_executive">Classic Executive</option>
                              <option value="ats_single_column">ATS Single Column (DOCX)</option>
                            </select>
                          </label>
                          <label className="space-y-1">
                            <span className="text-[#5C4D44]">Paper Size</span>
                            <select
                              value={layout.paper_size}
                              onChange={(e) =>
                                updateLayout({ paper_size: e.target.value as "a4" | "letter" })
                              }
                              className="w-full h-9 rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] px-2.5"
                            >
                              <option value="a4">A4 (210 × 297 mm)</option>
                              <option value="letter">US Letter (8.5 × 11 in)</option>
                            </select>
                          </label>
                          <label className="space-y-1">
                            <span className="text-[#5C4D44]">Font Family</span>
                            <select
                              value={layout.font_family}
                              onChange={(e) =>
                                updateLayout({
                                  font_family: e.target.value as "serif" | "sans" | "palatino",
                                })
                              }
                              className="w-full h-9 rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] px-2.5"
                            >
                              <option value="serif">Computer Modern (Serif)</option>
                              <option value="sans">Helvetica (Sans-Serif)</option>
                              <option value="palatino">Palatino</option>
                            </select>
                          </label>
                          <label className="space-y-1">
                            <span className="text-[#5C4D44]">Font Size</span>
                            <select
                              value={layout.font_size_pt}
                              onChange={(e) =>
                                updateLayout({ font_size_pt: Number(e.target.value) as 10 | 11 | 12 })
                              }
                              className="w-full h-9 rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] px-2.5"
                            >
                              <option value={10}>10 pt</option>
                              <option value={11}>11 pt</option>
                              <option value={12}>12 pt</option>
                            </select>
                          </label>
                          <label className="space-y-1">
                            <span className="text-[#5C4D44]">
                              Margins ({layout.margin_in.toFixed(2)} in)
                            </span>
                            <input
                              type="range"
                              min={0.35}
                              max={0.9}
                              step={0.05}
                              value={layout.margin_in}
                              onChange={(e) => updateLayout({ margin_in: Number(e.target.value) })}
                              className="w-full"
                            />
                          </label>
                          <label className="space-y-1">
                            <span className="text-[#5C4D44]">
                              Line Spacing ({layout.line_spacing.toFixed(2)}×)
                            </span>
                            <input
                              type="range"
                              min={0.95}
                              max={1.25}
                              step={0.05}
                              value={layout.line_spacing}
                              onChange={(e) =>
                                updateLayout({ line_spacing: Number(e.target.value) })
                              }
                              className="w-full"
                            />
                          </label>
                        </div>
                      </div>

                      <div className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-4 space-y-2">
                        <h3 className="text-xs font-semibold text-[#2C1E16]">
                          Section Ordering &amp; Visibility
                        </h3>
                        <div className="divide-y divide-[#E6DDD3] rounded-xl border border-[#E6DDD3] bg-[#FFFFFF]">
                          {layout.section_order.map((sec, idx) => {
                            const isHidden = layout.hidden_sections.includes(sec);
                            return (
                              <div
                                key={sec}
                                className="flex items-center justify-between px-3 py-2 text-xs"
                              >
                                <span
                                  className={`capitalize font-medium ${
                                    isHidden ? "line-through text-[#5C4D44]" : "text-[#2C1E16]"
                                  }`}
                                >
                                  {sec}
                                </span>
                                <div className="flex items-center gap-1">
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    aria-label={`Move ${sec} up`}
                                    disabled={idx === 0}
                                    onClick={() => moveSection(idx, -1)}
                                  >
                                    <ArrowUp className="h-3.5 w-3.5" />
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    aria-label={`Move ${sec} down`}
                                    disabled={idx === layout.section_order.length - 1}
                                    onClick={() => moveSection(idx, 1)}
                                  >
                                    <ArrowDown className="h-3.5 w-3.5" />
                                  </Button>
                                  <Button
                                    size="sm"
                                    variant="ghost"
                                    aria-label={isHidden ? `Show ${sec}` : `Hide ${sec}`}
                                    onClick={() => toggleSectionVisibility(sec)}
                                  >
                                    {isHidden ? (
                                      <EyeOff className="h-3.5 w-3.5" />
                                    ) : (
                                      <Eye className="h-3.5 w-3.5" />
                                    )}
                                  </Button>
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    </div>
                  )}

                  {studioTab === "ats" && (
                    <ATSAnalysisPanel
                      analysis={active.validation_report_json?.ats_analysis}
                      isAnalyzing={atsMutation.isPending}
                      onReanalyze={() => atsMutation.mutate()}
                    />
                  )}

                  {studioTab === "review" && (
                    <ReviewDiffPanel
                      content={draftContent}
                      claimsNeedingReview={active.validation_report_json?.claims_needing_review}
                      ungroundedStripped={active.validation_report_json?.ungrounded_claims_stripped}
                      approvedExport={approvedExport}
                      onToggleApprove={setApprovedExport}
                      onRevertSummary={() =>
                        setDraftContent({
                          ...draftContent,
                          summary: draftContent.baseline?.summary || "",
                          summary_fact_ids: draftContent.baseline?.summary_fact_ids || [],
                        })
                      }
                      onRemoveUnverifiedSkill={(idx) =>
                        setDraftContent({
                          ...draftContent,
                          skills: (draftContent.skills || []).filter((_, i) => i !== idx),
                        })
                      }
                      onRemoveExperienceBullet={(expIdx, bIdx) => {
                        const next = [...(draftContent.experiences || [])];
                        const exp = next[expIdx];
                        if (!exp) return;
                        next[expIdx] = {
                          ...exp,
                          bullets: exp.bullets.filter((_, i) => i !== bIdx),
                        };
                        setDraftContent({ ...draftContent, experiences: next });
                      }}
                    />
                  )}
                </div>

                {/* Right Column: Live A4 Preview */}
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#2C1E16]">
                      Live A4 Preview
                    </span>
                    <div className="flex gap-1.5">
                      {active.has_pdf && (
                        <Button
                          size="sm"
                          variant={previewMode === "pdf" ? "primary" : "secondary"}
                          onClick={() => setPreviewMode("pdf")}
                        >
                          PDF
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant={previewMode === "html" ? "primary" : "secondary"}
                        onClick={() => setPreviewMode("html")}
                      >
                        Draft Sheet
                      </Button>
                      {active.has_tex && (
                        <Button
                          size="sm"
                          variant={previewMode === "tex" ? "primary" : "secondary"}
                          onClick={() => handleInspectTex(active.id)}
                        >
                          <Code2 className="h-3.5 w-3.5" /> .tex
                        </Button>
                      )}
                    </div>
                  </div>

                  <ResumePreviewPane
                    content={draftContent}
                    pdfBlobUrl={pdfBlobUrl}
                    previewMode={previewMode}
                    texSource={texSource}
                  />
                </div>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}
