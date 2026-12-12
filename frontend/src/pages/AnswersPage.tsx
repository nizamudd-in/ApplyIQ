import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, MessageSquare, Trash2, X } from "lucide-react";
import { api, type ApplicationAnswerItem } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

function answerBadge(status: ApplicationAnswerItem["status"]) {
  if (status === "APPROVED") return "verified";
  if (status === "REJECTED") return "rejected";
  return "unverified";
}

export function AnswersPage() {
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [jobId, setJobId] = useState("");
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const { data: jobs = [] } = useQuery({ queryKey: ["jobs"], queryFn: api.listJobs });
  const { data: answers = [] } = useQuery({ queryKey: ["answers"], queryFn: api.listAnswers });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateAnswer({
        question,
        job_id: jobId || null,
      }),
    onSuccess: () => {
      setError(null);
      setQuestion("");
      queryClient.invalidateQueries({ queryKey: ["answers"] });
    },
    onError: (err) => setError(err instanceof Error ? err.message : "Failed to generate answer."),
  });

  const updateMutation = useMutation({
    mutationFn: ({
      id,
      answer,
      status,
    }: {
      id: string;
      answer?: string;
      status?: ApplicationAnswerItem["status"];
    }) => api.updateAnswer(id, { answer, status }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["answers"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteAnswer,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["answers"] }),
  });

  return (
    <div className="space-y-8">
      <div className="border-b border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] pb-5">
        <h1 className="text-2xl font-semibold tracking-tight text-[#000000]">
          Application Answers
        </h1>
        <p className="text-sm text-[#1F1F1F] mt-1">
          AI-generated answers stay pending until you review and approve them for reuse.
          Legal/sensitive declarations always require your direct input.
        </p>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-none border-[3px] border-[#000000] bg-[#FF5252] px-4 py-3 text-sm text-[#000000]"
        >
          {error}
        </div>
      )}

      <section className="rounded-none border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#000000]">Resolve or Draft Answer</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Input
            placeholder="Enter application question..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            className="md:col-span-2"
          />
          <select
            value={jobId}
            onChange={(e) => setJobId(e.target.value)}
            className="h-9 rounded-none border-[3px] border-[#000000] bg-[#FFFBEB] px-3 text-sm text-[#000000]"
          >
            <option value="">No specific job</option>
            {jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title}
              </option>
            ))}
          </select>
        </div>
        <div className="flex justify-end">
          <Button
            disabled={!question.trim() || generateMutation.isPending}
            onClick={() => generateMutation.mutate()}
          >
            <MessageSquare className="h-4 w-4" />
            {generateMutation.isPending ? "Resolving..." : "Resolve / Generate Answer"}
          </Button>
        </div>
      </section>

      <section className="space-y-3">
        {answers.map((item) => {
          const textValue = drafts[item.id] ?? item.answer;
          return (
            <div
              key={item.id}
              className="rounded-none border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] bg-[#FFFFFF] p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-medium text-[#000000]">{item.question}</div>
                <div className="flex items-center gap-2">
                  <Badge variant="neutral">{item.source_type}</Badge>
                  <Badge variant={answerBadge(item.status)}>{item.status}</Badge>
                </div>
              </div>

              {item.missing_information.length > 0 && (
                <div className="text-xs text-[#000000]">
                  Needs your input ({item.missing_information.join(", ")})
                </div>
              )}

              <textarea
                rows={3}
                value={textValue}
                onChange={(e) =>
                  setDrafts((prev) => ({ ...prev, [item.id]: e.target.value }))
                }
                placeholder="Enter your answer..."
                className="w-full rounded-none border-[3px] border-[#000000] bg-[#FFFBEB] p-3 text-sm text-[#000000] placeholder:text-[#1F1F1F] focus:border-[#000000] focus:outline-4 focus:outline-[#000000] focus:outline-none"
              />

              <div className="flex items-center justify-end gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={!textValue.trim() || updateMutation.isPending}
                  onClick={() =>
                    updateMutation.mutate({
                      id: item.id,
                      answer: textValue,
                      status: "APPROVED",
                    })
                  }
                >
                  <Check className="h-3.5 w-3.5 text-[#000000]" /> Approve for Reuse
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    updateMutation.mutate({ id: item.id, status: "REJECTED" })
                  }
                >
                  <X className="h-3.5 w-3.5 text-[#000000]" />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => deleteMutation.mutate(item.id)}
                >
                  <Trash2 className="h-3.5 w-3.5 text-[#1F1F1F] hover:text-[#000000]" />
                </Button>
              </div>
            </div>
          );
        })}
      </section>
    </div>
  );
}
