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
    <div className="space-y-7">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E6DDD3] pb-6">
        <div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-[#2C1E16]">Overview</h1>
          <p className="text-sm italic text-[#5C4D44] mt-1.5">
            Verified candidate evidence and workspace readiness.
          </p>
        </div>
        {health && (
          <Badge variant="verified">
            <CheckCircle2 className="h-3.5 w-3.5" /> API &amp; DB Connected
          </Badge>
        )}
      </div>

      {isLoading ? (
        <div className="text-sm text-[#5C4D44]">Loading profile summary…</div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-5 pb-card p-7 flex flex-col justify-between hover:scale-[1.015]">
            <div>
              <div className="text-xs font-semibold text-[#5C4D44]">Candidate</div>
              <div
                className="mt-2.5 text-[22px] font-bold text-[#2C1E16]"
                style={{ fontFamily: "var(--font-display)" }}
              >
                {profileData?.profile.full_name || "Profile incomplete"}
              </div>
              <div className="mt-1.5 text-sm italic text-[#5C4D44]">
                {profileData?.profile.location || "Add your location and summary"}
              </div>
            </div>
            <div className="mt-6 pt-4 border-t border-[#E6DDD3]">
              <Link
                to="/profile"
                className="inline-flex items-center gap-2 rounded-full border-[1.5px] border-[#2C1E16] px-5 py-2.5 text-sm font-semibold text-[#2C1E16] hover:bg-[#FFFFFF] transition-colors"
              >
                Open Profile <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>

          <div className="lg:col-span-7 rounded-[40px] bg-[#2C1E16] text-[#FBF9F6] p-7 shadow-[0_12px_32px_rgba(44,30,22,0.1)]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold text-[#F3ECE4]">Evidence Ledger</div>
              {unverifiedFacts > 0 && (
                <Link
                  to="/master-resume"
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#D9534F] px-3.5 py-1 text-xs font-semibold text-[#FFFFFF] hover:opacity-90 transition-opacity"
                >
                  Review pending <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              )}
            </div>

            <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="rounded-[24px] bg-[#FFFFFF] p-5 text-[#2C1E16]">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#5C4D44]">
                  <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-[#1F5127]" />
                  Verified facts
                </div>
                <div className="mt-2 text-3xl font-extrabold tabular-nums text-[#2C1E16]">
                  {verifiedFacts}
                </div>
                <div className="mt-1 text-xs text-[#5C4D44]">
                  Ready for evidence-grounded resumes &amp; answers
                </div>
              </div>

              <div className="rounded-[24px] bg-[#F3ECE4] p-5 text-[#2C1E16]">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#5C4D44]">
                  <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-[#D9534F]" />
                  Needs review
                </div>
                <div className="mt-2 flex items-center gap-2 text-3xl font-extrabold tabular-nums text-[#2C1E16]">
                  {unverifiedFacts}
                  {unverifiedFacts > 0 && <AlertTriangle className="h-5 w-5 text-[#9E2A27]" />}
                </div>
                <div className="mt-1 text-xs text-[#5C4D44]">
                  Unverified facts are never claimed without confirmation
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="rounded-[28px] border border-[#E6DDD3] bg-[#FAF7F2] p-7 shadow-[0_12px_32px_rgba(44,30,22,0.05)] flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-[#2C1E16]">Manage Candidate Profile</h2>
          <p className="text-sm text-[#5C4D44] mt-1">
            Add education, skills, work experience, projects, and certifications with provenance.
          </p>
        </div>
        <Link
          to="/profile"
          className="inline-flex items-center gap-2 rounded-full bg-[#2C1E16] px-7 py-3.5 text-[15px] font-semibold text-[#FBF9F6] hover:bg-[#3E2B20] hover:-translate-y-0.5 transition-[transform,background-color] duration-200"
        >
          Open Profile <ArrowRight className="h-4 w-4" />
        </Link>
      </div>
    </div>
  );
}
