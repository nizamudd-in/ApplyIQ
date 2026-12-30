import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AISettingItem } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function AISettingsPage() {
  const queryClient = useQueryClient();
  const { data: modelsData } = useQuery({
    queryKey: ["ai-models"],
    queryFn: api.getAIModels,
  });
  const { data: usageLogs = [] } = useQuery({
    queryKey: ["ai-usage"],
    queryFn: api.getAIUsage,
  });

  const [editing, setEditing] = useState<Record<string, string>>({});
  const [saveError, setSaveError] = useState("");

  const updateMutation = useMutation({
    mutationFn: api.updateAISetting,
    onSuccess: () => {
      setSaveError("");
      queryClient.invalidateQueries({ queryKey: ["ai-models"] });
    },
    onError: (err) => {
      setSaveError(err instanceof Error ? err.message : "Failed to save AI setting.");
    },
  });

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#2C1E16]">AI Settings</h1>
          <p className="text-sm text-[#5C4D44] mt-1">
            Configure per-task OpenRouter models and inspect AI usage logs. API keys remain
            backend-only.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={modelsData?.zero_cost_mode !== false ? "verified" : "unverified"}>
            {modelsData?.zero_cost_mode !== false
              ? "Zero-Cost Mode: Active"
              : "Zero-Cost Mode: Off"}
          </Badge>
          <Badge variant={modelsData?.openrouter_configured ? "verified" : "unverified"}>
            {modelsData?.openrouter_configured ? "OpenRouter Key Configured" : "Key Not Set in .env"}
          </Badge>
        </div>
      </div>

      {saveError && (
        <div className="rounded-2xl border border-[#EED0A2] bg-[#FDF0DC] px-4 py-3 text-xs text-[#7A4800]">
          {saveError}
        </div>
      )}

      {modelsData?.approved_free_models && modelsData.approved_free_models.length > 0 && (
        <section className="rounded-[24px] border border-[#E6DDD3] bg-[#FAF7F2] p-4 space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-[#5C4D44]">
            Approved Zero-Cost Allowlist
          </h2>
          <div className="flex flex-wrap gap-1.5">
            {modelsData.approved_free_models.map((m) => (
              <span
                key={m}
                className="rounded-full border border-[#E6DDD3] bg-[#FFFFFF] px-2.5 py-0.5 font-mono text-[11px] text-[#2C1E16]"
              >
                {m}
              </span>
            ))}
          </div>
        </section>
      )}

      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#2C1E16]">Per-Task Models</h2>
        <div className="divide-y divide-[#E6DDD3]">
          {modelsData?.tasks.map((t: AISettingItem) => {
            const val = editing[t.task] ?? t.model;
            return (
              <div key={t.task} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="w-48">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium capitalize text-[#2C1E16]">
                      {t.task.replace(/_/g, " ")}
                    </span>
                    <Badge variant={t.is_zero_cost_allowed ? "verified" : "unverified"}>
                      {t.is_zero_cost_allowed ? "Free (Allowlisted)" : "Paid / Blocked"}
                    </Badge>
                  </div>
                  <div className="text-[11px] text-[#5C4D44]">
                    {t.is_custom ? "Custom override" : "Default"}
                  </div>
                </div>
                <Input
                  value={val}
                  onChange={(e) => setEditing((prev) => ({ ...prev, [t.task]: e.target.value }))}
                  className="max-w-sm"
                />
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={updateMutation.isPending || !val.trim()}
                  onClick={() =>
                    updateMutation.mutate({
                      task: t.task,
                      model: val,
                      temperature: t.temperature,
                      max_tokens: t.max_tokens,
                    })
                  }
                >
                  Save
                </Button>
              </div>
            );
          })}
        </div>
      </section>

      <section className="rounded-[28px] border border-[#E6DDD3] shadow-[0_12px_32px_rgba(44,30,22,0.05)] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#2C1E16]">Recent AI Usage Logs</h2>
        {usageLogs.length === 0 ? (
          <div className="text-sm text-[#5C4D44]">No AI requests recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[#5C4D44] border-b border-[#E6DDD3]">
                <tr>
                  <th className="py-2 pr-4">Task</th>
                  <th className="py-2 pr-4">Requested Model</th>
                  <th className="py-2 pr-4">Actual Model</th>
                  <th className="py-2 pr-4">Tokens (In/Out)</th>
                  <th className="py-2 pr-4">HTTP</th>
                  <th className="py-2 pr-4">Fallback</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E6DDD3] text-[#2C1E16]">
                {usageLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2 pr-4 capitalize">{log.task.replace(/_/g, " ")}</td>
                    <td className="py-2 pr-4 font-mono">{log.configured_model || log.model}</td>
                    <td className="py-2 pr-4 font-mono">{log.actual_model || log.model}</td>
                    <td className="py-2 pr-4">
                      {log.prompt_tokens} / {log.completion_tokens}
                    </td>
                    <td className="py-2 pr-4">{log.http_status ?? "—"}</td>
                    <td className="py-2 pr-4">{log.fallback_used ? "Yes" : "No"}</td>
                    <td className="py-2 pr-4">{log.status}</td>
                    <td className="py-2 text-[#5C4D44] max-w-[260px] truncate">
                      {log.provider_error_message || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
