"""Bring! cache and mutations are tested without contacting a real account."""
import copy
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import stat
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bring_sync import BringAdapter, BringError, BringService, load_config, _check_config_permissions

LIST = "11111111-1111-4111-8111-111111111111"
ITEM = "22222222-2222-4222-8222-222222222222"
REQUEST = "33333333-3333-4333-8333-333333333333"
CONFIG = {"email": "qa@example.invalid", "password": "NOT_A_REAL_PASSWORD", "list_uuid": LIST, "list_name": "Testliste"}


class ConfigPermissionsTests(unittest.TestCase):
    def check(self, file_mode, *, context=True, parent_mode=0o510, wrong_location=False, symlink=False):
        directory = Path("/run/credentials").absolute() / "familienplaner.service"
        if wrong_location:
            directory = Path.cwd() / "credentials"
        path = directory / "bring.json"
        def metadata(target):
            if target == path:
                return SimpleNamespace(st_mode=(stat.S_IFLNK if symlink else stat.S_IFREG) | file_mode, st_uid=0)
            if target == directory:
                return SimpleNamespace(st_mode=stat.S_IFDIR | parent_mode, st_uid=0)
            raise AssertionError("Unexpected filesystem access")
        with patch.object(Path, "lstat", autospec=True, side_effect=metadata):
            _check_config_permissions(path, directory if context else None)

    def test_systemd_read_only_acl_mask_is_accepted(self):
        self.check(0o440)
        self.check(0o400, context=False)
        self.check(0o600, context=False)

    def test_group_read_is_rejected_for_normal_configuration(self):
        with self.assertRaises(BringError):
            self.check(0o640, context=False)
        with self.assertRaises(BringError):
            self.check(0o440, wrong_location=True)

    def test_writable_or_public_credentials_remain_rejected(self):
        for mode in (0o640, 0o660, 0o444, 0o446, 0o447, 0o450):
            with self.subTest(mode=oct(mode)), self.assertRaises(BringError):
                self.check(mode)
        for mode in (0o550, 0o570, 0o511):
            # Group-read/traverse is the ACL mask; only writable/public dirs fail.
            if mode == 0o550:
                self.check(0o440, parent_mode=mode)
            else:
                with self.assertRaises(BringError):
                    self.check(0o440, parent_mode=mode)

    def test_credential_symlink_is_rejected(self):
        with self.assertRaises(BringError):
            self.check(0o440, symlink=True)


class FakeAdapter:
    def __init__(self):
        self.data = {"items": [], "recent": []}
        self.calls = []
        self.fail_reads = False
        self.fail_writes = False
        self.fail_after_write = False
        self.ignore_writes = False

    def call(self, action, item=None):
        self.calls.append((action, copy.deepcopy(item)))
        if action == "read":
            if self.fail_reads:
                raise BringError("Bring! ist nicht erreichbar.")
            return copy.deepcopy(self.data)
        if self.fail_writes:
            raise RuntimeError("Private upstream response must never appear in the client")
        if self.ignore_writes:
            return
        if action == "add":
            self.data["items"].append(copy.deepcopy(item))
        elif action == "complete":
            self.data["items"] = [row for row in self.data["items"] if row["id"] != item["id"]]
            self.data["recent"].append(copy.deepcopy(item))
        if self.fail_after_write:
            self.fail_reads = True

    def close(self):
        pass


class BringServiceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.database = Path(folder.name) / "plan.sqlite3"
        self.adapter = FakeAdapter()
        self.service = BringService(self.database, CONFIG, self.adapter)

    def add(self, **changes):
        return self.service.change({"action": "add", "id": ITEM, "request_id": REQUEST, "name": "Milch", "spec": "2 Liter", **changes})

    def test_not_configured_never_calls_an_external_service(self):
        service = BringService(self.database)
        self.assertFalse(service.snapshot()["configured"])
        self.assertFalse(service.snapshot()["can_write"])
        self.assertEqual(service.change({})[0], 409)

    def test_add_and_complete_are_confirmed_by_a_fresh_read(self):
        self.assertEqual(self.add()[0], 200)
        state = self.service.snapshot()
        self.assertEqual(state["items"][0]["spec"], "2 Liter")
        status, response = self.service.change({"action": "complete", "id": ITEM, "request_id": "44444444-4444-4444-8444-444444444444"})
        self.assertEqual(status, 200)
        self.assertTrue(response["ok"])
        self.assertEqual(response["shopping"]["items"], [])
        self.assertEqual(response["shopping"]["recent"][0]["name"], "Milch")

    def test_retry_uses_receipt_and_does_not_duplicate_or_reopen_a_purchase(self):
        self.add()
        item = self.adapter.data["items"].pop()
        self.adapter.data["recent"].append(item)
        self.add()
        writes = [action for action, _ in self.adapter.calls if action != "read"]
        self.assertEqual(writes, ["add"])
        self.assertEqual(self.service.snapshot()["items"], [])
        self.assertEqual(self.add(name="Anderer Artikel")[0], 409)

    def test_cache_survives_restart_and_remains_visible_during_outage(self):
        self.add()
        before = self.service.snapshot()["fetched_at"]
        self.adapter.fail_reads = True
        restarted = BringService(self.database, CONFIG, self.adapter)
        state = restarted.snapshot()
        self.assertTrue(state["stale"])
        self.assertFalse(state["can_write"])
        self.assertEqual(state["items"][0]["name"], "Milch")
        self.assertEqual(state["fetched_at"], before)
        self.adapter.fail_reads = False
        self.assertFalse(restarted.snapshot(force=True)["stale"])

    def test_updates_from_bring_are_loaded_without_overwriting_other_items(self):
        self.add()
        self.adapter.data["items"].append({"id": "55555555-5555-4555-8555-555555555555", "name": "Extern", "spec": ""})
        result = self.service.snapshot(force=True)
        self.assertEqual([row["name"] for row in result["items"]], ["Milch", "Extern"])
        self.assertEqual(len([action for action, _ in self.adapter.calls if action != "read"]), 1)

    def test_failure_after_remote_write_reports_sent_but_stale(self):
        self.adapter.fail_after_write = True
        status, response = self.add()
        self.assertEqual(status, 200)
        self.assertTrue(response["ok"])
        self.assertTrue(response["shopping"]["stale"])
        self.assertFalse(response["shopping"]["can_write"])
        self.adapter.fail_reads = False
        self.add()
        self.assertEqual(len([action for action, _ in self.adapter.calls if action == "add"]), 1)

    def test_failed_write_does_not_change_cache_and_does_not_expose_upstream(self):
        self.service.snapshot()
        self.adapter.fail_writes = True
        status, response = self.add()
        self.assertEqual(status, 503)
        self.assertFalse(response["ok"])
        self.assertEqual(response["shopping"]["items"], [])
        self.assertNotIn("Private upstream", json.dumps(response))
        self.assertNotIn(CONFIG["password"], json.dumps(response))

    def test_outage_before_write_does_not_send_mutation(self):
        self.adapter.fail_reads = True
        self.assertEqual(self.add()[0], 503)
        self.assertEqual([action for action, _ in self.adapter.calls], ["read"])

    def test_stale_item_cannot_complete_another_article_with_the_same_name(self):
        self.adapter.data["items"].append({"id": "66666666-6666-4666-8666-666666666666", "name": "Milch", "spec": ""})
        status, _ = self.service.change({"action": "complete", "id": ITEM, "request_id": REQUEST})
        self.assertEqual(status, 409)
        self.assertEqual(len(self.adapter.data["items"]), 1)
        self.assertFalse(any(action == "complete" for action, _ in self.adapter.calls))

    def test_same_name_with_different_ids_can_be_completed_individually(self):
        self.add()
        other = "77777777-7777-4777-8777-777777777777"
        self.adapter.data["items"].append({"id": other, "name": "Milch", "spec": "Hafer"})
        self.service.change({"action": "complete", "id": ITEM, "request_id": other})
        self.assertEqual(self.service.snapshot()["items"][0]["id"], other)

    def test_readded_recent_article_is_still_completed_when_open(self):
        item = {"id": ITEM, "name": "Milch", "spec": "2 Liter"}
        self.adapter.data = {"items": [copy.deepcopy(item)], "recent": [copy.deepcopy(item)]}
        before = self.service.snapshot()
        self.assertEqual(before["recent"], [])
        status, response = self.service.change({"action": "complete", "id": ITEM, "request_id": REQUEST})
        self.assertEqual(status, 200)
        self.assertEqual(response["shopping"]["items"], [])
        self.assertEqual(response["shopping"]["recent"], [item])
        self.assertEqual(len([action for action, _ in self.adapter.calls if action == "complete"]), 1)

    def test_duplicate_upstream_rows_are_shown_once(self):
        item = {"id": ITEM, "name": "Milch", "spec": ""}
        self.adapter.data = {"items": [item, item], "recent": []}
        self.assertEqual(self.service.snapshot()["items"], [item])

    def test_accepted_but_ineffective_completion_is_not_reported_as_success(self):
        self.adapter.data["items"] = [{"id": ITEM, "name": "Milch", "spec": ""}]
        self.adapter.ignore_writes = True
        body = {"action": "complete", "id": ITEM, "request_id": REQUEST}
        for _ in range(2):
            status, response = self.service.change(body)
            self.assertEqual(status, 409)
            self.assertFalse(response["ok"])
            self.assertIn("weiterhin als offen", response["error"])
            self.assertFalse(response["shopping"]["stale"])
        self.assertEqual(len([action for action, _ in self.adapter.calls if action == "complete"]), 1)
        # A later real completion can confirm the receipt without another write.
        self.adapter.data["recent"] = self.adapter.data["items"]
        self.adapter.data["items"] = []
        status, response = self.service.change(body)
        self.assertEqual(status, 200)
        self.assertTrue(response["ok"])
        self.assertEqual(len([action for action, _ in self.adapter.calls if action == "complete"]), 1)

    def test_cache_of_another_list_is_never_returned(self):
        self.add()
        other_config = {**CONFIG, "list_uuid": "88888888-8888-4888-8888-888888888888"}
        self.adapter.fail_reads = True
        other = BringService(self.database, other_config, self.adapter)
        self.assertEqual(other.snapshot()["items"], [])

    def test_input_validation_and_config_errors_are_safe(self):
        self.assertEqual(self.add(id="invalid")[0], 400)
        self.assertEqual(self.add(name="  ")[0], 400)
        path = self.database.parent / "bring.json"
        path.write_text('{"password":"NOT_A_REAL_PASSWORD"}', encoding="utf-8")
        path.chmod(0o600)
        with self.assertRaises(BringError) as raised:
            load_config(path)
        self.assertNotIn("NOT_A_REAL_PASSWORD", str(raised.exception))


try:
    import bring_api
    SDK_AVAILABLE = True
except ImportError:
    SDK_AVAILABLE = False


@unittest.skipUnless(SDK_AVAILABLE, "optional Bring! SDK not installed")
class BringAdapterTests(unittest.TestCase):
    def test_real_sdk_types_and_operations_match_the_adapter(self):
        result = bring_api.BringItemsResponse(uuid=LIST, status=bring_api.Status.SHARED,
            items=bring_api.Items(purchase=[bring_api.BringPurchase(uuid=ITEM, itemId="Milch", specification="2 Liter")], recently=[]))
        sdk = SimpleNamespace(login=AsyncMock(), get_list=AsyncMock(return_value=result), batch_update_list=AsyncMock())
        with patch.object(bring_api, "Bring", return_value=sdk):
            adapter = BringAdapter(CONFIG)
            try:
                data = adapter.call("read")
                self.assertEqual(data["items"][0], {"id": ITEM, "name": "Milch", "spec": "2 Liter"})
                adapter.call("complete", data["items"][0])
                self.assertEqual(sdk.batch_update_list.call_args.args[2], bring_api.BringItemOperation.COMPLETE)
                self.assertEqual(sdk.batch_update_list.call_args.args[1]["uuid"], ITEM)
                self.assertEqual(sdk.login.await_count, 1)
            finally:
                adapter.close()

    def test_auth_failure_does_not_expose_the_password(self):
        sdk = SimpleNamespace(login=AsyncMock(side_effect=bring_api.BringAuthException("private token")))
        with patch.object(bring_api, "Bring", return_value=sdk):
            adapter = BringAdapter(CONFIG)
            try:
                with self.assertRaises(BringError) as raised:
                    adapter.call("read")
                self.assertNotIn("private token", str(raised.exception))
                self.assertIsNone(adapter.client)
            finally:
                adapter.close()
