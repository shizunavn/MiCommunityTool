import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from micommunity.miapply import cli


def sample(ms, delay):
    return str(ms), SimpleNamespace(offset=ms / 1000, delay=delay / 1000)


class NtpTests(unittest.TestCase):
    def test_fast_outlier(self):
        samples = [sample(342, 2), sample(341, 3), sample(343, 4), sample(290, 1)]
        self.assertEqual(cli.select_offset(samples), 0.342)

    def test_split_vote(self):
        samples = [sample(290, 1), sample(342, 2)]
        self.assertAlmostEqual(cli.select_offset(samples), 0.316)
        self.assertIsNone(cli.select_offset(samples, refresh=True))

    def test_one_source_only_at_startup(self):
        samples = [sample(0, 1)]
        self.assertEqual(cli.select_offset(samples), 0)
        self.assertIsNone(cli.select_offset(samples, refresh=True))

    def test_missing_replies(self):
        with patch.object(cli.threading, "Thread"), patch.object(cli, "NTP_TIMEOUT", 0):
            self.assertIsNone(cli.get_ntp(refresh=True))

    def test_refresh_preserves_target(self):
        start = datetime(2026, 12, 28, 23, 56, tzinfo=timezone(timedelta(hours=8)))
        for offset in (None, 0.0):
            with self.subTest(offset=offset), ExitStack() as stack:
                mock = stack.enter_context
                clock = mock(patch.object(cli, "time"))
                sync = mock(patch.object(cli, "get_ntp", side_effect=[0, offset]))
                mock(patch.object(cli, "anchor", side_effect=[
                    (start, 0), (start + timedelta(seconds=241), 200)
                ]))
                mock(patch.object(cli, "get_headers"))
                http = mock(patch.object(cli, "requests"))
                mock(patch.object(cli, "state", side_effect=[{}, {"code": 1}]))
                mock(patch.object(cli, "apply", return_value={}))
                mock(patch("builtins.input", return_value="500"))
                mock(patch.object(cli, "acquire_termux_wakelock"))
                clock.monotonic.side_effect = [200, 200, 240, 240]
                http.Session.return_value.post.return_value.json.return_value = {}
                cli.main()
                sync.assert_called_with(refresh=True)
                clock.sleep.assert_not_called()
                http.Session.return_value.post.assert_called_once()
