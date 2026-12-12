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

  const updateMutation = useMutation({
    mutationFn: api.updateAISetting,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["ai-models"] }),
  });

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between border-b border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#000000]">AI Settings</h1>
          <p className="text-sm text-[#1F1F1F] mt-1">
            Configure per-task OpenRouter models and inspect AI usage logs. API keys remain
            backend-only.
          </p>
        </div>
        <Badge variant={modelsData?.openrouter_configured ? "verified" : "unverified"}>
          {modelsData?.openrouter_configured ? "OpenRouter Key Configured" : "Key Not Set in .env"}
        </Badge>
      </div>

      <section className="rounded-none border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#000000]">Per-Task Models</h2>
        <div className="divide-y divide-[#000000]">
          {modelsData?.tasks.map((t: AISettingItem) => {
            const val = editing[t.task] ?? t.model;
            return (
              <div key={t.task} className="py-3 flex flex-wrap items-center justify-between gap-3">
                <div className="w-32">
                  <span className="text-sm font-medium capitalize text-[#000000]">{t.task}</span>
                  <div className="text-[11px] text-[#1F1F1F]">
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

      <section className="rounded-none border-[3px] border-[#000000] shadow-[6px_6px_0_#000000] bg-[#FFFFFF] p-6 space-y-4">
        <h2 className="text-base font-medium text-[#000000]">Recent AI Usage Logs</h2>
        {usageLogs.length === 0 ? (
          <div className="text-sm text-[#1F1F1F]">No AI requests recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[#1F1F1F] border-b border-[3px] border-[#000000]">
                <tr>
                  <th className="py-2 pr-4">Task</th>
                  <th className="py-2 pr-4">Model</th>
                  <th className="py-2 pr-4">Tokens (In/Out)</th>
                  <th className="py-2 pr-4">Latency</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#000000] text-[#000000]">
                {usageLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2 pr-4 capitalize">{log.task}</td>
                    <td className="py-2 pr-4 font-mono">{log.model}</td>
                    <td className="py-2 pr-4">
                      {log.prompt_tokens} / {log.completion_tokens}
                    </td>
                    <td className="py-2 pr-4">{log.latency_ms} ms</td>
                    <td className="py-2">{log.status}</td>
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
