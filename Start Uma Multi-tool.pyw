"""Double-click to start the Uma Multi-tool. (Windows opens .pyw files with Python and without a console window.)"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.join(HERE, 'app', 'Uma Multi-tool.pyw')


def problem(text):
    import tkinter as tk
    from tkinter import messagebox
    r = tk.Tk(); r.withdraw(); messagebox.showerror('Uma Multi-tool', text); r.destroy()


if not os.path.exists(MAIN):
    problem('The "app" folder is missing.\n\nIf this came as a zip file, extract all of it first (right-click, Extract All).')
else:
    # Python 3.14 as in the set up guide, else the Python that opened this file
    best = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Python', 'pythoncore-3.14-64', 'pythonw.exe')
    here = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    try: subprocess.Popen([next((p for p in (best, here) if os.path.exists(p)), sys.executable), '-I', '-B', MAIN])
    except OSError as e: problem(f'Python could not start the app: {e.strerror}')
