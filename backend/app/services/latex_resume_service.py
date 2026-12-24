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
    "clean_a4": TEMPLATES_DIR / "clean_a4.tex",
    "modern_ats": TEMPLATES_DIR / "modern_ats.tex",
    "classic_executive": TEMPLATES_DIR / "classic_executive.tex",
}

DEFAULT_SECTION_ORDER: list[str] = [
    "summary",
    "education",
    "experience",
    "projects",
    "skills",
    "certifications",
]

FONT_PACKAGE_MAP: dict[str, str] = {
    "serif": "",
    "sans": r"\IfFileExists{helvet.sty}{\usepackage{helvet}\renewcommand{\familydefault}{\sfdefault}}{}",
    "palatino": r"\IfFileExists{mathpazo.sty}{\usepackage{mathpazo}}{}",
}


def normalize_layout(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = raw or {}
    paper = "a4" if str(cfg.get("paper_size", "a4")).lower() == "a4" else "letter"
    raw_pt = cfg.get("font_size_pt", 11)
    try:
        pt_val = int(round(float(raw_pt)))
    except (TypeError, ValueError):
        pt_val = 11
    if pt_val not in (10, 11, 12):
        pt_val = 11

    font_family = str(cfg.get("font_family", "serif")).lower()
    if font_family not in FONT_PACKAGE_MAP:
        font_family = "serif"

    try:
        margin_in = float(cfg.get("margin_in", 0.5))
    except (TypeError, ValueError):
        margin_in = 0.5
    margin_in = max(0.35, min(1.0, margin_in))

    try:
        line_spacing = float(cfg.get("line_spacing", 1.0))
    except (TypeError, ValueError):
        line_spacing = 1.0
    line_spacing = max(0.9, min(1.3, line_spacing))

    raw_order = cfg.get("section_order") or DEFAULT_SECTION_ORDER
    order: list[str] = []
    for item in raw_order:
        key = str(item).lower()
        if key in DEFAULT_SECTION_ORDER and key not in order:
            order.append(key)
    for key in DEFAULT_SECTION_ORDER:
        if key not in order:
            order.append(key)

    raw_hidden = cfg.get("hidden_sections") or []
    hidden = [str(s).lower() for s in raw_hidden if str(s).lower() in DEFAULT_SECTION_ORDER]

    return {
        "paper_size": paper,
        "font_size_pt": pt_val,
        "font_family": font_family,
        "margin_in": round(margin_in, 2),
        "line_spacing": round(line_spacing, 2),
        "section_order": order,
        "hidden_sections": hidden,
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
    def _render_clean_a4(
        *,
        template: str,
        header: dict[str, Any],
        content: dict[str, Any],
    ) -> str:
        raw_layout = dict(content.get("layout") or {})
        raw_layout.setdefault("paper_size", "a4")
        raw_layout.setdefault("font_size_pt", 10)
        raw_layout.setdefault("margin_in", 0.6)
        layout = normalize_layout(raw_layout)

        full_name = escape_latex(header.get("full_name") or "Candidate")
        line1_parts: list[str] = []
        if header.get("location"):
            line1_parts.append(escape_latex(header["location"]))
        if header.get("phone"):
            line1_parts.append(escape_latex(header["phone"]))
        if header.get("email"):
            em = escape_latex(header["email"])
            em_url = sanitize_url(f"mailto:{header['email']}")
            line1_parts.append(rf"\href{{{em_url}}}{{{em}}}" if em_url else em)

        line2_parts: list[str] = []
        for key, label in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Portfolio")):
            safe_url = sanitize_url(header.get(key))
            if safe_url:
                line2_parts.append(rf"\href{{{safe_url}}}{{{label}}}")

        heading_lines = [r"\begin{center}", rf"{{\LARGE \textbf{{{full_name}}}}}\\[3pt]"]
        if line1_parts:
            suffix = r"\\[1pt]" if line2_parts else ""
            heading_lines.append(r" \quad|\quad ".join(line1_parts) + suffix)
        if line2_parts:
            heading_lines.append(r" \quad|\quad ".join(line2_parts))
        heading_lines.append(r"\end{center}")
        heading_block = "\n".join(heading_lines)

        sections_map: dict[str, str] = {}
        if content.get("summary"):
            sections_map["summary"] = (
                "\\section{Objective}\n" + escape_latex(content["summary"])
            )

        edu_list = content.get("education") or []
        if edu_list:
            edu_lines = [r"\section{Education}"]
            for edu in edu_list:
                inst = escape_latex(edu.get("institution", ""))
                deg_parts = ", ".join(
                    p for p in [edu.get("degree", ""), edu.get("field_of_study", "")] if p
                )
                deg = escape_latex(deg_parts) or "Degree"
                grad = escape_latex(edu.get("graduation_date", ""))
                if inst:
                    edu_lines.append(rf"\role{{{deg}}}{{{inst}}}{{{grad}}}")
            if len(edu_lines) > 1:
                sections_map["education"] = "\n".join(edu_lines)

        exp_list = content.get("experiences") or []
        if exp_list:
            exp_lines = [r"\section{Experience}"]
            for exp in exp_list:
                role = escape_latex(exp.get("role", ""))
                org = escape_latex(exp.get("organization", ""))
                dates = escape_latex(
                    " -- ".join(d for d in [exp.get("start_date", ""), exp.get("end_date", "")] if d)
                )
                bullets = [b for b in (exp.get("bullets") or []) if b.get("text")]
                if role or org:
                    exp_lines.append(rf"\role{{{role}}}{{{org}}}{{{dates}}}")
                    if bullets:
                        exp_lines.append(r"\begin{itemize}")
                        for b in bullets:
                            exp_lines.append(rf"  \item {escape_latex(b['text'])}")
                        exp_lines.append(r"\end{itemize}")
            if len(exp_lines) > 1:
                sections_map["experience"] = "\n".join(exp_lines)

        proj_list = content.get("projects") or []
        if proj_list:
            proj_lines = [r"\section{Projects}"]
            for proj in proj_list:
                name = escape_latex(proj.get("name", ""))
                techs = ", ".join(escape_latex(t) for t in (proj.get("technologies") or []) if t)
                dates = escape_latex(proj.get("date", ""))
                bullets = [b for b in (proj.get("bullets") or []) if b.get("text")]
                if name:
                    proj_lines.append(rf"\role{{{name}}}{{{techs}}}{{{dates}}}")
                    if bullets:
                        proj_lines.append(r"\begin{itemize}")
                        for b in bullets:
                            proj_lines.append(rf"  \item {escape_latex(b['text'])}")
                        proj_lines.append(r"\end{itemize}")
                    elif proj.get("description"):
                        proj_lines.append(r"\begin{itemize}")
                        proj_lines.append(rf"  \item {escape_latex(proj['description'])}")
                        proj_lines.append(r"\end{itemize}")
            if len(proj_lines) > 1:
                sections_map["projects"] = "\n".join(proj_lines)

        skills_list = [s.get("name", "") for s in (content.get("skills") or []) if s.get("name")]
        if skills_list:
            escaped_skills = ", ".join(escape_latex(s) for s in skills_list)
            sections_map["skills"] = (
                "\\section{Skills}\n\\textbf{Technical:} " + escaped_skills
            )

        cert_list = content.get("certifications") or []
        if cert_list:
            cert_lines = [r"\section{Certifications}", r"\begin{itemize}"]
            for cert in cert_list:
                cname = escape_latex(cert.get("name", ""))
                issuer = escape_latex(cert.get("issuer", ""))
                idate = escape_latex(cert.get("issue_date", ""))
                if cname:
                    entry = rf"\textbf{{{cname}}}" + (f" -- {issuer}" if issuer else "") + (f" ({idate})" if idate else "")
                    cert_lines.append(rf"  \item {entry}")
            cert_lines.append(r"\end{itemize}")
            if len(cert_lines) > 3:
                sections_map["certifications"] = "\n".join(cert_lines)

        hidden_set = set(layout["hidden_sections"])
        ordered_sections = [
            sections_map[key]
            for key in layout["section_order"]
            if key not in hidden_set and sections_map.get(key)
        ]
        sections_block = "\n\n".join(ordered_sections)

        paper_opt = "a4paper" if layout["paper_size"] == "a4" else "letterpaper"
        font_size_opt = f"{layout['font_size_pt']}pt"
        font_pkg = (
            r"\IfFileExists{lmodern.sty}{\usepackage{lmodern}}{}"
            if layout["font_family"] == "serif"
            else FONT_PACKAGE_MAP[layout["font_family"]]
        )
        margin_opt = f"{layout['margin_in']:.2f}"
        spacing_cmd = (
            rf"\IfFileExists{{setspace.sty}}{{\setstretch{{{layout['line_spacing']:.2f}}}}}{{}}"
            if abs(layout["line_spacing"] - 1.0) > 0.01
            else ""
        )

        return (
            template.replace("{{PAPER_SIZE}}", paper_opt)
            .replace("{{FONT_SIZE}}", font_size_opt)
            .replace("{{FONT_PACKAGE}}", font_pkg)
            .replace("{{MARGIN_IN}}", margin_opt)
            .replace("{{LINE_SPACING}}", spacing_cmd)
            .replace("{{HEADING_BLOCK}}", heading_block)
            .replace("{{SECTIONS_BLOCK}}", sections_block)
        )

    @staticmethod
    def render_tex(
        *,
        header: dict[str, Any],
        content: dict[str, Any],
        template_name: str = "jakes_resume",
    ) -> str:
        template = LatexResumeService.load_template(template_name)
        if template_name == "clean_a4":
            return LatexResumeService._render_clean_a4(
                template=template, header=header, content=content
            )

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

        sections_map = {
            "summary": summary_section,
            "education": education_section,
            "experience": experience_section,
            "projects": projects_section,
            "skills": skills_section,
            "certifications": cert_section,
        }

        layout = normalize_layout(content.get("layout"))
        hidden_set = set(layout["hidden_sections"])
        ordered_sections = [
            sections_map[key]
            for key in layout["section_order"]
            if key not in hidden_set and sections_map.get(key)
        ]
        sections_block = "\n\n".join(ordered_sections)

        paper_opt = "a4paper" if layout["paper_size"] == "a4" else "letterpaper"
        font_size_opt = f"{layout['font_size_pt']}pt"
        font_pkg = FONT_PACKAGE_MAP[layout["font_family"]]
        margin_opt = f"{layout['margin_in']:.2f}"
        spacing_cmd = (
            rf"\IfFileExists{{setspace.sty}}{{\setstretch{{{layout['line_spacing']:.2f}}}}}{{}}"
            if abs(layout["line_spacing"] - 1.0) > 0.01
            else ""
        )

        rendered = (
            template.replace("{{PAPER_SIZE}}", paper_opt)
            .replace("{{FONT_SIZE}}", font_size_opt)
            .replace("{{FONT_PACKAGE}}", font_pkg)
            .replace("{{MARGIN_IN}}", margin_opt)
            .replace("{{LINE_SPACING}}", spacing_cmd)
            .replace("{{HEADING_BLOCK}}", heading_block)
            .replace("{{SECTIONS_BLOCK}}", sections_block)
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
            font_names: set[str] = set()
            for page in doc:
                for font_info in page.get_fonts(full=True):
                    if len(font_info) >= 4 and font_info[3]:
                        font_names.add(str(font_info[3]))
            rect = doc[0].rect if page_count > 0 else None
            page_size = "Unknown"
            if rect is not None:
                w_pt, h_pt = round(rect.width), round(rect.height)
                if 590 <= w_pt <= 600 and 835 <= h_pt <= 850:
                    page_size = "A4"
                elif 605 <= w_pt <= 620 and 785 <= h_pt <= 800:
                    page_size = "Letter"
                else:
                    page_size = f"{w_pt}x{h_pt}pt"

        return {
            "pdf_valid": page_count >= 1 and len(full_text) > 0,
            "page_count": page_count,
            "page_size": page_size,
            "page_overflow": page_count > 2,
            "ats_text_extractable": len(full_text) > 20,
            "extracted_char_count": len(full_text),
            "fonts_embedded": len(font_names) > 0,
            "fonts": sorted(font_names),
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
