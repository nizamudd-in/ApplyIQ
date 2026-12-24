import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function OutreachCrmPage() {
  const contactsQ = useQuery({ queryKey: ["outreach-contacts"], queryFn: () => api.outreachListContacts() });
  const [supEmail, setSupEmail] = useState("");
  const supMut = useMutation({
    mutationFn: () => api.outreachAddSuppression({ email: supEmail, reason: "OPT_OUT" }),
    onSuccess: () => setSupEmail(""),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          Outreach CRM & Suppression
        </h1>
        <p className="text-sm text-[#5C4D44]">
          Manage discovered hiring contacts and recipient opt-out suppressions.
        </p>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 flex flex-wrap gap-3">
        <Input
          className="flex-1 min-w-[220px]"
          value={supEmail}
          onChange={(e) => setSupEmail(e.target.value)}
          placeholder="Add email to suppression list..."
        />
        <Button size="sm" disabled={!supEmail.trim()} onClick={() => supMut.mutate()}>
          Add Suppression
        </Button>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF]">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-[#E6DDD3] bg-[#FAF7F2] text-xs text-[#5C4D44]">
            <tr>
              <th className="p-3">Name</th>
              <th className="p-3">Designation</th>
              <th className="p-3">Company</th>
              <th className="p-3">Status</th>
            </tr>
          </thead>
          <tbody>
            {(contactsQ.data ?? []).map((c) => (
              <tr key={c.id} className="border-b border-[#E6DDD3] last:border-0">
                <td className="p-3 font-medium text-[#2C1E16]">{c.full_name}</td>
                <td className="p-3 text-[#5C4D44]">{c.designation}</td>
                <td className="p-3 text-[#5C4D44]">{c.company_name}</td>
                <td className="p-3">
                  <Badge variant={c.verification_status === "VERIFIED" ? "verified" : "neutral"}>
                    {c.verification_status}
                  </Badge>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function OutreachAnalyticsPage() {
  const q = useQuery({ queryKey: ["outreach-analytics"], queryFn: api.outreachAnalytics });
  const a = q.data;

  const cards = [
    { label: "Total Sent", value: a?.total_sent ?? 0 },
    { label: "Total Replies", value: a?.total_replies ?? 0 },
    { label: "Positive / Interview", value: a?.positive_replies ?? 0 },
    { label: "Reply Rate", value: `${a?.reply_rate_percent ?? 0}%` },
    { label: "Pending Follow-Ups", value: a?.pending_followups ?? 0 },
    { label: "Suppressed Emails", value: a?.suppressed_count ?? 0 },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          Outreach Analytics
        </h1>
        <p className="text-sm text-[#5C4D44]">Real-time outreach metrics from sent Gmail messages and synced replies.</p>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4">
            <div className="text-xs text-[#5C4D44]">{c.label}</div>
            <div className="text-2xl font-bold text-[#2C1E16] mt-1">{c.value}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function GmailCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const code = params.get("code") || "";
  const [error, setError] = useState("");

  useEffect(() => {
    if (!code) {
      setError("Missing OAuth authorization code.");
      return;
    }
    api
      .outreachGmailConnect({ code, include_reply_scope: true })
      .then(() => navigate("/outreach/dashboard"))
      .catch((err) => setError((err as Error)?.message || "Failed to connect Gmail."));
  }, [code, navigate]);

  return (
    <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-6 max-w-md mx-auto mt-10">
      <h2 className="text-lg font-semibold text-[#2C1E16]">Connecting Gmail...</h2>
      {error && <p className="text-sm text-[#B45309] mt-2">{error}</p>}
    </div>
  );
}
