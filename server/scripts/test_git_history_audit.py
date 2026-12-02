import unittest

from audit_git_history import content_findings, path_findings


class AuditTests(unittest.TestCase):
    def test_artifact_names(self):
        for name in (".env", "nested/.env.production", "backup.db", "signing.JKS", "id_ed25519"):
            self.assertTrue(path_findings(name), name)
        self.assertFalse(path_findings("server/.env.example"))
        self.assertFalse(path_findings("server/portal/models.py"))

    def test_secret_markers(self):
        key = b"-----BEGIN " + b"PRIVATE KEY-----"
        token = b"gh" + b"p_" + b"A" * 36
        self.assertIn("private-key block", content_findings(key))
        self.assertIn("GitHub token", content_findings(token))
        self.assertIn("SQLite database", content_findings(b"SQLite format 3" + bytes([0])))
        self.assertFalse(content_findings(b"PLEX_TOKEN_FILE=/run/secrets/plex_token"))


if __name__ == "__main__":
    unittest.main()
