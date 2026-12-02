"""Keep Qt and Shiboken DLL directories available in frozen Windows builds."""

import os
import sys

if sys.platform == "win32" and getattr(sys, "frozen", False):
    bundle_root = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    dll_directories = [
        os.path.join(bundle_root, "PySide6"),
        os.path.join(bundle_root, "shiboken6"),
        bundle_root,
    ]
    # Keep handles alive for the process lifetime; otherwise Windows can remove
    # the directories from the DLL search list before QtCore is imported.
    _dll_directory_handles = [
        os.add_dll_directory(path) for path in dll_directories if os.path.isdir(path)
    ]
    os.environ["PATH"] = os.pathsep.join(dll_directories + [os.environ.get("PATH", "")])
