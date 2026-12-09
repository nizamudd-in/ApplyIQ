import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { CheckCircle2, AlertTriangle, ArrowRight } from "lucide-react";
import { api } from "@/api/client";
import { Badge } from "@/components/ui/badge";

export function OverviewPage() {
  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: api.health,
  });

  const { data: profileData, isLoading } = useQuery({
    queryKey: ["profile"],
    queryFn: api.getProfile,
  });

  const verifiedFacts =
    profileData?.facts.filter((f) => f.verification_status === "VERIFIED").length ?? 0;
  const unverifiedFacts =
    profileData?.facts.filter((f) => f.verification_status === "UNVERIFIED").length ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between border-b border-zinc-800/80 pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-100">Overview</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Verified candidate evidence and workspace readiness.
          </p>
        </div>
        {health && (
          <Badge variant="verified">
            <CheckCircle2 className="h-3 w-3" /> API &amp; DB Connected
          </Badge>
        )}
      </div>

      {isLoading ? (
        <div className="text-sm text-zinc-400">Loading profile summary...</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5">
            <div className="text-xs font-medium text-zinc-400 uppercase tracking-wider">
              Candidate
            </div>
            <div className="mt-2 text-lg font-semibold text-zinc-100">
              {profileData?.profile.full_name || "Profile incomplete"}
            </div>
            <div className="mt-1 text-xs text-zinc-400">
              {profileData?.profile.location || "Add your location and summary"}
            </div>
          </div>

          <div className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5">
            <div className="text-xs font-medium text-zinc-400 uppercase tracking-wider">
              Verified Facts
            </div>
            <div className="mt-2 text-2xl font-semibold text-emerald-400">{verifiedFacts}</div>
            <div className="mt-1 text-xs text-zinc-400">
              Ready for evidence-grounded resumes &amp; answers
            </div>
          </div>

          <div className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5">
            <div className="text-xs font-medium text-zinc-400 uppercase tracking-wider">
              Needs Review
            </div>
            <div className="mt-2 flex items-center gap-2 text-2xl font-semibold text-amber-400">
              {unverifiedFacts}
              {unverifiedFacts > 0 && <AlertTriangle className="h-4 w-4" />}
            </div>
            <div className="mt-1 text-xs text-zinc-400">
              Unverified facts are never claimed without confirmation
            </div>
          </div>
        </div>
      )}

      <div className="rounded-lg border border-zinc-800/80 bg-[#11141a] p-5 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-medium text-zinc-100">Manage Candidate Profile</h2>
          <p className="text-xs text-zinc-400 mt-1">
            Add education, skills, work experience, projects, and certifications with provenance.
          </p>
        </div>
        <Link
          to="/profile"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-sky-400 hover:text-sky-300"
        >
          Open My Profile <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </div>
  );
}
