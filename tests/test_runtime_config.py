import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from main import Game, GameError


class RuntimeConfigTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(temp) / "game.sqlite3"
        self.enterContext(patch.dict(os.environ, {}, clear=True))

    def test_bothost_defaults_configure_the_app_without_enabling_payments(self):
        os.environ.update({
            "BOT_ID": "bot_12345",
            "BOT_TOKEN": "test-token",
            "DOMAIN": "bot-12345.bothost.tech",
        })
        game = Game(self.database)
        self.assertFalse(game.demo)
        self.assertEqual(game.mini_app_url, "https://bot-12345.bothost.tech")
        self.assertTrue(game.run_bot_polling)
        self.assertFalse(game.payments_enabled)
        self.assertRegex(game.admin_access_code, r"^[A-F0-9]{32}$")
        self.assertEqual(Game(self.database).admin_access_code, game.admin_access_code)
        with game.db(write=True) as db:
            game.upsert_user(db, {"id": 42, "first_name": "Owner"})
            self.assertFalse(game.redeem_admin_code(db, 42, "ClezzyKryt"))
            self.assertFalse(game.redeem_admin_code(db, 42, "неверный код"))
            self.assertTrue(game.redeem_admin_code(db, 42, game.admin_access_code))
        with Game(self.database).db() as db:
            self.assertTrue(game.is_admin(db, 42))

    def test_local_defaults_preserve_demo_mode(self):
        game = Game(self.database)
        self.assertTrue(game.demo)
        self.assertFalse(game.run_bot_polling)
        self.assertEqual(game.mini_app_url, "")
        self.assertEqual(game.admin_access_code, "")

    def test_explicit_settings_override_bothost_defaults(self):
        os.environ.update({
            "BOT_TOKEN": "test-token",
            "DOMAIN": "bot-12345.bothost.tech",
            "DEMO_MODE": "true",
            "MINI_APP_URL": "https://custom.example/app/",
            "BOT_USERNAME": "@custom_bot",
            "RUN_BOT_POLLING": "false",
            "ADMIN_ACCESS_CODE": "owner-only-code",
        })
        game = Game(self.database)
        self.assertTrue(game.demo)
        self.assertEqual(game.mini_app_url, "https://custom.example/app/")
        self.assertEqual(game.bot_username, "custom_bot")
        self.assertFalse(game.run_bot_polling)
        self.assertEqual(game.admin_access_code, "OWNER-ONLY-CODE")

    def test_bothost_does_not_fall_back_to_demo_if_token_is_missing(self):
        os.environ["BOT_ID"] = "bot_12345"
        self.assertFalse(Game(self.database).demo)

    def test_username_discovery_retries_without_touching_polling(self):
        os.environ["BOT_TOKEN"] = "test-token"
        game = Game(self.database)
        stop = Mock()
        stop.is_set.return_value = False
        with patch("main.telegram_api", side_effect=[GameError("Unavailable"), {"username": "oton_test_bot"}]) as api:
            game.discover_bot_username(stop)
        self.assertEqual(game.bot_username, "oton_test_bot")
        self.assertEqual(api.call_count, 2)
        api.assert_called_with("test-token", "getMe", {}, timeout=5)
        stop.wait.assert_called_once_with(60)
