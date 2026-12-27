"""Small Windows request window. Hide it before examining the user's desktop."""
from __future__ import annotations


def run(engine, name):
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(name)
    root.attributes("-topmost", True)
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=16)
    panel.pack()
    ttk.Label(panel, text="What would you like to do?", font=("Segoe UI", 12)).pack(anchor="w")
    entry = ttk.Entry(panel, width=55, font=("Segoe UI", 11))
    entry.pack(pady=10)
    status = tk.StringVar(value="Try open Notepad or open Calculator. Press Esc twice to stop.")
    ttk.Label(panel, textvariable=status, wraplength=440).pack(anchor="w")

    def submit(event=None):
        request = entry.get().strip()
        if not request:
            return
        root.withdraw()
        root.update_idletasks()
        try:
            result = engine.run(request)
            status.set(result.message or ("Done" if result.ok else "Stopped"))
            if result.ok:
                entry.delete(0, tk.END)
        except Exception as exc:
            status.set(str(exc))
        finally:
            root.deiconify()
            entry.focus_force()

    ttk.Button(panel, text="Run", command=submit).pack(anchor="e", pady=(10, 0))
    entry.bind("<Return>", submit)
    entry.focus_force()
    root.mainloop()
    if engine.planner:
        engine.planner.close()
    return 0
