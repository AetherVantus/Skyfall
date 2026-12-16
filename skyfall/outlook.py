"""Save attachments from the emails selected in classic Outlook into a project.

Uses Outlook's own COM automation as the current user (no admin). Outlook must be open.
The new Outlook for Windows and webmail have no such interface: save attachments into the
project folder instead (Project window > Open folder), or ask Skyfall to do it on screen.
"""
from __future__ import annotations

import logging
import sys
import tempfile
from pathlib import Path

log = logging.getLogger("skyfall.outlook")
KEEP = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".dwg", ".dxf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".txt", ".zip"}


class OutlookUnavailable(RuntimeError):
    pass


def selected_attachments(dest_project) -> list[Path]:
    if sys.platform != "win32":
        raise OutlookUnavailable("Outlook import works on Windows only.")
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        app = comtypes.client.GetActiveObject("Outlook.Application", dynamic=True)
    except Exception:
        raise OutlookUnavailable("Classic Outlook isn't open. Open it, select the email(s), and try again. "
                                 "(New Outlook and webmail: save the attachments into the project folder instead.)")
    explorer = app.ActiveExplorer()
    if explorer is None:
        raise OutlookUnavailable("Open an Outlook mail window and select the email(s) first.")
    selection = explorer.Selection
    saved: list[Path] = []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(1, selection.Count + 1):
            item = selection.Item(i)
            try:
                atts = item.Attachments
            except Exception:
                continue
            for j in range(1, atts.Count + 1):
                att = atts.Item(j)
                name = str(att.FileName or "")
                if Path(name).suffix.lower() not in KEEP:
                    continue  # skips inline signature images and unknown types
                target = Path(tmp) / name
                att.SaveAsFile(str(target))
                saved.extend(dest_project.add_files([target]))
    if not saved:
        raise OutlookUnavailable("The selected email(s) have no document attachments.")
    return saved
