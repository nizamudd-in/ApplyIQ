import { AlertTriangle, Check, RotateCcw } from "lucide-react";
import type { TailoredResumeContentJson } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { diffWords } from "./wordDiff";

interface Props {
  content: TailoredResumeContentJson;
  claimsNeedingReview?: Array<{ section: string; text: string }>;
  ungroundedStripped?: Array<{ section: string; claim: string }>;
  approvedExport: boolean;
  onToggleApprove: (approved: boolean) => void;
  onRevertSummary: () => void;
  onRemoveUnverifiedSkill: (index: number) => void;
  onRemoveExperienceBullet: (expIndex: number, bulletIndex: number) => void;
}

function WordDiffLine({ original, tailored }: { original: string; tailored: string }) {
  const segments = diffWords(original, tailored);
  return (
    <div className="text-xs leading-relaxed">
      {segments.map((seg, i) => {
        if (seg.type === "added") {
          return (
            <span key={i} className="bg-[#E7F2E8] text-[#1F5127] px-0.5 rounded mr-1">
              +{seg.text}
            </span>
          );
        }
        if (seg.type === "removed") {
          return (
            <span key={i} className="bg-[#FCE8E7] text-[#9E2A27] line-through px-0.5 rounded mr-1">
              {seg.text}
            </span>
          );
        }
        return (
          <span key={i} className="text-[#2C1E16] mr-1">
            {seg.text}
          </span>
        );
      })}
    </div>
  );
}

export function ReviewDiffPanel({
  content,
  claimsNeedingReview = [],
  ungroundedStripped = [],
  approvedExport,
  onToggleApprove,
  onRevertSummary,
  onRemoveUnverifiedSkill,
  onRemoveExperienceBullet,
}: Props) {
  const baseline = content.baseline;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] p-3">
        <div className="text-xs text-[#5C4D44]">
          Review AI-tailored changes against your verified master baseline before export. Your
          original master resume remains untouched.
        </div>
        <Button
          size="sm"
          variant={approvedExport ? "secondary" : "primary"}
          onClick={() => onToggleApprove(!approvedExport)}
        >
          <Check className="h-3.5 w-3.5" />
          {approvedExport ? "Approved for Export" : "Approve Changes"}
        </Button>
      </div>

      {(claimsNeedingReview.length > 0 || ungroundedStripped.length > 0) && (
        <div className="rounded-xl border border-[#E7B5B3] bg-[#FCE8E7] p-3 space-y-1.5">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-[#9E2A27]">
            <AlertTriangle className="h-3.5 w-3.5" />
            Claims Flagged for Provenance Review
          </div>
          {claimsNeedingReview.map((c, idx) => (
            <div key={`rev-${idx}`} className="text-xs text-[#2C1E16]">
              • <strong>{c.section}:</strong> {c.text} (no verified fact ID attached)
            </div>
          ))}
          {ungroundedStripped.map((c, idx) => (
            <div key={`strip-${idx}`} className="text-xs text-[#5C4D44]">
              • Stripped ungrounded {c.section}: {c.claim}
            </div>
          ))}
        </div>
      )}

      {/* Summary Diff */}
      <div className="rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] p-3 space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold text-[#2C1E16]">Summary Diff</span>
          {baseline?.summary !== undefined && baseline.summary !== content.summary && (
            <Button size="sm" variant="ghost" onClick={onRevertSummary}>
              <RotateCcw className="h-3 w-3" /> Revert to Master
            </Button>
          )}
        </div>
        <WordDiffLine original={baseline?.summary || ""} tailored={content.summary || ""} />
      </div>

      {/* Skills provenance */}
      {(content.skills || []).length > 0 && (
        <div className="rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] p-3 space-y-2">
          <span className="text-xs font-semibold text-[#2C1E16]">Skills Provenance</span>
          <div className="flex flex-wrap gap-1.5">
            {(content.skills || []).map((sk, idx) => {
              const verified = (sk.source_fact_ids || []).length > 0;
              return (
                <div key={`${sk.name}-${idx}`} className="flex items-center gap-1">
                  <Badge variant={verified ? "verified" : "unverified"}>
                    {sk.name} {verified ? `(${sk.source_fact_ids.length} fact)` : "(needs review)"}
                  </Badge>
                  {!verified && (
                    <button
                      type="button"
                      className="text-[11px] text-[#9E2A27] underline cursor-pointer"
                      onClick={() => onRemoveUnverifiedSkill(idx)}
                    >
                      Reject
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Experience Bullets */}
      {(content.experiences || []).map((exp, expIdx) => {
        const baseExp = baseline?.experiences?.[expIdx];
        return (
          <div
            key={`${exp.organization}-${expIdx}`}
            className="rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] p-3 space-y-2"
          >
            <div className="text-xs font-semibold text-[#2C1E16]">
              {exp.role} — {exp.organization}
            </div>
            {exp.bullets.map((b, bIdx) => {
              const origBullet = baseExp?.bullets?.[bIdx]?.text || "";
              const verified = (b.source_fact_ids || []).length > 0;
              return (
                <div
                  key={bIdx}
                  className="rounded-lg border border-[#E6DDD3] bg-[#FAF7F2] p-2 space-y-1"
                >
                  <WordDiffLine original={origBullet} tailored={b.text} />
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#5C4D44]">
                    <span>
                      {verified
                        ? `Verified facts: ${b.source_fact_ids.length}`
                        : "Unverified claim — needs review"}
                      {b.edit_reason ? ` · Reason: ${b.edit_reason}` : ""}
                    </span>
                    {!verified && (
                      <button
                        type="button"
                        className="text-[#9E2A27] underline cursor-pointer"
                        onClick={() => onRemoveExperienceBullet(expIdx, bIdx)}
                      >
                        Reject claim
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        );
      })}
    </div>
  );
}
