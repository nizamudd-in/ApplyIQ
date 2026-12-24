import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Building2, Sparkles, Users } from "lucide-react";
import { api, type CompanyResearch } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

const ROLE_PRESETS = [
  "AI Engineer",
  "AI/ML Engineer",
  "Machine Learning Engineer",
  "Generative AI Engineer",
  "LLM Engineer",
  "Python Developer",
  "Full-Stack Developer",
  "Software Developer Intern",
  "Data Science Intern",
];

export function DiscoverCompaniesPage() {
  const qc = useQueryClient();
  const [role, setRole] = useState("AI Engineer");
  const [location, setLocation] = useState("");
  const [researchMap, setResearchMap] = useState<Record<string, CompanyResearch>>({});

  const companiesQ = useQuery({ queryKey: ["outreach-companies"], queryFn: api.outreachListCompanies });

  const discoverMut = useMutation({
    mutationFn: () => api.outreachDiscoverCompanies({ role, location, limit: 15 }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["outreach-companies"] }),
  });

  const researchMut = useMutation({
    mutationFn: (companyId: string) => api.outreachResearchCompany({ company_id: companyId }),
    onSuccess: (res) => {
      setResearchMap((prev) => ({ ...prev, [res.company_id]: res }));
    },
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-[#2C1E16]" style={{ fontFamily: "var(--font-display)" }}>
          Discover Companies
        </h1>
        <p className="text-sm text-[#5C4D44]">
          Discover hiring companies via ApplyIQ's JobSpy + Firecrawl engine and run AI company research.
        </p>
      </div>

      <div className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-5 space-y-4">
        <div className="flex flex-wrap gap-1.5">
          {ROLE_PRESETS.map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => setRole(preset)}
              className={`px-3 py-1 rounded-full text-xs font-medium border cursor-pointer ${
                role === preset
                  ? "bg-[#2C1E16] text-[#FBF9F6] border-[#2C1E16]"
                  : "bg-[#FAF7F2] text-[#5C4D44] border-[#E6DDD3]"
              }`}
            >
              {preset}
            </button>
          ))}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Input value={role} onChange={(e) => setRole(e.target.value)} placeholder="Target role" />
          <Input value={location} onChange={(e) => setLocation(e.target.value)} placeholder="Location (optional)" />
          <Button disabled={discoverMut.isPending} onClick={() => discoverMut.mutate()}>
            {discoverMut.isPending ? "Discovering..." : "Discover Companies"}
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(companiesQ.data ?? []).map((c) => {
          const research = researchMap[c.id];
          return (
            <div key={c.id} className="rounded-2xl border border-[#E6DDD3] bg-[#FFFFFF] p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <Building2 className="h-4 w-4 text-[#5C4D44]" />
                    <h3 className="font-semibold text-[#2C1E16]">{c.name}</h3>
                  </div>
                  <p className="text-xs text-[#5C4D44]">
                    {c.normalized_domain || "No domain"} {c.location ? `· ${c.location}` : ""}
                  </p>
                </div>
                <Badge variant="neutral">{c.source}</Badge>
              </div>
              {research && (
                <div className="rounded-xl bg-[#FAF7F2] p-3 text-xs text-[#2C1E16] space-y-1">
                  <p className="font-medium">{research.industry}</p>
                  <p className="text-[#5C4D44]">{research.summary}</p>
                  {research.technologies_json.length > 0 && (
                    <p className="text-[#5C4D44]">Tech: {research.technologies_json.join(", ")}</p>
                  )}
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={researchMut.isPending}
                  onClick={() => researchMut.mutate(c.id)}
                >
                  <Sparkles className="h-3.5 w-3.5" /> Research Company
                </Button>
                <Link to={`/outreach/contacts?companyId=${c.id}&company=${encodeURIComponent(c.name)}&domain=${encodeURIComponent(c.normalized_domain)}`}>
                  <Button size="sm">
                    <Users className="h-3.5 w-3.5" /> Find Contacts
                  </Button>
                </Link>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
