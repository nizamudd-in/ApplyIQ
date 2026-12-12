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
      <div className="flex flex-wrap items-center justify-between gap-4 border-b-4 border-[#000000] pb-5">
        <div>
          <h1 className="text-3xl font-bold text-[#000000]">Overview</h1>
          <p className="text-sm font-bold text-[#1F1F1F] mt-1">
            <span className="highlight">Verified candidate evidence and workspace readiness.</span>
          </p>
        </div>
        {health && (
          <Badge variant="verified">
            <CheckCircle2 className="h-3.5 w-3.5" /> API &amp; DB Connected
          </Badge>
        )}
      </div>

      {isLoading ? (
        <div className="text-sm font-bold text-[#000000]">Loading profile summary…</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 border-4 border-[#000000] bg-[#FFFFFF] p-6 shadow-[8px_8px_0_#000000] flex flex-col justify-between">
            <div>
              <span className="tag">Candidate</span>
              <div className="mt-3 text-xl font-bold text-[#000000]">
                {profileData?.profile.full_name || "Profile incomplete"}
              </div>
              <div className="mt-1 text-sm text-[#1F1F1F]">
                {profileData?.profile.location || "Add your location and summary"}
              </div>
            </div>
            <div className="mt-5 pt-4 border-t-[3px] border-[#000000]">
              <Link
                to="/profile"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 border-[3px] border-[#000000] bg-[#2196F3] text-sm font-bold text-[#000000] shadow-[3px_3px_0_#000000] hover:bg-[#FFEB3B]"
              >
                Open Profile <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="lg:col-span-7 card">
            <div className="flex items-center justify-between gap-2">
              <span className="tag">Evidence Ledger</span>
              {unverifiedFacts > 0 && (
                <Link
                  to="/master-resume"
                  className="inline-flex items-center gap-1 px-2.5 py-1 border-[3px] border-[#000000] bg-[#FFFFFF] text-xs font-bold text-[#000000] shadow-[3px_3px_0_#000000] hover:bg-[#2196F3]"
                >
                  Review pending <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              )}
            </div>

            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="border-[3px] border-[#000000] bg-[#4CAF50] p-4 shadow-[4px_4px_0_#000000]">
                <div className="text-xs font-bold text-[#000000] uppercase">Verified facts</div>
                <div className="mt-2 text-3xl font-bold tabular-nums text-[#000000]">
                  {verifiedFacts}
                </div>
                <div className="mt-1 text-xs font-bold text-[#000000]">
                  Ready for evidence-grounded resumes &amp; answers
                </div>
              </div>

              <div className="border-[3px] border-[#000000] bg-[#FF9800] p-4 shadow-[4px_4px_0_#000000]">
                <div className="text-xs font-bold text-[#000000] uppercase">Needs review</div>
                <div className="mt-2 flex items-center gap-2 text-3xl font-bold tabular-nums text-[#000000]">
                  {unverifiedFacts}
                  {unverifiedFacts > 0 && <AlertTriangle className="h-5 w-5" />}
                </div>
                <div className="mt-1 text-xs font-bold text-[#000000]">
                  Unverified facts are never claimed without confirmation
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="border-4 border-[#000000] bg-[#FFFFFF] p-6 shadow-[8px_8px_0_#000000] flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-bold text-[#000000]">Manage Candidate Profile</h2>
          <p className="text-sm text-[#1F1F1F] mt-1">
            Add education, skills, work experience, projects, and certifications with provenance.
          </p>
        </div>
        <Link
          to="/profile"
          className="button inline-flex items-center gap-2 text-sm"
        >
          Open Profile <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </div>
  );
}
