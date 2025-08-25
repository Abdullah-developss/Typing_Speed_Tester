#!/usr/bin/env python3
"""
Typing Speed Tester (Tkinter, Windows, Python 3.12)
--------------------------------------------------
- Two modes: Time Test (15/30/60/120s) and Passage Test (finish the quote).
- Text sources: Built-in quotes (public-domain style). Time mode can also generate from
  letters or common words (difficulty).
- Metrics: WPM (5 chars), raw CPM, raw WPM, accuracy %, errors (char mismatches), net WPM.
- Rules: punctuation and whitespace must match exactly; backspace allowed; errors marked but you can continue.
- UI: per-character highlighting (green correct, red underline wrong, yellow current),
  Start / Pause / Restart, live stats, toggles for Sounds & Visual FX.
- High-DPI scaling for Windows.
- Results are saved to CSV on the user's Desktop: typing_test_results.csv
- History view shows saved runs in-app.
- Hotkeys: Esc=Reset, Ctrl+P=Pause/Resume, Ctrl+H=History, Space=Start when not running.
- Self-contained single file.
"""

import csv
import ctypes
import datetime as dt
import os
import random
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox

# Windows-only sounds (safe no-op elsewhere)
try:
    import winsound
    HAVE_WINSOUND = True
except Exception:
    HAVE_WINSOUND = False

APP_NAME = "Typing Speed Tester"
VERSION = "1.0.0"

# --------------------------- High DPI awareness (Windows) ---------------------------
def enable_high_dpi():
    try:
        if sys.platform.startswith("win"):
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Per-monitor DPI aware
    except Exception:
        # Fallback to Tk scaling
        try:
            root = tk._default_root  # type: ignore
            if root:
                root.tk.call("tk", "scaling", 1.25)
        except Exception:
            pass

# --------------------------- Data / Text Sources ---------------------------

QUOTES = [
    "The secret of getting ahead is getting started.",
    "Well done is better than well said.",
    "It always seems impossible until it is done.",
    "Simplicity is the ultimate sophistication.",
    "What we think, we become.",
    "Action is the foundational key to all success.",
    "Everything you can imagine is real.",
    "You miss one hundred percent of the shots you never take.",
    "If you tell the truth, you don't have to remember anything.",
    "The best way out is always through.",
    "The only limit to our realization of tomorrow is our doubts of today.",
    "If I have seen further it is by standing on the shoulders of giants.",
    "Not everything that can be counted counts, and not everything that counts can be counted.",
    "The journey of a thousand miles begins with one step.",
    "In the middle of difficulty lies opportunity.",
    "Opportunities don't happen, you create them.",
    "Do what you can, with what you have, where you are.",
    "Whether you think you can, or you think you can't—you're right.",
    "Knowledge speaks, but wisdom listens.",
    "Life is really simple, but we insist on making it complicated."
]

COMMON_WORDS = [
    # A compact list of very common English words
    "the","be","to","of","and","a","in","that","have","I",
    "it","for","not","on","with","he","as","you","do","at",
    "this","but","his","by","from","they","we","say","her","she",
    "or","an","will","my","one","all","would","there","their","what",
    "so","up","out","if","about","who","get","which","go","me",
    "when","make","can","like","time","no","just","him","know","take",
    "people","into","year","your","good","some","could","them","see","other",
    "than","then","now","look","only","come","its","over","think","also",
    "back","after","use","two","how","our","work","first","well","way",
    "even","new","want","because","any","these","give","day","most","us"
]

LETTERS = "abcdefghijklmnopqrstuvwxyz"

def generate_letters_stream(n_chars: int) -> str:
    return "".join(random.choice(LETTERS) for _ in range(n_chars))

def generate_common_words_stream(min_chars: int) -> str:
    words = []
    total = 0
    while total < min_chars:
        w = random.choice(COMMON_WORDS)
        words.append(w)
        total += len(w) + 1  # include space
    return " ".join(words)

# --------------------------- Metrics ---------------------------

def compute_metrics(target: str, typed: str, keystrokes: int, seconds: float) -> dict:
    seconds = max(seconds, 1e-6)
    minutes = seconds / 60.0

    # Count matches and mismatches positionally
    correct = 0
    mismatches = 0
    for i, ch in enumerate(typed):
        if i < len(target):
            if ch == target[i]:
                correct += 1
            else:
                mismatches += 1
        else:
            # Extra characters beyond target count as mismatches
            mismatches += 1

    total_typed_chars = len(typed)  # characters present after corrections
    # Accuracy is based on final typed characters vs correct counts
    accuracy = (correct / total_typed_chars * 100.0) if total_typed_chars > 0 else 0.0

    # Raw CPM/WPM uses keystrokes (includes corrections)
    raw_cpm = keystrokes / minutes
    raw_wpm = raw_cpm / 5.0

    # Gross WPM (sometimes used interchangeably with WPM) based on final typed chars
    gross_wpm = (total_typed_chars / 5.0) / minutes

    # Net WPM subtracts error rate (mismatches per minute) from gross WPM
    net_wpm = gross_wpm - (mismatches / minutes) / 5.0

    return {
        "correct": correct,
        "errors": mismatches,
        "accuracy": max(0.0, accuracy),
        "raw_cpm": raw_cpm,
        "raw_wpm": raw_wpm,
        "gross_wpm": gross_wpm,
        "net_wpm": max(0.0, net_wpm)
    }

# --------------------------- App ---------------------------

class TypingTestApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} — v{VERSION}")
        self.geometry("920x640")
        self.minsize(820, 560)
        enable_high_dpi()
        self.configure(bg="#f7f7fb")

        # State
        self.mode = tk.StringVar(value="time")  # "time" or "passage"
        self.duration = tk.IntVar(value=60)
        self.difficulty = tk.StringVar(value="common")  # "letters" or "common"
        self.sounds_enabled = tk.BooleanVar(value=True)
        self.fx_enabled = tk.BooleanVar(value=True)

        self.running = False
        self.paused = False
        self.start_time = 0.0
        self.pause_started = 0.0
        self.paused_total = 0.0
        self.keystrokes = 0
        self.target_text = ""
        self.prev_entry_text = ""

        self.desktop_csv_path = self._resolve_desktop_csv()
        self._build_ui()
        self._bind_hotkeys()
        self._load_text_for_current_settings()
        self._update_stats_loop()

    # ---------- UI ----------
    def _build_ui(self):
        # Header
        top = ttk.Frame(self, padding=(14, 12))
        top.pack(fill="x")
        self._style_widgets()

        title = ttk.Label(top, text="Typing Speed Tester", style="Title.TLabel")
        title.pack(side="left")

        # Settings panel
        settings = ttk.Frame(self, padding=(14, 0))
        settings.pack(fill="x")

        # Mode
        mode_frame = ttk.LabelFrame(settings, text="Mode", padding=12)
        mode_frame.pack(side="left", padx=(0, 12))

        ttk.Radiobutton(mode_frame, text="Time Test", value="time", variable=self.mode, command=self._on_mode_change).pack(anchor="w")
        ttk.Radiobutton(mode_frame, text="Passage Test", value="passage", variable=self.mode, command=self._on_mode_change).pack(anchor="w")

        # Duration & Difficulty (for time mode)
        dur_frame = ttk.LabelFrame(settings, text="Time Settings", padding=12)
        dur_frame.pack(side="left", padx=(0, 12))
        ttk.Label(dur_frame, text="Duration (sec):").grid(row=0, column=0, sticky="w")
        dur_box = ttk.Combobox(dur_frame, width=8, state="readonly",
                               values=[15, 30, 60, 120], textvariable=self.duration)
        dur_box.grid(row=0, column=1, padx=(6, 0), sticky="w")

        diff_frame = ttk.LabelFrame(settings, text="Difficulty (Time Test)", padding=12)
        diff_frame.pack(side="left", padx=(0, 12))

        ttk.Radiobutton(diff_frame, text="Common Words", value="common",
                        variable=self.difficulty, command=self._load_text_for_current_settings).pack(anchor="w")
        ttk.Radiobutton(diff_frame, text="Letters", value="letters",
                        variable=self.difficulty, command=self._load_text_for_current_settings).pack(anchor="w")

        # Toggles
        toggles = ttk.LabelFrame(settings, text="Toggles", padding=12)
        toggles.pack(side="left", padx=(0, 12))
        ttk.Checkbutton(toggles, text="Sounds", variable=self.sounds_enabled).pack(anchor="w")
        ttk.Checkbutton(toggles, text="Visual FX", variable=self.fx_enabled).pack(anchor="w")

        # Controls
        controls = ttk.Frame(settings, padding=(6, 0))
        controls.pack(side="left", padx=(4, 0))

        self.start_btn = ttk.Button(controls, text="Start", command=self.start_test)
        self.pause_btn = ttk.Button(controls, text="Pause", command=self.toggle_pause, state="disabled")
        self.reset_btn = ttk.Button(controls, text="Restart", command=self.reset_test, state="disabled")
        self.hist_btn = ttk.Button(controls, text="History", command=self.open_history)

        self.start_btn.grid(row=0, column=0, padx=6)
        self.pause_btn.grid(row=0, column=1, padx=6)
        self.reset_btn.grid(row=0, column=2, padx=6)
        self.hist_btn.grid(row=0, column=3, padx=6)

        # Sample text area
        text_frame = ttk.Frame(self, padding=(14, 10))
        text_frame.pack(fill="both", expand=True)

        self.sample = tk.Text(text_frame, height=10, wrap="word", font=("Consolas", 16),
                              bg="white", fg="#333", insertwidth=0, relief="flat", padx=10, pady=10)
        self.sample.pack(fill="both", expand=True)

        # Configure tags
        self.sample.tag_configure("base", foreground="#333")
        self.sample.tag_configure("correct", foreground="#177245")  # green
        self.sample.tag_configure("incorrect", foreground="#b00020", underline=1)
        self.sample.tag_configure("current", background="#fff3b0")

        # Input area
        input_frame = ttk.Frame(self, padding=(14, 8))
        input_frame.pack(fill="x")
        ttk.Label(input_frame, text="Type here:", style="LabelBold.TLabel").pack(anchor="w")

        self.entry = tk.Entry(input_frame, font=("Consolas", 16))
        self.entry.pack(fill="x", ipady=6)
        self.entry.configure(state="disabled")

        # Status & stats
        status_frame = ttk.Frame(self, padding=(14, 8))
        status_frame.pack(fill="x")

        self.status_lbl = ttk.Label(status_frame, text="Ready", style="Status.TLabel")
        self.status_lbl.pack(side="left")

        self.stats_lbl = ttk.Label(status_frame, text="WPM: 0 | Raw WPM: 0 | CPM: 0 | Acc: 0.0% | Errors: 0 | Net WPM: 0")
        self.stats_lbl.pack(side="right")

        # Bind entry changes
        self.entry.bind("<KeyRelease>", self.on_entry_change)
        for key in ("<Left>", "<Right>", "<Up>", "<Down>", "<Home>", "<End>", "<Prior>", "<Next>"):
            self.entry.bind(key, lambda e: "break")

    def _style_widgets(self):
        style = ttk.Style(self)
        try:
            self.tk.call("source", "sun-valley.tcl")  # if present
            style.theme_use("sun-valley-light")
        except Exception:
            # Fallback to default themes
            pass

        style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("LabelBold.TLabel", font=("Segoe UI", 11, "bold"))
        style.configure("Status.TLabel", foreground="#555")

    def _bind_hotkeys(self):
        self.bind("<Escape>", lambda e: self.reset_test())
        self.bind("<Control-p>", lambda e: self.toggle_pause())
        self.bind("<Control-h>", lambda e: self.open_history())
        # Space to start only when not running or paused and entry disabled
        self.bind("<space>", self._space_start_guard)

    def _space_start_guard(self, event):
        if not self.running and self.entry["state"] == "disabled":
            self.start_test()
            return "break"
        return None  # allow normal space when typing

    def _on_mode_change(self):
        self.reset_test(full_reset=False)
        self._load_text_for_current_settings()

    def _resolve_desktop_csv(self) -> str:
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        fname = "typing_test_results.csv"
        path = os.path.join(desktop, fname)
        # Create header if missing
        try:
            if not os.path.exists(path):
                with open(path, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["timestamp", "mode", "duration_sec", "text_len", "keystrokes",
                                "wpm", "raw_wpm", "cpm", "accuracy_pct", "errors", "net_wpm"])
        except Exception:
            # Fallback to current directory
            path = os.path.join(os.getcwd(), fname)
            if not os.path.exists(path):
                with open(path, "w", newline="", encoding="utf-8") as f:
                    w = csv.writer(f)
                    w.writerow(["timestamp", "mode", "duration_sec", "text_len", "keystrokes",
                                "wpm", "raw_wpm", "cpm", "accuracy_pct", "errors", "net_wpm"])
        return path

    # ---------- Logic ----------
    def _load_text_for_current_settings(self):
        if self.mode.get() == "passage":
            self.target_text = random.choice(QUOTES)
        else:
            # Time mode: create a long stream so user rarely reaches the end
            if self.difficulty.get() == "letters":
                self.target_text = generate_letters_stream(3000)
            else:
                self.target_text = generate_common_words_stream(4000)
        self._render_sample()
        self.prev_entry_text = ""

    def _render_sample(self):
        self.sample.configure(state="normal")
        self.sample.delete("1.0", "end")
        self.sample.insert("1.0", self.target_text, ("base",))
        self.sample.configure(state="disabled")
        self._apply_highlighting("")

    def start_test(self):
        if self.running:
            return
        self.running = True
        self.paused = False
        self.start_time = time.perf_counter()
        self.paused_total = 0.0
        self.keystrokes = 0
        self.prev_entry_text = ""
        self.entry.configure(state="normal")
        self.entry.delete(0, "end")
        self.entry.focus_set()
        self.pause_btn.configure(state="normal")
        self.reset_btn.configure(state="normal")
        self.start_btn.configure(state="disabled")
        self.status_lbl.configure(text="Running")
        if self.fx_enabled.get():
            self._flash_widget(self.entry, "#e8fff2")  # soft green start flash

    def toggle_pause(self):
        if not self.running:
            return
        if not self.paused:
            self.paused = True
            self.pause_started = time.perf_counter()
            self.entry.configure(state="disabled")
            self.status_lbl.configure(text="Paused")
        else:
            self.paused = False
            self.paused_total += time.perf_counter() - self.pause_started
            self.entry.configure(state="normal")
            self.entry.focus_set()
            self.status_lbl.configure(text="Running")

    def reset_test(self, full_reset=True):
        # Stop timers/states
        self.running = False
        self.paused = False
        self.start_time = 0.0
        self.paused_total = 0.0
        self.keystrokes = 0
        self.prev_entry_text = ""
        # UI
        self.entry.configure(state="disabled")
        self.entry.delete(0, "end")
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(state="disabled")
        self.reset_btn.configure(state="disabled")
        self.status_lbl.configure(text="Ready")
        # Reload text if asked or when changing modes
        if full_reset:
            self._load_text_for_current_settings()
        else:
            self._apply_highlighting("")

    def on_entry_change(self, event):
        if not self.running or self.paused:
            return

        curr = self.entry.get()

        # Update keystrokes (counts inserts and deletions only)
        delta = len(curr) - len(self.prev_entry_text)
        if delta != 0:
            self.keystrokes += abs(delta)

        # Detect fresh wrong char for sound/FX
        if len(curr) > 0 and len(curr) > len(self.prev_entry_text):
            idx = len(curr) - 1
            if idx < len(self.target_text):
                if curr[idx] != self.target_text[idx]:
                    self._on_error_feedback()

        self.prev_entry_text = curr
        self._apply_highlighting(curr)

        # End conditions
        if self.mode.get() == "passage":
            if len(curr) >= len(self.target_text):
                self._finish_test()
        else:
            # time mode ends by timer; ensure we have enough target length
            if len(curr) >= len(self.target_text) - 50:
                # extend buffer (only for letters/words streams)
                if self.difficulty.get() == "letters":
                    self.target_text += generate_letters_stream(1000)
                else:
                    self.target_text += " " + generate_common_words_stream(1200)
                # Re-render while preserving highlighting
                self._render_sample()
                self._apply_highlighting(curr)

    def _on_error_feedback(self):
        if self.fx_enabled.get():
            self._flash_widget(self.entry, "#ffecec")  # light red
        if self.sounds_enabled.get() and HAVE_WINSOUND:
            try:
                winsound.Beep(600, 80)
            except Exception:
                winsound.MessageBeep()

    def _apply_highlighting(self, typed: str):
        self.sample.configure(state="normal")
        self.sample.tag_remove("correct", "1.0", "end")
        self.sample.tag_remove("incorrect", "1.0", "end")
        self.sample.tag_remove("current", "1.0", "end")

        # Apply per-character tags
        # We'll compute line/column indices for each char
        idx = "1.0"
        for i, ch in enumerate(self.target_text):
            next_idx = self.sample.index(f"{idx} +1c")
            if i < len(typed):
                if typed[i] == ch:
                    self.sample.tag_add("correct", idx, next_idx)
                else:
                    self.sample.tag_add("incorrect", idx, next_idx)
            if i == len(typed):
                self.sample.tag_add("current", idx, next_idx)
            idx = next_idx

        # If typed beyond target, no more highlight needed; caret tag at end
        if len(typed) >= len(self.target_text):
            end_idx = self.sample.index("end-1c")
            self.sample.tag_add("current", end_idx, end_idx)

        self.sample.configure(state="disabled")

    def _finish_test(self):
        if not self.running:
            return
        self.running = False
        self.paused = False
        elapsed = self._elapsed_seconds()

        metrics = compute_metrics(self.target_text, self.entry.get(), self.keystrokes, elapsed)

        # Completion feedback
        if self.fx_enabled.get():
            self._flash_widget(self.entry, "#e8fff2")
        if self.sounds_enabled.get() and HAVE_WINSOUND:
            try:
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                winsound.MessageBeep()

        # Save CSV
        self._save_result(metrics, elapsed)

        # Show dialog
        msg = (
            f"Mode: {'Time Test' if self.mode.get() == 'time' else 'Passage Test'}\n"
            f"Duration: {self.duration.get() if self.mode.get() == 'time' else '—'} sec\n"
            f"Text length: {len(self.target_text)} chars\n"
            f"Keystrokes: {self.keystrokes}\n\n"
            f"WPM: {metrics['gross_wpm']:.1f}\n"
            f"Raw WPM: {metrics['raw_wpm']:.1f}\n"
            f"CPM: {metrics['raw_cpm']:.1f}\n"
            f"Accuracy: {metrics['accuracy']:.1f}%\n"
            f"Errors: {metrics['errors']}\n"
            f"Net WPM: {metrics['net_wpm']:.1f}"
        )
        messagebox.showinfo("Results", msg)

        # Reset UI (keep text for review)
        self.entry.configure(state="disabled")
        self.pause_btn.configure(state="disabled")
        self.start_btn.configure(state="normal")
        self.status_lbl.configure(text="Finished")

    def _elapsed_seconds(self) -> float:
        if not self.start_time:
            return 0.0
        now = time.perf_counter()
        if self.paused:
            now = self.pause_started
        return max(0.0, now - self.start_time - self.paused_total)

    def _update_stats_loop(self):
        # Timer end for time mode
        if self.running and not self.paused and self.mode.get() == "time":
            remaining = self.duration.get() - self._elapsed_seconds()
            if remaining <= 0:
                self._finish_test()

        # Update stats display live
        elapsed = self._elapsed_seconds() if self.running else max(self._elapsed_seconds(), 0.0001)
        metrics = compute_metrics(self.target_text, self.entry.get(), self.keystrokes, max(elapsed, 1e-6))

        self.stats_lbl.configure(
            text=(
                f"WPM: {metrics['gross_wpm']:.1f} | "
                f"Raw WPM: {metrics['raw_wpm']:.1f} | "
                f"CPM: {metrics['raw_cpm']:.1f} | "
                f"Acc: {metrics['accuracy']:.1f}% | "
                f"Errors: {metrics['errors']} | "
                f"Net WPM: {metrics['net_wpm']:.1f}"
            )
        )

        self.after(100, self._update_stats_loop)

    def _save_result(self, metrics: dict, elapsed: float):
        try:
            with open(self.desktop_csv_path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow([
                    dt.datetime.now().isoformat(timespec="seconds"),
                    "time" if self.mode.get() == "time" else "passage",
                    self.duration.get() if self.mode.get() == "time" else "",
                    len(self.target_text),
                    self.keystrokes,
                    f"{metrics['gross_wpm']:.2f}",
                    f"{metrics['raw_wpm']:.2f}",
                    f"{metrics['raw_cpm']:.2f}",
                    f"{metrics['accuracy']:.2f}",
                    metrics['errors'],
                    f"{metrics['net_wpm']:.2f}",
                ])
        except Exception as e:
            messagebox.showwarning("Save Failed", f"Could not save CSV to Desktop.\n{e}")

    def open_history(self):
        # Read CSV and display in a simple table
        try:
            rows = []
            with open(self.desktop_csv_path, "r", encoding="utf-8") as f:
                r = csv.reader(f)
                header = next(r, None)
                for row in r:
                    rows.append(row)
        except Exception as e:
            messagebox.showwarning("History", f"No history yet or failed to load.\n{e}")
            return

        win = tk.Toplevel(self)
        win.title("History")
        win.geometry("900x400")

        cols = ["timestamp","mode","duration_sec","text_len","keystrokes",
                "wpm","raw_wpm","cpm","accuracy_pct","errors","net_wpm"]
        tree = ttk.Treeview(win, columns=cols, show="headings")
        for c in cols:
            tree.heading(c, text=c)
            tree.column(c, width=90, anchor="center")
        tree.column("timestamp", width=160, anchor="center")
        tree.pack(fill="both", expand=True)

        for row in rows[-500:]:  # last 500
            if len(row) == len(cols):
                tree.insert("", "end", values=row)

        ttk.Label(win, text=f"CSV location: {self.desktop_csv_path}", padding=8).pack(anchor="w")

    def _flash_widget(self, widget, color: str, duration_ms: int = 140):
        try:
            orig = widget.cget("background")
        except tk.TclError:
            orig = "#ffffff"
        def on():
            try:
                widget.configure(background=color)
                widget.after(duration_ms, off)
            except tk.TclError:
                pass
        def off():
            try:
                widget.configure(background=orig)
            except tk.TclError:
                pass
        on()


def main():
    app = TypingTestApp()
    app.mainloop()


if __name__ == "__main__":
    main()
