"""Pi-only diagnosis: print technical facts, never credentials or household items."""
import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import logging
from pathlib import Path
from uuid import UUID

TEST_NAME = "Familienplaner Test B"


class TracedSession:
    def __init__(self, session, report):
        self.session = session
        self.report = report

    def __getattr__(self, name):
        return getattr(self.session, name)

    async def request(self, method, url, **kwargs):
        response = await self.session.request(method, url, **kwargs)
        if method == "PUT" and str(url).endswith("/items"):
            changes = kwargs.get("json", {}).get("changes", [])
            self.report["write"] = {
                "status": response.status,
                "change_count": len(changes),
                "operations": [str(row.get("operation")) for row in changes],
                "has_uuid": all(bool(row.get("uuid")) for row in changes),
                "test_name_matches": all(row.get("itemId") == TEST_NAME for row in changes),
            }
        return response


def state(result, item_id):
    return {
        "open": any(row.uuid == item_id for row in result.items.purchase),
        "recent": any(row.uuid == item_id for row in result.items.recently),
    }


def test_item(result):
    rows = [row for row in result.items.purchase if row.itemId == TEST_NAME]
    if len(rows) != 1:
        raise ValueError("Exactly one open test item is required")
    UUID(rows[0].uuid)
    return rows[0]


async def diagnose(config, complete_test, report):
    import aiohttp
    from bring_api import Bring, BringItemOperation

    logging.getLogger("bring_api").setLevel(logging.CRITICAL)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        client = Bring(TracedSession(session, report), config["email"], config["password"])
        report["phase"] = "login"
        print("[Bring-Pruefung] Anmeldung bei Bring! ...", flush=True)
        await client.login()
        report["phase"] = "read"
        print("[Bring-Pruefung] Testartikel lesen ...", flush=True)
        before = await client.get_list(config["list_uuid"])
        item = test_item(before)
        item_id = item.uuid
        original_ids = {row.uuid for row in before.items.purchase if row.uuid != item_id}
        report["before"] = state(before, item_id)
        if complete_test:
            report["phase"] = "complete_test"
            print("[Bring-Pruefung] Nur Test B als gekauft markieren ...", flush=True)
            await client.batch_update_list(config["list_uuid"],
                {"uuid": item_id, "itemId": item.itemId, "spec": item.specification},
                BringItemOperation.COMPLETE)
    # A second login/session excludes stale data in the SDK's ETag cache.
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        report["phase"] = "fresh_read"
        print("[Bring-Pruefung] Ergebnis mit neuer Anmeldung pruefen ...", flush=True)
        fresh = Bring(session, config["email"], config["password"])
        await fresh.login()
        after = await fresh.get_list(config["list_uuid"])
        report["after_fresh_login"] = state(after, item_id)
        report["other_open_items_preserved"] = original_ids.issubset({row.uuid for row in after.items.purchase})
    report["phase"] = "finished"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--complete-test", action="store_true", help="Only complete the uniquely named Familienplaner Test B")
    args = parser.parse_args()
    report = {"diagnostic_version": 1}
    try:
        report["sdk_version"] = importlib.metadata.version("bring-api")
        report["program_hashes"] = {name: hashlib.sha256((Path('/opt/familienplaner') / name).read_bytes()).hexdigest()
                                    for name in ("server.py", "bring_sync.py")}
        config = json.loads(Path('/etc/familienplaner/bring.json').read_text(encoding='utf-8'))
        asyncio.run(asyncio.wait_for(diagnose(config, args.complete_test, report), timeout=80))
    except Exception as error:
        # Upstream exceptions may contain credentials, tokens or private payloads.
        report["error_type"] = type(error).__name__
    print(json.dumps(report, ensure_ascii=True), flush=True)
    return 0 if report.get("phase") == "finished" else 1


if __name__ == "__main__":
    raise SystemExit(main())
