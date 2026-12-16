import io

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from skyfall.config import Config
from skyfall.projects import context_for, create_project, list_projects, read_text
from skyfall.submittal import Meta, basic_plan, build, parse_pages, plan, summarize, validate_plan


def make_pdf(path, pages, text):
    c = canvas.Canvas(str(path))
    for i in range(pages):
        c.drawString(72, 720, f"{text} page {i + 1}")
        c.showPage()
    c.save()


def test_parse_pages():
    assert parse_pages("all", 3) == [0, 1, 2]
    assert parse_pages("1-2,5", 4) == [0, 1]
    assert parse_pages("3-1", 5) == [0, 1, 2]
    assert parse_pages("99", 2) == [0, 1]


def test_projects_and_context(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    p = create_project("Main St Clinic", notes="GC: Acme. Architect: Lee & Co.")
    src = tmp_path / "spec.pdf"
    make_pdf(src, 2, "SECTION 08 7100 DOOR HARDWARE 1.3 ACTION SUBMITTALS A. Product Data")
    p.add_files([src, src])
    assert [f.name for f in p.files()] == ["spec (2).pdf", "spec.pdf"]
    create_project("Main St Clinic")  # same name gets its own folder
    assert len(list_projects()) == 2
    ctx = context_for(p, list_projects())
    assert "Active project: Main St Clinic" in ctx and "spec.pdf (2 pages)" in ctx and "Other projects" in ctx
    assert "DOOR HARDWARE" in read_text(p.find_file("spec.pdf"))


def test_validate_plan_drops_invented_documents(tmp_path):
    docs = [tmp_path / "hinges.pdf"]
    p = validate_plan({"items": [
        {"title": "Hinges", "category": "Product Data", "document": "HINGES.pdf", "pages": "all", "requirement_ids": [], "note": ""},
        {"title": "Ghost", "category": "Bogus", "document": "nope.pdf", "pages": "all", "requirement_ids": [], "note": ""},
    ], "questions": []}, docs)
    assert [i["document"] for i in p["items"]] == ["hinges.pdf"]
    assert any("nope.pdf" in q for q in p["questions"])


def test_plan_without_model_and_build(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    proj = create_project("Clinic")
    a, b = tmp_path / "Hinges data.pdf", tmp_path / "Locks shop dwg.pdf"
    make_pdf(a, 3, "Hinges")
    make_pdf(b, 2, "Locks")
    proj.add_files([a, b])
    cfg = Config()
    cfg.backend = "ollama"
    cfg.fallback_to_ollama = False
    cfg.ollama_url = "http://127.0.0.1:9"
    docs = proj.files()
    pl = plan(cfg, proj, None, docs)
    assert pl == basic_plan("", docs)
    pl["items"][1]["pages"] = "2"
    pl["items"][1]["category"] = "Shop Drawings"
    pl["missing"] = [{"requirement_id": "1.3.C", "text": "Samples of finish"}]
    out = build(proj, pl, Meta(project_name="Clinic", number="08 7100-01", submitted_by="Mystic"))
    r = PdfReader(str(out))
    # cover + index + (divider + 3) + (divider + 1)
    assert len(r.pages) == 1 + 1 + 4 + 2
    assert "DRAFT" in out.name and out.parent == proj.submittals
    assert [o.title for o in r.outline] == ["Cover", "Index", "1. Hinges data", "2. Locks shop dwg"]
    index = r.pages[1].extract_text()
    assert "Hinges data" in index and "Samples of finish" in index
    assert "Page 8 of 8 - DRAFT" in r.pages[7].extract_text()
    assert "Locks page 2" in r.pages[7].extract_text()
    assert "Section" in summarize(pl)


def test_plan_uses_model_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("SKYFALL_DATA", str(tmp_path))
    proj = create_project("Clinic")
    a = tmp_path / "hinges.pdf"
    make_pdf(a, 1, "Hinges")
    proj.add_files([a])
    seen = {}

    def fake(cfg, system, user, schema):
        seen["user"] = user
        return {"spec_section": {"number": "08 7100", "title": "Door Hardware"},
                "requirements": [{"id": "1.3.A", "category": "Product Data", "text": "Product data"}],
                "items": [{"title": "Hinges", "category": "Product Data", "document": "hinges.pdf",
                           "pages": "all", "requirement_ids": ["1.3.A"], "note": ""}],
                "missing": [], "questions": []}

    import skyfall.llm
    monkeypatch.setattr(skyfall.llm, "ask_json", fake)
    pl = plan(Config(), proj, None, proj.files(), extra_notes="Owner wants BHMA grade 1")
    assert pl["spec_section"]["number"] == "08 7100"
    assert "Hinges page 1" in seen["user"] and "BHMA" in seen["user"]
