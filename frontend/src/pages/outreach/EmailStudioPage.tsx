import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, Send, Sparkles } from "lucide-react";
import { api, type OutreachEmailDraft } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const PURPOSES = [
  "hiring_manager_outreach",
  "internship_inquiry",
  "ai_ml_internship",
  "python_developer_internship",
  "fullstack_developer_internship",
  "founder_outreach",
  "referral_request",
  "resume_submission",
  "follow_up",
];

export function EmailStudioPage() {
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const [contactId, setContactId] = useState(params.get("contactId") || "");
  const jobId = params.get("jobId") || undefined;
  const [purpose, setPurpose] = useState(params.get("purpose") || "hiring_manager_outreach");
  const [tone, setTone] = useState("professional");
  const [activeDraft, setActiveDraft] = useState<OutreachEmailDraft | null>(null);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const contactsQ = useQuery({ queryKey: ["outreach-contacts"], queryFn: () => api.outreachListContacts() });
  const draftsQ = useQuery({ queryKey: ["outreach-drafts"], queryFn: api.outreachListDrafts });

  useEffect(() => {
    if (activeDraft) {
      setSubject(activeDraft.subject);
      setBody(activeDraft.body);
    }
  }, [activeDraft]);

  const genMut = useMutation({
    mutationFn: () => api.outreachGenerateDraft({ contact_id: contactId, job_id: jobId, purpose, tone }),
    onSuccess: (d) => {
      setActiveDraft(d);
      setStatusMsg("Generated fact-grounded draft (unapproved).");
      qc.invalidateQueries({ queryKey: ["outreach-drafts"] });
    },
  });

  const saveApproveMut = useMutation({
    mutationFn: (approved: boolean) =>
      api.outreachUpdateDraft(activeDraft!.id, { subject, body, approved }),
    onSuccess: (d) => {
      setActiveDraft(d);
      setStatusMsg(d.approved ? "Draft approved for sending." : "Draft saved.");
      qc.invalidateQueries({ queryKey: ["outreach-drafts"] });
    },
  });

  const sendMut = useMutation({
    mutationFn: async () => {
      const msg = await api.outreachQueueDraft(activeDraft!.id, {
        recipient_email: recipientEmail || undefined,
      });
      return api.outreachSendMessage(msg.id);
    },
    onSuccess: (m) => setStatusMsg(`Sent via Gmail (Thread ID: ${m.gmail_thread_id}).`),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          AI Email Studio
        </h1>
        <p className="text-sm text-[#5C4D44]">
          Generate personalized outreach grounded strictly in your verified ApplyIQ profile facts.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-3">
          <h2 className="text-sm font-semibold text-[#2C1E16]">Configuration</h2>
          <select
            className="w-full rounded-xl border border-[#E6DDD3] bg-[#FBF9F6] px-3 py-2 text-sm"
            value={contactId}
            onChange={(e) => setContactId(e.target.value)}
          >
            <option value="">Select contact...</option>
            {(contactsQ.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.full_name} ({c.company_name})
              </option>
            ))}
          </select>
          <select
            className="w-full rounded-xl border border-[#E6DDD3] bg-[#FBF9F6] px-3 py-2 text-sm"
            value={purpose}
            onChange={(e) => setPurpose(e.target.value)}
          >
            {PURPOSES.map((p) => (
              <option key={p} value={p}>{p.replace(/_/g, " ")}</option>
            ))}
          </select>
          <select
            className="w-full rounded-xl border border-[#E6DDD3] bg-[#FBF9F6] px-3 py-2 text-sm"
            value={tone}
            onChange={(e) => setTone(e.target.value)}
          >
            <option value="professional">Professional</option>
            <option value="concise">Concise</option>
            <option value="enthusiastic">Enthusiastic</option>
          </select>
          <Button className="w-full" disabled={!contactId || genMut.isPending} onClick={() => genMut.mutate()}>
            <Sparkles className="h-4 w-4" />
            {genMut.isPending ? "Generating..." : "Generate Grounded Draft"}
          </Button>

          <div className="pt-3 border-t border-[#E6DDD3] space-y-2">
            <h3 className="text-xs font-semibold text-[#5C4D44]">Saved Drafts</h3>
            {(draftsQ.data ?? []).slice(0, 6).map((d) => (
              <button
                key={d.id}
                type="button"
                onClick={() => setActiveDraft(d)}
                className="w-full text-left rounded-xl border border-[#E6DDD3] p-2.5 text-xs hover:bg-[#FAF7F2] cursor-pointer"
              >
                <div className="font-medium text-[#2C1E16] truncate">{d.subject || "Untitled"}</div>
                <div className="text-[#5C4D44]">{d.approved ? "Approved" : "Needs approval"}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2 rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 space-y-4">
          {activeDraft ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Badge variant={activeDraft.approved ? "verified" : "neutral"}>
                  {activeDraft.approved ? "Approved" : "Pending Human Approval"}
                </Badge>
                <span className="text-xs text-[#5C4D44]">
                  Verified Facts Used: {activeDraft.used_fact_ids_json.length}
                </span>
              </div>
              <Input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Subject" />
              <textarea
                rows={10}
                className="w-full rounded-xl border border-[#E6DDD3] bg-[#FBF9F6] p-3 text-sm text-[#2C1E16]"
                value={body}
                onChange={(e) => setBody(e.target.value)}
              />
              {activeDraft.personalization_explanation && (
                <p className="text-xs text-[#5C4D44] bg-[#FAF7F2] rounded-xl p-3">
                  <strong>Why personalized:</strong> {activeDraft.personalization_explanation}
                </p>
              )}
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="secondary" onClick={() => saveApproveMut.mutate(false)}>
                  Save Edits
                </Button>
                <Button size="sm" variant="secondary" onClick={() => saveApproveMut.mutate(true)}>
                  <CheckCircle2 className="h-3.5 w-3.5" /> Approve Draft
                </Button>
                <Input
                  className="max-w-[220px]"
                  value={recipientEmail}
                  onChange={(e) => setRecipientEmail(e.target.value)}
                  placeholder="Override email (optional)"
                />
                <Button size="sm" disabled={!activeDraft.approved || sendMut.isPending} onClick={() => sendMut.mutate()}>
                  <Send className="h-3.5 w-3.5" /> Send via Gmail
                </Button>
              </div>
              {statusMsg && <p className="text-xs text-[#2C1E16] font-medium">{statusMsg}</p>}
            </>
          ) : (
            <p className="text-sm text-[#5C4D44]">Select a contact and generate or pick a draft to edit and approve.</p>
          )}
        </div>
      </div>
    </div>
  );
}
