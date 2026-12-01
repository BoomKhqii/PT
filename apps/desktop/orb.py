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
import math
import ctypes  # Calls Windows APIs using Python's standard library.
from ctypes import wintypes

from statistics import median
import tkinter as tk
import tkinter.font as tkfont
from time import perf_counter  # Elapsed-time clock for animation and audio timing.

import queue  # Safely carries replies from the HTTP thread to the UI thread.
import threading  # Keeps waiting for a reply from freezing the interface.
import requests  # Sends a message and selected agent to PT's local backend.

from logic import StatusIcon, make_draggable, SOUND_LABEL, listening_context, has_speech, is_playback_echo, background_brightness

import re
from collections import deque  # Bounded playback history used for echo detection.
from difflib import SequenceMatcher  # Compares recognized words with PT's speech.
import subprocess  # Starts and stops the external Whisper microphone process.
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

def orb():
    global canvas
    # The borderless orb and chat are separate windows positioned together.
    orb = tk.Tk()
    orb.title("PT Orb")
    orb.overrideredirect(True)
    # Remove the native title bar; our drag handler supplies window movement.
    orb.attributes("-topmost", True)
    orb.attributes("-transparentcolor", TRANSPARENT)
    orb.attributes("-alpha", 0.52)
    # Alpha controls opacity: zero is invisible, one is fully opaque.
    size = 80
    orb.geometry(f"{size}x{size}+{max(0, orb.winfo_screenwidth() - 120)}+100")

    canvas = tk.Canvas(orb, bg=TRANSPARENT, highlightthickness=0, cursor="hand2")
    canvas.pack(fill="both", expand=True)
    orb.status_icon = StatusIcon(canvas)

    chat = tk.Toplevel(orb)
    chat.title("PT Chat")
    chat.withdraw()
    # Build the chat window while hidden. The orb's click callback reveals it.
    chat.overrideredirect(True)
    chat.attributes("-topmost", True)
    chat.attributes("-alpha", 0.61)
    chat.attributes("-transparentcolor", TRANSPARENT)
    chat.configure(bg=TRANSPARENT)
    width, height = 520, size

    surface = tk.Canvas(chat, bg=TRANSPARENT, highlightthickness=0)
    # A thick line with round caps forms the input capsule.
    capsule = surface.create_line(0, 0, 0, 0, fill=PANEL, width=58,
                                  capstyle="round")
    content = tk.Frame(surface, bg=PANEL)
    # A Canvas can position and clip an embedded Frame during the slide animation.
    controls = surface.create_window(0, height / 2, anchor="w", window=content)
    header = tk.Frame(content, bg=PANEL, cursor="fleur")
    header.pack(side="right", fill="y")
    close_button = tk.Button(header, text="×", bg=PANEL, fg=TEXT,
                             activebackground=FIELD, activeforeground=TEXT,
                             relief="flat", font=("Segoe UI", 15), cursor="hand2")
    close_button.pack(expand=True)
    make_draggable(header, orb)
    # Dragging the chat's trailing header moves the orb; position_chat follows it.

    composer = tk.Frame(content, bg=PANEL)
    composer.pack(side="left", fill="both", expand=True)
    draft = tk.Entry(composer, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=("Segoe UI", 12), width=1)

    draft.insert(0, "Type a message…")
    draft.configure(fg=MUTED)
    state = {"placeholder_visible": True}
    current_theme = THEMES["dark"].copy()
    # Track the placeholder explicitly so theme color changes cannot erase a draft.

    def clear_placeholder(_event):
        """Remove the hint on the first click or keypress."""
        if state["placeholder_visible"]:
            state["placeholder_visible"] = False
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
    agents = ("general", "personal", "academic", "trading")
    row_height, rows_top, picker_width = 35, 36, 182
    picker_height = rows_top + row_height * len(agents) + 8
    picker = tk.Toplevel(chat)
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
        """Use the highlighted specialist for subsequent messages."""
        selected_agent.set(agents[index])
        agent_label.set(f"{agents[index].title()}  ▾")
        dismiss_picker()
        draft.focus_set()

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

    
    global animation, progress, opened, response,response_font
    progress = 0.0
    # progress is the visible width fraction; opened is the animation's target.
    opened = False
    animation = None

    response_font = tkfont.Font(family="Segoe UI", size=11)
    response = tk.Text(surface, wrap="word", font=response_font, bg=PANEL,
                       fg=TEXT, relief="flat", borderwidth=0, highlightthickness=0,
                       padx=14, pady=12, state="disabled", cursor="arrow")
    response_box = surface.create_window(10, 0, anchor="nw", window=response,
                                         state="hidden")
    # Replies are read-only and appear above the composer only when needed.
    global response_text
    response_text = ""

    return orb, picker, selected_agent, state, mic_shell, mic_button, agent_shell, agent_button, send_shell, send_button, current_theme, draw_choices, content, header, composer, size, width, height, chat, surface, response_box, capsule, controls, draft, close_button

def main():
    """Build the interface and start Tk's event loop."""
    orb_window, picker, selected_agent, state, mic_shell, mic_button, agent_shell, agent_button, send_shell, send_button, current_theme, draw_choices, content, header, composer, size, width, height, chat, surface, response_box, capsule, controls, draft, close_button = orb()

    speaking = False
    voice_output_enabled = True

    def set_response(text):
        """Set preview content and resize the panel. Call on the Tk UI thread."""
        global response_text
        response_text = str(text)
        # Temporarily unlock the display to replace its text, then make it read-only.
        response.configure(state="normal")
        response.delete("1.0", "end")
        response.insert("1.0", response_text)
        response.configure(state="disabled")
        position_chat()

    # Expose the display callback for callers running on the Tk UI thread.
    orb_window.set_response = set_response

    def position_chat(_event=None):
        """Follow the orb, measure the reply, and clip the panel to its slide width."""
        if not progress:
            return

        x, y = orb_window.winfo_x(), orb_window.winfo_y()
        screen_width = orb_window.winfo_screenwidth()

        # Open toward the screen center and limit width to the available space.
        right = x + size / 2 < screen_width / 2

        # An orb on the left opens right, and an orb on the right opens left.
        available = screen_width - (x + size - 2) if right else x + 2
        panel_width = max(1, min(width, available))

        # Estimate wrapped lines using the actual font's measured word widths.
        line_width = max(1, panel_width - 48)
        lines = 0

        for paragraph in response_text.split("\n"):
            used = 0
            lines += 1
            for word in paragraph.split():
                pixels = response_font.measure(word + " ")
                if used and used + pixels > line_width:
                    lines += 1
                    used = 0
                lines += max(0, (pixels - 1) // line_width)
                used += pixels % line_width

        response_height = min(300, max(64, lines * response_font.metrics("linespace") + 24))
       
       # Cap the reply height; the Text widget can still scroll longer replies.
        response_height = min(response_height, max(40, orb_window.winfo_screenheight() - height - 12))
        has_response = bool(response_text.strip())
       
       # Reserve space above the input only while there is a reply or status.
        offset = response_height + 8 if has_response else 0
        total_height = height + offset
        panel_y = max(0, min(y - offset, orb_window.winfo_screenheight() - total_height))
        visible = max(1, round(panel_width * progress))
        panel_x = x + size - 2 if right else x - visible + 2
        chat.geometry(f"{visible}x{total_height}+{panel_x}+{panel_y}")
       
       # Clip the full surface to the animated window width for the sliding effect.
        surface.place(x=0 if right else visible - panel_width, y=0,
                      width=panel_width, height=total_height)
        surface.itemconfigure(response_box, width=max(1, panel_width - 20),
                              height=response_height,
                              state="normal" if has_response else "hidden")
        surface.coords(capsule, 29, offset + height / 2,
                       max(30, panel_width - 29), offset + height / 2)
        surface.coords(controls, 25, offset + height / 2)
        surface.itemconfigure(controls, width=max(1, panel_width - 48))

    def animate():
        """Advance the sliding window toward its current open/closed target."""
        global progress, animation

        # Each scheduled tick moves toward the latest open or closed target.
        progress = min(1.0, progress + 0.065) if opened else max(0.0, progress - 0.065)
        if progress:
            position_chat()
            if chat.state() == "withdrawn":
                chat.deiconify()
                orb_window.lift()
        else:
            chat.withdraw()

        if 0 < progress < 1:
            animation = orb_window.after(15, animate)
        else:
            animation = None
            if opened:
                draft.focus_set()

    def toggle_chat():
        """Reverse the target while allowing an in-progress animation to continue."""
        global opened

        opened = not opened
        # An existing animation will pick up the new target on its next tick.
        if animation is None:
            animate()

    def close_chat():
        """Request a closing animation if the panel is currently opening or open."""
        if opened:
            toggle_chat()

    menu = tk.Menu(orb_window, tearoff=False)
    menu.add_command(label="Quit PT Orb", command=orb_window.destroy)

    def show_menu(event):
        """Open the right-click quit menu and release its mouse grab afterward."""
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    make_draggable(canvas, orb_window, toggle_chat)
    canvas.bind("<Button-3>", show_menu)
    close_button.configure(command=close_chat)
    # Follow the orb whenever its window moves or changes size.
    orb_window.bind("<Configure>", position_chat)
    chat.bind("<Escape>", lambda _event: close_chat())

    # Workers put results here; only the Tk thread reads them and updates widgets.
    replies = queue.Queue()
    # The reader queues individual segments for display and end-of-block markers
    # for the delayed send. Tk owns the accumulated speech draft.
    transcripts = queue.Queue()
    speech_parts = []
    speech_context = "unknown"
    speech_deadline = None
    # Keep only the last eight spoken answers and their playback time ranges.
    recent_playback = deque(maxlen=8)
    # Load the voice lazily on the first spoken reply and reuse it afterward.
    voice = None
    # The audio worker signals completion here, including when playback fails.
    speech_done = queue.Queue()
    # Prevent simultaneous sends and microphone restarts while PT speaks.
    speaking = False

    def play_reply(answer):
        # This worker performs model loading and playback away from the Tk thread.
        # nonlocal updates the voice variable shared with main().
        nonlocal voice
        # None indicates playback failed before it could start.
        started = None
        try:
            if voice is None:
                # parents[2] resolves from apps/desktop/orb.py to the repo root.
                model = Path(__file__).resolve().parents[2] / "en_GB-jenny_dioco-medium.onnx"
                voice = PiperVoice.load(str(model))
            started = perf_counter()
            speak(answer, voice)
        except Exception as error:
            print(f"PT voice error: {error}")
        finally:
            # Always notify the UI so speaking can reset even after a voice error.
            speech_done.put((answer, started, perf_counter()))

    listener_errors = queue.Queue()
    # listener holds the running subprocess, or None when it is stopped.
    listener = None
    muted = False
    # Incremented when muting; transcripts from older generations are discarded.
    mic_generation = 0
    # True while an HTTP request is outstanding.
    sending = False

    def read_microphone(process, generation):
        # Worker thread: read the text output of this specific Whisper process.
        # Publish each recognized segment immediately instead of waiting for the
        # whole block. Whisper itself still determines when text becomes available.
        with process.stdout as lines:
            for line in lines:
                # Extract speech following timestamps such as
                # [00:00:01.000 --> 00:00:03.000]. Ignore other log lines.
                segment = re.match(r"^\[[\d:.,]+ --> [\d:.,]+\]\s*(.+)", line)
                if segment:
                    message = SOUND_LABEL.sub("", segment.group(1)).strip()
                    if has_speech(message):
                        transcripts.put(("segment", message, listening_context(),
                                         perf_counter(), generation))
                elif re.fullmatch(r"### Transcription \d+ END", line.strip()):
                    # Mark the end so the UI starts its thinking-pause allowance.
                    transcripts.put(("end", "", "unknown", perf_counter(), generation))
        # stdout closes when the process exits. Collect its exit code.
        exit_code = process.wait()
        # Intentional stops clear listener first, so they don't report an error.
        if listener is process:
            listener_errors.put(f"Microphone listener stopped (exit {exit_code}).")

    def stop_microphone():
        nonlocal listener, mic_generation
        process = listener
        # Clear the shared reference before terminating so read_microphone()
        # can distinguish an intentional stop from an unexpected exit.
        listener = None
        # Discard queued events from any listener stopped for sending or muting.
        mic_generation += 1
        # poll() returns None while the process is still running.
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait()

    def start_microphone():
        nonlocal listener
        if muted or sending or speaking or (listener is not None and listener.poll() is None):
            return
        # The guard above prevents duplicate listeners and listening during
        # requests, playback, or an explicit mute.
        folder = Path(__file__).resolve().parents[2] / "Whisper"
        try:
            listener = subprocess.Popen(
                # Run the local English model with Whisper's VAD-based mode
                # (--step 0). Capture stdout so read_microphone can parse speech.
                [str(folder / "whisper-stream.exe"), "-m", str(folder / "ggml-base.bin"),
                 "--step", "0", "-l", "en"],
                stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            # Startup errors travel back through a queue for display on Tk.
            listener_errors.put(f"Could not start microphone listener: {error}")
            return
        # The daemon reader waits for Whisper output without blocking interaction.
        threading.Thread(target=read_microphone, args=(listener, mic_generation), daemon=True).start()

    def toggle_microphone():
        nonlocal muted, speech_deadline
        muted = not muted
        mic_button.configure(text="Unmute mic" if muted else "Mute mic")
        if muted:
            # Cancel pending speech so unmuting cannot send an old half-sentence.
            if speech_parts:
                set_response("Speech draft cancelled.")
            speech_parts.clear()
            speech_deadline = None
            stop_microphone()
        else:
            start_microphone()

    mic_button.configure(command=toggle_microphone)

    def request_reply(message, agent, context, was_listening):
        """Send plain values to the backend and queue a reply or readable error."""
        # Runs in a worker thread. Communicate with the UI through the queue.
        try:
            # Send one completed request to the local FastAPI server. This waits
            # for a complete JSON answer with a 300-second request timeout.
            result = requests.post(
                "http://127.0.0.1:8000/chat",
                json={"message": message, "agent": agent, "desktop_context": context,
                      "listening": was_listening},
                timeout=300,
            )
            result.raise_for_status()
            # raise_for_status raises for HTTP errors such as 422 or 500.

            # server.py returns a JSON object containing the completed reply.
            payload = result.json()
            answer = payload["reply"]
            if not isinstance(answer, str):
                raise ValueError("The server returned an invalid reply.")

            commands = payload.get("commands", [])

            if not isinstance(commands, list):
                raise ValueError("Invalid commands response.")

            for command in commands:
                if (
                    not isinstance(command, dict)
                    or command.get("action") != "set_voice_output"
                    or not isinstance(command.get("enabled"), bool)
                ):
                    raise ValueError("Invalid voice command.")

            replies.put((answer, True, commands))
            # True means a successful reply; errors are queued with False below
            # so the UI displays them without speaking them.
        except (requests.RequestException, ValueError, KeyError) as error:
            # Route failures through the same display path as successful replies.
            replies.put((f"Could not get a reply: {error}", False, []))

    def send_message(_event=None):
        """Validate the draft, capture the agent, and launch one HTTP request."""

        # Ignore repeat sends and the placeholder while a request is pending.
        if sending or speaking:
            return

        # Read Tk widgets here, before handing plain text to the worker.
        message = "" if state["placeholder_visible"] else draft.get().strip()
        if not message:
            # The send arrow can submit a visible speech draft before its timer.
            if speech_parts:
                dispatch(" ".join(speech_parts), speech_context)
            return

        draft.delete(0, "end")
        # Typed input carries "unknown"; the desktop hint is collected only for
        # microphone transcripts. Both input sources converge in dispatch().
        dispatch(message, "unknown")

    def dispatch(message, context):
        nonlocal sending, speech_deadline
        sending = True
        speech_parts.clear()
        speech_deadline = None
        # Capture the microphone state before stopping it; send that earlier
        # state to the backend as the request's listening flag.
        was_listening = listener is not None and listener.poll() is None
        stop_microphone()
        send_button.configure(state="disabled")
        agent_button.configure(state="disabled")
        # Freeze selection until completion so the visible agent matches this reply.
        agent = selected_agent.get()
        set_response("Thinking…")

        # The network call runs separately so it cannot block Tk's event loop.
        # A daemon worker does not keep the orb process alive after closing it.
        threading.Thread(
            target=request_reply,
            args=(message, agent, context, was_listening),
            daemon=True,
        ).start()

    def check_replies():
        """Poll the thread-safe queue every 50 ms without blocking Tk."""
        # This callback runs on the UI thread and never waits for a result.
        nonlocal speech_context, speech_deadline
        nonlocal sending, speaking, voice_output_enabled
        # get_nowait raises queue.Empty immediately if no item is available.
        # Each section checks its own queue, then lets the UI continue.
        try:
            error = listener_errors.get_nowait()
        except queue.Empty:
            pass
        else:
            # A failed listener must never auto-send an unfinished draft.
            speech_parts.clear()
            speech_deadline = None
            set_response(error)
            if not opened:
                toggle_chat()
        try:
            answer, success, commands = replies.get_nowait()
        except queue.Empty:
            pass
        else:
            set_response(answer)
            sending = False

            for command in commands:
                voice_output_enabled = command["enabled"]

            if answer and not opened:
                toggle_chat()
            if success and answer.strip() and voice_output_enabled:
                speaking = True

                worker = threading.Thread(
                    target=play_reply,
                    args=(answer,),
                    daemon=True,
                )

                orb_window.after_idle(lambda: orb_window.after(0, worker.start))
            else:
                start_microphone()

        try:
            spoken, started, ended = speech_done.get_nowait()
        except queue.Empty:
            pass
        else:
            if started is not None:
                # Preserve playback timing so delayed microphone text can be
                # compared with answers PT has just spoken.
                recent_playback.append((spoken, started, ended))
            speaking = False
            start_microphone()

        if not sending and not speaking:
            # Accept a queued transcript only while PT is idle.
            send_button.configure(state="normal")
            agent_button.configure(state="normal")
            # Drain queued events before testing the deadline, so a continuation
            # already recognized in this tick cannot be sent as a separate turn.
            while True:
                try:
                    kind, text, context, heard_at, generation = transcripts.get_nowait()
                except queue.Empty:
                    break
                if muted or generation != mic_generation:
                    continue
                if kind == "segment":
                    if is_playback_echo(text, heard_at, recent_playback):
                        continue
                    speech_parts.append(text)
                    speech_context = context
                    # A new segment means the current block is still arriving.
                    speech_deadline = None
                    set_response("You: " + " ".join(speech_parts) + "\n\nListening…")
                    if not opened:
                        toggle_chat()
                elif kind == "end" and speech_parts:
                    speech_deadline = perf_counter() + SPEECH_SEND_DELAY
                    set_response("You: " + " ".join(speech_parts)
                                 + f"\n\nWaiting {SPEECH_SEND_DELAY:g}s for you to continue…")

            if speech_parts and speech_deadline is not None and perf_counter() >= speech_deadline:
                dispatch(" ".join(speech_parts), speech_context)

        # Keep polling after both empty checks and completed requests.
        orb_window.after(50, check_replies)

    # Both input methods share validation, loading state, and request handling.
    send_button.configure(command=send_message)
    draft.bind("<Return>", send_message)
    check_replies()

    def apply_theme(colors):
        """Apply the same palette to input, replies, buttons, and both menus."""
        current_theme.update(colors)
        panel, text = colors["panel"], colors["text"]

        for widget in (content, header, composer):
            widget.configure(bg=panel)

        surface.itemconfigure(capsule, fill=panel)
        draft.configure(bg=panel, fg=colors["muted"] if state["placeholder_visible"] else text,
                        insertbackground=text, selectbackground=colors["hover"],
                        selectforeground=text)

        response.configure(bg=panel, fg=text, selectbackground=colors["hover"],
                           selectforeground=text)

        close_button.configure(bg=panel, fg=text, activebackground=colors["hover"],
                               activeforeground=text, disabledforeground=colors["muted"])

        # Both controls use the same surface and foreground in each palette.
        face = colors["hover"]

        for shell, widget in ((agent_shell, agent_button), (send_shell, send_button),
                              (mic_shell, mic_button)):
            shell.configure(bg=panel)
            shell.itemconfigure("face", fill=face)
            widget.configure(bg=face, fg=text, activebackground=face,
                             activeforeground=text, disabledforeground=colors["muted"])

        menu.configure(bg=panel, fg=text, activebackground=colors["hover"],
                       activeforeground=text)

        if picker.winfo_ismapped():
            draw_choices()

    theme_name = "dark"
    pending_theme = None
    # theme_name is committed; pending_theme tracks the previous screen reading.

    def transition_theme(target, step=1, start=None):
        """Blend RGB channels over ten frames, taking approximately 200 ms."""
        start = current_theme.copy() if start is None else start
        fraction = step / 10
        colors = {}
        for key, end in THEMES[target].items():
            # Interpolate each pair of hexadecimal red, green, and blue digits.
            channels = [
                round(int(start[key][i:i + 2], 16) * (1 - fraction)
                      + int(end[i:i + 2], 16) * fraction)
                for i in (1, 3, 5)
            ]
            colors[key] = "#" + "".join(f"{channel:02x}" for channel in channels)
        apply_theme(colors)
        if step < 10:
            orb_window.after(20, transition_theme, target, step + 1, start)

    def check_background():
        """Sample nearby colors and switch palettes after two consistent readings."""
        nonlocal theme_name, pending_theme
        brightness = background_brightness((orb_window, chat))
        target = theme_name
        if brightness is not None:
            # The gap between thresholds keeps ambiguous gray backgrounds stable.
            if brightness > 0.49:
                target = "light"
            elif brightness < 0.36:
                target = "dark"
        # Require two consistent samples and a neutral band to avoid flickering.
        if target != theme_name and target == pending_theme:
            theme_name = target
            orb_window.status_icon.set_background(target)
            transition_theme(target)
        pending_theme = target
        orb_window.after(900, check_background)

    apply_theme(current_theme)
    # Start theme detection after Tk has had time to position its windows.
    orb_window.after(300, check_background)
    # Tk now handles input, animation timers, and queued replies until Quit.
    orb_window.after_idle(start_microphone)
    try:
        orb_window.mainloop()
    finally:
        # Closing the interface also stops its Whisper subprocess.
        stop_microphone()


if __name__ == "__main__":
    # Launch only when run as a script, so importing does not open desktop windows.
    main()
