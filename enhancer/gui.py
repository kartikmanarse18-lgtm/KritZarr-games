#!/usr/bin/env python3
"""Desktop window for the Fast mode enhancer (this is what the Windows .exe runs).
Run directly with: python gui.py
"""
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

import auto


class Out:
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s.strip():
            self.q.put(s.rstrip())
        return len(s)

    def flush(self):
        pass


def main():
    q = queue.Queue()
    root = tk.Tk()
    root.title("Dialogue Enhancer")
    root.geometry("640x460")

    path = tk.StringVar()
    strength = tk.IntVar(value=30)

    top = ttk.Frame(root, padding=10)
    top.pack(fill="x")
    ttk.Entry(top, textvariable=path).pack(side="left", fill="x", expand=True)
    ttk.Button(top, text="Choose video...",
               command=lambda: path.set(filedialog.askopenfilename(
                   filetypes=[("Video/audio", "*.mp4 *.mkv *.avi *.mov *.mp3 *.wav *.m4a"),
                              ("All files", "*.*")]) or path.get())).pack(side="left", padx=6)

    mid = ttk.Frame(root, padding=(10, 0))
    mid.pack(fill="x")
    ttk.Label(mid, text="Noise removal strength").pack(side="left")
    ttk.Scale(mid, from_=5, to=100, variable=strength, orient="horizontal",
              length=220).pack(side="left", padx=8)
    start = ttk.Button(mid, text="Enhance")
    start.pack(side="right")

    log = scrolledtext.ScrolledText(root, height=18, state="disabled")
    log.pack(fill="both", expand=True, padx=10, pady=10)

    def work(video):
        old = sys.stdout
        sys.stdout = Out(q)
        try:
            auto.MODE = "fast"
            auto.NR_DB = int(strength.get())
            auto.main(video)
        except SystemExit as e:
            q.put(f"Stopped: {e}")
        except Exception as e:
            q.put(f"Error: {e}")
        finally:
            sys.stdout = old
            q.put("__done__")

    def go():
        if not path.get():
            messagebox.showinfo("Dialogue Enhancer", "Choose a video first.")
            return
        start.state(["disabled"])
        threading.Thread(target=work, args=(path.get(),), daemon=True).start()

    start.configure(command=go)

    def poll():
        while not q.empty():
            line = q.get()
            if line == "__done__":
                start.state(["!disabled"])
                continue
            log.configure(state="normal")
            log.insert("end", line + "\n")
            log.see("end")
            log.configure(state="disabled")
        root.after(300, poll)

    poll()
    root.mainloop()


if __name__ == "__main__":
    main()
