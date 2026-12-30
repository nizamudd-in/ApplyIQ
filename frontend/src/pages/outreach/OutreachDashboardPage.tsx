import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Mail, Send, Users, Building2, ShieldCheck, BarChart3 } from "lucide-react";
import { api } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function OutreachDashboardPage() {
  const qc = useQueryClient();
  const dashQ = useQuery({ queryKey: ["outreach-dashboard"], queryFn: api.outreachDashboard });
  const gmailQ = useQuery({ queryKey: ["outreach-gmail"], queryFn: api.outreachGmailStatus });
  const autoQ = useQuery({
    queryKey: ["outreach-auto-settings"],
    queryFn: api.outreachGetAutoSettings,
  });

  const autoMut = useMutation({
    mutationFn: api.outreachUpdateAutoSettings,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outreach-auto-settings"] }),
  });

  const connectMut = useMutation({
    mutationFn: async (includeReplyScope: boolean) => {
      const { auth_url } = await api.outreachGmailAuthUrl(includeReplyScope);
      window.location.href = auth_url;
    },
  });

  const disconnectMut = useMutation({
    mutationFn: api.outreachGmailDisconnect,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["outreach-gmail"] });
      qc.invalidateQueries({ queryKey: ["outreach-dashboard"] });
    },
  });

  const d = dashQ.data;
  const stats = [
    { label: "Companies", value: d?.companies_count ?? 0, icon: Building2, to: "/outreach/companies" },
    { label: "Contacts", value: d?.contacts_count ?? 0, icon: Users, to: "/outreach/contacts" },
    { label: "Verified Emails", value: d?.verified_emails_count ?? 0, icon: ShieldCheck, to: "/outreach/verification" },
    { label: "Drafts", value: d?.drafts_count ?? 0, icon: Mail, to: "/outreach/studio" },
    { label: "Sent", value: d?.sent_messages_count ?? 0, icon: Send, to: "/outreach/campaigns" },
    { label: "Replies", value: d?.replies_count ?? 0, icon: BarChart3, to: "/outreach/inbox" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
            Career Outreach
          </h1>
          <p className="text-sm text-[#5C4D44]">
            Discover hiring contacts, verify emails, and send fact-grounded outreach via Gmail.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link to="/outreach/companies">
            <Button variant="secondary" size="sm">Discover Companies</Button>
          </Link>
          <Link to="/outreach/studio">
            <Button size="sm">Open AI Email Studio</Button>
          </Link>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
        {stats.map((s) => {
          const Icon = s.icon;
          return (
            <Link
              key={s.label}
              to={s.to}
              className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 hover:border-[#2C1E16] transition-colors"
            >
              <div className="flex items-center justify-between text-[#5C4D44] mb-2">
                <span className="text-xs font-medium">{s.label}</span>
                <Icon className="h-4 w-4" />
              </div>
              <div className="text-2xl font-bold text-[#2C1E16]">{s.value}</div>
            </Link>
          );
        })}
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-base font-semibold text-[#2C1E16]">Gmail Integration</h2>
            <Badge variant={gmailQ.data?.connected ? "verified" : "neutral"}>
              {gmailQ.data?.connected ? `Connected: ${gmailQ.data.google_email}` : "Not Connected"}
            </Badge>
          </div>
          <p className="text-xs text-[#5C4D44] mt-1">
            Uses incremental OAuth 2.0 scopes (`gmail.send` by default; `gmail.readonly` optional for reply sync).
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {gmailQ.data?.connected ? (
            <Button
              variant="secondary"
              size="sm"
              disabled={disconnectMut.isPending}
              onClick={() => disconnectMut.mutate()}
            >
              Disconnect Gmail
            </Button>
          ) : (
            <>
              <Button
                variant="secondary"
                size="sm"
                disabled={connectMut.isPending}
                onClick={() => connectMut.mutate(false)}
              >
                Connect Gmail (Send Only)
              </Button>
              <Button
                size="sm"
                disabled={connectMut.isPending}
                onClick={() => connectMut.mutate(true)}
              >
                Connect Gmail + Reply Sync
              </Button>
            </>
          )}
        </div>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 space-y-3">
        <div>
          <h2 className="text-base font-semibold text-[#2C1E16]">Auto-Outreach on Job Apply</h2>
          <p className="text-xs text-[#5C4D44]">
            Automatically finds hiring contacts, verifies their email, and drafts a grounded outreach email in the background whenever you mark a job as Applied.
          </p>
        </div>
        <div className="flex flex-wrap gap-6 text-sm text-[#2C1E16]">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(autoQ.data?.auto_outreach_on_apply)}
              onChange={(e) => autoMut.mutate({ auto_outreach_on_apply: e.target.checked })}
            />
            Auto-find contacts & draft email
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(autoQ.data?.auto_send_on_apply)}
              onChange={(e) => autoMut.mutate({ auto_send_on_apply: e.target.checked })}
            />
            Auto-send verified emails via Gmail (max {autoQ.data?.daily_limit ?? 10}/day)
          </label>
        </div>
      </div>
    </div>
  );
}
