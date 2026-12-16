"""Project window and submittal builder window."""
from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from skyfall.projects import create_project, get_project

BG, FG, MUTED = "#14161c", "#e8eaf0", "#8a90a0"


def open_path(path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # opens in the user's own app (Explorer, PDF viewer)


def _btn(parent, text, cmd):
    return tk.Button(parent, text=text, command=cmd, bg="#20232c", fg=FG, relief="flat",
                     font=("Segoe UI", 9), padx=8, pady=3, activebackground="#2a2e3a")


class ProjectWindow:
    def __init__(self, app, slug: str):
        self.app = app
        self.project = get_project(slug)
        w = self.win = tk.Toplevel(app.root)
        w.title(f"Project: {self.project.name}")
        w.configure(bg=BG)
        w.geometry("560x480")
        w.attributes("-topmost", True)
        tk.Label(w, text=self.project.name, bg=BG, fg=FG, font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=10, pady=(8, 0))
        tk.Label(w, text="Notes for Skyfall (who's who, preferences, spec divisions):", bg=BG, fg=MUTED,
                 font=("Segoe UI", 9)).pack(anchor="w", padx=10, pady=(6, 0))
        self.notes = tk.Text(w, height=4, bg="#1b1e26", fg=FG, insertbackground=FG, relief="flat", font=("Segoe UI", 9))
        self.notes.insert("1.0", self.project.notes)
        self.notes.pack(fill="x", padx=10)
        tk.Label(w, text="Reference documents:", bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=10, pady=(8, 0))
        self.files = tk.Listbox(w, bg="#1b1e26", fg=FG, relief="flat", font=("Segoe UI", 9), selectmode="extended")
        self.files.pack(fill="both", expand=True, padx=10)
        self.files.bind("<Double-Button-1>", lambda e: self._open_selected())
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x", padx=10, pady=8)
        for text, cmd in (("Add files", self.add_files), ("From Outlook", self.from_outlook),
                          ("Open folder", lambda: open_path(self.project.docs)),
                          ("Build submittal", self.submittal), ("Save notes", self.save)):
            _btn(row, text, cmd).pack(side="left", padx=(0, 6))
        self.refresh()
        app.root.after(200, lambda: app._protect(w))

    def refresh(self):
        self.files.delete(0, "end")
        for f in self.project.files():
            self.files.insert("end", f.name)

    def _open_selected(self):
        for i in self.files.curselection():
            p = self.project.find_file(self.files.get(i))
            if p:
                open_path(p)

    def add_files(self):
        paths = filedialog.askopenfilenames(parent=self.win, title="Add reference documents")
        if paths:
            self.project.add_files(paths)
            self.refresh()

    def from_outlook(self):
        from skyfall.outlook import OutlookUnavailable, selected_attachments
        try:
            saved = selected_attachments(self.project)
        except OutlookUnavailable as e:
            messagebox.showinfo("Outlook", str(e), parent=self.win)
            return
        self.refresh()
        messagebox.showinfo("Outlook", f"Added {len(saved)} attachment(s).", parent=self.win)

    def save(self):
        self.project.notes = self.notes.get("1.0", "end-1c")
        self.project.save()
        self.app.set_status("Project notes saved.")

    def submittal(self):
        self.save()
        SubmittalWindow(self.app, self.project)


class SubmittalWindow:
    def __init__(self, app, project):
        self.app, self.project, self.plan = app, project, None
        w = self.win = tk.Toplevel(app.root)
        w.title(f"Build submittal: {project.name}")
        w.configure(bg=BG)
        w.geometry("720x620")
        w.attributes("-topmost", True)
        pdfs = [f.name for f in project.files() if f.suffix.lower() == ".pdf"]
        texts = [f.name for f in project.files() if f.suffix.lower() in (".pdf", ".txt", ".md")]

        top = tk.Frame(w, bg=BG)
        top.pack(fill="x", padx=10, pady=8)
        tk.Label(top, text="Specification section:", bg=BG, fg=FG).grid(row=0, column=0, sticky="w")
        self.spec = tk.StringVar(value=next((n for n in texts if "spec" in n.lower() or "section" in n.lower()), ""))
        ttk.Combobox(top, textvariable=self.spec, values=[""] + texts, width=50, state="readonly").grid(row=0, column=1, sticky="w")
        tk.Label(top, text="Submittal no.:", bg=BG, fg=FG).grid(row=1, column=0, sticky="w")
        self.number = tk.StringVar(value="001")
        tk.Entry(top, textvariable=self.number, width=20).grid(row=1, column=1, sticky="w")
        tk.Label(top, text="Submitted by:", bg=BG, fg=FG).grid(row=2, column=0, sticky="w")
        self.by = tk.StringVar(value=app.cfg.extra.get("submitted_by", ""))
        tk.Entry(top, textvariable=self.by, width=40).grid(row=2, column=1, sticky="w")
        self.dividers = tk.BooleanVar(value=True)
        tk.Checkbutton(top, text="Divider page before each item", variable=self.dividers, bg=BG, fg=FG,
                       selectcolor="#20232c", activebackground=BG).grid(row=3, column=1, sticky="w")
        tk.Label(top, text="Extra instructions:", bg=BG, fg=FG).grid(row=4, column=0, sticky="w")
        self.extra = tk.StringVar()
        tk.Entry(top, textvariable=self.extra, width=60).grid(row=4, column=1, sticky="w")

        tk.Label(w, text="Documents to include (Ctrl+click to choose):", bg=BG, fg=MUTED).pack(anchor="w", padx=10)
        self.docs = tk.Listbox(w, selectmode="extended", height=7, bg="#1b1e26", fg=FG, relief="flat", exportselection=False)
        for n in pdfs:
            self.docs.insert("end", n)
            if n != self.spec.get():
                self.docs.selection_set("end")
        self.docs.pack(fill="x", padx=10)

        self.out = tk.Text(w, bg="#1b1e26", fg=FG, relief="flat", font=("Consolas", 9), wrap="word")
        self.out.pack(fill="both", expand=True, padx=10, pady=8)
        self.out.insert("1.0", "1. Pick the spec section and documents.\n2. Click Plan. Skyfall maps documents to the "
                               "spec's submittal requirements and lists anything missing.\n3. Check the plan, then click "
                               "Build draft PDF. Nothing is sent: you review the draft and submit it yourself.")
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x", padx=10, pady=(0, 10))
        self.plan_btn = _btn(row, "Plan", self.do_plan)
        self.plan_btn.pack(side="left", padx=(0, 6))
        self.build_btn = _btn(row, "Build draft PDF", self.do_build)
        self.build_btn.pack(side="left")
        self.build_btn.configure(state="disabled")
        app.root.after(200, lambda: app._protect(w))

    def _show(self, text):
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)

    def do_plan(self):
        from skyfall.submittal import plan, summarize
        spec = self.project.find_file(self.spec.get()) if self.spec.get() else None
        docs = [self.project.find_file(self.docs.get(i)) for i in self.docs.curselection()]
        docs = [d for d in docs if d is not None]
        if not docs:
            self._show("Choose at least one document.")
            return
        self.plan_btn.configure(state="disabled")
        self._show("Planning... this can take a minute for long specifications.")

        def work():
            try:
                p = plan(self.app.cfg, self.project, spec, docs, self.extra.get())
                text = summarize(p)
            except Exception as e:
                p, text = None, f"Planning failed: {type(e).__name__}: {e}"

            def done():
                self.plan = p
                self._show(text)
                self.plan_btn.configure(state="normal")
                self.build_btn.configure(state="normal" if p else "disabled")
            self.app.q.put((done, ()))
        threading.Thread(target=work, daemon=True).start()

    def do_build(self):
        from skyfall.submittal import Meta, build
        if not self.plan:
            return
        self.app.cfg.extra["submitted_by"] = self.by.get()
        self.app.cfg.save()
        try:
            path = build(self.project, self.plan, Meta(project_name=self.project.name, number=self.number.get(),
                                                        submitted_by=self.by.get(), dividers=self.dividers.get()))
        except Exception as e:
            self._show(f"Build failed: {type(e).__name__}: {e}")
            return
        self.out.insert("end", f"\n\nDraft saved: {path}\nOpening it for your review.")
        open_path(path)


def new_project_dialog(app) -> str | None:
    from tkinter import simpledialog
    name = simpledialog.askstring("New project", "Project name (for example the job name):", parent=app.root)
    if not name or not name.strip():
        return None
    return create_project(name.strip()).slug
