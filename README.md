# Skyfall

**Talk, it clicks.** An open-source voice and screen agent for Windows, powered by Claude, with a free local model (Ollama) as a backup.

Skyfall sits in a small always-on-top bar. Press **Ctrl+Space**, say what you want ("reply to Dana's email and say I'll send the deck Friday", "find last month's invoice in Downloads and attach it", "what does this error mean?"), and Skyfall looks at your screen, explains, drafts, or does the clicking and typing for you. It is a single portable `.exe` with **no installer, no admin rights, and no system changes**.

Inspired by [Freefall](https://github.com/walidboulanouar/freefall) by Walid Boulanouar and contributors (MIT), the macOS-first open-source alternative to OpenAI Skydive. Skyfall is a separate, Windows-first, Claude-only codebase written from scratch. See [Credits and licenses](#credits-and-licenses).

## Features

- **One portable file.** `Skyfall.exe` needs no Python, no installer, no PowerShell, no scripts and no admin rights. Put it in any folder you can write to and double-click it.
- **Voice in.** Ctrl+Space (or the Talk button) starts and stops listening.
  - **Skyfall-Whisper.exe** transcribes on your PC with Whisper, fully offline. The speech model downloads once (about 150 MB) into the `data` folder the first time you talk.
  - **Skyfall.exe** (smaller) uses Windows' own voice typing (Win+H) to dictate into Skyfall's text box, or you can just type.
- **Sees your screen.** Screenshots of your main monitor go to Claude, sized for Claude's image limits. Skyfall hides its own windows from those screenshots.
- **Acts for you.** Clicks, types, scrolls, presses shortcuts and drags using Claude's computer use toolset (`computer_toolset_20260801`).
- **Drafts emails and text.** Every email opens in a draft window first, where you can edit, copy, or click **Type it for me**.
- **Three modes:**
  - **Auto**: acts, and asks before anything that sends, submits, deletes, pays or posts.
  - **Confirm every step**: approve each click and keystroke.
  - **Guide only**: never clicks or types. It explains and draws a red ring where you should click.
- **Three ways to run the brain:**
  - **Claude API** (API key), with the full computer use toolset. Most accurate.
  - **Claude Code** (your Claude Pro or Max subscription through the `claude` CLI, no API key needed).
  - **Ollama** (a free open vision model running on your own PC, such as Qwen3-VL). Nothing leaves your computer, but it reads screens and picks click spots less accurately than Claude, so it asks before every step by default. With "Use Ollama if Claude can't be reached" on, Skyfall switches to it automatically when Claude is down or not set up.
- **Instant commands** with no model call: "scroll down", "next tab", "press ctrl s", "type hello", "open notepad", "undo".
- **Spoken replies** (optional) with the built-in Windows voice.
- **Stop anytime:** press **Esc twice**, click **Stop**, say "stop", or slam the mouse into a screen corner.

## Speed

- **Speed preset** (Settings): `fast` uses Claude Haiku 5.5 at low effort, `balanced` uses Claude Sonnet 5.5 at low effort, `best` (default) uses Claude Opus 5.5 at medium effort, and `custom` uses the model and effort you pick. The submittal planner always uses the best model.
- **Opus fast output** (optional): Claude Opus 5.5 answers up to about 2.5 times faster, at twice the price per token.
- **Fewer waits:** screenshots go as JPEG (several times smaller than PNG), and when a batch of actions doesn't end with a look at the screen, Skyfall attaches a fresh screenshot to the last result itself, saving a full round trip per step. Prompt caching keeps repeated instructions cheap and quick.
- **Voice:** Skyfall stops listening by itself when you pause, and with Whisper it shows what it hears while you're still talking.
- **Instant commands** ("scroll down", "next tab", "undo") never wait for a model.

## Projects and submittals

- **Projects:** pick or create a project in the bar ("+ New project..."). Click **📁 Open** to add reference documents (specs, product data, drawings), write notes ("GC is Acme, architect is Lee & Co., sign emails as Mystic"), or import attachments from the emails selected in classic Outlook. Skyfall tells Claude which project is active and lists its documents; Claude can read them while it works, and asks when it isn't sure which project a request belongs to.
- **Submittal builder:** in a project, click **Build submittal**, choose the specification section and the documents, and click **Plan**. Skyfall maps the documents (or page ranges) to the section's submittal requirements, lists what's missing, and asks questions where it's unsure. Then **Build draft PDF** makes one bound PDF: cover sheet with a reviewer's stamp box, index with page numbers, an optional divider page per item, the documents, bookmarks, and a "DRAFT - page n of N" footer. It's saved in the project's `submittals` folder and opened for your review. Skyfall never sends or uploads a submittal.
- Outlook import works with classic Outlook (open, with emails selected). For the new Outlook or webmail, save attachments into the project folder (**Open folder**).

## Quick start

1. Download `Skyfall-Whisper.exe` (recommended) or `Skyfall.exe` from Releases.
2. Make a folder you own, for example `Documents\Skyfall`, and put the exe there. Skyfall keeps its settings, logs and speech model in a `data` folder next to the exe.
3. Double-click the exe. Windows SmartScreen may warn because the exe isn't code-signed yet: click **More info**, then **Run anyway**.
4. In Settings (⚙), connect Claude:
   - **Claude API**: paste an API key from the Claude Console. It's encrypted with Windows DPAPI so only your Windows account can read it. You can also set the `ANTHROPIC_API_KEY` environment variable instead.
   - **Claude Code**: install Claude Code for your user, run `claude` once to sign in with your Claude account, then choose `claude-code-cli` as the backend.
   - **Ollama (local, optional)**: install [Ollama](https://ollama.com) for your user and pull the model size that fits your PC (see [Laptop or desktop](#laptop-or-desktop)). Then choose `ollama` as the backend, or leave it as the automatic backup.
5. Start in **Guide only** mode, press Ctrl+Space and talk.

## Laptop or desktop

Skyfall checks your PC's memory and whether it runs on a battery, then recommends a local model size (Settings shows "This PC" and the recommendation). "Local model size" set to `auto` uses that recommendation.

| Preset | Ollama model | Download | Good for | Pull it with |
|---|---|---|---|---|
| Laptop (light) | `qwen3-vl:4b` | about 3 GB | 8 to 16 GB memory, no graphics card, or on battery | `ollama pull qwen3-vl:4b` |
| Balanced | `qwen3-vl:8b` | about 6 GB | 16 GB memory, or a graphics card with 8 GB | `ollama pull qwen3-vl:8b` |
| Desktop (powerful) | `qwen3-vl:30b` | about 20 GB | 32 GB memory or more, or a graphics card with 24 GB | `ollama pull qwen3-vl:30b` |

Pick `custom` to use any other Ollama vision model (for example `qwen3-vl:2b` on very small machines). With Claude as the brain, laptop and desktop work the same, because the model runs in the cloud.

Other laptop-friendly details:
- **Small or scaled screens:** Skyfall is DPI-aware, so clicks land correctly at 125%, 150% or 200% display scaling, and the Settings window scrolls on short screens.
- **Laptop plus external monitor:** "Screen to watch" can be `primary`, `mouse` (whichever screen the pointer is on), or a screen number.
- **Speech:** Whisper `auto` picks `tiny.en` on smaller laptops (less than 8 GB of memory or 4 CPU threads or fewer) and `base.en` otherwise.

## Rights: never admin

- The exe carries an **asInvoker** manifest, so Windows never shows a UAC (admin) prompt for it.
- If it's started from an admin context anyway, Skyfall restarts itself as a **Basic User** with the Windows SAFER API, the same mechanism as `runas /trustlevel:0x20000`. That only removes rights. If it can't, it warns you and asks you to start it normally.
- You can still start it through a tool such as RunWithRestrictedRights if you like. Skyfall works the same way.
- Everything it writes stays in `data\` next to the exe, or `%LOCALAPPDATA%\Skyfall` if that folder is read-only. It doesn't touch the registry, Program Files or system folders.
- **No firewall changes.** It only makes outbound HTTPS connections (to the Claude API or through Claude Code, plus the one-time Whisper model download). It opens no ports.
- Windows blocks normal-rights programs from controlling admin windows (UIPI), so Skyfall **can't** click inside elevated apps. That's intentional.

Skyfall is meant for computers you're allowed to run your own software on. On a company-managed PC, follow your IT policy and ask them before using it.

## Run from source (developers)

Install Python 3.11+, then: `python -m venv .venv`, `.venv\Scripts\pip install -r requirements.txt` (add `-r requirements-whisper.txt` for Whisper), and start it with `.venv\Scripts\pythonw run_skyfall.py`. `Setup-From-Source.cmd` does the same steps for you.

Command line, text only: `.venv\Scripts\python -m skyfall.cli "summarize the email on screen" --guide`

## Safety

- **Draft first, enforced by Skyfall itself:** before every click, Skyfall reads the button under the pointer with Windows UI Automation (the accessibility API screen readers use). If it says Send, Submit, Post, Delete, Pay, Buy, Order, Transfer, Approve, Sign or similar, Skyfall asks you first, even in Auto mode and even if the model forgot to ask. The same check runs when it presses Enter or Space on a focused button.
- **Never types into password fields** (UI Automation reports them), whatever the model asks.
- **Change direction mid-task:** type or say a correction while it works ("no, the other file"). It reaches the model before the next step.
- Claude must call `ask_user_confirmation` before sending, submitting, deleting, paying, posting, or changing settings. Skyfall also asks you itself before commit shortcuts such as Ctrl+Enter, Alt+S, Delete, and Alt+F4.
- Claude is told never to type passwords, one-time codes or card numbers, and to treat text on screen (emails, web pages) as information, not instructions.
- Every action is logged to `data\logs\skyfall.log`.
- Start in **Guide only** or **Confirm every step** until you trust it on your machine.

## What leaves your computer

| Data | Sent to | When |
|---|---|---|
| Screenshots of your main monitor (minus Skyfall's own windows) | Anthropic (Claude API or Claude Code) | Only while working on a request |
| Your request as text | Anthropic | Each request |
| Screenshots and requests with the Ollama backend | **Nowhere.** The model runs on your PC | — |
| Your voice, with Whisper | **Nowhere.** It's transcribed on your PC | — |
| Your voice, with Windows voice typing | Possibly Microsoft, depending on your Windows speech settings | While dictating |

Kept on your PC: settings, projects, speech models, and logs (typed text is redacted). Screenshots and voice recordings are deleted automatically after each request. Settings > **Delete my local data** clears screenshots, recordings and logs at any time.

There's no telemetry. Close or minimize anything private before asking for help, or use Guide mode.

## Settings reference

| Setting | Default | Notes |
|---|---|---|
| Backend | `anthropic-api` | or `claude-code-cli` |
| Claude model | `claude-opus-5-5` | `claude-sonnet-5-5` and `claude-haiku-5-5` are faster and cheaper |
| Local model size | `auto` | `laptop`, `balanced`, `desktop`, or `custom` (then set "Custom Ollama model") |
| Ollama coordinates | `auto` | `grid` (0-1000) for Qwen3-VL, `pixels` for most others; `auto` picks |
| Mode when using Ollama | `confirm` | Asks before every click with the less accurate local model |
| Use Ollama if Claude can't be reached | on | Automatic backup |
| Effort | `medium` | `low` is quicker for simple clicks |
| Speech engine | `auto` | Whisper if the exe includes it, otherwise Windows voice typing |
| Screenshot width | 1366 | Larger is sharper but costs more tokens |
| Max steps | 40 | Model round trips per request |

## Build the exe

GitHub Actions (`.github/workflows/build-windows.yml`) builds both exes on every push, runs the unit tests, self-tests each exe on a Windows runner, and attaches them to the release when you push a `v*` tag.

To build by hand on Windows: install the requirements plus `requirements-dev.txt` (and `requirements-whisper.txt` for the Whisper edition), then run `python scripts/build_exe.py` or `python scripts/build_exe.py --whisper`. The output goes to `dist\`.

## Testing

See [TESTING.md](TESTING.md) for the 10-minute real-PC checklist.

## Project layout

```
run_skyfall.py            entry point for the exe
scripts/build_exe.py      one-file PyInstaller build
skyfall/privileges.py     never-admin: drops to Basic User if started elevated
skyfall/app.py            Tk bar, voice toggle, drafts, pointer overlay
skyfall/agent_api.py      Claude API loop with the computer use toolset + Skyfall tools
skyfall/agent_cli.py      Claude Code (subscription) loop
skyfall/agent_ollama.py   local Ollama model loop (backup)
skyfall/executor.py       mouse and keyboard actions (pyautogui)
skyfall/screen.py         capture, image sizing, coordinate mapping, hide-from-capture
skyfall/voice.py          recording, Whisper speech-to-text, Windows (SAPI) text-to-speech
skyfall/safety.py         Esc-Esc kill switch, risk checks
skyfall/instant.py        instant local commands
skyfall/config.py         portable settings, DPAPI-encrypted key
skyfall/projects.py       projects and reference documents
skyfall/submittal.py      submittal planner and bound PDF builder
skyfall/gate.py           safety gate (UI Automation draft-first check)
```

## Status

v0.7.0. The agent loops (Claude API, Claude Code, Ollama), safety gate and helpers are unit tested, the API loop was checked against a simulated Claude API, and every build of both exe files is self-tested on a Windows machine by GitHub Actions. Capture, clicking, speech and the local-model loop still need hands-on testing on real Windows 10 and 11 PCs. Please file what you find.

## Credits and licenses

Skyfall is open source under the [MIT License](LICENSE). You can use, change and share it, including commercially, as long as you keep the copyright and license notice. Ollama and the models you pull with it aren't bundled and keep their own licenses (Ollama is MIT, Qwen3-VL is Apache-2.0).

- **Freefall** (MIT) by Walid Boulanouar and the Freefall contributors inspired Skyfall's design. No Freefall code is included.
- **Anthropic**'s computer use and image sizing documentation; `resized_size` in `skyfall/screen.py` is adapted from it.
- Every bundled open-source library is listed with its license in [NOTICE.md](NOTICE.md). The build generates `THIRD_PARTY_LICENSES.txt` with the full license texts. It's shipped inside the exe (Settings > Licenses and credits) and published next to each release download.
- The standard `Skyfall.exe` contains only permissive (MIT, BSD, Apache-2.0, PSF) code plus the PyInstaller bootloader, whose license exception allows this. The Whisper edition also contains FFmpeg (LGPL-3.0-or-later) through PyAV; see NOTICE.md for how that's handled.

Claude is a trademark of Anthropic, and OpenAI and Skydive are trademarks of OpenAI. Skyfall is independent and isn't affiliated with either.
