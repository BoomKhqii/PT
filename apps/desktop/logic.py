import re
from difflib import SequenceMatcher  # Compares recognized words with PT's speech.
import ctypes
from ctypes import wintypes 
from statistics import median
import tkinter as tk

from pathlib import Path
import math
from time import perf_counter  # Elapsed-time clock for animation and audio timing.


# Whisper may output bracketed sound descriptions. Compile this pattern once so
# speech filtering and echo matching can remove those labels from every segment.
SOUND_LABEL = re.compile(
    r"(?:\[|\()\s*(?:clapping|applause|silence|no (?:sound|speech|noise)|"
    r"blank[_ ]audio|music(?: playing)?|background noise|laughter|inaudible)"
    r"\s*(?:\]|\))", re.IGNORECASE
)

def has_speech(text):
    # Strip known sound labels, then require at least one Unicode letter or digit.
    # [^\W_] excludes punctuation, whitespace, and underscores.
    return bool(re.search(r"[^\W_]", SOUND_LABEL.sub("", text)))

def is_playback_echo(text, heard_at, recent_playback):
    # Detect microphone transcripts that repeat something PT recently said.
    def words(value):
        # Normalize case and punctuation, remove sound labels, and normalize
        # Whisper's "jah" spelling to "ja" before comparing word sequences.
        return re.findall(r"\w+", SOUND_LABEL.sub("", value).casefold().replace("jah", "ja"))

    heard = words(text)
    if not heard:
        return False
    # Each saved playback contains its answer and start/end perf_counter readings.
    for reply, start, end in recent_playback:
        # Whisper emits a segment after the sound and a pause.
        if not start <= heard_at <= end + 5:
            continue
        spoken = words(reply)
        # Compare against every equally sized section of the spoken answer:
        # the microphone can pick up just part of PT's sentence.
        for i in range(len(spoken)):
            fragment = spoken[i:i + len(heard)]
            if heard == fragment:
                return True
            # Longer fragments also allow approximate matches for transcription
            # errors. Short fragments require exact matches to reduce false hits.
            if len(heard) >= 5 and SequenceMatcher(None, heard, fragment).ratio() >= 0.88:
                return True
    return False # disregards if rika hears herself

def listening_context():
    """Return a coarse desktop hint when Whisper delivers a segment."""
    user32 = ctypes.windll.user32
    # Declare the native return type so a window handle fits on 64-bit Windows.
    user32.GetForegroundWindow.restype = wintypes.HWND
    title = ctypes.create_unicode_buffer(1024)
    # GetWindowTextW writes Unicode text into the buffer passed as its second
    # argument. The third argument specifies the buffer capacity.
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW(user32.GetForegroundWindow(), title, len(title))
    # Read the active window's title and compare without case sensitivity.
    if "youtube" in title.value.casefold():
        return "youtube"
    state = ctypes.c_int()
    # Pass a pointer so Windows can write the notification-state code into state.
    # Zero is the API's successful return code; the state is read separately.
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
        # QUNS_RUNNING_D3D_FULL_SCREEN.
        if state.value == 3:
            return "direct3d_fullscreen"
    # Covers other desktops and failure to obtain the notification state.
    return "unknown"

def background_brightness(windows):
    """Sample nearby desktop pixels outside PT's visible windows on Windows."""
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    # Declare native argument and return types, including full-size handles on
    # 64-bit Windows. GetDC acquires a screen drawing context; GetPixel reads it.
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    gdi32.GetPixel.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.GetPixel.restype = wintypes.DWORD
    # Measure only mapped (currently visible) windows in desktop coordinates.
    bounds = [(w.winfo_rootx(), w.winfo_rooty(),
               w.winfo_rootx() + w.winfo_width(),
               w.winfo_rooty() + w.winfo_height())
              for w in windows if w.winfo_ismapped()]
    # Virtual desktop bounds include monitors with negative screen coordinates.
    left, top = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    right = left + user32.GetSystemMetrics(78)
    bottom = top + user32.GetSystemMetrics(79)
    dc = user32.GetDC(None)
    if not dc:
        return None
    samples = []
    try:
        for x1, y1, x2, y2 in bounds:
            points = []
            # Sample three positions along each edge, 12 pixels outside the UI.
            # This approximates the background without reading our own colors.
            for fraction in (0.2, 0.5, 0.8):
                x = round(x1 + (x2 - x1) * fraction)
                y = round(y1 + (y2 - y1) * fraction)
                points.extend(((x, y1 - 12), (x, y2 + 12),
                               (x1 - 12, y), (x2 + 12, y)))
            for x, y in points:
                # Skip positions beyond the desktop or inside either PT window.
                if not (left <= x < right and top <= y < bottom):
                    continue
                if any(a <= x < c and b <= y < d for a, b, c, d in bounds):
                    continue
                color = gdi32.GetPixel(dc, x, y)
                # Windows reports an unreadable pixel with this sentinel value.
                if color == 0xFFFFFFFF:
                    continue
                r, g, b = color & 255, (color >> 8) & 255, (color >> 16) & 255
                # COLORREF packs red into the lowest byte. Weight green most
                # heavily to estimate perceived brightness between zero and one.
                samples.append((0.2126 * r + 0.7152 * g + 0.0722 * b) / 255)
    finally:
        # Always release the context, even if sampling raises an exception.
        user32.ReleaseDC(None, dc)
    # The median reduces the effect of individual bright details or text.
    return median(samples) if samples else None# UI contrast theme

def make_draggable(widget, window, on_click=None):
    """Move a window with this widget; optionally treat a short gesture as a click."""
    # Use screen coordinates so movement stays consistent as the window moves.
    start = None
    dragging = False

    def press(event):
        """Remember where the mouse and window were when the gesture began."""
        nonlocal start, dragging
        start = (event.x_root, event.y_root, window.winfo_x(), window.winfo_y())
        dragging = False

    def move(event):
        """Apply the mouse displacement to the original window position."""
        nonlocal dragging
        if start is None:
            return
        mouse_x, mouse_y, window_x, window_y = start
        dx, dy = event.x_root - mouse_x, event.y_root - mouse_y
        # Small movements still count as clicks and can toggle the chat panel.
        if dragging or math.hypot(dx, dy) >= 5:
            dragging = True
            window.geometry(f"+{window_x + dx}+{window_y + dy}")

    def release(_event):
        """Trigger the click action only when the gesture did not become a drag."""
        nonlocal start
        if start is not None and not dragging and on_click is not None:
            on_click()
        start = None

    widget.bind("<ButtonPress-1>", press)
    widget.bind("<B1-Motion>", move)
    widget.bind("<ButtonRelease-1>", release)

class StatusIcon:
    """Manual animation controls. Call these methods on the Tk UI thread."""

    def __init__(self, canvas):
        """Load the ring-to-character sprite strip and display its first frame."""
        self.canvas = canvas
        self.palettes = {}
        for backdrop, tone in (("dark", "pearl"), ("light", "ink")):
            path = Path(__file__).with_name("assets") / f"ring-rika-{tone}.png"
            sheet = tk.PhotoImage(master=canvas, file=str(path))
            frames = []
            for x in range(0, sheet.width(), 80):
                frame = tk.PhotoImage(master=canvas, width=80, height=80)
                frame.tk.call(str(frame), "copy", str(sheet), "-from", x, 0, x + 80, 80)
                frames.append(frame)
            self.palettes[backdrop] = frames
        self.frames = self.palettes["dark"]
        self.index = 0
        self.item = canvas.create_image(40, 40, image=self.frames[0])
        self.timer = None
        self.active = False

    def set_background(self, backdrop):
        """Switch ink while preserving the current sprite animation frame."""
        self.frames = self.palettes[backdrop]
        self.canvas.itemconfigure(self.item, image=self.frames[self.index])

    def transform_to_rika(self):
        """Start the transition once; repeated calls while active do nothing."""
        if not self.active:
            self.active = True
            self._play(1)

    def _play(self, index):
        """Display the next sprite frame, then start the idle breathing motion."""
        # Schedule frames on Tk's event loop so input and dragging stay responsive.
        self.index = index
        self.canvas.itemconfigure(self.item, image=self.frames[index])
        if index + 1 < len(self.frames):
            self.timer = self.canvas.after(160, self._play, index + 1)
        else:
            self._breathe(perf_counter())

    def _breathe(self, started):
        """Use elapsed time for a repeating five-second vertical motion."""
        # After the transition, gently move the final frame up and down.
        phase = (perf_counter() - started) * math.tau / 5
        self.canvas.coords(self.item, 40, 40 + math.sin(phase))
        self.timer = self.canvas.after(100, self._breathe, started)

    def return_to_ring(self):
        """Stop animation and restore the original ring image and position."""
        # Cancel the pending animation before restoring the idle frame.
        self.active = False
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None
        self.canvas.coords(self.item, 40, 40)
        self.index = 0
        self.canvas.itemconfigure(self.item, image=self.frames[0])

