import argparse
import base64
import html
import json
import os
import threading
from pathlib import Path

import websocket
from discovery import discover
from gassist_text import TextAssistant
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

TOKEN = Path.home() / ".config/opendeck-google-home/credentials.json"
ACTION = "io.github.mspiechowicz.googlehome.control"
MODES = {"toggle": "Toggle", "on": "Turn on", "off": "Turn off", "custom": ""}
# Only bundled 24-unit artwork can be selected by a profile.
ICONS = {
    path.stem: path.read_text().split(">", 1)[1].split("</svg>")[0]
    for path in Path(__file__).with_name("icons").glob("*.svg")
}


def login(client):
    flow = InstalledAppFlow.from_client_secrets_file(
        client, ["https://www.googleapis.com/auth/assistant-sdk-prototype"]
    )
    credentials = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent")
    if not credentials.refresh_token:
        raise SystemExit("Google did not provide offline access.")
    os.umask(0o077)
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    temp = TOKEN.with_suffix(".tmp")
    temp.write_text(credentials.to_json())
    temp.chmod(0o600)
    temp.replace(TOKEN)


def command(settings):
    mode = settings.get("mode", "toggle")
    value = settings.get("command" if mode == "custom" else "device", "").strip()
    if not value or mode not in MODES:
        return ""
    return f"{MODES[mode]} {value}".strip()


def assist(query, language):
    credentials = Credentials.from_authorized_user_file(TOKEN)
    with TextAssistant(credentials, language_code=language, deadline_sec=12) as assistant:
        assistant.assist(query)


def image(settings, status):
    name = settings.get("label") or settings.get("device") or "Google Home"
    label = html.escape(name[:11])
    color = "#ff7979" if status in ("Error", "Sign in") else "#ffcb64"
    icon = ICONS.get(settings.get("icon"), ICONS["google"])
    size = 17 if len(name) < 10 else 14
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="144" height="144" viewBox="0 0 144 144">
    <rect width="144" height="144" rx="10" fill="#0d1117"/>
    <rect x="9" y="9" width="126" height="126" rx="14" fill="{color}" fill-opacity=".06"
          stroke="{color}" stroke-opacity=".46" stroke-width="2"/>
    <g transform="translate(43.2 19) scale(2.4)">{icon}</g>
    <g font-family="sans-serif" text-anchor="middle" font-weight="bold">
    <text x="72" y="98" font-size="{size}" fill="#f3f5f7">{label}</text>
    <text x="72" y="121" font-size="14" fill="{color}">{html.escape(status)}</text>
    </g></svg>'''
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


class Plugin:
    def __init__(self, socket):
        self.socket = socket
        self.keys = {}
        self.busy = set()
        self.scanning = set()
        self.lock = threading.Lock()

    def draw(self, context, status=None):
        settings = self.keys[context]
        if not status:
            if not TOKEN.is_file():
                status = "Sign in"
            else:
                status = settings.get("mode", "toggle").capitalize() if command(settings) else "Set up"
        self.socket.send(json.dumps(dict(event="setImage", context=context,
                                         payload=dict(image=image(settings, status), target=0, state=0))))

    def scan(self):
        try:
            payload = dict(type="devices", devices=discover())
        except Exception as exc:
            print("Discovery failed:", type(exc).__name__, flush=True)
            payload = dict(type="devices", error=True)
        with self.lock:
            contexts, self.scanning = self.scanning, set()
        for ctx in contexts:
            self.socket.send(json.dumps(dict(event="sendToPropertyInspector", action=ACTION,
                                             context=ctx, payload=payload)))

    def event(self, msg):
        if msg.get("action") != ACTION:
            return
        ctx, event = msg["context"], msg["event"]
        with self.lock:
            if event == "sendToPlugin" and msg.get("payload", {}).get("type") == "authStatus":
                self.socket.send(json.dumps(dict(event="sendToPropertyInspector", action=ACTION,
                    context=ctx, payload=dict(type="authStatus", configured=TOKEN.is_file()))))
                if ctx in self.keys and ctx not in self.busy:
                    self.draw(ctx)
            elif event == "sendToPlugin" and msg.get("payload", {}).get("type") == "discover":
                start = not self.scanning
                self.scanning.add(ctx)
                if start:
                    threading.Thread(target=self.scan, daemon=True).start()
            elif event == "willDisappear":
                self.keys.pop(ctx, None)
                self.scanning.discard(ctx)
            elif event in ("willAppear", "didReceiveSettings", "keyDown"):
                settings = msg.get("payload", {}).get("settings", self.keys.get(ctx, {}))
                if event != "keyDown":
                    self.keys[ctx] = settings
                    self.draw(ctx)
                elif ctx not in self.busy and command(settings):
                    self.keys[ctx] = settings
                    self.busy.add(ctx)
                    self.draw(ctx, "Sending…")
                    threading.Thread(target=self.press, args=(ctx, settings), daemon=True).start()

    def press(self, ctx, settings):
        try:
            language = settings.get("language") if settings.get("mode") == "custom" else None
            assist(command(settings), language or "en-US")
            status = "Sent"
        except FileNotFoundError:
            status = "Sign in"
        except Exception as exc:
            print("Assistant request failed:", type(exc).__name__, flush=True)
            status = "Error"
        with self.lock:
            self.busy.discard(ctx)
            if self.keys.get(ctx) is settings:
                self.draw(ctx, status)
                timer = threading.Timer(2, self.restore, args=(ctx, settings))
                timer.daemon = True
                timer.start()

    def restore(self, ctx, settings):
        with self.lock:
            if self.keys.get(ctx) is settings and ctx not in self.busy:
                self.draw(ctx)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--login")
    parser.add_argument("-port", type=int)
    parser.add_argument("-pluginUUID")
    parser.add_argument("-registerEvent")
    args, _ = parser.parse_known_args()
    if args.login:
        login(args.login)
    else:
        ws = websocket.create_connection(f"ws://127.0.0.1:{args.port}")
        ws.send(json.dumps(dict(event=args.registerEvent, uuid=args.pluginUUID)))
        plugin = Plugin(ws)
        while raw := ws.recv():
            plugin.event(json.loads(raw))
