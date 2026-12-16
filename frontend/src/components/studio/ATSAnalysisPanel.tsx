import { AlertTriangle, CheckCircle2, RefreshCw } from "lucide-react";
import type { ATSAnalysisReport } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface Props {
  analysis?: ATSAnalysisReport;
  isAnalyzing: boolean;
  onReanalyze: () => void;
}

export function ATSAnalysisPanel({ analysis, isAnalyzing, onReanalyze }: Props) {
  if (!analysis) {
    return (
      <div className="space-y-3 text-sm text-[#5C4D44]">
        <p>Run deterministic ATS checks against the selected job description and PDF.</p>
        <Button size="sm" onClick={onReanalyze} disabled={isAnalyzing}>
          <RefreshCw className="h-3.5 w-3.5" />
          {isAnalyzing ? "Analyzing…" : "Run ATS Checks"}
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Badge variant={analysis.keyword_match_percent >= 65 ? "verified" : "unverified"}>
            Keyword Match: {analysis.keyword_match_percent}%
          </Badge>
          {analysis.pdf_checks?.page_size && analysis.pdf_checks.page_size !== "N/A" && (
            <Badge variant="neutral">
              {analysis.pdf_checks.page_size} · {analysis.pdf_checks.page_count}p
            </Badge>
          )}
        </div>
        <Button size="sm" variant="secondary" onClick={onReanalyze} disabled={isAnalyzing}>
          <RefreshCw className="h-3.5 w-3.5" />
          {isAnalyzing ? "Analyzing…" : "Re-run Checks"}
        </Button>
      </div>

      <div className="rounded-xl border border-[#E6DDD3] bg-[#FAF7F2] px-3 py-2 text-xs text-[#5C4D44]">
        {analysis.disclaimer}
      </div>

      <div className="space-y-1.5">
        <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5C4D44]">
          Deterministic Formatting &amp; Parser Checks
        </h4>
        <div className="divide-y divide-[#E6DDD3] rounded-xl border border-[#E6DDD3] bg-[#FFFFFF]">
          {analysis.checks.map((chk) => (
            <div key={chk.name} className="flex items-center justify-between gap-2 px-3 py-2 text-xs">
              <div className="flex items-center gap-2 font-medium text-[#2C1E16]">
                {chk.passed ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#1F5127]" />
                ) : (
                  <AlertTriangle className="h-3.5 w-3.5 text-[#9E2A27]" />
                )}
                <span>{chk.name}</span>
              </div>
              <span className="text-[#5C4D44] text-right">{chk.detail}</span>
            </div>
          ))}
        </div>
      </div>

      {(analysis.required_skills_matched.length > 0 ||
        analysis.required_skills_missing.length > 0) && (
        <div className="space-y-1.5">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5C4D44]">
            Required Skills
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {analysis.required_skills_matched.map((s) => (
              <Badge key={`rm-${s}`} variant="verified">
                {s}
              </Badge>
            ))}
            {analysis.required_skills_missing.map((s) => (
              <Badge key={`rmiss-${s}`} variant="unverified">
                Missing: {s}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {(analysis.preferred_skills_matched.length > 0 ||
        analysis.preferred_skills_missing.length > 0) && (
        <div className="space-y-1.5">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5C4D44]">
            Preferred Skills
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {analysis.preferred_skills_matched.map((s) => (
              <Badge key={`pm-${s}`} variant="verified">
                {s}
              </Badge>
            ))}
            {analysis.preferred_skills_missing.map((s) => (
              <Badge key={`pmiss-${s}`} variant="neutral">
                Missing: {s}
              </Badge>
            ))}
          </div>
        </div>
      )}

      {analysis.matched_keywords.length > 0 && (
        <div className="space-y-1.5">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5C4D44]">
            Matched Keywords &amp; Evidence ({analysis.matched_keywords.length})
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {analysis.matched_keywords.slice(0, 20).map((kw) => (
              <Badge key={kw.keyword} variant="verified">
                {kw.keyword} ({kw.evidence_sections.join(", ")})
              </Badge>
            ))}
          </div>
        </div>
      )}

      {analysis.missing_keywords.length > 0 && (
        <div className="space-y-1.5">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-[#5C4D44]">
            Missing JD Keywords ({analysis.missing_keywords.length})
          </h4>
          <div className="flex flex-wrap gap-1.5">
            {analysis.missing_keywords.slice(0, 20).map((kw) => (
              <Badge key={kw} variant="unverified">
                {kw}
              </Badge>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
