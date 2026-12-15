from unittest import TestCase

from scripts.check_release import blocked_paths


class ReleasePathsTests(TestCase):
    def test_rejects_working_data_and_private_settings(self):
        blocked = ["sub/.env", ".env.production", "db.sqlite3-wal", ".venv/bin/python",
                   "history/backup.git.bundle", "server/service.p12"]
        allowed = [".env.example", "data/demo.sqlite3", "data/muiv_reference.sqlite3", "static/site.css"]
        self.assertEqual(list(blocked_paths(blocked + allowed)), blocked)
