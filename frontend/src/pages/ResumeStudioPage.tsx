import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Code2, Download, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { api, type TailoredResumeItem } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function ResumeStudioPage() {
  const queryClient = useQueryClient();
  const [selectedJobId, setSelectedJobId] = useState("");
  const [customJd, setCustomJd] = useState("");
  const [template, setTemplate] = useState("jakes_resume");
  const [selectedResume, setSelectedResume] = useState<TailoredResumeItem | null>(null);
  const [texSource, setTexSource] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: jobs = [] } = useQuery({
    queryKey: ["jobs"],
    queryFn: api.listJobs,
  });

  const { data: tailoredList = [] } = useQuery({
    queryKey: ["tailored-resumes"],
    queryFn: api.listTailoredResumes,
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.tailorResume({
        job_id: selectedJobId || null,
        job_description: selectedJobId ? "" : customJd,
        template,
      }),
    onSuccess: (created) => {
      setError(null);
      setTexSource(null);
      setSelectedResume(created);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Generation failed."),
  });

  const regenMutation = useMutation({
    mutationFn: api.regenerateTailoredResume,
    onSuccess: (created) => {
      setError(null);
      setTexSource(null);
      setSelectedResume(created);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Regeneration failed."),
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

  const active = selectedResume ?? tailoredList[0] ?? null;

  async function handleInspectTex(id: string) {
    if (texSource !== null) {
      setTexSource(null);
      return;
    }
    const res = await api.getGeneratedResumeSource(id);
    setTexSource(res.tex_source);
  }

  return (
    <div className="space-y-8">
      <div className="border-b border-zinc-800/80 pb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">Resume Studio</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Generate job-specific or general-purpose ATS resumes using Jake&apos;s LaTeX template,
          strictly grounded in verified candidate facts.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300"
        >
          {error}
        </div>
      )}

      <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Select saved job"
            value={selectedJobId}
            onChange={(e) => setSelectedJobId(e.target.value)}
            className="h-9 flex-1 min-w-[220px] rounded-md border border-zinc-800 bg-[#0b0d10] px-3 text-sm text-zinc-100 focus:border-sky-500 focus:outline-none"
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
            className="h-9 rounded-md border border-zinc-800 bg-[#0b0d10] px-3 text-sm text-zinc-100 focus:border-sky-500 focus:outline-none"
          >
            <option value="jakes_resume">Jake&apos;s Resume (LaTeX PDF)</option>
            <option value="ats_single_column">ATS Single Column (DOCX)</option>
          </select>

          <Button
            disabled={generateMutation.isPending}
            onClick={() => generateMutation.mutate()}
          >
            <Sparkles className="h-4 w-4" />
            {generateMutation.isPending ? "Compiling..." : "Generate Resume"}
          </Button>
        </div>

        {!selectedJobId && (
          <textarea
            rows={3}
            placeholder="Optional: paste a job description here to tailor for a specific role (leave blank for a general-purpose verified resume)..."
            value={customJd}
            onChange={(e) => setCustomJd(e.target.value)}
            className="w-full rounded-md border border-zinc-800 bg-[#0b0d10] p-3 text-xs text-zinc-100 placeholder:text-zinc-500 focus:border-sky-500 focus:outline-none"
          />
        )}
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 space-y-3">
          <h2 className="text-base font-medium text-zinc-100">
            Versions ({tailoredList.length})
          </h2>
          <div className="divide-y divide-zinc-800/60">
            {tailoredList.map((item) => (
              <div key={item.id} className="py-2.5 flex items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setSelectedResume(item);
                    setTexSource(null);
                  }}
                  className="flex-1 text-left hover:bg-zinc-900/50 rounded px-2 py-1 cursor-pointer min-w-0"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-zinc-100">
                      v{item.version} ({item.template})
                    </span>
                    <Badge variant={item.has_pdf ? "verified" : "unverified"}>
                      {item.has_pdf ? "PDF Ready" : "DOCX"}
                    </Badge>
                  </div>
                  <div className="text-xs text-zinc-400 truncate mt-0.5">
                    {item.job_id ? `Job: ${item.job_id}` : "General-purpose"}
                  </div>
                </button>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label="Delete resume version"
                  onClick={() => deleteMutation.mutate(item.id)}
                >
                  <Trash2 className="h-3.5 w-3.5 text-zinc-400 hover:text-red-400" />
                </Button>
              </div>
            ))}
          </div>
        </section>

        <section className="lg:col-span-2 rounded-lg border border-zinc-800/80 bg-[#11141a] p-6 space-y-5">
          {!active ? (
            <div className="text-sm text-zinc-500 py-8 text-center">
              Click &ldquo;Generate Resume&rdquo; to compile your LaTeX PDF and preview verified
              claims.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800/80 pb-4">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-base font-medium text-zinc-100">
                    Resume v{active.version}
                  </h2>
                  <Badge variant="verified">
                    <CheckCircle2 className="h-3 w-3" /> Evidence Tracked
                  </Badge>
                  {active.validation_report_json?.layout_validation?.page_count && (
                    <Badge variant="neutral">
                      {active.validation_report_json.layout_validation.page_count} Page(s)
                    </Badge>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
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
                          `resume_v${active.version}.pdf`
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
                    </Button>
                  )}
                  {active.has_tex && (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() =>
                          api.downloadTailoredResume(
                            active.id,
                            "tex",
                            `resume_v${active.version}.tex`
                          )
                        }
                      >
                        <Download className="h-3.5 w-3.5" /> .tex
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleInspectTex(active.id)}
                      >
                        <Code2 className="h-3.5 w-3.5" /> {texSource ? "Hide LaTeX" : "View LaTeX"}
                      </Button>
                    </>
                  )}
                  {active.has_docx && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        api.downloadTailoredResume(
                          active.id,
                          "docx",
                          `resume_v${active.version}.docx`
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> DOCX
                    </Button>
                  )}
                </div>
              </div>

              {active.validation_report_json?.latex_error && (
                <div className="rounded border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-300">
                  LaTeX compilation notice: {active.validation_report_json.latex_error}
                </div>
              )}

              {texSource !== null && (
                <pre className="max-h-72 overflow-y-auto rounded border border-zinc-800 bg-[#0b0d10] p-3 text-xs font-mono text-zinc-300">
                  {texSource}
                </pre>
              )}

              {active.content_json.summary && (
                <div>
                  <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                    Summary
                  </h3>
                  <p className="text-sm text-zinc-200 mt-1">{active.content_json.summary}</p>
                </div>
              )}

              {active.content_json.skills && active.content_json.skills.length > 0 && (
                <div>
                  <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400 mb-1.5">
                    Included Verified Skills
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    {active.content_json.skills.map((s, i) => (
                      <Badge key={i} variant="neutral">
                        {s.name} ({s.source_fact_ids.length} fact)
                      </Badge>
                    ))}
                  </div>
                </div>
              )}

              {active.content_json.experiences && active.content_json.experiences.length > 0 && (
                <div className="space-y-3">
                  <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                    Experience
                  </h3>
                  {active.content_json.experiences.map((exp, i) => (
                    <div key={i} className="rounded border border-zinc-800/70 bg-[#0b0d10] p-3">
                      <div className="text-sm font-medium text-zinc-100">
                        {exp.role} — {exp.organization}
                      </div>
                      <ul className="mt-2 space-y-1 text-xs text-zinc-300">
                        {exp.bullets.map((b, j) => (
                          <li key={j}>
                            • {b.text}{" "}
                            <span className="text-sky-400/80">
                              [facts: {b.source_fact_ids.length}]
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}

              {active.content_json.projects && active.content_json.projects.length > 0 && (
                <div className="space-y-3">
                  <h3 className="text-xs font-medium uppercase tracking-wider text-zinc-400">
                    Projects
                  </h3>
                  {active.content_json.projects.map((proj, i) => (
                    <div key={i} className="rounded border border-zinc-800/70 bg-[#0b0d10] p-3">
                      <div className="text-sm font-medium text-zinc-100">{proj.name}</div>
                      <ul className="mt-2 space-y-1 text-xs text-zinc-300">
                        {proj.bullets.map((b, j) => (
                          <li key={j}>
                            • {b.text}{" "}
                            <span className="text-sky-400/80">
                              [facts: {b.source_fact_ids.length}]
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}
