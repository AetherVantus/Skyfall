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
        top = self.win = tk.Toplevel(parent)
        top.title("Skyfall settings")
        top.configure(bg=BG)
        top.attributes("-topmost", True)
        # Scrollable form so it fits small laptop screens and high display scaling.
        canvas = tk.Canvas(top, bg=BG, highlightthickness=0)
        bar = tk.Scrollbar(top, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        w = tk.Frame(canvas, bg=BG)
        canvas.create_window((0, 0), window=w, anchor="nw")

        def fit(_e=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
            sh = top.winfo_screenheight()
            height = min(w.winfo_reqheight(), int(sh * 0.85))
            canvas.configure(width=w.winfo_reqwidth(), height=height)

        w.bind("<Configure>", fit)
        top.bind("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"))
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
        combo("speed", "Speed (fast / balanced / best)", ["fast", "balanced", "best", "custom"])
        combo("model", "Claude model (custom speed)", MODELS)
        combo("effort", "Effort (custom speed)", EFFORTS)
        check("opus_fast_mode", "Opus fast output (quicker replies, about 2x price)")
        combo("mode", "Mode", MODES)
        entry("ollama_url", "Ollama address (local)")
        from skyfall.hardware import PRESET_NAMES, PRESETS, detect, recommend
        hw = detect()
        rec = recommend(hw)
        label("This PC")
        tk.Label(w, text=f"{hw.describe()}\nRecommended local model: {PRESETS[rec]['label']} ({PRESETS[rec]['model']})",
                 bg=BG, fg="#8a90a0", font=("Segoe UI", 8), justify="left").grid(row=row, column=1, sticky="w", padx=10)
        row += 1
        combo("ollama_preset", "Local model size", PRESET_NAMES)
        entry("ollama_model", "Custom Ollama model")
        combo("ollama_coordinates", "Ollama coordinates", ["auto", "pixels", "grid"])
        combo("ollama_mode", "Mode when using Ollama", MODES)
        check("fallback_to_ollama", "Use Ollama if Claude can't be reached")
        combo("stt_engine", "Speech engine", STT_ENGINES)
        combo("whisper_model", "Whisper model (if whisper)", ["auto", "tiny.en", "base.en", "small.en", "small"])
        combo("monitor", "Screen to watch", ["primary", "mouse", "1", "2", "3"])
        entry("hotkey", "Talk hotkey (restart to apply)")
        entry("max_steps", "Max steps per request")
        entry("screenshot_max_width", "Screenshot width sent to Claude")
        check("speak_replies", "Speak replies out loud (Windows voice)")
        check("auto_stop_listening", "Stop listening when I pause")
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
        tk.Button(w, text="Delete my local data", command=self.delete_data).grid(row=row + 1, column=0, sticky="w",
                                                                                 padx=10, pady=(0, 10))
        tk.Button(w, text="Save", command=self.save, width=12).grid(row=row, column=1, sticky="e", padx=10, pady=10)
        if protect:
            top.after(200, lambda: protect(top))

    def delete_data(self):
        from tkinter import messagebox
        from skyfall.privacy import delete_local_data
        if messagebox.askyesno("Delete local data", "Delete Skyfall's screenshots, voice recordings and logs "
                               "from this PC? Settings, projects and speech models are kept.", parent=self.win):
            removed = delete_local_data()
            messagebox.showinfo("Deleted", "Deleted: " + ", ".join(removed), parent=self.win)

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
