"""Projects: a folder per job with reference documents and notes, so Skyfall knows the context.

data\\projects\\<slug>\\project.json   name, notes
                     docs\\           reference files (specs, product data, drawings, emails)
                     submittals\\     drafts built by the submittal builder
"""
from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from skyfall.config import data_dir

TEXT_EXT = {".txt", ".md", ".csv", ".eml", ".htm", ".html", ".json", ".xml"}


def slugify(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._ -]+", "", name).strip().replace(" ", "-")
    return s[:60] or "project"


@dataclass
class Project:
    name: str
    slug: str
    notes: str = ""
    created: float = field(default_factory=time.time)

    @property
    def path(self) -> Path:
        return projects_dir() / self.slug

    @property
    def docs(self) -> Path:
        return self.path / "docs"

    @property
    def submittals(self) -> Path:
        return self.path / "submittals"

    def save(self) -> None:
        self.docs.mkdir(parents=True, exist_ok=True)
        self.submittals.mkdir(parents=True, exist_ok=True)
        (self.path / "project.json").write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    def files(self) -> list[Path]:
        if not self.docs.exists():
            return []
        return sorted(p for p in self.docs.rglob("*") if p.is_file())

    def add_files(self, paths) -> list[Path]:
        self.docs.mkdir(parents=True, exist_ok=True)
        added = []
        for src in paths:
            src = Path(src)
            if not src.is_file():
                continue
            dest = self.docs / src.name
            n = 2
            while dest.exists():
                dest = self.docs / f"{src.stem} ({n}){src.suffix}"
                n += 1
            shutil.copy2(src, dest)
            added.append(dest)
        return added

    def find_file(self, name: str) -> Path | None:
        name = name.strip().lower()
        for p in self.files():
            if p.name.lower() == name:
                return p
        for p in self.files():
            if name in p.name.lower():
                return p
        return None


def projects_dir() -> Path:
    d = data_dir() / "projects"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_projects() -> list[Project]:
    out = []
    for f in sorted(projects_dir().glob("*/project.json")):
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            out.append(Project(**{k: raw[k] for k in ("name", "slug", "notes", "created") if k in raw}))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return out


def get_project(slug_or_name: str) -> Project | None:
    if not slug_or_name:
        return None
    for p in list_projects():
        if p.slug == slug_or_name or p.name.lower() == slug_or_name.lower():
            return p
    return None


def create_project(name: str, notes: str = "") -> Project:
    base = slugify(name)
    slug, n = base, 2
    while (projects_dir() / slug).exists():
        slug = f"{base}-{n}"
        n += 1
    p = Project(name=name.strip() or slug, slug=slug, notes=notes)
    p.save()
    return p


def read_text(path: Path, max_chars: int = 40000, max_pages: int | None = None) -> str:
    """Plain text from a PDF or text file. Other formats return a short note."""
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            parts, total = [], 0
            for i, page in enumerate(reader.pages):
                if max_pages is not None and i >= max_pages:
                    break
                t = page.extract_text() or ""
                parts.append(f"[page {i + 1}]\n{t}")
                total += len(t)
                if total > max_chars:
                    break
            return "\n".join(parts)[:max_chars]
        if suffix in TEXT_EXT:
            return path.read_text(encoding="utf-8", errors="replace")[:max_chars]
    except Exception as e:
        return f"(Couldn't read {path.name}: {type(e).__name__})"
    return f"({path.name} is a {suffix or 'binary'} file; open it to view.)"


def page_count(path: Path) -> int:
    if path.suffix.lower() != ".pdf":
        return 0
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)
    except Exception:
        return 0


def context_for(project: Project | None, all_projects: list[Project] | None = None) -> str:
    """Text added to the system prompt."""
    others = [p.name for p in (all_projects or []) if not project or p.slug != project.slug]
    if project is None:
        txt = "No project is active."
        if others:
            txt += (" Known projects: " + ", ".join(others) + ". If the request is about one of them, "
                    "ask the user to confirm which project before using its documents.")
        return txt
    lines = [f"Active project: {project.name}"]
    if project.notes.strip():
        lines.append("Project notes from the user:\n" + project.notes.strip())
    files = project.files()
    if files:
        lines.append("Reference documents in this project (read one with read_project_file):")
        for f in files[:200]:
            pc = page_count(f)
            lines.append(f"- {f.name}" + (f" ({pc} pages)" if pc else ""))
    else:
        lines.append("This project has no reference documents yet.")
    if others:
        lines.append("Other projects: " + ", ".join(others) + ". If the request seems to belong to a different "
                     "project than the active one, or you aren't sure which, ask the user before continuing.")
    return "\n".join(lines)
