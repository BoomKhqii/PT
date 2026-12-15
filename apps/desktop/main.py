import tkinter as tk
from time import perf_counter  # Elapsed-time clock for animation and audio timing.

import queue  # Safely carries replies from the HTTP thread to the UI thread.
import threading  # Keeps waiting for a reply from freezing the interface.
import requests  # Sends a message and selected agent to PT's local backend.

from logic import StatusIcon, make_draggable, listening_context, has_speech, is_playback_echo, background_brightness

from orb import orb

import state

import re
from collections import deque  # Bounded playback history used for echo detection.
import subprocess  # Starts and stops the external Whisper microphone process.
from pathlib import Path
from piper import PiperVoice  # Loads the local text-to-speech voice model.
# Package execution and direct script execution need different import paths.

from uuid import uuid4

from idle_behaviour import ExtractionError, MeetingCapture, extract_meeting, start_reader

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
SPEECH_SEND_DELAY = 2.5
# Theme names describe the desktop behind PT. The panel contrasts with it.
# muted is placeholder/disabled text; hover is the selected or hovered surface.
THEMES = {
    "light": {"panel": "#14171b", "text": "#f0f2f5", "muted": "#aeb6c0",
             "hover": "#30353c"},
    "dark": {"panel": "#edf0f3", "text": "#171d25", "muted": "#515e6c",
              "hover": "#d2d9e0"},
}

def idle_extraction_request(message, thread_id, meeting_id, recording, attempt):
    result = requests.post(
        "http://127.0.0.1:8000/chat",
        json={
            "message": message,
            "agent": "idle",
            "desktop_context": "unknown",
            "listening": True,
            "thread_id": thread_id,
            "meeting_id": meeting_id,
            "recording": recording,
            "extraction_attempt": attempt,
        },
        timeout=(5, 660),
    )

    if not result.ok:
        reason = f"HTTP {result.status_code}"
        if result.status_code == 502:
            try:
                diagnostic = result.json()["detail"]["idle_error"]
                if isinstance(diagnostic, str) and re.fullmatch(r"[\w .,()?/-]{1,160}", diagnostic):
                    reason += f" ({diagnostic})"
            except (KeyError, TypeError, ValueError):
                pass
        raise ExtractionError(reason)

    payload = result.json()
    extracted = payload.get("idle") if isinstance(payload, dict) else None

    if not isinstance(extracted, dict):
        raise ExtractionError("Server response is missing idle results.")

    return extracted

def main():
    """Build the interface and start Tk's event loop."""
    capture = MeetingCapture()
    capture.recover_meetings()

    # Keep the outgoing agent selected until its reader, reply and playback finish.
    quit_target = object()
    pending_agent = None
    switch_was_listening = False

    def request_agent_change(target):
        nonlocal pending_agent, switch_was_listening, speech_deadline
        if target == selected_agent.get() or sending or speaking:
            return
        if pending_agent is not None:
            if target is quit_target:
                pending_agent = quit_target
            return

        switch_was_listening = listener is not None and listener.poll() is None
        try:
            stop_microphone(drain=True)
        except OSError as error:
            set_response(f"Could not stop microphone: {error}")
            if not state.opened:
                toggle_chat()
            return
        pending_agent = target
        speech_deadline = None
        for button in (agent_button, send_button, mic_button):
            button.configure(state="disabled")

    orb_window, picker, selected_agent, ui_state, mic_shell, mic_button, agent_shell, agent_button, send_shell, send_button, current_theme, draw_choices, content, header, composer, size, width, height, chat, surface, response_box, capsule, controls, draft, close_button = orb(request_agent_change)

    speaking = False
    voice_output_enabled = True
    thread_id = str(uuid4())  # Generate a unique thread ID for the conversation

    def set_response(text):
        """Set preview content and resize the panel. Call on the Tk UI thread."""
        state.response_text = str(text)

        # Temporarily unlock the display to replace its text, then make it read-only.
        state.response.configure(state="normal")
        state.response.delete("1.0", "end")
        state.response.insert("1.0", state.response_text)
        state.response.configure(state="disabled")
        position_chat()

    # Expose the display callback for callers running on the Tk UI thread.
    orb_window.set_response = set_response

    def position_chat(_event=None):
        """Follow the orb, measure the reply, and clip the panel to its slide width."""
        if not state.progress:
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

        for paragraph in state.response_text.split("\n"):
            used = 0
            lines += 1
            for word in paragraph.split():
                pixels = state.response_font.measure(word + " ")
                if used and used + pixels > line_width:
                    lines += 1
                    used = 0
                lines += max(0, (pixels - 1) // line_width)
                used += pixels % line_width

        response_height = min(300, max(64, lines * state.response_font.metrics("linespace") + 24))
       
       # Cap the reply height; the Text widget can still scroll longer replies.
        response_height = min(response_height, max(40, orb_window.winfo_screenheight() - height - 12))
        has_response = bool(state.response_text.strip())
       
       # Reserve space above the input only while there is a reply or status.
        offset = response_height + 8 if has_response else 0
        total_height = height + offset
        panel_y = max(0, min(y - offset, orb_window.winfo_screenheight() - total_height))
        visible = max(1, round(panel_width * state.progress))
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
        # Each scheduled tick moves toward the latest open or closed target.
        state.progress = min(1.0, state.progress + 0.065) if state.opened else max(0.0, state.progress - 0.065)
        if state.progress:
            position_chat()
            if state.chat.state() == "withdrawn":
                state.chat.deiconify()
                orb_window.lift()
        else:
            state.chat.withdraw()

        if 0 < state.progress < 1:
            state.animation = orb_window.after(15, animate)
        else:
            state.animation = None
            if state.opened:
                draft.focus_set()

    def toggle_chat():
        """Reverse the target while allowing an in-progress animation to continue."""
        state.opened = not state.opened
        # An existing animation will pick up the new target on its next tick.
        if state.animation is None:
            animate()

    def close_chat():
        """Request a closing animation if the panel is currently opening or open."""
        if state.opened:
            toggle_chat()

    def quit_desktop():
        if selected_agent.get() == "idle":
            request_agent_change(quit_target)
        else:
            orb_window.destroy()

    menu = tk.Menu(orb_window, tearoff=False)
    menu.add_command(label="Quit PT Orb", command=quit_desktop)
    orb_window.protocol("WM_DELETE_WINDOW", quit_desktop)

    def show_menu(event):
        """Open the right-click quit menu and release its mouse grab afterward."""
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    make_draggable(state.canvas, orb_window, toggle_chat)
    state.canvas.bind("<Button-3>", show_menu)
    state.close_button.configure(command=close_chat)
    # Follow the orb whenever its window moves or changes size.
    orb_window.bind("<Configure>", position_chat)
    state.chat.bind("<Escape>", lambda _event: close_chat())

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
    mic_reader = None
    muted = False
    # Queued events from older microphone generations are discarded.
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
                    message = re.sub(r'\[[^\]]*\]', '', segment.group(1)).strip()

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
            listener_errors.put((generation, f"Microphone listener stopped (exit {exit_code})."))

    def stop_microphone(*, drain=False):
        nonlocal listener, mic_generation
        process = listener
        # Clear the shared reference before terminating so read_microphone()
        # can distinguish an intentional stop from an unexpected exit.
        listener = None
        # A switch keeps this generation valid until the reader reaches EOF.
        if not drain:
            mic_generation += 1
        # poll() returns None while the process is still running.
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                listener = process
                raise
            if not drain:
                process.wait()

    def start_microphone():
        nonlocal listener, mic_reader
        if muted or sending or speaking or pending_agent is not None:
            return
        if listener is not None and listener.poll() is None:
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
            listener_errors.put((mic_generation, f"Could not start microphone listener: {error}"))
            return
        # The daemon reader waits for Whisper output without blocking interaction.
        mic_reader = threading.Thread(target=read_microphone, args=(listener, mic_generation), daemon=True)
        mic_reader.start()

    def toggle_microphone():
        nonlocal muted, speech_deadline
        if pending_agent is not None:
            return
        idle = selected_agent.get() == "idle"
        if idle and not muted:
            drain_transcripts()
        muted = not muted
        mic_button.configure(text="Unmute mic" if muted else "Mute mic")
        if muted:
            if speech_parts and not idle:
                set_response("Speech draft cancelled.")
                speech_parts.clear()
            speech_deadline = None
            stop_microphone()
        else:
            if idle and speech_parts:
                speech_deadline = perf_counter() + SPEECH_SEND_DELAY
            start_microphone()

    mic_button.configure(command=toggle_microphone)

    def request_reply(message, agent, context, was_listening):
        """Send plain values to the backend and queue a reply or readable error."""
        # Runs in a worker thread. Communicate with the UI through the queue.
        try:
            result = requests.post(
                "http://127.0.0.1:8000/chat",
                json={"message": message, "agent": agent, "desktop_context": context,
                      "listening": was_listening, "thread_id": thread_id},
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

            replies.put((answer, True, commands, None))

        except (requests.RequestException, ValueError, KeyError) as error:
            # Route failures through the same display path as successful replies.
            replies.put((f"Could not get a reply: {error}", False, [], None))

    def send_message(_event=None):
        """Send a typed message or submit the current speech draft."""

        # Ignore repeat sends and the placeholder while a request is pending.
        if sending or speaking or pending_agent is not None:
            return

        # Read Tk widgets here, before handing plain text to the worker.
        message = "" if ui_state["placeholder_visible"] else draft.get().strip()
        if not message:
            # The send arrow can submit a visible speech draft before its timer.
            if speech_parts:
                dispatch(" ".join(speech_parts), speech_context, from_speech=True)
            return

        if dispatch(message, "unknown"):
            draft.delete(0, "end")

    def dispatch(message, context, *, from_speech=False):
        nonlocal sending, speech_deadline

        agent = selected_agent.get()

        if agent == "idle":
            try:
                capture.append_idle_capture(message)
            except OSError as error:
                if from_speech:
                    speech_deadline = None

                set_response(f"Could not save transcript: {error}")
                return False

            if from_speech:
                speech_parts.clear()
                speech_deadline = None

            set_response(f"Captured: {message}")
            return True

        sending = True
        speech_deadline = None

        if pending_agent is not None:
            # The switch already stopped the mic. Keep the draft until success.
            was_listening = switch_was_listening
        else:
            speech_parts.clear()
            was_listening = listener is not None and listener.poll() is None
            stop_microphone()

        send_button.configure(state="disabled")
        agent_button.configure(state="disabled")

        # Freeze selection until completion so the visible agent matches this reply.
        set_response("Thinking…")

        # The network call runs separately so it cannot block Tk's event loop.
        # A daemon worker does not keep the orb process alive after closing it.
        threading.Thread(
            target=request_reply,
            args=(message, agent, context, was_listening),
            daemon=True,
        ).start()

        return True

    def drain_transcripts():
        """Collect recognized speech before testing deadlines or ending capture."""
        nonlocal speech_context, speech_deadline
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
                if not state.opened:
                    toggle_chat()
            elif kind == "end" and speech_parts:
                speech_deadline = perf_counter() + SPEECH_SEND_DELAY

    def finish_idle_meeting():
        if speech_parts and not dispatch(" ".join(speech_parts), speech_context, from_speech=True):
            return False
        try:
            capture.finish_meeting()
        except (OSError, ValueError) as error:
            set_response(f"Could not finish meeting: {error}")
            return False
        return True

    def finish_switch(success):
        nonlocal pending_agent, speech_context
        if success:
            selected_agent.set(pending_agent)
            speech_context = "unknown"
        elif not state.opened:
            toggle_chat()
        pending_agent = None
        mic_button.configure(state="normal")
        start_microphone()

    def outgoing_speech_finished():
        """Poll without joining on Tk. A stopped reader cannot enqueue more lines."""
        nonlocal mic_reader, mic_generation
        if mic_reader is not None:
            if mic_reader.is_alive():
                return False
            mic_reader = None
            drain_transcripts()
            mic_generation += 1

        if selected_agent.get() == "idle":
            if not finish_idle_meeting():
                finish_switch(False)
                return False
        elif speech_parts:
            dispatch(" ".join(speech_parts), speech_context, from_speech=True)
            return False
        return True

    def handle_idle_limit():
        """Consume reader notifications on Tk, using the normal A2 switch path."""
        try:
            folder, error = capture.limit_events.get_nowait()
        except queue.Empty:
            return
        if (selected_agent.get() != "idle" or folder != capture.active_meeting
                or pending_agent is not None):
            return
        if error is not None:
            set_response(f"Idle token count unavailable. Switch manually to end the meeting. {error}")
            if not state.opened:
                toggle_chat()
            return
        request_agent_change("general")

    def check_replies():
        """Poll the thread-safe queue every 50 ms without blocking Tk."""
        # This callback runs on the UI thread and never waits for a result.

        nonlocal speech_deadline
        nonlocal sending, speaking, voice_output_enabled

        # get_nowait raises queue.Empty immediately if no item is available.
        # Each section checks its own queue, then lets the UI continue.
        try:
            generation, error = listener_errors.get_nowait()
        except queue.Empty:
            pass
        else:
            # A failed listener must never auto-send an unfinished draft.
            if generation == mic_generation and pending_agent is None:
                if selected_agent.get() != "idle":
                    speech_parts.clear()
                speech_deadline = None
                set_response(error)
                if not state.opened:
                    toggle_chat()

        try:
            answer, success, commands, idle_result = replies.get_nowait()
        except queue.Empty:
            pass
        else:
            set_response(answer)
            sending = False
            if pending_agent is not None and success:
                speech_parts.clear()

            for command in commands:
                voice_output_enabled = command["enabled"]

            if answer and not state.opened:
                toggle_chat()
            if success and answer.strip() and voice_output_enabled:
                speaking = True

                worker = threading.Thread(
                    target=play_reply,
                    args=(answer,),
                    daemon=True,
                )

                orb_window.after_idle(lambda: orb_window.after(0, worker.start))
            elif not success and pending_agent is not None:
                finish_switch(False)
            else:
                start_microphone()

        # Check for completed speech playback and queue it for display.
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

        handle_idle_limit()
        if pending_agent is not None and not sending and not speaking and outgoing_speech_finished():
            if pending_agent is quit_target:
                orb_window.destroy()
                return
            finish_switch(True)

        if not sending and not speaking and pending_agent is None:
            # Accept a queued transcript only while PT is idle.
            send_button.configure(state="normal")
            agent_button.configure(state="normal")
            drain_transcripts()

            if speech_parts and speech_deadline is not None and perf_counter() >= speech_deadline:
                dispatch(" ".join(speech_parts), speech_context, from_speech=True)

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
        draft.configure(bg=panel, fg=colors["muted"] if ui_state["placeholder_visible"] else text,
                        insertbackground=text, selectbackground=colors["hover"],
                        selectforeground=text)

        state.response.configure(bg=panel, fg=text, selectbackground=colors["hover"],
                           selectforeground=text)

        state.close_button.configure(bg=panel, fg=text, activebackground=colors["hover"],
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

    def extraction_worker():
        # This worker never holds up the switch to General or the token counter.
        while (folder := capture.finished.get()) is not None:
            try:
                extract_meeting(folder, idle_extraction_request)
            except Exception as error:
                print(f"Extraction stopped for {folder.name} ({type(error).__name__})")

    threading.Thread(
        target=extraction_worker,
        daemon=True,
    ).start()

    threading.Thread(
        target=start_reader,
        args=(capture,),
        daemon=True,
    ).start()

    apply_theme(current_theme)
    # Start theme detection after Tk has had time to position its windows.
    orb_window.after(300, check_background)
    # Tk now handles input, animation timers, and queued replies until Quit.
    orb_window.after_idle(start_microphone)
    try:
        orb_window.mainloop()
    finally:
        capture.saved.put(None)
        capture.finished.put(None)
        stop_microphone()


if __name__ == "__main__":
    # Launch only when run as a script, so importing does not open desktop windows.
    main()
