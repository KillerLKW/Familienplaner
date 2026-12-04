"""Gemeinsamer Tagesplan für das Heimnetz. Start: python3 server.py"""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID


ROOT = Path(__file__).resolve().parent
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/storage.js": ("storage.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS member (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS task (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    owner INTEGER REFERENCES member(id),
    created TEXT NOT NULL,
    finished TEXT,
    revision INTEGER NOT NULL DEFAULT 0
);
"""


def label(value, limit):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError(f"Bitte zwischen 1 und {limit} Zeichen eingeben.")
    return value.strip()


class Planner(BaseHTTPRequestHandler):
    def reply(self, status, payload, mime="application/json"):
        if mime == "application/json":
            payload = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def connect(self):
        db = sqlite3.connect(self.server.database)
        db.execute("PRAGMA foreign_keys = ON")
        db.row_factory = sqlite3.Row
        return db

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, mime = ASSETS[path]
            return self.reply(200, (ROOT / "web" / name).read_bytes(), mime)
        if path != "/api/day":
            return self.reply(404, {"error": "Seite nicht gefunden."})
        today = date.today().isoformat()
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            members = db.execute("SELECT id, name FROM member ORDER BY name").fetchall()
            tasks = db.execute(
                "SELECT * FROM task WHERE finished IS NULL OR finished = ? ORDER BY rowid",
                (today,),
            ).fetchall()
        self.reply(200, {"date": today, "members": list(map(dict, members)),
                         "tasks": list(map(dict, tasks))})

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "JSON erforderlich."})
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc != self.headers.get("Host"):
            return self.reply(403, {"error": "Ungültiger Ursprung."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                raise ValueError("Ungültige Anfragegröße.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Ungültige Anfrage.")
            with closing(self.connect()) as db, db:
                status, result = self.change(db, body)
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"error": "Bitte die Eingaben prüfen."})
        except sqlite3.IntegrityError:
            return self.reply(400, {"error": "Bitte eine vorhandene Person auswählen."})
        except sqlite3.OperationalError:
            return self.reply(503, {"error": "Speichern gerade nicht möglich. Bitte erneut versuchen."})
        self.reply(status, result)

    def change(self, db, body):
        if self.path == "/api/members":
            name = label(body["name"], 40)
            db.execute("INSERT OR IGNORE INTO member(name) VALUES (?)", (name,))
            member = db.execute("SELECT id FROM member WHERE name = ?", (name,)).fetchone()
            return 200, dict(member)
        if self.path not in ("/api/tasks", "/api/tasks/change"):
            return 404, {"error": "Unbekannte Aktion."}
        task_id = str(UUID(str(body["id"])))
        today = date.today().isoformat()
        if self.path == "/api/tasks":
            db.execute(
                "INSERT INTO task(id,title,owner,created) VALUES (?,?,?,?) ON CONFLICT(id) DO NOTHING",
                (task_id, label(body["title"], 140), body.get("owner"), today),
            )
            return 200, {"id": task_id}
        action = body["action"]
        if action == "claim":
            if type(body.get("owner")) is not int:
                raise ValueError("Person fehlt")
            update = "UPDATE task SET owner=?, revision=revision+1 WHERE id=? AND revision=? AND owner IS NULL AND finished IS NULL"
            value = body["owner"]
        elif action in ("complete", "reopen"):
            update = "UPDATE task SET finished=?, revision=revision+1 WHERE id=? AND revision=?"
            value = today if action == "complete" else None
        else:
            raise ValueError("Unbekannte Aktion")
        if db.execute(update, (value, task_id, body["revision"])).rowcount == 0:
            return HTTPStatus.CONFLICT, {"error": "Die Aufgabe wurde inzwischen geändert. Der Plan wird aktualisiert."}
        return 200, {"id": task_id}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8796)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "plan.sqlite3")
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        db.executescript(SCHEMA)
    with ThreadingHTTPServer((args.host, args.port), Planner) as server:
        server.database = args.db
        print(f"Familienplaner auf http://{args.host}:{server.server_port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
