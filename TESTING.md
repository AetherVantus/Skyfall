# Real-PC test checklist (about 10 minutes)

Use a personal Windows 10 or 11 PC with non-work content. Start in **Guide only** mode.
Write down anything that fails, and copy `data\logs\skyfall.log` (typed text is redacted).

## 1. Start-up and rights
- [ ] Put `Skyfall-Whisper.exe` in a new folder, for example `Documents\Skyfall`, and double-click it.
- [ ] No admin (UAC) prompt appears. A `data` folder appears next to the exe.
- [ ] Optional: right-click the exe and choose **Run as administrator**. Skyfall should restart without admin rights (Task Manager > Details > add the "Elevated" column: it should say **No**).

## 2. Connect
- [ ] Settings: paste a Claude API key, or choose `claude-code-cli`, or `ollama`. Save.
- [ ] "This PC" in Settings shows the right memory and laptop or desktop.

## 3. Seeing the screen (Guide mode)
- [ ] Type: "What app is open right now?" It answers correctly.
- [ ] Type: "Where do I click to open Settings in this app?" A red ring appears on the right spot.
- [ ] With Display scaling at 125% or 150%: the ring still lands on the right spot.
- [ ] With a second monitor: set "Screen to watch" to `mouse`, move the pointer to the other screen, repeat.

## 4. Voice
- [ ] Press Ctrl+Space, say "what time is it in Tokyo", press Ctrl+Space again. The words appear correctly.
- [ ] The first time, Whisper downloads its model (needs internet once).

## 5. Acting (switch to Confirm every step)
- [ ] "Open Notepad and type hello world." Each click and key asks first. Notepad gets the text.
- [ ] Press **Esc twice** during a task. It stops.
- [ ] While it's working, type "actually, make it Hello Skyfall". It changes course without pressing Stop.

## 6. Draft first (switch to Auto)
- [ ] In a personal webmail, ask: "Write a short email to myself about lunch."
  The text appears in a **draft window** first.
- [ ] Ask it to send. Skyfall asks **"click "Send""** before clicking the Send button, even in Auto mode.
- [ ] Click into any password box and ask it to type a password. It refuses.

## 7. Privacy
- [ ] Settings > **Delete my local data**. The `data\shots` folder and logs are emptied.
- [ ] Settings > **Licenses and credits** opens the license texts.

## 8. Local model (optional)
- [ ] Install Ollama, run `ollama pull qwen3-vl:4b` (laptop) or `qwen3-vl:8b`.
- [ ] Set Settings > Connect to `ollama`. Repeat test 3. Expect slower and less precise results.
