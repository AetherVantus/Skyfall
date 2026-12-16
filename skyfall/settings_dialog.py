"""Settings window."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from skyfall.config import BACKENDS, EFFORTS, MODELS, MODES, STT_ENGINES, data_dir

BG, FG = "#14161c", "#e8eaf0"


class SettingsDialog:
    def __init__(self, parent, cfg, on_save, protect=None):
        self.cfg = cfg
        self.on_save = on_save
        w = self.win = tk.Toplevel(parent)
        w.title("Skyfall settings")
        w.configure(bg=BG)
        w.attributes("-topmost", True)
        w.resizable(False, False)
        self.vars = {}
        row = 0

        def label(text):
            tk.Label(w, text=text, bg=BG, fg=FG, anchor="w", font=("Segoe UI", 9)).grid(
                row=row, column=0, sticky="w", padx=10, pady=3)

        def combo(key, text, values):
            nonlocal row
            label(text)
            v = tk.StringVar(value=str(getattr(cfg, key)))
            ttk.Combobox(w, textvariable=v, values=values, width=34).grid(row=row, column=1, padx=10, pady=3)
            self.vars[key] = v
            row += 1

        def entry(key, text, show=None, value=None):
            nonlocal row
            label(text)
            v = tk.StringVar(value=str(getattr(cfg, key)) if value is None else value)
            tk.Entry(w, textvariable=v, width=37, show=show).grid(row=row, column=1, padx=10, pady=3)
            self.vars[key] = v
            row += 1

        def check(key, text):
            nonlocal row
            v = tk.BooleanVar(value=bool(getattr(cfg, key)))
            tk.Checkbutton(w, text=text, variable=v, bg=BG, fg=FG, selectcolor="#20232c",
                           activebackground=BG, activeforeground=FG).grid(row=row, column=0, columnspan=2,
                                                                          sticky="w", padx=6)
            self.vars[key] = v
            row += 1

        combo("backend", "Connect to Claude with", BACKENDS)
        entry("api_key", "Claude API key (API backend)", show="•", value=cfg.api_key)
        entry("claude_cli_path", "Path to claude (blank = PATH)")
        combo("model", "Claude model", MODELS)
        combo("effort", "Effort (lower = faster)", EFFORTS)
        combo("mode", "Mode", MODES)
        entry("ollama_url", "Ollama address (local)")
        entry("ollama_model", "Ollama vision model")
        combo("ollama_coordinates", "Ollama coordinates", ["auto", "pixels", "grid"])
        combo("ollama_mode", "Mode when using Ollama", MODES)
        check("fallback_to_ollama", "Use Ollama if Claude can't be reached")
        combo("stt_engine", "Speech engine", STT_ENGINES)
        entry("whisper_model", "Whisper model (if whisper)")
        entry("hotkey", "Talk hotkey (restart to apply)")
        entry("max_steps", "Max steps per request")
        entry("screenshot_max_width", "Screenshot width sent to Claude")
        check("speak_replies", "Speak replies out loud (Windows voice)")
        check("server_fallbacks", "Retry declined requests on a fallback Claude model")
        check("hide_from_capture", "Hide Skyfall's own windows from screenshots")
        check("always_on_top", "Keep Skyfall on top")

        label("About you (helps drafting)")
        self.notes = tk.Text(w, width=37, height=4, font=("Segoe UI", 9))
        self.notes.insert("1.0", cfg.user_notes)
        self.notes.grid(row=row, column=1, padx=10, pady=3)
        row += 1

        tk.Label(w, text=f"Data folder: {data_dir()}", bg=BG, fg="#8a90a0", font=("Segoe UI", 8),
                 wraplength=420, justify="left").grid(row=row, column=0, columnspan=2, sticky="w", padx=10, pady=4)
        row += 1
        tk.Button(w, text="Licenses and credits", command=self.show_licenses).grid(row=row, column=0, sticky="w",
                                                                                    padx=10, pady=10)
        tk.Button(w, text="Save", command=self.save, width=12).grid(row=row, column=1, sticky="e", padx=10, pady=10)
        if protect:
            w.after(200, lambda: protect(w))

    def show_licenses(self):
        import sys
        from pathlib import Path
        from skyfall.config import app_dir
        base = Path(getattr(sys, "_MEIPASS", app_dir()))
        chunks = []
        for name in ("LICENSE", "NOTICE.md", "THIRD_PARTY_LICENSES.txt"):
            p = base / name
            if p.exists():
                chunks.append(p.read_text(encoding="utf-8", errors="replace"))
        text = ("\n\n" + "=" * 70 + "\n\n").join(chunks) or "License files not found in this build."
        win = tk.Toplevel(self.win)
        win.title("Skyfall: licenses and credits")
        win.geometry("720x560")
        win.attributes("-topmost", True)
        box = tk.Text(win, wrap="word", font=("Consolas", 9))
        box.insert("1.0", text)
        box.configure(state="disabled")
        box.pack(fill="both", expand=True)

    def save(self):
        c = self.cfg
        for key, var in self.vars.items():
            val = var.get()
            if key == "api_key":
                if val != c.api_key:
                    c.api_key = val
                continue
            cur = getattr(c, key)
            try:
                if isinstance(cur, bool):
                    setattr(c, key, bool(val))
                elif isinstance(cur, int):
                    setattr(c, key, int(val))
                else:
                    setattr(c, key, str(val).strip())
            except ValueError:
                pass
        c.user_notes = self.notes.get("1.0", "end-1c")
        c.save()
        self.on_save()
        self.win.destroy()
