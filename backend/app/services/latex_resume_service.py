import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

import fitz  # PyMuPDF

from app.core.config import get_settings

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
MANAGED_TEMPLATES: dict[str, Path] = {
    "jakes_resume": TEMPLATES_DIR / "jakes_resume.tex",
}

LATEX_REPLACEMENTS: dict[str, str] = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "%": r"\%",
    "#": r"\#",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}
LATEX_ESCAPE_RE = re.compile(r"([\\{}$&%#_~^])")


def escape_latex(text: str | None) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", str(text))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return LATEX_ESCAPE_RE.sub(lambda m: LATEX_REPLACEMENTS[m.group(1)], cleaned)


def sanitize_url(url: str | None) -> str:
    if not url:
        return ""
    raw = str(url).strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https", "mailto"):
        if "." in raw and " " not in raw:
            raw = f"https://{raw}"
            parsed = urlparse(raw)
        else:
            return ""
    if parsed.scheme in ("http", "https") and not parsed.netloc:
        return ""
    # Escape characters that break \href{url}{label}
    return raw.replace("%", r"\%").replace("#", r"\#").replace("&", r"\&").replace("_", r"\_")


def _display_url(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", url.strip()).rstrip("/")


class LatexCompilationError(RuntimeError):
    pass


class LatexResumeService:
    @staticmethod
    def _storage_root() -> Path:
        root = get_settings().file_storage_path.resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def resolve_compiler() -> tuple[str, str] | None:
        for name in ("tectonic", "pdflatex", "xelatex"):
            found = shutil.which(name)
            if found:
                return name, found
        return None

    @staticmethod
    def load_template(template_name: str = "jakes_resume") -> str:
        path = MANAGED_TEMPLATES.get(template_name)
        if path is None or not path.exists():
            raise ValueError(f"Unsupported or missing managed template: {template_name}")
        return path.read_text(encoding="utf-8")

    @staticmethod
    def render_tex(
        *,
        header: dict[str, Any],
        content: dict[str, Any],
        template_name: str = "jakes_resume",
    ) -> str:
        template = LatexResumeService.load_template(template_name)

        full_name = escape_latex(header.get("full_name") or "Candidate")
        contact_items: list[str] = []
        if header.get("phone"):
            contact_items.append(escape_latex(header["phone"]))
        if header.get("location"):
            contact_items.append(escape_latex(header["location"]))
        if header.get("email"):
            em = escape_latex(header["email"])
            em_url = sanitize_url(f"mailto:{header['email']}")
            contact_items.append(rf"\href{{{em_url}}}{{\underline{{{em}}}}}" if em_url else em)
        for key in ("linkedin", "github", "website"):
            raw_url = header.get(key)
            safe_url = sanitize_url(raw_url)
            if safe_url:
                disp = escape_latex(_display_url(str(raw_url)))
                contact_items.append(rf"\href{{{safe_url}}}{{\underline{{{disp}}}}}")

        contact_line = r" $|$ ".join(contact_items)
        heading_block = "\n".join(
            [
                r"\begin{center}",
                rf"    \textbf{{\Huge \scshape {full_name}}} \\ \vspace{{1pt}}",
                rf"    \small {contact_line}" if contact_line else "",
                r"\end{center}",
            ]
        ).strip()

        # Summary (optional)
        summary_section = ""
        if content.get("summary"):
            summary_text = escape_latex(content["summary"])
            summary_section = "\n".join(
                [
                    r"\section{Summary}",
                    r"  \resumeSubHeadingListStart",
                    rf"    \small{{\item{{{summary_text}}}}}",
                    r"  \resumeSubHeadingListEnd",
                ]
            )

        # Education
        education_section = ""
        edu_list = content.get("education") or []
        if edu_list:
            lines = [r"\section{Education}", r"  \resumeSubHeadingListStart"]
            for edu in edu_list:
                inst = escape_latex(edu.get("institution", ""))
                loc = escape_latex(edu.get("location", ""))
                deg_parts = " ".join(
                    p for p in [edu.get("degree", ""), edu.get("field_of_study", "")] if p
                )
                deg = escape_latex(deg_parts)
                grad = escape_latex(edu.get("graduation_date", ""))
                if inst:
                    lines.extend(
                        [
                            r"    \resumeSubheading",
                            rf"      {{{inst}}}{{{loc}}}",
                            rf"      {{{deg}}}{{{grad}}}",
                        ]
                    )
            lines.append(r"  \resumeSubHeadingListEnd")
            if len(lines) > 3:
                education_section = "\n".join(lines)

        # Experience
        experience_section = ""
        exp_list = content.get("experiences") or []
        if exp_list:
            lines = [r"\section{Experience}", r"  \resumeSubHeadingListStart"]
            for exp in exp_list:
                role = escape_latex(exp.get("role", ""))
                org = escape_latex(exp.get("organization", ""))
                dates = escape_latex(
                    " -- ".join(
                        d for d in [exp.get("start_date", ""), exp.get("end_date", "")] if d
                    )
                )
                loc = escape_latex(exp.get("location", ""))
                bullets = [b for b in (exp.get("bullets") or []) if b.get("text")]
                if role or org:
                    lines.extend(
                        [
                            r"    \resumeSubheading",
                            rf"      {{{role}}}{{{dates}}}",
                            rf"      {{{org}}}{{{loc}}}",
                        ]
                    )
                    if bullets:
                        lines.append(r"      \resumeItemListStart")
                        for b in bullets:
                            lines.append(rf"        \resumeItem{{{escape_latex(b['text'])}}}")
                        lines.append(r"      \resumeItemListEnd")
            lines.append(r"  \resumeSubHeadingListEnd")
            if len(lines) > 3:
                experience_section = "\n".join(lines)

        # Projects
        projects_section = ""
        proj_list = content.get("projects") or []
        if proj_list:
            lines = [r"\section{Projects}", r"  \resumeSubHeadingListStart"]
            for proj in proj_list:
                name = escape_latex(proj.get("name", ""))
                techs = ", ".join(escape_latex(t) for t in (proj.get("technologies") or []) if t)
                heading_left = (
                    rf"\textbf{{{name}}} $|$ \emph{{{techs}}}" if techs else rf"\textbf{{{name}}}"
                )
                dates = escape_latex(proj.get("date", ""))
                bullets = [b for b in (proj.get("bullets") or []) if b.get("text")]
                if name:
                    lines.extend(
                        [
                            r"    \resumeProjectHeading",
                            rf"      {{{heading_left}}}{{{dates}}}",
                        ]
                    )
                    if bullets:
                        lines.append(r"      \resumeItemListStart")
                        for b in bullets:
                            lines.append(rf"        \resumeItem{{{escape_latex(b['text'])}}}")
                        lines.append(r"      \resumeItemListEnd")
                    elif proj.get("description"):
                        lines.append(r"      \resumeItemListStart")
                        lines.append(rf"        \resumeItem{{{escape_latex(proj['description'])}}}")
                        lines.append(r"      \resumeItemListEnd")
            lines.append(r"  \resumeSubHeadingListEnd")
            if len(lines) > 3:
                projects_section = "\n".join(lines)

        # Technical Skills
        skills_section = ""
        skills_list = [s.get("name", "") for s in (content.get("skills") or []) if s.get("name")]
        if skills_list:
            escaped_skills = ", ".join(escape_latex(s) for s in skills_list)
            skills_section = "\n".join(
                [
                    r"\section{Technical Skills}",
                    r" \resumeSubHeadingListStart",
                    r"    \small{\item{",
                    rf"     \textbf{{Skills}}{{: {escaped_skills}}}",
                    r"    }}",
                    r" \resumeSubHeadingListEnd",
                ]
            )

        # Certifications & Achievements (optional)
        cert_section = ""
        cert_list = content.get("certifications") or []
        if cert_list:
            lines = [r"\section{Certifications}", r"  \resumeSubHeadingListStart"]
            for cert in cert_list:
                cname = escape_latex(cert.get("name", ""))
                issuer = escape_latex(cert.get("issuer", ""))
                idate = escape_latex(cert.get("issue_date", ""))
                if cname:
                    left = rf"\textbf{{{cname}}}" + (f" -- {issuer}" if issuer else "")
                    lines.extend(
                        [
                            r"    \resumeProjectHeading",
                            rf"      {{{left}}}{{{idate}}}",
                        ]
                    )
            lines.append(r"  \resumeSubHeadingListEnd")
            if len(lines) > 3:
                cert_section = "\n".join(lines)

        rendered = (
            template.replace("{{HEADING_BLOCK}}", heading_block)
            .replace("{{SUMMARY_SECTION}}", summary_section)
            .replace("{{EDUCATION_SECTION}}", education_section)
            .replace("{{EXPERIENCE_SECTION}}", experience_section)
            .replace("{{PROJECTS_SECTION}}", projects_section)
            .replace("{{SKILLS_SECTION}}", skills_section)
            .replace("{{CERTIFICATIONS_SECTION}}", cert_section)
        )
        return rendered

    @staticmethod
    def compile_pdf(tex_source: str, timeout_seconds: int = 30) -> tuple[bytes, dict[str, Any]]:
        compiler = LatexResumeService.resolve_compiler()
        if compiler is None:
            raise LatexCompilationError(
                "No LaTeX compiler (tectonic, pdflatex, or xelatex) found on PATH."
            )

        compiler_name, compiler_path = compiler
        with tempfile.TemporaryDirectory(prefix="jobpilot_tex_") as tmp_dir:
            tmp_path = Path(tmp_dir)
            tex_file = tmp_path / "resume.tex"
            tex_file.write_text(tex_source, encoding="utf-8")

            if compiler_name == "tectonic":
                cmd = [compiler_path, "--outdir", str(tmp_path), str(tex_file)]
            else:
                cmd = [
                    compiler_path,
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-output-directory",
                    str(tmp_path),
                    str(tex_file),
                ]

            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(tmp_path),
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise LatexCompilationError(
                    f"LaTeX compilation timed out after {timeout_seconds}s."
                ) from exc

            pdf_file = tmp_path / "resume.pdf"
            if proc.returncode != 0 or not pdf_file.exists():
                snippet = (proc.stdout or proc.stderr or "")[-600:]
                raise LatexCompilationError(
                    f"LaTeX compilation failed ({compiler_name}): {snippet}"
                )

            pdf_bytes = pdf_file.read_bytes()
            layout_report = LatexResumeService.validate_pdf(pdf_bytes)
            layout_report["compiler"] = compiler_name
            return pdf_bytes, layout_report

    @staticmethod
    def validate_pdf(pdf_bytes: bytes) -> dict[str, Any]:
        if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
            raise LatexCompilationError("Generated output is not a valid PDF.")

        with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
            page_count = doc.page_count
            extracted_pages = [page.get_text("text").strip() for page in doc]
            full_text = "\n".join(extracted_pages).strip()

        return {
            "pdf_valid": page_count >= 1 and len(full_text) > 0,
            "page_count": page_count,
            "page_overflow": page_count > 2,
            "ats_text_extractable": len(full_text) > 20,
            "extracted_char_count": len(full_text),
        }

    @staticmethod
    def store_artifacts(
        *,
        user_id: UUID,
        resume_id: UUID,
        version: int,
        tex_source: str,
        pdf_bytes: bytes | None,
    ) -> tuple[str, str | None]:
        rel_dir = f"{user_id}/tailored"
        out_dir = LatexResumeService._storage_root() / rel_dir
        out_dir.mkdir(parents=True, exist_ok=True)

        base_name = f"{resume_id}_v{version}"
        tex_rel = f"{rel_dir}/{base_name}.tex"
        (LatexResumeService._storage_root() / tex_rel).write_text(tex_source, encoding="utf-8")

        pdf_rel: str | None = None
        if pdf_bytes is not None:
            pdf_rel = f"{rel_dir}/{base_name}.pdf"
            (LatexResumeService._storage_root() / pdf_rel).write_bytes(pdf_bytes)

        return tex_rel, pdf_rel
