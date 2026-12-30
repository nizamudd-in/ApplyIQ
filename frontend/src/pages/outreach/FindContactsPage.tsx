import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { Mail, Search, UserCheck } from "lucide-react";
import { api } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function FindContactsPage() {
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const jobId = params.get("jobId") || "";
  const companyId = params.get("companyId") || "";
  const [companyName, setCompanyName] = useState(params.get("company") || "");
  const [domain, setDomain] = useState(params.get("domain") || "");
  const [rolesText, setRolesText] = useState("HR Manager, Talent Acquisition, Technical Recruiter, Engineering Manager");

  const contactsQ = useQuery({
    queryKey: ["outreach-contacts", companyId, jobId],
    queryFn: () => api.outreachListContacts({ companyId: companyId || undefined, jobId: jobId || undefined }),
  });

  const discoverMut = useMutation({
    mutationFn: () => {
      const roles = rolesText.split(",").map((r) => r.trim()).filter(Boolean);
      if (jobId) {
        return api.outreachFindJobContacts(jobId, { domain: domain || undefined, roles, limit: 10 });
      }
      return api.outreachDiscoverContacts({
        company_id: companyId || undefined,
        company_name: companyName || undefined,
        domain: domain || undefined,
        roles,
        limit: 10,
      });
    },
    onSuccess: (res) => {
      if (res.resolved_domain && !domain) setDomain(res.resolved_domain);
      qc.invalidateQueries({ queryKey: ["outreach-contacts"] });
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          Find Hiring Contacts
        </h1>
        <p className="text-sm text-[#5C4D44]">
          Discover HR, Talent Acquisition, Engineering Managers, and Founders from configured providers.
        </p>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Input value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="Company name" />
          <Input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Domain (e.g. acme.ai)" />
          <Button disabled={discoverMut.isPending} onClick={() => discoverMut.mutate()}>
            <Search className="h-4 w-4" />
            {discoverMut.isPending ? "Searching..." : jobId ? "Find Job Contacts" : "Discover Contacts"}
          </Button>
        </div>
        <Input value={rolesText} onChange={(e) => setRolesText(e.target.value)} placeholder="Target roles (comma-separated)" />
        {discoverMut.data?.status_message && (
          <p className="text-xs text-[#B45309] bg-[#FDF0DC] border border-[#EED0A2] rounded-xl px-3 py-2">
            {discoverMut.data.status_message}
          </p>
        )}
        {discoverMut.data?.provider_errors && discoverMut.data.provider_errors.length > 0 && (
          <p className="text-xs text-[#B45309]">
            Partial provider notices: {discoverMut.data.provider_errors.join(" | ")}
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(contactsQ.data ?? []).map((ct) => (
          <div key={ct.id} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="font-semibold text-[#2C1E16] flex items-center gap-1.5">
                  <UserCheck className="h-4 w-4 text-[#5C4D44]" />
                  {ct.full_name}
                </h3>
                <p className="text-xs text-[#5C4D44]">
                  {ct.designation || "Role unknown"} {ct.company_name ? `@ ${ct.company_name}` : ""}
                </p>
              </div>
              <Badge variant={ct.verification_status === "VERIFIED" ? "verified" : "neutral"}>
                {ct.verification_status}
              </Badge>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link to={`/outreach/email-finder?contactId=${ct.id}&name=${encodeURIComponent(ct.full_name)}`}>
                <Button size="sm" variant="secondary">Find Email</Button>
              </Link>
              <Link to={`/outreach/studio?contactId=${ct.id}${jobId ? `&jobId=${jobId}` : ""}`}>
                <Button size="sm">
                  <Mail className="h-3.5 w-3.5" /> Draft Email
                </Button>
              </Link>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
