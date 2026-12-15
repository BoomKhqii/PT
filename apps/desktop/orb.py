"""PT's floating Windows interface.

Run this file to create the orb and its sliding chat window. Messages are sent
to server.py at http://127.0.0.1:8000/chat, so that backend must be running
to receive an answer.

Reading order:
    background_brightness: reads screen colors for automatic contrast.
    make_draggable: handles mouse gestures.
    StatusIcon: plays the orb's image animation.
    main: creates widgets and connects their callbacks.

Tk owns the main thread. Mouse events, drawing, and timer callbacks run there.
The HTTP request uses a worker thread, which returns its result through a queue.
"""

import tkinter as tk
import tkinter.font as tkfont
from time import perf_counter  # Elapsed-time clock for animation and audio timing.

from logic import StatusIcon, make_draggable, listening_context, has_speech, is_playback_echo, background_brightness

import state 

from collections import deque  # Bounded playback history used for echo detection.
from pathlib import Path
from piper import PiperVoice  # Loads the local text-to-speech voice model.

# Package execution and direct script execution need different import paths.
if __package__:
    from .pt_speech import speak
else:
    from pt_speech import speak

# Windows treats this color as fully transparent; window alpha controls the rest.
TRANSPARENT = "#ff00ff"
PANEL = "#111111"
FIELD = PANEL
TEXT = "#eeeeee"
MUTED = "#c0c0c0"

# Allow thinking pauses between Whisper segments before sending the full turn.
SPEECH_SEND_DELAY = 5.0

# Theme names describe the desktop behind PT. The panel contrasts with it.
# muted is placeholder/disabled text; hover is the selected or hovered surface.
THEMES = {
    "light": {"panel": "#14171b", "text": "#f0f2f5", "muted": "#aeb6c0",
             "hover": "#30353c"},
    "dark": {"panel": "#edf0f3", "text": "#171d25", "muted": "#515e6c",
              "hover": "#d2d9e0"},
}

def orb(request_agent_change):
    # The borderless orb and chat are separate windows positioned together.
    orb = state.orb
    orb.title("PT Orb")
    orb.overrideredirect(True)
    # Remove the native title bar; our drag handler supplies window movement.
    orb.attributes("-topmost", True)
    orb.attributes("-transparentcolor", TRANSPARENT)
    orb.attributes("-alpha", 0.52)
    # Alpha controls opacity: zero is invisible, one is fully opaque.
    size = 80
    orb.geometry(f"{size}x{size}+{max(0, orb.winfo_screenwidth() - 120)}+100")

    # canvas = tk.Canvas(orb, bg=TRANSPARENT, highlightthickness=0, cursor="hand2")
    state.canvas.pack(fill="both", expand=True)
    orb.status_icon = StatusIcon(state.canvas)

    
    state.chat.title("PT Chat")
    state.chat.withdraw()
    # Build the chat window while hidden. The orb's click callback reveals it.
    state.chat.overrideredirect(True)
    state.chat.attributes("-topmost", True)
    state.chat.attributes("-alpha", 0.61)
    state.chat.attributes("-transparentcolor", TRANSPARENT)
    state.chat.configure(bg=TRANSPARENT)
    width, height = 520, size

    surface = state.surface
    # A thick line with round caps forms the input capsule.
    capsule = surface.create_line(0, 0, 0, 0, fill=PANEL, width=58,
                                  capstyle="round")
    
    # A Canvas can position and clip an embedded Frame during the slide animation.
    controls = surface.create_window(0, height / 2, anchor="w", window=state.content)
    
    state.header.pack(side="right", fill="y")
    state.close_button.pack(expand=True)
    make_draggable(state.header, orb)
    # Dragging the chat's trailing header moves the orb; position_chat follows it.

    composer = tk.Frame(state.content, bg=PANEL)
    composer.pack(side="left", fill="both", expand=True)
    draft = tk.Entry(composer, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=("Segoe UI", 12), width=1)

    draft.insert(0, "Type a message…")
    draft.configure(fg=MUTED)
    ui_state = {"placeholder_visible": True}
    current_theme = THEMES["dark"].copy()
    # Track the placeholder explicitly so theme color changes cannot erase a draft.

    def clear_placeholder(_event):
        """Remove the hint on the first click or keypress."""
        if ui_state["placeholder_visible"]:
            ui_state["placeholder_visible"] = False
            draft.delete(0, "end")
            draft.configure(fg=current_theme["text"])

    draft.bind("<KeyPress>", clear_placeholder)
    draft.bind("<ButtonPress-1>", clear_placeholder)
    draft.pack(side="left", fill="x", expand=True, ipady=8)

    def rounded_surface(width, height, spacing):
        """Draw the curved ends around a native control; Tk buttons are rectangular."""
        shell = tk.Canvas(composer, width=width, height=height, bg=PANEL,
                          borderwidth=0, highlightthickness=0)
        shell.pack(side="right", padx=spacing)
        radius = height / 2
        if width == height:
            shell.create_oval(1, 1, width - 1, height - 1, outline="",
                              fill=FIELD, tags="face")
        else:
            shell.create_line(radius, radius, width - radius, radius,
                              width=height - 2, capstyle="round", fill=FIELD, tags="face")
        return shell

    # A 28-pixel disc frames a slim arrow. A negative Tk font size uses pixels,
    # so the arrow stays proportional to the disc at different font settings.
    send_shell = rounded_surface(28, 28, (5, 7))
    send_button = tk.Button(
        send_shell,
        text="↑",
        bg=PANEL,
        fg=TEXT,
        activebackground=FIELD,
        activeforeground=TEXT,
        cursor="hand2",
        relief="flat",
        font=("Segoe UI Symbol", -16, "normal"),
    )
    send_button.configure(borderwidth=0, highlightthickness=0, padx=0, pady=0)
    send_shell.create_window(14, 14, window=send_button, width=17, height=20)
    send_shell.tag_bind("face", "<ButtonRelease-1>", lambda _event: send_button.invoke())

    mic_shell = rounded_surface(82, 28, (4, 0))
    mic_button = tk.Button(mic_shell, text="Mute mic", relief="flat", borderwidth=0,
                           highlightthickness=0, cursor="hand2", padx=0, pady=0)

    mic_shell.create_window(41, 14, window=mic_button, width=68, height=22)
    mic_shell.tag_bind("face", "<ButtonRelease-1>", lambda _event: mic_button.invoke())

    selected_agent = tk.StringVar(master=orb, value="general")
    agent_label = tk.StringVar(master=orb, value="General  ▾")
    selected_agent.trace_add(
        "write", lambda *_: agent_label.set(f"{selected_agent.get().title()}  ▾")
    )
    # Keep the API identifier separate from its human-readable button label.
    agent_shell = rounded_surface(110, 32, (6, 0))
    agent_button = tk.Button(
        agent_shell,
        textvariable=agent_label,
        bg=PANEL,
        fg=MUTED,
        activebackground="#252525",
        activeforeground=TEXT,
        relief="flat",
        borderwidth=0,
        highlightthickness=0,
        cursor="hand2",
        font=("Segoe UI", 10),
        padx=8,
        pady=6,
    )
    agent_shell.create_window(55, 16, window=agent_button, width=88, height=22)
    agents = ("general", "personal", "academic", "trading", "idle")

    row_height, rows_top, picker_width = 35, 36, 182
    picker_height = rows_top + row_height * len(agents) + 8
    picker = tk.Toplevel(state.chat)
    picker.withdraw()
    picker.overrideredirect(True)
    picker.attributes("-topmost", True)
    picker.attributes("-transparentcolor", TRANSPARENT)
    picker.attributes("-alpha", 0.91)
    choices = tk.Canvas(picker, bg=TRANSPARENT, highlightthickness=0)
    choices.pack(fill="both", expand=True)
    highlighted = 0

    def draw_choices():
        """Use the composer's palette and leave the rounded corners transparent."""
        choices.delete("all")
        w, h, r = picker_width, picker_height, 15
        c = current_theme
        choices.create_polygon(r,1,w-r,1,w-1,1,w-1,r,w-1,h-r,w-1,h-1,
                               w-r,h-1,r,h-1,1,h-1,1,h-r,1,r,1,1,
                               smooth=True, fill=c["panel"], outline=c["hover"])
        choices.create_text(17, 19, anchor="w", text="Choose agent",
                            fill=c["muted"], font=("Segoe UI", 9))
        for i, agent in enumerate(agents):
            y = rows_top + (i + 0.5) * row_height
            if i == highlighted:
                choices.create_line(23, y, w-23, y, width=30, capstyle="round",
                                    fill=c["hover"])
            choices.create_text(20, y, anchor="w", text=agent.title(),
                                fill=c["text"], font=("Segoe UI", 10))
            if selected_agent.get() == agent:
                choices.create_text(w-23, y, text="✓", fill=c["text"])

    def dismiss_picker():
        """Release menu input and return to the composer."""
        if picker.grab_current() == choices:
            choices.grab_release()
        picker.withdraw()

    def choose_agent(index):
        """Let the desktop finish outgoing speech before updating the selection."""
        dismiss_picker()
        draft.focus_set()
        request_agent_change(agents[index])

    def highlight(index):
        nonlocal highlighted
        highlighted = index % len(agents)
        draw_choices()

    def pointer_choice(event):
        """Use screen coordinates so clicks outside the grabbed popup dismiss it."""
        x = event.x_root - choices.winfo_rootx()
        y = event.y_root - choices.winfo_rooty()
        index = (y - rows_top) // row_height
        inside = 7 <= x < picker_width - 7 and 0 <= index < len(agents)
        if event.type == tk.EventType.ButtonPress:
            if inside:
                choose_agent(index)
            else:
                dismiss_picker()
        elif inside and index != highlighted:
            highlight(index)

    def open_picker():
        """Align the popup with the selector, using space above or below it."""
        x = max(0, min(agent_shell.winfo_rootx() + agent_shell.winfo_width() - picker_width,
                       orb.winfo_screenwidth() - picker_width))
        y = agent_shell.winfo_rooty() - picker_height - 5
        if y < 0:
            y = agent_shell.winfo_rooty() + agent_shell.winfo_height() + 5
        picker.geometry(f"{picker_width}x{picker_height}+{x}+{y}")
        highlight(agents.index(selected_agent.get()))
        picker.deiconify()
        picker.lift()
        choices.focus_force()
        choices.grab_set()

    agent_button.configure(command=open_picker)
    agent_shell.tag_bind("face", "<ButtonRelease-1>", lambda _e: agent_button.invoke())
    choices.bind("<Motion>", pointer_choice)
    choices.bind("<ButtonPress-1>", pointer_choice)
    choices.bind("<Up>", lambda _e: highlight(highlighted - 1))
    choices.bind("<Down>", lambda _e: highlight(highlighted + 1))
    choices.bind("<Return>", lambda _e: choose_agent(highlighted))
    choices.bind("<space>", lambda _e: choose_agent(highlighted))
    choices.bind("<Escape>", lambda _e: (dismiss_picker(), agent_button.focus_set()))
    choices.bind("<FocusOut>", lambda _e: dismiss_picker())    
    
    response_box = state.surface.create_window(10, 0, anchor="nw", window=state.response,
                                         state="hidden")
    # Replies are read-only and appear above the composer only when needed.
    state.response_text = ""

    return orb, picker, selected_agent, ui_state, mic_shell, mic_button, agent_shell, agent_button, send_shell, send_button, current_theme, draw_choices, state.content, state.header, composer, size, width, height, state.chat, state.surface, response_box, capsule, controls, draft, state.close_button
