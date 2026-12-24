import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2, SearchCheck, Trash2, XCircle } from "lucide-react";
import { api, type JobAnalysisItem } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function JobAnalyzerPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [company, setCompany] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [description, setDescription] = useState("");
  const [analysis, setAnalysis] = useState<JobAnalysisItem | null>(null);
  const [error, setError] = useState<string | null>(null);

  const { data: jobs = [] } = useQuery({
    queryKey: ["jobs"],
    queryFn: api.listJobs,
  });

  const createMutation = useMutation({
    mutationFn: () =>
      api.createJob({
        title,
        company,
        job_url: jobUrl,
        description,
      }),
    onSuccess: (created) => {
      setTitle("");
      setCompany("");
      setJobUrl("");
      setDescription("");
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      analyzeMutation.mutate(created.id);
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to save job."),
  });

  const analyzeMutation = useMutation({
    mutationFn: api.analyzeJob,
    onSuccess: (res) => {
      setError(null);
      setAnalysis(res);
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Analysis failed."),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteJob,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["jobs"] }),
  });

  return (
    <div className="space-y-8">
      <div className="border-b border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] pb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-[#2C1E16]">Job Analyzer</h1>
        <p className="text-sm text-[#5C4D44] mt-1">
          Save a job posting and compare requirements against your verified candidate evidence.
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

      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#2C1E16]">New Job Posting</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Input
            placeholder="Job title (e.g. Backend Engineer)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <Input
            placeholder="Company"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
          />
          <Input
            placeholder="Job URL (optional)"
            value={jobUrl}
            onChange={(e) => setJobUrl(e.target.value)}
          />
        </div>
        <textarea
          rows={5}
          placeholder="Paste full job description..."
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          className="w-full rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] p-3 text-sm text-[#2C1E16] placeholder:text-[#5C4D44] focus:border-[#2C1E16] focus:outline-none focus:ring-2 focus:ring-[#2C1E16]/15 focus:outline-none focus:ring-1 focus:ring-sky-500"
        />
        <div className="flex justify-end">
          <Button
            disabled={!title.trim() || !description.trim() || createMutation.isPending}
            onClick={() => createMutation.mutate()}
          >
            <SearchCheck className="h-4 w-4" />
            {createMutation.isPending || analyzeMutation.isPending
              ? "Analyzing..."
              : "Save & Analyze Job"}
          </Button>
        </div>
      </section>

      {analysis && (
        <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-5">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-medium text-[#2C1E16]">Evidence-Based Analysis</h2>
            <Badge variant="neutral">
              Keyword Coverage: {(analysis.keyword_coverage * 100).toFixed(0)}%
            </Badge>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-2xl border border-[#E6DDD3] bg-[#E7F2E8] p-4 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-medium text-[#2C1E16] tabular-nums">
                <CheckCircle2 className="h-4 w-4" /> Supported ({analysis.matches_json.length})
              </div>
              <ul className="space-y-1.5 text-xs text-[#2C1E16]">
                {analysis.matches_json.map((m, idx) => (
                  <li key={idx}>• {m.requirement}</li>
                ))}
              </ul>
            </div>

            <div className="rounded-2xl border border-[#E6DDD3] bg-[#FDF0DC] p-4 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-medium text-[#2C1E16] tabular-nums">
                <AlertTriangle className="h-4 w-4" /> Unverified (
                {analysis.unverified_json.length})
              </div>
              <ul className="space-y-1.5 text-xs text-[#2C1E16]">
                {analysis.unverified_json.map((m, idx) => (
                  <li key={idx}>• {m.requirement}</li>
                ))}
              </ul>
            </div>

            <div className="rounded-2xl border border-[#E6DDD3] bg-[#FCE8E7] p-4 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-medium text-[#2C1E16] tabular-nums">
                <XCircle className="h-4 w-4" /> Missing ({analysis.missing_json.length})
              </div>
              <ul className="space-y-1.5 text-xs text-[#2C1E16]">
                {analysis.missing_json.map((m, idx) => (
                  <li key={idx}>• {m.requirement}</li>
                ))}
              </ul>
            </div>
          </div>
        </section>
      )}

      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-3">
        <h2 className="text-base font-medium text-[#2C1E16]">Saved Jobs ({jobs.length})</h2>
        <div className="divide-y divide-[#E6DDD3]">
          {jobs.map((job) => (
            <div key={job.id} className="py-3 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <div className="text-sm font-medium text-[#2C1E16] truncate">
                  {job.title} {job.company ? `— ${job.company}` : ""}
                </div>
                <div className="text-xs text-[#5C4D44] truncate">{job.normalized_url || "Manual"}</div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={analyzeMutation.isPending}
                  onClick={() => analyzeMutation.mutate(job.id)}
                >
                  Analyze
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    navigate(
                      `/outreach/contacts?jobId=${job.id}&company=${encodeURIComponent(job.company || "")}`
                    )
                  }
                >
                  Find Contacts
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => deleteMutation.mutate(job.id)}
                >
                  <Trash2 className="h-3.5 w-3.5 text-[#5C4D44] hover:text-[#2C1E16]" />
                </Button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
