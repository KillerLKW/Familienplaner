"""Local QA only: a fake Bring! account and controls for network/write failures."""
import argparse
import json
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from bring_sync import BringService
from test_bring import CONFIG, FakeAdapter

CONTROLS = '''<div style="padding:16px;border:2px solid #818b9f;margin:16px" aria-label="Nur lokale Teststeuerung">
<button id="qa-offline" type="button">QA Ausfall</button><button id="qa-online" type="button">QA Verbindung wiederherstellen</button>
<button id="qa-fail-write" type="button">QA Schreibfehler</button><button id="qa-external" type="button">QA In Bring abhaken</button>
</div><script>for(const action of ['offline','online','fail-write','external'])document.getElementById('qa-'+action).onclick=()=>fetch('./qa/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action})});</script>'''


class Preview(server.Planner):
    def do_GET(self):
        if self.path == "/":
            html = (server.ROOT / "web/index.html").read_text(encoding="utf-8")
            return self.reply(200, html.replace("</body>", CONTROLS + "</body>").encode(), "text/html")
        return super().do_GET()

    def do_POST(self):
        if self.path == "/qa/control":
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            action = body["action"]
            adapter = self.server.shopping.adapter
            if action == "offline":
                adapter.fail_reads = True
            elif action == "online":
                adapter.fail_reads = adapter.fail_writes = False
            elif action == "fail-write":
                adapter.fail_writes = True
            elif action == "external":
                adapter.data["recent"].extend(adapter.data["items"])
                adapter.data["items"] = []
            return self.reply(200, {"ok": True})
        return super().do_POST()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--db", type=Path, default=server.ROOT / "data/qa-bring.sqlite3")
    args = parser.parse_args()
    args.db.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        server.initialize(db)
    shopping = BringService(args.db, CONFIG, FakeAdapter())
    try:
        with ThreadingHTTPServer(("127.0.0.1", args.port), Preview) as app:
            app.database, app.shopping = args.db, shopping
            print(f"Bring! QA (nur Testdaten): http://127.0.0.1:{args.port}", flush=True)
            app.serve_forever()
    finally:
        shopping.close()
