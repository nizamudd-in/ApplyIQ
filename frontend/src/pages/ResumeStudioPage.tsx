import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, RefreshCw, Sparkles } from "lucide-react";
import { api, type TailoredResumeItem } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function ResumeStudioPage() {
  const queryClient = useQueryClient();
  const [selectedJobId, setSelectedJobId] = useState("");
  const [selectedResume, setSelectedResume] = useState<TailoredResumeItem | null>(null);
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
    mutationFn: () => api.tailorResume({ job_id: selectedJobId }),
    onSuccess: (created) => {
      setError(null);
      setSelectedResume(created);
      queryClient.invalidateQueries({ queryKey: ["tailored-resumes"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Tailoring failed."),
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

  const active = selectedResume ?? tailoredList[0] ?? null;

  return (
    <div className="space-y-8">
      <div className="border-b border-zinc-800/80 pb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">Resume Studio</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Generate job-specific ATS resumes strictly grounded in verified candidate fact IDs.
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

      <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 flex flex-wrap items-center gap-3">
        <select
          value={selectedJobId}
          onChange={(e) => setSelectedJobId(e.target.value)}
          className="h-9 flex-1 min-w-[220px] rounded-md border border-zinc-800 bg-[#0b0d10] px-3 text-sm text-zinc-100 focus:border-sky-500 focus:outline-none"
        >
          <option value="">Select a saved job...</option>
          {jobs.map((j) => (
            <option key={j.id} value={j.id}>
              {j.title} {j.company ? `— ${j.company}` : ""}
            </option>
          ))}
        </select>

        <Button
          disabled={!selectedJobId || generateMutation.isPending}
          onClick={() => generateMutation.mutate()}
        >
          <Sparkles className="h-4 w-4" />
          {generateMutation.isPending ? "Generating..." : "Generate Tailored Resume"}
        </Button>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 space-y-3">
          <h2 className="text-base font-medium text-zinc-100">
            Versions ({tailoredList.length})
          </h2>
          <div className="divide-y divide-zinc-800/60">
            {tailoredList.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedResume(item)}
                className="w-full py-2.5 text-left hover:bg-zinc-900/50 rounded px-2 cursor-pointer"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium text-zinc-100">
                    Version {item.version}
                  </span>
                  <Badge variant={item.validation_report_json?.valid ? "verified" : "unverified"}>
                    {item.validation_report_json?.valid ? "Grounded" : "Filtered"}
                  </Badge>
                </div>
                <div className="text-xs text-zinc-400 mt-0.5 truncate">Job: {item.job_id}</div>
              </button>
            ))}
          </div>
        </section>

        <section className="lg:col-span-2 rounded-lg border border-zinc-800/80 bg-[#11141a] p-6 space-y-5">
          {!active ? (
            <div className="text-sm text-zinc-500 py-8 text-center">
              Select a job and click &ldquo;Generate Tailored Resume&rdquo; to preview and
              download.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800/80 pb-4">
                <div className="flex items-center gap-2">
                  <h2 className="text-base font-medium text-zinc-100">
                    Tailored Resume v{active.version}
                  </h2>
                  <Badge variant="verified">
                    <CheckCircle2 className="h-3 w-3" /> Evidence Tracked
                  </Badge>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={regenMutation.isPending}
                    onClick={() => regenMutation.mutate(active.id)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" /> Regenerate
                  </Button>
                  {active.has_docx && (
                    <Button
                      size="sm"
                      onClick={() =>
                        api.downloadTailoredResume(
                          active.id,
                          "docx",
                          `tailored_resume_v${active.version}.docx`
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> DOCX
                    </Button>
                  )}
                  {active.has_pdf && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        api.downloadTailoredResume(
                          active.id,
                          "pdf",
                          `tailored_resume_v${active.version}.pdf`
                        )
                      }
                    >
                      <Download className="h-3.5 w-3.5" /> PDF
                    </Button>
                  )}
                </div>
              </div>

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
                    Tailored Skills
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
            </>
          )}
        </section>
      </div>
    </div>
  );
}
