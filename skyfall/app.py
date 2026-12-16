"""Skyfall desktop app (Tkinter): a small always-on-top bar you talk or type to."""
from __future__ import annotations

import logging
import os
import queue
import sys
import threading
import time
import tkinter as tk
from logging.handlers import RotatingFileHandler
from tkinter import messagebox, ttk

from skyfall import APP_NAME, __version__, instant
from skyfall.config import Config, data_dir
from skyfall.safety import KillSwitch, StopFlag
from skyfall.screen import enable_dpi_awareness, exclude_window_from_capture

log = logging.getLogger("skyfall")

MODE_LABELS = {"auto": "Auto (asks before risky steps)", "confirm": "Confirm every step", "guide": "Guide only (never clicks)"}
BG, FG, ACCENT, MUTED = "#14161c", "#e8eaf0", "#5b8cff", "#8a90a0"


def setup_logging() -> None:
    logs = data_dir() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(logs / "skyfall.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(h)


class TkBridge:
    """Thread-safe bridge from the agent thread to the Tk main loop."""

    def __init__(self, app: "SkyfallApp"):
        self.app = app

    def _post(self, fn, *args):
        self.app.q.put((fn, args))

    def status(self, text: str) -> None:
        self._post(self.app.set_status, text)

    def say(self, text: str) -> None:
        self._post(self.app.add_message, "Skyfall", text)
        if self.app.cfg.speak_replies:
            self.app.speaker.say(text)

    def show_draft(self, title: str, body: str) -> None:
        self._post(self.app.open_draft, title, body)

    def point_at(self, x: int, y: int, label: str) -> None:
        self._post(self.app.show_pointer, x, y, label)

    def pending_feedback(self) -> str:
        """Things the user said or typed while the agent was working."""
        items = []
        while True:
            try:
                items.append(self.app.feedback.get_nowait())
            except queue.Empty:
                break
        return "\n".join(items)

    def confirm(self, summary: str) -> bool:
        done = threading.Event()
        box = {"ok": False}

        def ask():
            box["ok"] = messagebox.askyesno(f"{APP_NAME}: allow this?", f"Skyfall wants to:\n\n{summary}\n\nAllow it?",
                                            parent=self.app.root, icon="warning")
            done.set()

        self._post(ask)
        while not done.wait(0.2):
            if self.app.stop.is_set():
                return False
        return box["ok"]


def run_backend(cfg, ui, stop, history, text: str) -> str:
    """Run one request on the chosen backend, falling back to a local Ollama model if Claude is unreachable."""
    if cfg.backend == "ollama":
        return _run_ollama(cfg, ui, stop, history, text)
    if cfg.backend == "claude-code-cli":
        from skyfall.agent_cli import CliAgent as Agent
    else:
        from skyfall.agent_api import ApiAgent as Agent
    result = Agent(cfg, ui, stop, history).run(text)
    if result == "error" and cfg.fallback_to_ollama and not stop.is_set():
        from skyfall.agent_ollama import ollama_available
        if ollama_available(cfg.ollama_url):
            ui.say(f"Claude isn't available, so I'm using the local model ({cfg.effective_ollama_model()}) instead. "
                   "It's less accurate, so I'll ask before each step.")
            return _run_ollama(cfg, ui, stop, history, text)
    return result


def _run_ollama(cfg, ui, stop, history, text: str) -> str:
    import dataclasses
    from skyfall.agent_ollama import OllamaAgent
    local = dataclasses.replace(cfg, mode=cfg.mode if cfg.mode == "guide" else cfg.ollama_mode)
    return OllamaAgent(local, ui, stop, history).run(text)


class SkyfallApp:
    def __init__(self) -> None:
        self.cfg = Config.load()
        self.stop = StopFlag()
        self.q: queue.Queue = queue.Queue()
        self.feedback: queue.Queue = queue.Queue()  # mid-task corrections
        self.history: list[str] = []
        self.busy = False
        self._dictating = False
        from skyfall.voice import Recorder, Speaker
        self.recorder = Recorder()
        self.speaker = Speaker()

        self.root = tk.Tk()
        self.root.title(f"{APP_NAME}")
        self.root.configure(bg=BG)
        self.root.geometry("460x360+40+40")
        self.root.minsize(360, 220)
        self.root.attributes("-topmost", self.cfg.always_on_top)
        self._build()
        self.root.after(50, self._pump)
        self.root.after(300, self._after_show)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

        self.kill = KillSwitch(self.emergency_stop)
        self.kill.start()
        self._hotkeys = None
        self._start_hotkey()

    # ---------------------------------------------------------------- UI --
    def _build(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TCombobox", fieldbackground="#20232c", background="#20232c", foreground=FG)
        style.map("TCombobox", fieldbackground=[("readonly", "#20232c")], foreground=[("readonly", FG)],
                  selectbackground=[("readonly", "#20232c")], selectforeground=[("readonly", FG)])

        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=10, pady=(8, 4))
        tk.Label(top, text="Skyfall", fg=FG, bg=BG, font=("Segoe UI Semibold", 12)).pack(side="left")
        self.mode_var = tk.StringVar(value=MODE_LABELS[self.cfg.mode])
        mode = ttk.Combobox(top, textvariable=self.mode_var, values=list(MODE_LABELS.values()), state="readonly", width=26)
        mode.pack(side="right")
        mode.bind("<<ComboboxSelected>>", self._mode_changed)
        tk.Button(top, text="⚙", command=self.open_settings, bg=BG, fg=FG, relief="flat",
                  activebackground="#20232c", font=("Segoe UI", 11)).pack(side="right", padx=4)

        prow = tk.Frame(self.root, bg=BG)
        prow.pack(fill="x", padx=10, pady=(0, 4))
        tk.Label(prow, text="Project:", fg=MUTED, bg=BG, font=("Segoe UI", 9)).pack(side="left")
        self.project_var = tk.StringVar()
        self.project_box = ttk.Combobox(prow, textvariable=self.project_var, state="readonly", width=30)
        self.project_box.pack(side="left", padx=4)
        self.project_box.bind("<<ComboboxSelected>>", self._project_changed)
        tk.Button(prow, text="📁 Open", command=self.open_project, bg=BG, fg=FG, relief="flat",
                  activebackground="#20232c", font=("Segoe UI", 9)).pack(side="left")
        self._refresh_projects()

        self.status_var = tk.StringVar(value="Ready. Press the talk hotkey (Ctrl+Space) to talk, or type below. Esc Esc stops.")
        tk.Label(self.root, textvariable=self.status_var, fg=MUTED, bg=BG, anchor="w", justify="left",
                 wraplength=410, font=("Segoe UI", 9)).pack(fill="x", padx=10)

        self.log_box = tk.Text(self.root, height=8, bg="#1b1e26", fg=FG, relief="flat", wrap="word",
                               font=("Segoe UI", 10), padx=8, pady=6, insertbackground=FG)
        self.log_box.pack(fill="both", expand=True, padx=10, pady=6)
        self.log_box.tag_configure("you", foreground=ACCENT)
        self.log_box.tag_configure("sky", foreground=FG)
        self.log_box.configure(state="disabled")

        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=10, pady=(0, 10))
        self.mic_btn = tk.Button(bottom, text="🎤 Talk", width=8, command=self.toggle_talk, bg=ACCENT, fg="white",
                                 relief="flat", font=("Segoe UI Semibold", 10))
        self.mic_btn.pack(side="left")
        self.entry = tk.Entry(bottom, bg="#20232c", fg=FG, relief="flat", insertbackground=FG, font=("Segoe UI", 10))
        self.entry.pack(side="left", fill="x", expand=True, padx=6, ipady=5)
        self.entry.bind("<Return>", lambda e: self.submit_text())
        tk.Button(bottom, text="Stop", width=6, command=self.emergency_stop, bg="#c0392b", fg="white",
                  relief="flat", font=("Segoe UI Semibold", 10)).pack(side="right")

    def _after_show(self) -> None:
        self._protect(self.root)
        first_run = not Config.path().exists()
        if self.cfg.backend == "anthropic-api" and not self.cfg.api_key and not os.environ.get("ANTHROPIC_API_KEY"):
            if first_run:
                self.add_message("Skyfall", "Welcome! Open Settings (⚙) to connect Claude: paste an API key, "
                                            "choose the Claude Code backend to use your Claude subscription, "
                                            "or choose 'ollama' to use a free local model running on this PC.")
                self.open_settings()

    def _protect(self, win) -> None:
        if self.cfg.hide_from_capture and sys.platform == "win32":
            try:
                win.update_idletasks()
                hwnd = int(win.wm_frame(), 16)
                exclude_window_from_capture(hwnd)
            except Exception:
                log.exception("could not exclude window from capture")

    def _pump(self) -> None:
        try:
            while True:
                fn, args = self.q.get_nowait()
                fn(*args)
        except queue.Empty:
            pass
        self.root.after(50, self._pump)

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def add_message(self, who: str, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"{who}: ", "you" if who == "You" else "sky")
        self.log_box.insert("end", text.strip() + "\n\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    NO_PROJECT, NEW_PROJECT = "(no project)", "+ New project..."

    def _refresh_projects(self) -> None:
        from skyfall.projects import get_project, list_projects
        self._projects = list_projects()
        self.project_box["values"] = [self.NO_PROJECT] + [p.name for p in self._projects] + [self.NEW_PROJECT]
        active = get_project(self.cfg.active_project)
        self.project_var.set(active.name if active else self.NO_PROJECT)

    def _project_changed(self, _event=None) -> None:
        from skyfall.project_ui import new_project_dialog
        choice = self.project_var.get()
        if choice == self.NEW_PROJECT:
            slug = new_project_dialog(self)
            if slug:
                self.cfg.active_project = slug
        elif choice == self.NO_PROJECT:
            self.cfg.active_project = ""
        else:
            match = next((p for p in self._projects if p.name == choice), None)
            self.cfg.active_project = match.slug if match else ""
        self.cfg.save()
        self._refresh_projects()
        self.set_status(f"Project: {self.project_var.get()}")

    def open_project(self) -> None:
        from skyfall.project_ui import ProjectWindow
        if not self.cfg.active_project:
            self.set_status("Choose or create a project first.")
            return
        ProjectWindow(self, self.cfg.active_project)

    def _mode_changed(self, _event=None) -> None:
        label = self.mode_var.get()
        self.cfg.mode = next(k for k, v in MODE_LABELS.items() if v == label)
        self.cfg.save()
        self.set_status(f"Mode: {label}")

    # ------------------------------------------------------------ voice --
    def _start_hotkey(self) -> None:
        from skyfall.winkeys import GlobalHotkey
        try:
            self._hotkeys = GlobalHotkey(self.cfg.hotkey, lambda: self.q.put((self.toggle_talk, ())))
            self._hotkeys.start()
            if sys.platform == "win32" and not self._hotkeys.ok:
                self.set_status(f"The talk hotkey {self.cfg.hotkey} is taken by another app. Change it in Settings.")
        except ValueError as e:
            self.set_status(str(e))

    def toggle_talk(self) -> None:
        from skyfall.voice import resolve_engine
        self.speaker.stop()
        engine = resolve_engine(self.cfg.stt_engine)
        if engine == "voice-typing":
            self._toggle_voice_typing()
            return
        if self.recorder.recording:
            path = self.recorder.stop()
            self.mic_btn.configure(text="🎤 Talk", bg=ACCENT)
            if not path:
                self.set_status("Didn't hear anything.")
                return
            self.set_status("Transcribing on this PC...")
            threading.Thread(target=self._transcribe, args=(path,), daemon=True).start()
            return
        if engine == "off":
            self.set_status("Speech input is off (Settings). Type your request.")
            return
        if self.cfg.auto_stop_listening:
            self.recorder.on_silence = lambda: self.q.put((self._auto_stop, ()))
        else:
            self.recorder.on_silence = None
        try:
            self.recorder.start()
        except Exception as e:
            self.set_status(f"Microphone error: {e}")
            return
        self.mic_btn.configure(text="■ Done", bg="#c0392b")
        self.set_status("Listening... I'll stop when you pause (or press Ctrl+Space).")
        if engine == "whisper":
            threading.Thread(target=self._live_partial, daemon=True).start()

    def _auto_stop(self) -> None:
        if self.recorder.recording:
            self.toggle_talk()

    def _live_partial(self) -> None:
        """Show what Whisper hears while you talk (every ~1.5 s), so you can see it's on track."""
        from skyfall.voice import RATE, transcribe, write_wav
        tmp = data_dir() / "partial.wav"
        while self.recorder.recording:
            time.sleep(1.5)
            audio = self.recorder.snapshot()
            if not self.recorder.recording or len(audio) < RATE * 2:
                continue
            try:
                text = transcribe(write_wav(audio[-RATE * 2 * 20:], tmp), "whisper", self.cfg.effective_whisper_model())
            except Exception:
                return
            if text and self.recorder.recording:
                self.q.put((self.set_status, (f"Heard: {text[-140:]}",)))
        try:
            tmp.unlink()
        except OSError:
            pass

    def _toggle_voice_typing(self) -> None:
        """Windows' built-in voice typing (Win+H) dictates into Skyfall's text box."""
        if self._dictating:
            self._dictating = False
            self.mic_btn.configure(text="🎤 Talk", bg=ACCENT)
            try:
                import pyautogui
                pyautogui.press("esc")  # closes the voice typing panel
            except Exception:
                pass
            self.root.after(300, self.submit_text)
            return
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self.entry.focus_set()
        self._dictating = True
        self.mic_btn.configure(text="■ Send", bg="#c0392b")
        self.set_status("Speak now (Windows voice typing). Press Ctrl+Space or Send when done.")

        def open_panel():
            try:
                import pyautogui
                pyautogui.hotkey("win", "h")
            except Exception as e:
                self.set_status(f"Couldn't start Windows voice typing: {e}")
        self.root.after(250, open_panel)

    def _transcribe(self, path) -> None:
        from skyfall.voice import transcribe
        try:
            text = transcribe(path, self.cfg.stt_engine, self.cfg.effective_whisper_model())
        except Exception as e:
            self.q.put((self.set_status, (str(e),)))
            return
        finally:
            try:
                path.unlink()  # voice recordings are never kept
            except OSError:
                pass
        if not text:
            self.q.put((self.set_status, ("Couldn't make out any words. Try again or type it.",)))
            return
        self.q.put((self.handle_request, (text,)))

    # ----------------------------------------------------------- agent --
    def submit_text(self) -> None:
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self.handle_request(text)

    def handle_request(self, text: str) -> None:
        if text.strip().lower() in ("stop", "cancel", "never mind", "nevermind"):
            self.emergency_stop()
            return
        if self.busy:
            # Change direction mid-task: the agent picks this up before its next step.
            self.add_message("You", text)
            self.feedback.put(text)
            self.set_status("Got it. I'll adjust at the next step.")
            return
        self.add_message("You", text)
        self.stop.clear()
        while not self.feedback.empty():
            self.feedback.get_nowait()
        self.busy = True
        threading.Thread(target=self._run_agent, args=(text,), daemon=True).start()

    def _run_agent(self, text: str) -> None:
        bridge = TkBridge(self)
        try:
            actions = instant.parse(text) if self.cfg.mode != "guide" else None
            if actions:
                self._run_instant(actions, bridge)
                return
            result = run_backend(self.cfg, bridge, self.stop, self.history, text)
            self.history.append(f"{text} -> {str(result)[:120]}")
        except Exception as e:
            log.exception("agent crashed")
            bridge.say(f"Something went wrong: {type(e).__name__}: {e}")
        finally:
            from skyfall.privacy import clear_temp
            clear_temp()
            self.busy = False
            bridge.status("Ready.")

    def _run_instant(self, actions, bridge) -> None:
        from skyfall.executor import Executor
        from skyfall.screen import Screen
        ex = Executor(Screen(self.cfg.screenshot_max_width, self.cfg.monitor), self.stop)
        for name, inp in actions:
            if name == "open":
                if sys.platform == "win32":
                    os.startfile(inp["target"])  # per-user launch, same rights as Skyfall
                bridge.status(f"Opened {inp['target']}")
                continue
            if self.cfg.mode == "confirm" and not bridge.confirm(f"{name} {inp}"):
                return
            ex.run(name, inp)
        bridge.status("Done (instant command).")

    def emergency_stop(self) -> None:
        self.stop.set()
        self.speaker.stop()
        self.q.put((self.set_status, ("Stopped. Ready for the next request.",)))

    # ---------------------------------------------------------- windows --
    def open_draft(self, title: str, body: str) -> None:
        win = tk.Toplevel(self.root)
        win.title(f"Draft: {title}")
        win.configure(bg=BG)
        win.geometry("560x420")
        win.attributes("-topmost", True)
        txt = tk.Text(win, wrap="word", bg="#1b1e26", fg=FG, insertbackground=FG, font=("Segoe UI", 10),
                      relief="flat", padx=10, pady=8)
        txt.insert("1.0", body)
        txt.pack(fill="both", expand=True, padx=10, pady=10)
        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", padx=10, pady=(0, 10))

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(txt.get("1.0", "end-1c"))
            self.set_status("Draft copied to the clipboard.")

        def type_it():
            content = txt.get("1.0", "end-1c")
            win.withdraw()
            self.set_status("Click where the text should go. Typing in 4 seconds...")

            def later():
                time.sleep(4)
                from skyfall.executor import Executor
                from skyfall.screen import Screen
                Executor(Screen(), self.stop).type_text(content)
                self.q.put((self.set_status, ("Draft typed. Review it before sending.",)))
            threading.Thread(target=later, daemon=True).start()

        for label, cmd in (("Copy", copy), ("Type it for me", type_it), ("Close", win.destroy)):
            tk.Button(row, text=label, command=cmd, bg="#20232c", fg=FG, relief="flat",
                      font=("Segoe UI", 10), padx=10).pack(side="left", padx=(0, 6))
        self.root.after(200, lambda: self._protect(win))

    def show_pointer(self, x: int, y: int, label: str) -> None:
        r = 28
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        key = "#ff00ff"
        win.configure(bg=key)
        try:
            win.attributes("-transparentcolor", key)
        except tk.TclError:
            pass
        w, h = 360, 2 * r + 40
        win.geometry(f"{w}x{h}+{x - r - 4}+{y - r - 4}")
        c = tk.Canvas(win, width=w, height=h, bg=key, highlightthickness=0)
        c.pack()
        c.create_oval(4, 4, 4 + 2 * r, 4 + 2 * r, outline="#ff3b30", width=4)
        if label:
            c.create_text(2 * r + 14, r + 4, text=label, anchor="w", fill="#ff3b30", font=("Segoe UI Semibold", 12))
        self.root.after(200, lambda: self._protect(win))
        self.root.after(5000, win.destroy)

    def open_settings(self) -> None:
        from skyfall.settings_dialog import SettingsDialog
        SettingsDialog(self.root, self.cfg, on_save=self._settings_saved, protect=self._protect)

    def _settings_saved(self) -> None:
        self.mode_var.set(MODE_LABELS[self.cfg.mode])
        self.root.attributes("-topmost", self.cfg.always_on_top)
        self.set_status("Settings saved.")

    def quit(self) -> None:
        self.stop.set()
        self.speaker.stop()
        if self.recorder.recording:
            self.recorder.stop()
        self.kill.stop()
        from skyfall.privacy import clear_temp
        clear_temp()
        if self._hotkeys:
            self._hotkeys.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def selftest(out_path: str) -> int:
    """Used by the build pipeline: import every runtime dependency inside the frozen exe."""
    results = []
    for mod in ("anthropic", "mss", "PIL.Image", "pyautogui", "pyperclip", "sounddevice", "comtypes.client", "tkinter", "skyfall.agent_api", "skyfall.agent_cli",
                "skyfall.agent_ollama", "skyfall.winkeys",
                "skyfall.submittal", "skyfall.project_ui", "pypdf", "reportlab.pdfgen.canvas"):
        try:
            __import__(mod)
            results.append(f"ok {mod}")
        except Exception as e:
            results.append(f"FAIL {mod}: {type(e).__name__}: {e}")
    if sys.platform == "win32":
        try:
            from skyfall.uia import UIA
            results.append("ok ui-automation" if UIA().available else "FAIL ui-automation: unavailable")
        except Exception as e:
            results.append(f"FAIL ui-automation: {type(e).__name__}: {e}")
    from skyfall.voice import whisper_available
    if whisper_available():
        try:
            import faster_whisper  # noqa: F401
            import ctranslate2  # noqa: F401
            results.append("ok faster_whisper")
        except Exception as e:
            results.append(f"FAIL faster_whisper: {type(e).__name__}: {e}")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(results) + "\n")
    return 1 if any(r.startswith("FAIL") for r in results) else 0


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        raise SystemExit(selftest(sys.argv[2]))
    setup_logging()
    from skyfall.privileges import ensure_not_admin
    rights = ensure_not_admin()
    if rights == "relaunched":
        log.info("started a Basic User copy of Skyfall; this elevated copy exits")
        return
    enable_dpi_awareness()
    log.info("Skyfall %s starting, data folder %s, rights=%s", __version__, data_dir(), rights)
    app = SkyfallApp()
    if rights == "elevated":
        app.set_status("Warning: running as administrator and could not drop rights. "
                       "Close Skyfall and start it from a normal (non-admin) Explorer window.")
    app.run()


if __name__ == "__main__":
    main()
