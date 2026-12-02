import tkinter as tk
import tkinter.font as tkfont

TRANSPARENT = "#ff00ff"
PANEL = "#111111"
FIELD = PANEL
TEXT = "#eeeeee"
MUTED = "#c0c0c0"

progress = 0.0
# progress is the visible width fraction; opened is the animation's target.
opened = False
animation = None




orb = tk.Tk()
response_font = tkfont.Font(family="Segoe UI", size=11)
chat = tk.Toplevel(orb)
canvas = tk.Canvas(orb, bg=TRANSPARENT, highlightthickness=0, cursor="hand2")
surface = tk.Canvas(chat, bg=TRANSPARENT, highlightthickness=0)
response = tk.Text(surface, wrap="word", font=response_font, bg=PANEL,
                       fg=TEXT, relief="flat", borderwidth=0, highlightthickness=0,
                       padx=14, pady=12, state="disabled", cursor="arrow")
content = tk.Frame(surface, bg=PANEL)
header = tk.Frame(content, bg=PANEL, cursor="fleur")
close_button = tk.Button(header, text="×", bg=PANEL, fg=TEXT,
                             activebackground=FIELD, activeforeground=TEXT,
                             relief="flat", font=("Segoe UI", 15), cursor="hand2")