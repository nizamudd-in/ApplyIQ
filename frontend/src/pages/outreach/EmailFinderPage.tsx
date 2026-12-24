import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { ShieldCheck, Search } from "lucide-react";
import { api, type EmailVerification, type ProfessionalEmail } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

export function EmailFinderPage() {
  const [params] = useSearchParams();
  const contactId = params.get("contactId") || undefined;
  const [fullName, setFullName] = useState(params.get("name") || "");
  const [domain, setDomain] = useState(params.get("domain") || "");
  const [emails, setEmails] = useState<ProfessionalEmail[]>([]);

  const findMut = useMutation({
    mutationFn: () => api.outreachFindEmails({ contact_id: contactId, full_name: fullName, domain }),
    onSuccess: (res) => setEmails(res.emails),
  });

  const verifyMut = useMutation({
    mutationFn: (em: ProfessionalEmail) =>
      api.outreachVerifyEmail({ email: em.email, professional_email_id: em.id }),
    onSuccess: (ver) => {
      setEmails((prev) =>
        prev.map((e) => (e.id === ver.professional_email_id ? { ...e, status: ver.result } : e))
      );
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          Professional Email Finder
        </h1>
        <p className="text-sm text-[#5C4D44]">
          Discover business emails with explicit origin and confidence tracking.
        </p>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 grid grid-cols-1 md:grid-cols-3 gap-3">
        <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Contact full name" />
        <Input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="Company domain (e.g. acme.ai)" />
        <Button disabled={findMut.isPending} onClick={() => findMut.mutate()}>
          <Search className="h-4 w-4" />
          {findMut.isPending ? "Finding..." : "Find Email"}
        </Button>
      </div>

      <div className="space-y-3">
        {emails.map((em) => (
          <div key={em.id} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="font-semibold text-[#2C1E16]">{em.email}</div>
              <div className="text-xs text-[#5C4D44]">
                Origin: {em.origin} · Provider: {em.provider} · Confidence: {Math.round(em.confidence_score * 100)}%
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={em.status === "VERIFIED" ? "verified" : "neutral"}>{em.status}</Badge>
              <Button size="sm" variant="secondary" onClick={() => verifyMut.mutate(em)}>
                Verify
              </Button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function EmailVerificationPage() {
  const [email, setEmail] = useState("");
  const [result, setResult] = useState<EmailVerification | null>(null);

  const verifyMut = useMutation({
    mutationFn: () => api.outreachVerifyEmail({ email }),
    onSuccess: (res) => setResult(res),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          Email Verification
        </h1>
        <p className="text-sm text-[#5C4D44]">
          Verify deliverability via Hunter, ZeroBounce, or NeverBounce before sending campaigns.
        </p>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 flex flex-wrap gap-3">
        <Input className="flex-1 min-w-[240px]" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.com" />
        <Button disabled={!email.trim() || verifyMut.isPending} onClick={() => verifyMut.mutate()}>
          <ShieldCheck className="h-4 w-4" />
          {verifyMut.isPending ? "Verifying..." : "Verify Email"}
        </Button>
      </div>

      {result && (
        <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-[#2C1E16]">{result.email}</span>
            <Badge variant={result.result === "VERIFIED" ? "verified" : "neutral"}>{result.result}</Badge>
          </div>
          <p className="text-xs text-[#5C4D44]">
            Provider: {result.provider} · Confidence: {Math.round(result.confidence_score * 100)}%
          </p>
        </div>
      )}
    </div>
  );
}
