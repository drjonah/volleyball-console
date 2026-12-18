"""The browser cannot supply a filesystem path. Ask the desktop user directly."""

import subprocess
import sys
from pathlib import Path

from .library import SourceError

MAC_PICKER = """
try
    return POSIX path of (choose file with prompt "Select a volleyball recording")
on error number -128
    return ""
end try
"""
TK_PICKER = """
import tkinter as tk
from tkinter.filedialog import askopenfilename
root = tk.Tk()
root.withdraw()
print(askopenfilename(title='Select a volleyball recording'))
"""


def pick_recording() -> Path | None:
    command = (["osascript", "-e", MAC_PICKER] if sys.platform == "darwin"
               else [sys.executable, "-c", TK_PICKER])
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        raise SourceError(
            "Could not open the desktop picker. Run the console on your Mac or "
            "restart with --import followed by the recording path."
        ) from None
    filename = result.stdout.removesuffix("\n")
    return Path(filename) if filename else None
