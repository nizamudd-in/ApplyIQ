import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, ExternalLink, Plus, Trash2 } from "lucide-react";
import { api, type ApplicationItem, type ApplicationStatus } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const STATUSES: ApplicationStatus[] = [
  "SAVED",
  "PREPARING",
  "APPLIED",
  "ASSESSMENT",
  "INTERVIEW",
  "OFFER",
  "REJECTED",
  "WITHDRAWN",
];

function statusBadgeVariant(status: ApplicationStatus) {
  if (status === "OFFER" || status === "APPLIED" || status === "INTERVIEW") return "verified";
  if (status === "REJECTED" || status === "WITHDRAWN") return "rejected";
  return "unverified";
}

export function JobTrackerPage() {
  const queryClient = useQueryClient();
  const [filterStatus, setFilterStatus] = useState<ApplicationStatus | "ALL">("ALL");
  const [newJobId, setNewJobId] = useState("");
  const [newNotes, setNewNotes] = useState("");
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});

  const { data: jobs = [] } = useQuery({ queryKey: ["jobs"], queryFn: api.listJobs });
  const { data: applications = [], isLoading } = useQuery({
    queryKey: ["applications"],
    queryFn: api.listApplications,
  });

  const createMutation = useMutation({
    mutationFn: () => api.createApplication({ job_id: newJobId, notes: newNotes }),
    onSuccess: () => {
      setNewJobId("");
      setNewNotes("");
      queryClient.invalidateQueries({ queryKey: ["applications"] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      status,
      notes,
    }: {
      id: string;
      status?: ApplicationStatus;
      notes?: string;
    }) => api.updateApplication(id, { status, notes }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["applications"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteApplication,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["applications"] }),
  });

  const visible =
    filterStatus === "ALL"
      ? applications
      : applications.filter((a: ApplicationItem) => a.status === filterStatus);

  return (
    <div className="space-y-8">
      <div className="border-b border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] pb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-[#000000]">Job Tracker</h1>
        <p className="text-sm text-[#1F1F1F] mt-1">
          Track saved, prepared, and manually submitted applications with notes.
        </p>
      </div>

      <section className="rounded-none border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] bg-[#FFFFFF] p-5 flex flex-wrap items-center gap-3">
        <select
          aria-label="Select job to track"
          value={newJobId}
          onChange={(e) => setNewJobId(e.target.value)}
          className="h-9 flex-1 min-w-[200px] rounded-none border-[3px] border-[#000000] bg-[#FFFBEB] px-3 text-sm text-[#000000]"
        >
          <option value="">Select a saved job...</option>
          {jobs.map((j) => (
            <option key={j.id} value={j.id}>
              {j.title} {j.company ? `— ${j.company}` : ""}
            </option>
          ))}
        </select>
        <Input
          placeholder="Notes (optional)"
          value={newNotes}
          onChange={(e) => setNewNotes(e.target.value)}
          className="max-w-xs"
        />
        <Button
          disabled={!newJobId || createMutation.isPending}
          onClick={() => createMutation.mutate()}
        >
          <Plus className="h-4 w-4" /> Track Job
        </Button>
      </section>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter by status">
        <button
          type="button"
          onClick={() => setFilterStatus("ALL")}
          className={`px-3 py-1 rounded text-xs cursor-pointer border ${
            filterStatus === "ALL"
              ? "bg-[#000000] text-[#FFFFFF]/15 text-[#000000] border-sky-500/30"
              : "bg-[#FFFBEB] text-[#1F1F1F] border-[3px] border-[#000000]"
          }`}
        >
          ALL ({applications.length})
        </button>
        {STATUSES.map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setFilterStatus(st)}
            className={`px-3 py-1 rounded text-xs cursor-pointer border ${
              filterStatus === st
                ? "bg-[#000000] text-[#FFFFFF]/15 text-[#000000] border-sky-500/30"
                : "bg-[#FFFBEB] text-[#1F1F1F] border-[3px] border-[#000000]"
            }`}
          >
            {st}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="text-sm text-[#1F1F1F]">Loading applications...</div>
      ) : visible.length === 0 ? (
        <div className="rounded-none border border-dashed border-[3px] border-[#000000] p-8 text-center text-sm text-[#1F1F1F]">
          <Briefcase className="h-6 w-6 mx-auto mb-2 text-zinc-600" />
          No applications in this status yet.
        </div>
      ) : (
        <div className="space-y-3">
          {visible.map((app) => {
            const noteVal = noteDrafts[app.id] ?? app.notes;
            return (
              <div
                key={app.id}
                className="rounded-none border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] bg-[#FFFFFF] p-5 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-[#000000]">
                        {app.job_title || "Untitled Role"}
                      </span>
                      {app.job_company && (
                        <span className="text-xs text-[#1F1F1F]">— {app.job_company}</span>
                      )}
                      <Badge variant={statusBadgeVariant(app.status)}>{app.status}</Badge>
                    </div>
                    {app.job_url && (
                      <a
                        href={app.job_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-[#000000] hover:text-[#000000] mt-1"
                      >
                        Open Posting <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    <select
                      aria-label={`Status for ${app.job_title}`}
                      value={app.status}
                      onChange={(e) =>
                        updateMutation.mutate({
                          id: app.id,
                          status: e.target.value as ApplicationStatus,
                        })
                      }
                      className="h-8 rounded border-[3px] border-[#000000] bg-[#FFFBEB] px-2 text-xs text-[#000000]"
                    >
                      {STATUSES.map((st) => (
                        <option key={st} value={st}>
                          {st}
                        </option>
                      ))}
                    </select>
                    <Button
                      size="sm"
                      variant="ghost"
                      aria-label="Delete application"
                      onClick={() => deleteMutation.mutate(app.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5 text-[#1F1F1F] hover:text-[#000000]" />
                    </Button>
                  </div>
                </div>

                <div className="flex gap-2">
                  <Input
                    value={noteVal}
                    onChange={(e) =>
                      setNoteDrafts((prev) => ({ ...prev, [app.id]: e.target.value }))
                    }
                    placeholder="Add notes..."
                  />
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => updateMutation.mutate({ id: app.id, notes: noteVal })}
                  >
                    Save Note
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
