import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pause, Play, Plus } from "lucide-react";
import { api, type CampaignPreview } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function CampaignsPage() {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [targetRole, setTargetRole] = useState("AI Engineer");
  const [preview, setPreview] = useState<CampaignPreview | null>(null);

  const campaignsQ = useQuery({ queryKey: ["outreach-campaigns"], queryFn: api.outreachListCampaigns });

  const createMut = useMutation({
    mutationFn: () => api.outreachCreateCampaign({ name, target_role: targetRole }),
    onSuccess: () => {
      setName("");
      qc.invalidateQueries({ queryKey: ["outreach-campaigns"] });
    },
  });

  const actionMut = useMutation({
    mutationFn: async ({ id, action }: { id: string; action: "approve" | "pause" | "resume" | "schedule" }) => {
      if (action === "approve") return api.outreachApproveCampaign(id);
      if (action === "pause") return api.outreachPauseCampaign(id);
      if (action === "resume") return api.outreachResumeCampaign(id);
      return api.outreachScheduleFollowups(id);
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outreach-campaigns"] }),
  });

  const processFollowupsMut = useMutation({ mutationFn: api.outreachProcessFollowups });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
            Outreach Campaigns
          </h1>
          <p className="text-sm text-[#5C4D44]">
            Human-approved outreach campaigns with automated follow-up scheduling (4, 9, 15 days).
          </p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => processFollowupsMut.mutate()}>
          Process Due Follow-Ups
        </Button>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 grid grid-cols-1 md:grid-cols-3 gap-3">
        <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Campaign name" />
        <Input value={targetRole} onChange={(e) => setTargetRole(e.target.value)} placeholder="Target role" />
        <Button disabled={!name.trim() || createMut.isPending} onClick={() => createMut.mutate()}>
          <Plus className="h-4 w-4" /> Create Campaign
        </Button>
      </div>

      <div className="space-y-3">
        {(campaignsQ.data ?? []).map((c) => (
          <div key={c.id} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-semibold text-[#2C1E16]">{c.name}</h3>
                <Badge variant={c.status === "ACTIVE" ? "verified" : "neutral"}>{c.status}</Badge>
              </div>
              <p className="text-xs text-[#5C4D44]">
                Role: {c.target_role || "Any"} · Approval: {c.approval_mode} · Daily Limit: {c.daily_limit}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" onClick={async () => setPreview(await api.outreachPreviewCampaign(c.id))}>
                Preview
              </Button>
              {c.status === "DRAFT" && (
                <Button size="sm" onClick={() => actionMut.mutate({ id: c.id, action: "approve" })}>
                  Activate
                </Button>
              )}
              {c.status === "ACTIVE" ? (
                <Button size="sm" variant="secondary" onClick={() => actionMut.mutate({ id: c.id, action: "pause" })}>
                  <Pause className="h-3.5 w-3.5" /> Pause
                </Button>
              ) : (
                <Button size="sm" variant="secondary" onClick={() => actionMut.mutate({ id: c.id, action: "resume" })}>
                  <Play className="h-3.5 w-3.5" /> Resume
                </Button>
              )}
              <Button size="sm" variant="secondary" onClick={() => actionMut.mutate({ id: c.id, action: "schedule" })}>
                Schedule Follow-Ups
              </Button>
            </div>
          </div>
        ))}
      </div>

      {preview && (
        <div className="rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] p-4 text-xs space-y-1">
          <div className="font-semibold text-[#2C1E16]">
            Campaign Preview: {preview.eligible_count} / {preview.total_contacts} eligible
          </div>
          {preview.contacts.map((ct) => (
            <div key={ct.contact_id} className="text-[#5C4D44]">
              {ct.full_name} ({ct.state}) — {ct.eligible ? "Eligible" : ct.reasons.join(", ")}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
