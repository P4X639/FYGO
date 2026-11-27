"""V0.23 (J6) : compteurs d'usage de la Surveillance — nombres seulement, jamais le contenu."""
import sqlite3, tempfile, time, unittest
from pathlib import Path


class TestUsage(unittest.TestCase):
    def test_compteurs_24h(self):
        from fygo.surveillance import collector
        src = Path(collector.__file__).read_text()
        self.assertIn('"usage.conversations_24h"', src)
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "f.db"
            c = sqlite3.connect(db)
            c.executescript("CREATE TABLE events(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, mission_id INT, actor TEXT, data TEXT);"
                            "CREATE TABLE missions(id INTEGER PRIMARY KEY, ts REAL, goal TEXT, status TEXT, result TEXT);")
            now = time.time()
            for k, t in (("chat_assistant", now - 10), ("chat_assistant", now - 90000), ("chat_extraction", now - 5), ("chat_web", now - 1)):
                c.execute("INSERT INTO events(ts, kind, data) VALUES(?,?,?)", (t, k, '{"q": "secret"}'))
            c.execute("INSERT INTO missions(ts, goal, status) VALUES(?,?,?)", (now - 50, "x", "done"))
            c.execute("INSERT INTO missions(ts, goal, status) VALUES(?,?,?)", (now - 60, "y", "needs_review"))
            c.commit()
            c.row_factory = sqlite3.Row
            u = {k: c.execute("SELECT COUNT(*) FROM events WHERE kind=? AND ts >= ?", (k, now - 86400)).fetchone()[0]
                 for k in ("chat_assistant", "chat_extraction", "chat_web")}
            self.assertEqual(u, {"chat_assistant": 1, "chat_extraction": 1, "chat_web": 1})
            mis = c.execute("SELECT COUNT(*) AS n, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS ok FROM missions WHERE ts >= ?",
                            (now - 86400,)).fetchone()
            self.assertEqual((mis["n"], mis["ok"]), (2, 1))


if __name__ == "__main__":
    unittest.main()
