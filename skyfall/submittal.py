"""Submittal builder: reference PDFs + a specification section -> one bound PDF draft for review.

1. plan():  the model reads the spec section's submittal requirements and the first pages of each
            document, and maps documents (or page ranges) to requirements. It lists what's missing
            and asks questions when unsure. Without a model, documents are listed in order.
2. build(): cover sheet, index, optional divider pages, the documents, bookmarks, and a
            "DRAFT" footer with page numbers. Saved in the project's submittals folder.
Skyfall never sends or uploads a submittal. You review the draft and send it yourself.
"""
from __future__ import annotations

import datetime
import io
import json
import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path

from skyfall.projects import Project, page_count, read_text

log = logging.getLogger("skyfall.submittal")

CATEGORIES = ["Product Data", "Shop Drawings", "Samples", "Certificates", "Test Reports", "Calculations",
              "Warranty", "Operation and Maintenance", "Qualification Data", "Other"]

SCHEMA = {
    "type": "object",
    "properties": {
        "spec_section": {
            "type": "object",
            "properties": {"number": {"type": "string"}, "title": {"type": "string"}},
            "required": ["number", "title"], "additionalProperties": False,
        },
        "requirements": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "category": {"type": "string"}, "text": {"type": "string"}},
            "required": ["id", "category", "text"], "additionalProperties": False}},
        "items": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "title": {"type": "string"}, "category": {"type": "string"}, "document": {"type": "string"},
                "pages": {"type": "string"}, "requirement_ids": {"type": "array", "items": {"type": "string"}},
                "note": {"type": "string"}},
            "required": ["title", "category", "document", "pages", "requirement_ids", "note"],
            "additionalProperties": False}},
        "missing": {"type": "array", "items": {
            "type": "object",
            "properties": {"requirement_id": {"type": "string"}, "text": {"type": "string"}},
            "required": ["requirement_id", "text"], "additionalProperties": False}},
        "questions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["spec_section", "requirements", "items", "missing", "questions"],
    "additionalProperties": False,
}

SYSTEM = f"""You assemble construction submittal packages from documents a contractor already has.
Read the specification section's submittal requirements (usually Part 1, "Submittals" / "Action
Submittals" / "Informational Submittals" / "Closeout Submittals"). Give each requirement a short id
such as "1.3.A". Then map the provided documents, or page ranges inside them, to those requirements.

Rules:
- Use only the documents listed. Never invent documents, pages, products, or compliance claims.
- "document" must be one of the exact file names given. "pages" is "all" or ranges like "1-3,7".
- Order items the way the specification lists its requirements.
- category is one of: {", ".join(CATEGORIES)}.
- List every requirement that no document satisfies in "missing".
- If a document's purpose or the right section is unclear, add a question instead of guessing.
- Leave out documents that don't belong to this section, and mention them in a question.
"""


@dataclass
class Meta:
    project_name: str
    number: str = "001"
    submitted_by: str = ""
    date: str = ""
    dividers: bool = True


def parse_pages(spec: str, n: int) -> list[int]:
    """'all' or '1-3,7' -> zero-based page indexes, clamped to the document."""
    spec = (spec or "all").strip().lower()
    if spec in ("all", "", "*"):
        return list(range(n))
    out: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > b:
                a, b = b, a
            out.extend(i - 1 for i in range(a, b + 1) if 1 <= i <= n)
        elif part.isdigit() and 1 <= int(part) <= n:
            out.append(int(part) - 1)
    return out or list(range(n))


def basic_plan(spec_name: str, docs: list[Path]) -> dict:
    return {
        "spec_section": {"number": "", "title": Path(spec_name).stem if spec_name else ""},
        "requirements": [],
        "items": [{"title": d.stem, "category": "Product Data", "document": d.name, "pages": "all",
                   "requirement_ids": [], "note": ""} for d in docs],
        "missing": [],
        "questions": ["No AI model was available, so documents are listed in the order given. "
                      "Check the categories and order before sending."],
    }


def plan(cfg, project: Project, spec: Path | None, docs: list[Path], extra_notes: str = "") -> dict:
    from skyfall.llm import NoModel, ask_json
    spec_text = read_text(spec, max_chars=60000) if spec else "(No specification section given.)"
    doc_lines = []
    for d in docs:
        pc = page_count(d)
        first = read_text(d, max_chars=2500, max_pages=2)
        doc_lines.append(f"=== {d.name} ({pc} pages) ===\n{first}")
    user = (f"Project: {project.name}\n" + (f"Notes from the user: {extra_notes}\n" if extra_notes else "")
            + f"\nSPECIFICATION SECTION ({spec.name if spec else 'none'}):\n{spec_text}\n\n"
            + "DOCUMENTS AVAILABLE (first pages of each):\n" + "\n\n".join(doc_lines))
    try:
        result = ask_json(cfg, SYSTEM, user, SCHEMA)
    except NoModel as e:
        log.warning("planning without a model: %s", e)
        return basic_plan(spec.name if spec else "", docs)
    return validate_plan(result, docs)


def validate_plan(p: dict, docs: list[Path]) -> dict:
    names = {d.name for d in docs}
    lower = {d.name.lower(): d.name for d in docs}
    items, questions = [], list(p.get("questions") or [])
    for it in p.get("items") or []:
        name = str(it.get("document", ""))
        if name not in names:
            name = lower.get(name.lower(), "")
        if not name:
            questions.append(f"The plan named a document that isn't in the project: {it.get('document')!r}. Skipped.")
            continue
        it["document"] = name
        if it.get("category") not in CATEGORIES:
            it["category"] = "Other"
        items.append(it)
    p["items"] = items
    p["questions"] = questions
    p.setdefault("requirements", [])
    p.setdefault("missing", [])
    p.setdefault("spec_section", {"number": "", "title": ""})
    return p


def summarize(p: dict) -> str:
    sec = p.get("spec_section", {})
    lines = [f"Section {sec.get('number', '')} {sec.get('title', '')}".strip(), ""]
    lines.append("Package contents:")
    for i, it in enumerate(p.get("items", []), 1):
        req = ", ".join(it.get("requirement_ids") or [])
        lines.append(f"  {i}. {it['title']}  [{it['category']}]  {it['document']} pages {it['pages']}"
                     + (f"  (meets {req})" if req else "") + (f"  Note: {it['note']}" if it.get("note") else ""))
    if p.get("missing"):
        lines += ["", "Missing (not covered by any document):"]
        lines += [f"  - {m['requirement_id']}: {m['text']}" for m in p["missing"]]
    if p.get("questions"):
        lines += ["", "Questions to check:"]
        lines += [f"  - {q}" for q in p["questions"]]
    return "\n".join(lines)


# ------------------------------------------------------------------ PDF --
def _canvas_page(draw):
    from pypdf import PdfReader
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    draw(c, *letter)
    c.save()
    buf.seek(0)
    return PdfReader(buf)


def _draft_mark(c, w, h):
    c.saveState()
    c.setFont("Helvetica-Bold", 10)
    c.setFillGray(0.4)
    c.drawRightString(w - 40, h - 30, "DRAFT FOR REVIEW - NOT SUBMITTED")
    c.restoreState()


def _cover(meta: Meta, p: dict):
    sec = p.get("spec_section", {})

    def draw(c, w, h):
        _draft_mark(c, w, h)
        c.setFont("Helvetica-Bold", 30)
        c.drawCentredString(w / 2, h - 170, "SUBMITTAL")
        c.setFont("Helvetica", 14)
        y = h - 240
        rows = [("Project", meta.project_name), ("Submittal No.", meta.number),
                ("Specification Section", f"{sec.get('number', '')} {sec.get('title', '')}".strip()),
                ("Submitted by", meta.submitted_by), ("Date", meta.date)]
        for label, value in rows:
            c.setFont("Helvetica-Bold", 12)
            c.drawString(90, y, f"{label}:")
            c.setFont("Helvetica", 12)
            c.drawString(250, y, str(value)[:60])
            y -= 30
        c.rect(90, 120, w - 180, 160)
        c.setFont("Helvetica-Bold", 11)
        c.drawString(100, 262, "Reviewer's stamp / action")
    return _canvas_page(draw)


def _index_pages(meta: Meta, p: dict, starts: list[int], per_page: int = 24):
    items = p.get("items", [])
    missing = p.get("missing", [])
    rows = [(str(i + 1), it["title"], it["category"], it["document"], str(starts[i])) for i, it in enumerate(items)]
    pages = []
    n_pages = max(1, math.ceil(len(rows) / per_page))
    for k in range(n_pages):
        chunk = rows[k * per_page:(k + 1) * per_page]
        last = k == n_pages - 1

        def draw(c, w, h, chunk=chunk, last=last, k=k):
            _draft_mark(c, w, h)
            c.setFont("Helvetica-Bold", 16)
            c.drawString(50, h - 70, "Index" + (" (continued)" if k else ""))
            c.setFont("Helvetica-Bold", 9)
            y = h - 100
            for x, t in ((50, "No."), (80, "Item"), (290, "Type"), (390, "Document"), (540, "Page")):
                c.drawString(x, y, t)
            c.line(50, y - 4, w - 40, y - 4)
            c.setFont("Helvetica", 9)
            y -= 18
            for no, title, cat, doc, page in chunk:
                c.drawString(50, y, no)
                c.drawString(80, y, title[:40])
                c.drawString(290, y, cat[:18])
                c.drawString(390, y, doc[:28])
                c.drawString(540, y, page)
                y -= 16
            if last and missing:
                y -= 14
                c.setFont("Helvetica-Bold", 10)
                c.drawString(50, y, "Not included / outstanding:")
                c.setFont("Helvetica", 9)
                for m in missing[:12]:
                    y -= 14
                    c.drawString(60, y, f"{m['requirement_id']}: {m['text']}"[:100])
        pages.append(_canvas_page(draw))
    return pages


def _divider(n: int, it: dict):
    def draw(c, w, h):
        _draft_mark(c, w, h)
        c.setFont("Helvetica-Bold", 22)
        c.drawCentredString(w / 2, h / 2 + 40, f"Item {n}")
        c.setFont("Helvetica", 16)
        c.drawCentredString(w / 2, h / 2, it["title"][:70])
        c.setFont("Helvetica", 12)
        c.drawCentredString(w / 2, h / 2 - 30, it["category"])
        req = ", ".join(it.get("requirement_ids") or [])
        if req:
            c.drawCentredString(w / 2, h / 2 - 55, f"Specification requirement(s): {req}"[:90])
    return _canvas_page(draw)


def _footer(text: str, w: float, h: float):
    from pypdf import PdfReader
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setFont("Helvetica", 8)
    c.setFillGray(0.35)
    c.drawCentredString(w / 2, 14, text)
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


def safe_name(s: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "-", s).strip()[:120]


def build(project: Project, p: dict, meta: Meta, out_path: Path | None = None) -> Path:
    from pypdf import PdfReader, PdfWriter

    meta.date = meta.date or datetime.date.today().isoformat()
    items = p.get("items", [])
    readers = {}
    for it in items:
        path = project.find_file(it["document"])
        if path is not None and it["document"] not in readers:
            readers[it["document"]] = PdfReader(str(path))
    item_pages = [parse_pages(it.get("pages", "all"), len(readers[it["document"]].pages))
                  if it["document"] in readers else [] for it in items]

    n_index = max(1, math.ceil(len(items) / 24))
    starts, page = [], 1 + n_index + 1
    for pages in item_pages:
        starts.append(page)
        page += (1 if meta.dividers else 0) + len(pages)

    writer = PdfWriter()
    writer.add_page(_cover(meta, p).pages[0])
    writer.add_outline_item(title="Cover", page_number=0)
    for r in _index_pages(meta, p, starts):
        writer.add_page(r.pages[0])
    writer.add_outline_item(title="Index", page_number=1)
    for n, (it, pages) in enumerate(zip(items, item_pages), 1):
        first = len(writer.pages)
        if meta.dividers:
            writer.add_page(_divider(n, it).pages[0])
        src = readers.get(it["document"])
        for i in pages:
            writer.add_page(src.pages[i])
        if len(writer.pages) > first:
            writer.add_outline_item(title=f"{n}. {it['title']}", page_number=first)

    total = len(writer.pages)
    sec = p.get("spec_section", {}).get("number", "")
    for i, pg in enumerate(writer.pages, 1):
        w, h = float(pg.mediabox.width), float(pg.mediabox.height)
        label = f"Submittal {meta.number}" + (f" - Section {sec}" if sec else "") + f" - Page {i} of {total} - DRAFT"
        pg.merge_page(_footer(label, w, h))

    project.submittals.mkdir(parents=True, exist_ok=True)
    if out_path is None:
        title = f"Submittal {meta.number}" + (f" - {sec}" if sec else "") + " - DRAFT.pdf"
        out_path = project.submittals / safe_name(title)
    with open(out_path, "wb") as f:
        writer.write(f)
    out_path.with_suffix(".plan.json").write_text(json.dumps(p, indent=2), encoding="utf-8")
    return out_path
