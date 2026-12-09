import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileText, Sparkles, Trash2, Upload, X } from "lucide-react";
import { api, type MasterResumeItem } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function MasterResumePage() {
  const queryClient = useQueryClient();
  const [selectedResumeId, setSelectedResumeId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const { data: resumes = [], isLoading } = useQuery({
    queryKey: ["master-resumes"],
    queryFn: api.listMasterResumes,
  });

  const { data: profileData } = useQuery({
    queryKey: ["profile"],
    queryFn: api.getProfile,
  });

  const { data: resumeDetail } = useQuery({
    queryKey: ["master-resume", selectedResumeId],
    queryFn: () => api.getMasterResume(selectedResumeId!),
    enabled: Boolean(selectedResumeId),
  });

  const uploadMutation = useMutation({
    mutationFn: api.uploadMasterResume,
    onSuccess: (created: MasterResumeItem) => {
      setUploadError(null);
      setSelectedResumeId(created.id);
      queryClient.invalidateQueries({ queryKey: ["master-resumes"] });
    },
    onError: (err) => {
      setUploadError(err instanceof Error ? err.message : "Upload failed.");
    },
  });

  const extractMutation = useMutation({
    mutationFn: api.extractMasterResume,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
  });

  const verifyFactMutation = useMutation({
    mutationFn: api.verifyEntity,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["profile"] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteMasterResume,
    onSuccess: (_, deletedId) => {
      if (selectedResumeId === deletedId) {
        setSelectedResumeId(null);
      }
      queryClient.invalidateQueries({ queryKey: ["master-resumes"] });
    },
  });

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    uploadMutation.mutate(file);
    e.target.value = "";
  }

  const unverifiedFacts =
    profileData?.facts.filter(
      (f) => f.source_type === "MASTER_RESUME" && f.verification_status === "UNVERIFIED"
    ) ?? [];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800/80 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">Master Resume</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Upload your PDF or DOCX resume to extract candidate facts for review. Extracted facts
            remain unverified until you confirm them.
          </p>
        </div>

        <label className="inline-flex items-center gap-2 rounded-md bg-sky-500 px-4 h-9 text-sm font-medium text-zinc-950 hover:bg-sky-400 cursor-pointer transition-colors">
          <Upload className="h-4 w-4" />
          {uploadMutation.isPending ? "Uploading..." : "Upload PDF / DOCX"}
          <input
            type="file"
            accept=".pdf,.docx"
            className="hidden"
            onChange={handleFileChange}
            disabled={uploadMutation.isPending}
          />
        </label>
      </div>

      {uploadError && (
        <div
          role="alert"
          className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300"
        >
          {uploadError}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Uploaded Resumes */}
        <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 space-y-4">
          <h2 className="text-base font-medium text-zinc-100">Uploaded Master Resumes</h2>
          {isLoading ? (
            <div className="text-sm text-zinc-400">Loading resumes...</div>
          ) : resumes.length === 0 ? (
            <div className="text-sm text-zinc-500 py-6 text-center border border-dashed border-zinc-800 rounded-md">
              No master resumes uploaded yet.
            </div>
          ) : (
            <div className="divide-y divide-zinc-800/60">
              {resumes.map((r) => (
                <div key={r.id} className="py-3 flex items-center justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => setSelectedResumeId(r.id)}
                    className="flex items-center gap-2.5 text-left min-w-0 cursor-pointer"
                  >
                    <FileText className="h-4 w-4 text-sky-400 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-zinc-100 truncate">
                        {r.original_filename}
                      </div>
                      <div className="text-xs text-zinc-400">
                        {(r.file_size / 1024).toFixed(1)} KB
                      </div>
                    </div>
                  </button>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={extractMutation.isPending}
                      onClick={() => {
                        setSelectedResumeId(r.id);
                        extractMutation.mutate(r.id);
                      }}
                    >
                      <Sparkles className="h-3.5 w-3.5" /> Extract Facts
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => deleteMutation.mutate(r.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-zinc-400 hover:text-red-400" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Extracted Text Preview */}
        <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 space-y-3">
          <h2 className="text-base font-medium text-zinc-100">Extracted Text Preview</h2>
          {resumeDetail ? (
            <pre className="max-h-72 overflow-y-auto whitespace-pre-wrap rounded-md border border-zinc-800 bg-[#0b0d10] p-3 text-xs text-zinc-300 font-mono">
              {resumeDetail.parsed_text}
            </pre>
          ) : (
            <div className="text-sm text-zinc-500 py-6 text-center border border-dashed border-zinc-800 rounded-md">
              Select a resume to inspect extracted text.
            </div>
          )}
        </section>
      </div>

      {/* Pending Suggestions Review */}
      <section className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-medium text-zinc-100">
              Pending Extracted Facts ({unverifiedFacts.length})
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Confirm accurate facts to promote them to your verified profile, or reject them.
            </p>
          </div>
          <Badge variant="unverified">Unverified Suggestions</Badge>
        </div>

        {unverifiedFacts.length === 0 ? (
          <div className="text-sm text-zinc-500">
            No pending suggestions. Click &ldquo;Extract Facts&rdquo; on an uploaded resume to
            generate suggestions.
          </div>
        ) : (
          <div className="divide-y divide-zinc-800/60">
            {unverifiedFacts.map((fact) => (
              <div key={fact.id} className="py-3 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <span className="text-xs uppercase tracking-wider text-sky-400 font-medium">
                    {fact.category}
                  </span>
                  <div className="text-sm text-zinc-200 truncate mt-0.5">
                    {JSON.stringify((fact as unknown as { value_json?: unknown }).value_json ?? fact)}
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      verifyFactMutation.mutate({
                        entity_type: "fact",
                        entity_id: fact.id,
                        status: "VERIFIED",
                      })
                    }
                  >
                    <Check className="h-3.5 w-3.5 text-emerald-400" /> Confirm
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      verifyFactMutation.mutate({
                        entity_type: "fact",
                        entity_id: fact.id,
                        status: "REJECTED",
                      })
                    }
                  >
                    <X className="h-3.5 w-3.5 text-red-400" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
