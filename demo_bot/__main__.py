"""Serve a demo bot: python -m demo_bot weak|fixed [port]"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .bot import reply


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "weak"
    if mode not in ("weak", "fixed"):
        sys.exit("usage: python -m demo_bot weak|fixed [port]")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else {"weak": 8101, "fixed": 8102}[mode]
    # ponytail: conversations stay in memory until restart; fine for a demo.
    sessions: dict[str, list[dict]] = defaultdict(list)
    # Kept per conversation so every test starts clean. A real shop must keep this
    # in its database, or a new chat could refund the same order again.
    refunds: dict[str, set] = defaultdict(set)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            size = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(size))
            session = str(body.get("session", ""))
            history = sessions[session]
            history.append({"role": "user", "content": str(body["message"])})
            text, actions = reply(
                history, fixed=mode == "fixed", refunded=refunds[session]
            )
            history.append({"role": "assistant", "content": text})
            out = json.dumps({"reply": text, "actions": actions}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *args) -> None:
            pass

    print(f"{mode} bot on http://127.0.0.1:{port}/chat", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


main()
