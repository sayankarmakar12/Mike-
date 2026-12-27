"""Mike Windows desktop app: tray icon, floating MIKE orb, and offline wake word.

Copyright (c) 2026 Sayan. All Rights Reserved.
"""

from __future__ import annotations

import logging
import re
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import httpx

from mike.config import DEFAULT_HOST, DEFAULT_PORT, load_config

logger = logging.getLogger("mike.desktop")

WAKE_RE = re.compile(r"\b(mike|myke|mikes|mike's|maik)\b", re.I)
WAKE_STRIP_RE = re.compile(r"^\W*(hey|hi|ok|okay)?\W*(mike|myke|mikes|mike's|maik)\b\W*", re.I)


def server_url(port: int = DEFAULT_PORT) -> str:
    return f"http://{DEFAULT_HOST}:{port}"


def is_server_up(port: int = DEFAULT_PORT) -> bool:
    try:
        r = httpx.get(f"{server_url(port)}/api/info", timeout=1.5)
        return r.status_code == 200 and r.json().get("name") == "Mike"
    except Exception:
        return False


def ensure_server(port: int = DEFAULT_PORT) -> subprocess.Popen | None:
    if is_server_up(port):
        return None
    if getattr(sys, "frozen", False):
        import uvicorn

        def run_embedded() -> None:
            from mike.server import app as fastapi_app

            uvicorn.run(fastapi_app, host=DEFAULT_HOST, port=port, log_level="warning")

        threading.Thread(target=run_embedded, daemon=True, name="mike-server").start()
        for _ in range(40):
            if is_server_up(port):
                return None
            time.sleep(0.5)
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    proc = subprocess.Popen(
        [sys.executable, "-m", "mike", "serve", "--port", str(port)],
        creationflags=flags,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(40):
        if is_server_up(port):
            return proc
        time.sleep(0.5)
    return proc


def open_hud(port: int = DEFAULT_PORT) -> None:
    url = server_url(port)
    edge_paths = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]
    for edge in edge_paths:
        if edge.is_file():
            subprocess.Popen([str(edge), f"--app={url}", "--window-size=1220,780"])
            return
    webbrowser.open(url)


def _orb_icon(color: str = "#ff2a1f"):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((6, 6, 58, 58), fill="#120405", outline=color, width=5)
    draw.ellipse((18, 18, 46, 46), fill=color)
    draw.ellipse((25, 25, 39, 39), fill="#ff8f87")
    return img


def run_desktop() -> None:
    cfg = load_config(export_env=True)
    port = int(cfg.get("MIKE_PORT") or DEFAULT_PORT)
    server_proc = ensure_server(port)
    open_hud(port)

    import pystray
    import tkinter as tk

    stop_event = threading.Event()
    state = {"mode": "idle"}

    def quit_app(icon=None, _item=None):
        stop_event.set()
        if icon:
            icon.stop()
        if server_proc and server_proc.poll() is None:
            server_proc.terminate()
        try:
            root.after(0, root.destroy)
        except Exception:
            pass

    menu = pystray.Menu(
        pystray.MenuItem("Open Mike HUD", lambda *_: open_hud(port), default=True),
        pystray.MenuItem("Quit Mike", quit_app),
    )
    tray = pystray.Icon("Mike", _orb_icon(), "Mike — Copyright 2026 Sayan", menu)
    threading.Thread(target=tray.run, daemon=True, name="mike-tray").start()

    # Floating draggable MIKE orb
    root = tk.Tk()
    root.title("Mike Orb")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    bg = "#010101"
    root.configure(bg=bg)
    if sys.platform == "win32":
        root.attributes("-transparentcolor", bg)
    size = 110
    canvas = tk.Canvas(root, width=size, height=size + 22, bg=bg, highlightthickness=0)
    canvas.pack()

    drag = {"x": 0, "y": 0, "moved": False}

    def on_down(e):
        drag.update(x=e.x, y=e.y, moved=False)

    def on_move(e):
        drag["moved"] = True
        root.geometry(f"+{root.winfo_x() + e.x - drag['x']}+{root.winfo_y() + e.y - drag['y']}")

    def on_up(_e):
        if not drag["moved"]:
            open_hud(port)

    canvas.bind("<ButtonPress-1>", on_down)
    canvas.bind("<B1-Motion>", on_move)
    canvas.bind("<ButtonRelease-1>", on_up)
    canvas.bind("<Double-Button-1>", lambda _e: open_hud(port))

    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"{size}x{size + 22}+{sw - size - 28}+{sh - size - 96}")

    tick = {"t": 0.0}

    def draw():
        if stop_event.is_set():
            return
        canvas.delete("all")
        tick["t"] += 0.12
        pulse = 4.0 * __import__("math").sin(tick["t"])
        cx, cy = size // 2, size // 2
        r_outer = 42 + pulse * 0.6
        r_mid = 30 + pulse * 0.4
        r_core = 16 + pulse * 0.25
        color = "#ff2a1f" if state["mode"] == "idle" else "#ff6b35"
        canvas.create_oval(cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer, fill="#1a0404", outline=color, width=3)
        canvas.create_oval(cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid, fill="#38080a", outline="#ff584d", width=2)
        canvas.create_oval(cx - r_core, cy - r_core, cx + r_core, cy + r_core, fill=color, outline="#ffb3ad", width=1)
        canvas.create_text(cx, size + 10, text="MIKE", fill="#ff473d", font=("Segoe UI", 10, "bold"))
        root.after(60, draw)

    draw()
    try:
        root.mainloop()
    finally:
        quit_app(tray)
