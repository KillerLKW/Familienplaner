"""Optional Bring! bridge. Credentials and cached household data stay on the server."""
import asyncio
import json
import logging
import os
import sqlite3
import stat
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID


class BringError(Exception):
    """A user-facing error which contains no upstream response or credentials."""


def _check_config_permissions(path, credential_directory=None):
    info = path.lstat()
    mode = stat.S_IMODE(info.st_mode)
    if not stat.S_ISREG(info.st_mode):
        raise BringError("Die Bring!-Konfiguration muss eine reguläre, geschützte Datei sein.")
    if mode & 0o077 == 0:
        return
    # systemd grants the service's dynamic UID an ACL. Its ACL mask appears as
    # group-read in stat(2), even though the owning group has no read permission.
    # Accept that only for systemd's explicit, root-managed credential location.
    if credential_directory is not None:
        directory = Path(credential_directory)
        managed_root = Path("/run/credentials").absolute()
        if (directory.is_absolute() and directory.parent == managed_root
                and path.absolute().parent == directory and path.name == "bring.json"
                and ".." not in directory.parts):
            parent = directory.lstat()
            current_uid = getattr(os, "geteuid", lambda: 0)()
            if (stat.S_ISDIR(parent.st_mode) and parent.st_uid in (0, current_uid)
                    and info.st_uid in (0, current_uid)
                    and stat.S_IMODE(parent.st_mode) & 0o027 == 0
                    and mode in (0o400, 0o440)):
                return
    raise BringError("Die Bring!-Konfiguration ist nicht geschützt. Bitte die Dateirechte auf dem Server prüfen.")


def load_config(path, credential_directory=None):
    if path is None:
        return None
    try:
        path = Path(path)
        if os.name != "nt":
            _check_config_permissions(path, credential_directory)
        config = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError()
        for field in ("email", "password", "list_uuid", "list_name"):
            if not isinstance(config.get(field), str) or not config[field].strip():
                raise ValueError()
        config["list_uuid"] = str(UUID(config["list_uuid"]))
        return config
    except BringError:
        raise
    except (OSError, ValueError, TypeError):
        raise BringError("Die Bring!-Konfiguration konnte nicht gelesen werden. Bitte auf dem Server neu einrichten.") from None


class BringAdapter:
    """Run the supported async SDK in one worker with a persistent HTTP session."""
    def __init__(self, config):
        self.config = config
        self.loop = asyncio.new_event_loop()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="bring")
        self.session = None
        self.client = None

    async def _request(self, action, item):
        try:
            import aiohttp
            from bring_api import Bring, BringAuthException, BringItemOperation
        except ImportError:
            raise BringError("Das Bring!-Paket fehlt auf dem Server. Bitte die Einrichtung abschließen.") from None
        # SDK debug messages can include upstream payloads. Do not expose them in logs.
        logging.getLogger("bring_api").setLevel(logging.CRITICAL)
        try:
            if self.session is None:
                self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
            if self.client is None:
                self.client = Bring(self.session, self.config["email"], self.config["password"])
                await self.client.login()
            if action == "read":
                result = await self.client.get_list(self.config["list_uuid"])
                def rows(items):
                    return [{"id": str(UUID(row.uuid)), "name": row.itemId, "spec": row.specification}
                            for row in items]
                return {"items": rows(result.items.purchase), "recent": rows(result.items.recently)}
            operation = BringItemOperation.ADD if action == "add" else BringItemOperation.COMPLETE
            await self.client.batch_update_list(self.config["list_uuid"],
                {"uuid": item["id"], "itemId": item["name"], "spec": item["spec"]}, operation)
        except BringAuthException:
            self.client = None
            raise BringError("Die Anmeldung bei Bring! ist fehlgeschlagen. Bitte die Verbindung auf dem Server neu einrichten.") from None
        except Exception:
            self.client = None
            raise BringError("Bring! ist gerade nicht erreichbar oder hat unerwartet geantwortet. Bitte erneut abrufen.") from None

    def call(self, action, item=None):
        async def bounded():
            try:
                return await asyncio.wait_for(self._request(action, item), timeout=20)
            except asyncio.TimeoutError:
                self.client = None
                raise BringError("Der Abruf bei Bring! hat zu lange gedauert. Bitte erneut versuchen.") from None
        return self.worker.submit(self.loop.run_until_complete, bounded()).result()

    def close(self):
        if self.session is not None:
            self.worker.submit(self.loop.run_until_complete, self.session.close()).result()
        self.worker.shutdown(wait=True)
        self.loop.close()


class BringService:
    """Cache reads persistently; send only individual, explicit item changes."""
    def __init__(self, database, config=None, adapter=None, setup_error=None):
        self.database = database
        self.config = config
        self.adapter = adapter or (BringAdapter(config) if config else None)
        self.error = setup_error
        self.lock = threading.Lock()
        self.last_attempt = None
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS bring_cache (
                    list_uuid TEXT PRIMARY KEY, payload TEXT NOT NULL, fetched_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bring_receipt (
                    list_uuid TEXT NOT NULL, request_id TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(list_uuid,request_id)
                );
            """)
        self.cache = None
        self.fetched_at = None
        if config:
            with closing(sqlite3.connect(database)) as db:
                row = db.execute("SELECT payload,fetched_at FROM bring_cache WHERE list_uuid=?", (config["list_uuid"],)).fetchone()
            if row:
                try:
                    self.cache = self._normalize(json.loads(row[0]))
                    self.fetched_at = row[1]
                except (ValueError, KeyError, TypeError):
                    self.cache = None

    @staticmethod
    def _normalize(data):
        if not isinstance(data, dict):
            raise ValueError()
        result = {}
        for group in ("items", "recent"):
            if not isinstance(data.get(group), list):
                raise ValueError()
            result[group] = []
            seen = set()
            for item in data[group]:
                item_id = str(UUID(item["id"]))
                if not isinstance(item["name"], str) or not item["name"].strip() or not isinstance(item["spec"], str):
                    raise ValueError()
                if item_id not in seen:
                    result[group].append({"id": item_id, "name": item["name"], "spec": item["spec"]})
                    seen.add(item_id)
        # Bring! may return an article in both groups after it was re-added from
        # the recent list. Its presence in the purchase list takes precedence.
        open_ids = {item["id"] for item in result["items"]}
        result["recent"] = [item for item in result["recent"] if item["id"] not in open_ids]
        return result

    def _read(self):
        self.last_attempt = time.monotonic()
        try:
            cache = self._normalize(self.adapter.call("read"))
            fetched_at = datetime.now(timezone.utc).isoformat()
            with closing(sqlite3.connect(self.database)) as db, db:
                db.execute("INSERT OR REPLACE INTO bring_cache VALUES (?,?,?)",
                           (self.config["list_uuid"], json.dumps(cache, ensure_ascii=False), fetched_at))
            self.cache, self.fetched_at, self.error = cache, fetched_at, None
            return True
        except BringError as error:
            self.error = str(error)
        except Exception:
            self.error = "Die Einkaufsliste konnte nicht aktualisiert werden. Der letzte Abruf bleibt sichtbar."
        return False

    def _snapshot(self):
        return {"configured": self.config is not None,
                "list_name": self.config["list_name"] if self.config else "Bring!",
                "items": self.cache["items"] if self.cache else [],
                "recent": self.cache["recent"] if self.cache else [],
                "fetched_at": self.fetched_at,
                "stale": self.error is not None or self.fetched_at is None,
                "can_write": self.config is not None and self.error is None and self.fetched_at is not None,
                "error": self.error}

    def snapshot(self, force=False):
        with self.lock:
            if self.config and (force or self.last_attempt is None or time.monotonic() - self.last_attempt >= 25):
                self._read()
            return self._snapshot()

    def _change_result(self, action, item_id):
        # A successful upstream HTTP response alone does not confirm completion.
        # Keep the receipt to avoid repeating a write, but report a still-open
        # article consistently on the original request and on later retries.
        if (action == "complete" and self.error is None and self.cache is not None
                and any(row["id"] == item_id for row in self.cache["items"])):
            return 409, {"ok": False,
                         "error": "Bring! zeigt diesen Artikel weiterhin als offen. Das Abhaken ist noch nicht bestätigt. Bitte erneut abrufen.",
                         "shopping": self._snapshot()}
        return 200, {"ok": True, "shopping": self._snapshot()}

    def change(self, body):
        if not self.config:
            return 409, {"ok": False, "error": "Bring! ist auf diesem Server noch nicht eingerichtet.", "shopping": self.snapshot()}
        try:
            request_id = str(UUID(body["request_id"]))
            action = body["action"]
            item_id = str(UUID(body["id"]))
            if action not in ("add", "complete"):
                raise ValueError()
            if action == "add":
                name, spec = body["name"], body.get("spec", "")
                if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 140
                        or not isinstance(spec, str) or len(spec.strip()) > 140):
                    raise ValueError()
                item = {"id": item_id, "name": name.strip(), "spec": spec.strip()}
            else:
                item = {"id": item_id}
        except (ValueError, KeyError, TypeError):
            return 400, {"ok": False, "error": "Bitte Artikel und Eingaben prüfen."}
        payload = json.dumps({"action": action, **item}, sort_keys=True)
        with self.lock:
            with closing(sqlite3.connect(self.database)) as db:
                receipt = db.execute("SELECT payload FROM bring_receipt WHERE list_uuid=? AND request_id=?",
                                     (self.config["list_uuid"], request_id)).fetchone()
            if receipt:
                if receipt[0] != payload:
                    return 409, {"ok": False, "error": "Diese Anfrage wurde bereits für einen anderen Artikel verwendet."}
                self._read()
                return self._change_result(action, item_id)
            # Fetch immediately before writing, so stale screens cannot complete another item.
            if not self._read():
                return 503, {"ok": False, "error": "Änderung nicht gesendet. Bitte die Liste erneut abrufen.", "shopping": self._snapshot()}
            open_item = next((row for row in self.cache["items"] if row["id"] == item_id), None)
            existing = open_item or next((row for row in self.cache["recent"] if row["id"] == item_id), None)
            if action == "complete" and existing is None:
                return 409, {"ok": False, "error": "Dieser Artikel ist nicht mehr in der Liste. Der aktuelle Stand wird angezeigt.", "shopping": self._snapshot()}
            already_applied = existing is not None if action == "add" else open_item is None
            try:
                if not already_applied:
                    self.adapter.call(action, item if action == "add" else existing)
                with closing(sqlite3.connect(self.database)) as db, db:
                    db.execute("INSERT INTO bring_receipt VALUES (?,?,?)", (self.config["list_uuid"], request_id, payload))
            except Exception:
                self.error = "Die Änderung konnte nicht bestätigt werden. Bitte erneut abrufen und den Artikel prüfen."
                return 503, {"ok": False, "error": self.error, "shopping": self._snapshot()}
            self._read()
            return self._change_result(action, item_id)

    def close(self):
        if self.adapter:
            self.adapter.close()
