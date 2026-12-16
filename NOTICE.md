# Notices and credits

Skyfall is free and open-source software under the MIT License (see `LICENSE`).
Source code: https://github.com/AetherVantus/skyfall

## Credits

- **Freefall** by Walid Boulanouar and the Freefall contributors (MIT License),
  https://github.com/walidboulanouar/freefall. Freefall, the open-source voice and screen agent for
  macOS, inspired Skyfall's design: talk-to-act flow, a safety gate that asks before risky steps,
  Esc pressed twice to stop, guide/confirm modes, and instant local commands. Skyfall is a separate
  Windows codebase written from scratch; it contains no Freefall source code.
- **Anthropic** documentation for the Claude computer use toolset and image sizing. The
  `resized_size` function in `skyfall/screen.py` is adapted from the example in Anthropic's
  "Image coordinates and resizing" guide.
- Everyone behind the open-source libraries listed below.

## Third-party software in the exe

Full license texts are in `THIRD_PARTY_LICENSES.txt`, generated at build time and shipped inside the
exe (Settings > Licenses) and next to each release download.

| Component | License | Used for |
|---|---|---|
| Python (CPython) | PSF License | runtime |
| Tcl/Tk (tkinter) | BSD-style (Tcl/Tk license) | user interface |
| anthropic (Anthropic Python SDK) | Apache-2.0 | Claude API |
| httpx2, httpcore2, idna, anyio, h11, sniffio, jiter, pydantic, distro, truststore | BSD-3-Clause / MIT / Apache-2.0 | SDK dependencies |
| mss | MIT | screen capture |
| Pillow | MIT-CMU (HPND) | image processing |
| PyAutoGUI, PyScreeze, PyTweening, PyMsgBox, PyGetWindow, PyRect | BSD-3-Clause / MIT | mouse and keyboard input |
| pyperclip | BSD-3-Clause | clipboard |
| sounddevice + PortAudio | MIT | microphone |
| comtypes | MIT | Windows voice (SAPI), UI Automation, Outlook import |
| pypdf | BSD-3-Clause | reading and assembling PDFs |
| ReportLab | BSD-3-Clause | cover, index and divider pages |
| PyInstaller bootloader | GPL-2.0 with bootloader exception | packaging the exe (the exception allows distributing any program) |

Whisper edition only:

| Component | License | Used for |
|---|---|---|
| faster-whisper | MIT | offline speech-to-text |
| CTranslate2 | MIT | Whisper inference |
| ONNX Runtime | MIT | voice activity detection |
| tokenizers, huggingface_hub | Apache-2.0 | model loading |
| PyAV | BSD-3-Clause | audio decoding |
| FFmpeg (bundled inside PyAV) | LGPL-3.0-or-later | audio decoding |
| tqdm | MPL-2.0 AND MIT | progress output |
| numpy | BSD-3-Clause (and others) | arrays |
| Whisper model weights (downloaded at first use, not bundled) | MIT (OpenAI Whisper, converted by Systran) | speech recognition |

### LGPL components

The Whisper edition includes FFmpeg (LGPL-3.0-or-later) through PyAV. FFmpeg's source is available
at https://ffmpeg.org and PyAV's at https://github.com/PyAV-Org/PyAV. Skyfall's complete source and
build scripts are public, so you can rebuild the exe with a modified FFmpeg or PyAV
(`python scripts/build_exe.py --whisper`). The standard edition (`Skyfall.exe`) contains no
LGPL or GPL code apart from the PyInstaller bootloader, which is covered by its exception.

Skyfall deliberately does not bundle MouseInfo (GPL-3.0), an optional PyAutoGUI add-on it doesn't use.

## Not bundled

Ollama (MIT) and any model you download with it (for example Qwen3-VL, Apache-2.0) are installed
separately by you and keep their own licenses. Skyfall only talks to Ollama over its local HTTP API.

## Trademarks

Claude is a trademark of Anthropic. OpenAI and Skydive are trademarks of OpenAI. Windows is a
trademark of Microsoft. Skyfall is an independent project and isn't affiliated with or endorsed by
any of them; the names are used only to describe compatibility and purpose.
