import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Sparkles } from "lucide-react";
import { api, type OutreachReply } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function OutreachInboxPage() {
  const qc = useQueryClient();
  const [replies, setReplies] = useState<OutreachReply[]>([]);

  const threadsQ = useQuery({ queryKey: ["outreach-inbox"], queryFn: api.outreachListInbox });

  const syncMut = useMutation({
    mutationFn: api.outreachSyncInbox,
    onSuccess: (res) => {
      setReplies(res.new_replies);
      qc.invalidateQueries({ queryKey: ["outreach-inbox"] });
    },
  });

  const classifyMut = useMutation({
    mutationFn: api.outreachClassifyReply,
    onSuccess: (updated) => {
      setReplies((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
            Outreach Inbox
          </h1>
          <p className="text-sm text-[#5C4D44]">
            Track Gmail threads, sync replies, classify intent, and review suggested responses.
          </p>
        </div>
        <Button size="sm" disabled={syncMut.isPending} onClick={() => syncMut.mutate()}>
          <RefreshCw className="h-4 w-4" />
          {syncMut.isPending ? "Syncing..." : "Sync Gmail Replies"}
        </Button>
      </div>

      {syncMut.isError && (
        <p className="text-xs text-[#B45309]">
          {(syncMut.error as Error)?.message || "Could not sync inbox. Ensure Gmail reply-sync scope is connected."}
        </p>
      )}

      {replies.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-[#2C1E16]">Synced Replies</h2>
          {replies.map((r) => (
            <div key={r.id} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm text-[#2C1E16]">{r.sender_email}</span>
                <Badge variant={r.classification === "UNSUBSCRIBE" ? "neutral" : "verified"}>
                  {r.classification}
                </Badge>
              </div>
              <p className="text-xs text-[#5C4D44]">{r.snippet}</p>
              {r.suggested_reply && (
                <div className="rounded-xl bg-[#FAF7F2] p-3 text-xs text-[#2C1E16]">
                  <strong>Suggested Reply:</strong> {r.suggested_reply}
                </div>
              )}
              <Button size="sm" variant="secondary" onClick={() => classifyMut.mutate(r.id)}>
                <Sparkles className="h-3.5 w-3.5" /> Classify & Draft Reply
              </Button>
            </div>
          ))}
        </div>
      )}

      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-[#2C1E16]">Active Threads</h2>
        {(threadsQ.data ?? []).map((t) => (
          <div key={t.id} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 flex items-center justify-between">
            <div>
              <div className="font-semibold text-sm text-[#2C1E16]">{t.subject || "(No subject)"}</div>
              <div className="text-xs text-[#5C4D44]">Gmail Thread: {t.gmail_thread_id}</div>
            </div>
            <Badge variant="neutral">{t.is_closed ? "Closed" : "Open"}</Badge>
          </div>
        ))}
        {(threadsQ.data ?? []).length === 0 && (
          <p className="text-sm text-[#5C4D44]">No outreach threads yet.</p>
        )}
      </div>
    </div>
  );
}
