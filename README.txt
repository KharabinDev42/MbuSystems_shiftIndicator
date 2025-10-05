MbuSystems – Shift Indicator (Caps Lock Overlay)
================================================

What is it?
-----------
Tiny Windows tray app. Shows a clean transparent overlay ONLY when Caps Lock is ON.
No taskbar button. Tray icon menu controls everything.

Files (this repo)
-----------------
MbuSystemsShift_Indicator.py   -> main app (run this)
MajLockOverlay.ico             -> app icon (multi-size)
MajLockOverlay.spec            -> PyInstaller spec
pyinstallercomands.txt         -> build notes/commands
M

Run (dev)
---------
python MbuSystemsShift_Indicator.py

Requirements
------------
pip install PyQt6
# Optional for clean Startup shortcut:
pip install pywin32

Build EXE (portable)
--------------------
# Use your spec:
pyinstaller MajLockOverlay.spec

# Or raw command:
pyinstaller --onefile --noconsole --icon MajLockOverlay.ico --name MajLockOverlay MbuSystemsShift_Indicator.py

Output: dist\MajLockOverlay.exe

Tray Menu
---------
• Opacity / Size
• Click-through (overlay ignores mouse)
• Launch at Startup (creates .lnk if pywin32 is installed, else .bat fallback)
• About / Quit

Behavior
--------
• Overlay appears only when CAPS is ON
• Always on top, draggable when visible
• Remembers position, opacity, size, click-through (per user)

License
-------
MIT
