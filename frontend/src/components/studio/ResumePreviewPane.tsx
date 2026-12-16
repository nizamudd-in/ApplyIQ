import type { TailoredResumeContentJson } from "@/api/client";

interface Props {
  content: TailoredResumeContentJson;
  pdfBlobUrl: string | null;
  previewMode: "pdf" | "html" | "tex";
  texSource: string | null;
}

export function ResumePreviewPane({ content, pdfBlobUrl, previewMode, texSource }: Props) {
  if (previewMode === "tex") {
    return (
      <pre className="max-h-[760px] overflow-auto rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2] p-4 text-xs font-mono text-[#5C4D44]">
        {texSource ?? "Click 'View LaTeX' or save to load LaTeX source."}
      </pre>
    );
  }

  if (previewMode === "pdf" && pdfBlobUrl) {
    return (
      <div className="w-full overflow-hidden rounded-2xl border border-[#E6DDD3] bg-[#FAF7F2]">
        <iframe
          title="Live A4 Resume PDF Preview"
          src={pdfBlobUrl}
          className="w-full h-[780px] border-0"
        />
      </div>
    );
  }

  // Fallback / Live Structured A4 Sheet Preview
  const layout = content.layout;
  const order = layout?.section_order ?? [
    "summary",
    "education",
    "experience",
    "projects",
    "skills",
    "certifications",
  ];
  const hidden = new Set(layout?.hidden_sections ?? []);
  const header = content.header ?? {};
  const fontClass =
    layout?.font_family === "sans"
      ? "font-sans"
      : layout?.font_family === "palatino"
        ? "font-serif"
        : "font-serif";

  return (
    <div
      className={`mx-auto w-full max-w-[794px] min-h-[720px] rounded-xl border border-[#E6DDD3] bg-[#FFFFFF] text-[#111827] shadow-sm ${fontClass}`}
      style={{
        padding: `${Math.round((layout?.margin_in ?? 0.5) * 48)}px`,
        fontSize: `${layout?.font_size_pt ?? 11}pt`,
        lineHeight: layout?.line_spacing ?? 1.15,
      }}
    >
      <div className="text-center border-b border-[#D1D5DB] pb-2 mb-3">
        <div className="text-xl font-bold tracking-tight">
          {header.full_name || "Candidate Name"}
        </div>
        <div className="text-xs text-[#4B5563] mt-0.5">
          {[header.phone, header.location, header.email, header.linkedin, header.github]
            .filter(Boolean)
            .join(" | ")}
        </div>
      </div>

      <div className="space-y-3">
        {order.map((sec) => {
          if (hidden.has(sec)) return null;
          if (sec === "summary" && content.summary) {
            return (
              <section key="summary">
                <h3 className="text-xs font-bold uppercase tracking-wider border-b border-[#E5E7EB] pb-0.5 mb-1">
                  Summary
                </h3>
                <p className="text-xs">{content.summary}</p>
              </section>
            );
          }
          if (sec === "education" && (content.education?.length ?? 0) > 0) {
            return (
              <section key="education">
                <h3 className="text-xs font-bold uppercase tracking-wider border-b border-[#E5E7EB] pb-0.5 mb-1">
                  Education
                </h3>
                {content.education!.map((ed, i) => (
                  <div key={i} className="flex justify-between text-xs">
                    <div>
                      <strong>{ed.institution}</strong> — {ed.degree} {ed.field_of_study}
                    </div>
                    <span className="text-[#4B5563]">{ed.graduation_date}</span>
                  </div>
                ))}
              </section>
            );
          }
          if (sec === "experience" && (content.experiences?.length ?? 0) > 0) {
            return (
              <section key="experience" className="space-y-2">
                <h3 className="text-xs font-bold uppercase tracking-wider border-b border-[#E5E7EB] pb-0.5 mb-1">
                  Experience
                </h3>
                {content.experiences!.map((exp, i) => (
                  <div key={i} className="text-xs">
                    <div className="flex justify-between font-semibold">
                      <span>
                        {exp.role} — {exp.organization}
                      </span>
                      <span className="text-[#4B5563] font-normal">
                        {[exp.start_date, exp.end_date].filter(Boolean).join(" – ")}
                      </span>
                    </div>
                    <ul className="list-disc pl-4 mt-0.5 space-y-0.5">
                      {exp.bullets.map((b, j) => (
                        <li key={j}>{b.text}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </section>
            );
          }
          if (sec === "projects" && (content.projects?.length ?? 0) > 0) {
            return (
              <section key="projects" className="space-y-2">
                <h3 className="text-xs font-bold uppercase tracking-wider border-b border-[#E5E7EB] pb-0.5 mb-1">
                  Projects
                </h3>
                {content.projects!.map((proj, i) => (
                  <div key={i} className="text-xs">
                    <div className="font-semibold">
                      {proj.name}
                      {(proj.technologies?.length ?? 0) > 0 && (
                        <span className="font-normal italic text-[#4B5563]">
                          {" "}
                          | {proj.technologies!.join(", ")}
                        </span>
                      )}
                    </div>
                    <ul className="list-disc pl-4 mt-0.5 space-y-0.5">
                      {proj.bullets.map((b, j) => (
                        <li key={j}>{b.text}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </section>
            );
          }
          if (sec === "skills" && (content.skills?.length ?? 0) > 0) {
            return (
              <section key="skills">
                <h3 className="text-xs font-bold uppercase tracking-wider border-b border-[#E5E7EB] pb-0.5 mb-1">
                  Technical Skills
                </h3>
                <p className="text-xs">{content.skills!.map((s) => s.name).join(", ")}</p>
              </section>
            );
          }
          if (sec === "certifications" && (content.certifications?.length ?? 0) > 0) {
            return (
              <section key="certifications">
                <h3 className="text-xs font-bold uppercase tracking-wider border-b border-[#E5E7EB] pb-0.5 mb-1">
                  Certifications
                </h3>
                {content.certifications!.map((c, i) => (
                  <div key={i} className="flex justify-between text-xs">
                    <span>
                      <strong>{c.name}</strong> {c.issuer ? `— ${c.issuer}` : ""}
                    </span>
                    <span className="text-[#4B5563]">{c.issue_date}</span>
                  </div>
                ))}
              </section>
            );
          }
          return null;
        })}
      </div>
    </div>
  );
}
