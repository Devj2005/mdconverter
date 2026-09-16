#!/usr/bin/env python3
"""
converter.py - the conversion engine for MD Converter.

Pure logic, no GUI. Usable on its own:
    python3 converter.py somefile.pdf
"""

import shutil
import subprocess
import sys
import traceback
from pathlib import Path

# Files we never try to convert (binaries that would produce garbage).
SKIP_SUFFIXES = {".exe", ".dll", ".so", ".dylib", ".bin", ".iso", ".dmg",
                 ".app", ".pkg", ".deb", ".rpm", ".o", ".a", ".pyc"}

MARKDOWN_SUFFIXES = {".md", ".markdown", ".mdown", ".mkd"}

# Plain-text-ish files that don't need a heavy converter.
PLAINTEXT_SUFFIXES = {
    ".txt", ".text", ".log", ".rst", ".org", ".tex", ".py", ".js", ".ts",
    ".jsx", ".tsx", ".c", ".h", ".cpp", ".hpp", ".java", ".go", ".rs",
    ".rb", ".php", ".sh", ".bash", ".zsh", ".fish", ".sql", ".yaml",
    ".yml", ".toml", ".ini", ".cfg", ".conf", ".env", ".r", ".swift",
    ".kt", ".lua", ".pl", ".vim", ".dockerfile", ".gitignore", ".css",
    ".scss", ".less",
}

PDF_CSS = """
@page {
    size: A4;
    margin: 2.2cm 2cm;
    @bottom-center {
        content: counter(page);
        font-family: -apple-system, "Segoe UI", "Noto Sans", sans-serif;
        font-size: 9pt;
        color: #888;
    }
}
body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Serif",
                 Georgia, serif;
    font-size: 11pt;
    line-height: 1.55;
    color: #1a1a1a;
}
h1, h2, h3, h4, h5, h6 {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans",
                 Helvetica, sans-serif;
    font-weight: 600;
    line-height: 1.25;
    margin-top: 1.4em;
    margin-bottom: 0.5em;
    page-break-after: avoid;
}
h1 { font-size: 22pt; border-bottom: 1px solid #ddd; padding-bottom: 0.25em; }
h2 { font-size: 16pt; }
h3 { font-size: 13pt; }
h4, h5, h6 { font-size: 11pt; }
p { margin: 0 0 0.85em 0; }
a { color: #0b5fa5; text-decoration: none; }
code {
    font-family: "SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 9.5pt;
    background: #f4f4f6;
    padding: 0.12em 0.32em;
    border-radius: 3px;
}
pre {
    background: #f6f7f9;
    border: 1px solid #e4e6ea;
    border-radius: 5px;
    padding: 0.8em 1em;
    overflow-x: auto;
    page-break-inside: avoid;
}
pre code { background: none; padding: 0; font-size: 9pt; }
blockquote {
    margin: 1em 0;
    padding: 0.2em 0 0.2em 1em;
    border-left: 3px solid #d0d3d8;
    color: #555;
}
table {
    border-collapse: collapse;
    width: 100%;
    margin: 1em 0;
    font-size: 10pt;
    page-break-inside: avoid;
}
th, td { border: 1px solid #dcdee2; padding: 0.45em 0.6em; text-align: left; }
th { background: #f4f5f7; font-weight: 600; }
img { max-width: 100%; }
hr { border: none; border-top: 1px solid #ddd; margin: 1.6em 0; }
ul, ol { margin: 0 0 0.85em 0; padding-left: 1.5em; }
li { margin-bottom: 0.25em; }
"""


# --------------------------------------------------------------------------
# Conversion engine (pure logic, no GUI - importable and testable)
# --------------------------------------------------------------------------

class ConversionError(Exception):
    pass


def have_pandoc() -> bool:
    return shutil.which("pandoc") is not None


def unique_path(path: Path) -> Path:
    """Return `path`, or `name (1).ext` etc. if it already exists."""
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    n = 1
    while True:
        candidate = parent / f"{stem} ({n}){suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def read_text_best_effort(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except (UnicodeDecodeError, ValueError):
            continue
    raise ConversionError("Could not read this file as text.")


LANG_MAP = {
    "py": "python", "js": "javascript", "ts": "typescript",
    "rb": "ruby", "rs": "rust", "sh": "bash", "zsh": "bash",
    "yml": "yaml", "kt": "kotlin", "pl": "perl", "h": "c",
    "hpp": "cpp", "cfg": "ini", "conf": "ini",
}


def tidy_markdown(text: str) -> str:
    """Strip trailing spaces and collapse runs of blank lines."""
    lines = [line.rstrip() for line in text.splitlines()]
    cleaned, blanks = [], 0
    for line in lines:
        if line:
            blanks = 0
            cleaned.append(line)
        else:
            blanks += 1
            if blanks <= 2:
                cleaned.append(line)
    return "\n".join(cleaned).strip()


def add_title(text: str, title: str) -> str:
    """Prepend an H1 only if the document has no heading of its own."""
    has_heading = any(line.lstrip().startswith("#")
                      for line in text.splitlines()[:40])
    if has_heading:
        return text
    return f"# {title}\n\n{text}"


def to_markdown(src: Path, outdir: Path) -> Path:
    """Convert any supported file to Markdown."""
    out = unique_path(outdir / (src.stem + ".md"))
    suffix = src.suffix.lower()

    # 1. Plain text / source code -> wrap in a fenced block.
    if suffix in PLAINTEXT_SUFFIXES:
        body = read_text_best_effort(src)
        raw = suffix.lstrip(".")
        lang = LANG_MAP.get(raw, raw)
        if suffix in {".txt", ".text", ".log"}:
            content = f"# {src.stem}\n\n{body}\n"
        else:
            content = f"# {src.name}\n\n```{lang}\n{body}\n```\n"
        out.write_text(content, encoding="utf-8")
        return out

    # 2. PDFs: pymupdf4llm keeps headings, tables and bold far better
    #    than a generic text extractor.
    if suffix == ".pdf":
        try:
            import io
            import contextlib
            import pymupdf4llm
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), \
                 contextlib.redirect_stderr(io.StringIO()):
                text = pymupdf4llm.to_markdown(str(src))
            text = (text or "").strip()
            if text:
                out.write_text(tidy_markdown(add_title(text, src.stem)) + "\n",
                               encoding="utf-8")
                return out
        except ImportError:
            pass
        except Exception:
            traceback.print_exc()

    # 3. MarkItDown handles DOCX, PPTX, XLSX, HTML, CSV, JSON, XML,
    #    images, audio, EPUB, ZIP and PDF.
    try:
        from markitdown import MarkItDown
    except ImportError:
        MarkItDown = None

    if MarkItDown is not None:
        try:
            result = MarkItDown().convert(str(src))
            text = (result.text_content or "").strip()
            if text:
                title = getattr(result, "title", None) or src.stem
                out.write_text(tidy_markdown(add_title(text, title)) + "\n",
                               encoding="utf-8")
                return out
        except Exception:
            pass  # fall through to pandoc

    # 3. Pandoc fallback.
    if have_pandoc():
        try:
            subprocess.run(
                ["pandoc", str(src), "-t", "gfm", "-o", str(out)],
                check=True, capture_output=True, timeout=180,
            )
            if out.exists() and out.stat().st_size > 0:
                return out
        except Exception:
            pass

    raise ConversionError(
        f"No converter could read '{suffix or 'this file'}'. "
        "Try installing pandoc for wider format support."
    )


def markdown_to_html(text: str, title: str) -> str:
    try:
        import markdown as md_lib
    except ImportError:
        raise ConversionError(
            "The 'markdown' package is missing. Re-run install.sh."
        )
    html_body = md_lib.markdown(
        text,
        extensions=["extra", "tables", "fenced_code", "sane_lists",
                    "toc", "attr_list"],
    )
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<title>{title}</title></head><body>{html_body}</body></html>"
    )


def md_to_pdf(src: Path, outdir: Path) -> Path:
    """Convert a Markdown file to PDF."""
    out = unique_path(outdir / (src.stem + ".pdf"))
    text = read_text_best_effort(src)

    # 1. WeasyPrint (preferred - good CSS support, no LaTeX needed).
    try:
        from weasyprint import HTML, CSS
        html = markdown_to_html(text, src.stem)
        HTML(string=html, base_url=str(src.parent)).write_pdf(
            str(out), stylesheets=[CSS(string=PDF_CSS)]
        )
        if out.exists():
            return out
    except ImportError:
        pass
    except Exception:
        traceback.print_exc()

    # 2. Pandoc fallback.
    if have_pandoc():
        for engine in ("weasyprint", "wkhtmltopdf", "pdflatex"):
            if engine != "weasyprint" and not shutil.which(engine):
                continue
            try:
                subprocess.run(
                    ["pandoc", str(src), f"--pdf-engine={engine}",
                     "-o", str(out)],
                    check=True, capture_output=True, timeout=180,
                )
                if out.exists() and out.stat().st_size > 0:
                    return out
            except Exception:
                continue

    raise ConversionError(
        "PDF engine unavailable. On Fedora run:  sudo dnf install pango "
        "cairo\nOn macOS run:  brew install pango libffi"
    )


def convert_one(src: Path, outdir: Path, mode: str) -> Path:
    """mode: 'auto' | 'md' | 'pdf'"""
    if not src.exists():
        raise ConversionError("File no longer exists.")
    if src.suffix.lower() in SKIP_SUFFIXES:
        raise ConversionError("Binary file - nothing to convert.")

    outdir.mkdir(parents=True, exist_ok=True)
    is_md = src.suffix.lower() in MARKDOWN_SUFFIXES

    if mode == "pdf" or (mode == "auto" and is_md):
        if not is_md:
            # Non-markdown -> PDF: go via markdown first.
            tmp = to_markdown(src, outdir)
            try:
                return md_to_pdf(tmp, outdir)
            finally:
                tmp.unlink(missing_ok=True)
        return md_to_pdf(src, outdir)

    if is_md and mode == "md":
        raise ConversionError("Already Markdown.")
    return to_markdown(src, outdir)


def collect_files(paths) -> list:
    """Expand dropped folders into their files."""
    files = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and not child.name.startswith("."):
                    files.append(child)
        elif p.is_file():
            files.append(p)
    return files


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python3 converter.py FILE [FILE...]")
        sys.exit(1)
    for arg in sys.argv[1:]:
        p = Path(arg)
        try:
            out = convert_one(p, p.parent, "auto")
            print(f"OK  {p.name} -> {out.name}")
        except ConversionError as e:
            print(f"!!  {p.name}: {e}")
