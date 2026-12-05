"""The Pi diagnostic must target only the agreed test and print no credentials."""
import asyncio
import io
import json
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from tools.check_bring import TEST_NAME, TracedSession, main, test_item as select_test_item


class BringDiagnosticTests(unittest.TestCase):
    def item(self, name=TEST_NAME, uuid="11111111-1111-4111-8111-111111111111"):
        return SimpleNamespace(itemId=name, uuid=uuid)

    def test_only_unique_named_open_test_is_selected(self):
        target = self.item()
        result = SimpleNamespace(items=SimpleNamespace(purchase=[self.item('Milch'), target]))
        self.assertIs(select_test_item(result), target)
        for rows in ([self.item('Milch')], [target, self.item(uuid='22222222-2222-4222-8222-222222222222')]):
            with self.assertRaises(ValueError):
                select_test_item(SimpleNamespace(items=SimpleNamespace(purchase=rows)))

    def test_trace_records_only_technical_write_facts(self):
        report = {}
        session = SimpleNamespace(request=AsyncMock(return_value=SimpleNamespace(status=200)))
        asyncio.run(TracedSession(session, report).request('PUT', 'https://example.invalid/items',
            headers={'Authorization': 'SECRET_TOKEN'}, json={'changes': [
                {'uuid': 'test-id', 'itemId': TEST_NAME, 'operation': 'TO_RECENTLY', 'spec': 'PRIVATE_SPEC'}]}))
        self.assertEqual(report['write']['operations'], ['TO_RECENTLY'])
        self.assertTrue(report['write']['test_name_matches'])
        self.assertNotIn('SECRET', json.dumps(report))
        self.assertNotIn('PRIVATE', json.dumps(report))

    def test_exception_text_is_never_printed(self):
        output = io.StringIO()
        with patch('sys.argv', ['check_bring.py']), patch('importlib.metadata.version', side_effect=ValueError('SECRET_PASSWORD')), redirect_stdout(output):
            self.assertEqual(main(), 1)
        self.assertNotIn('SECRET_PASSWORD', output.getvalue())
        self.assertEqual(json.loads(output.getvalue())['error_type'], 'ValueError')
