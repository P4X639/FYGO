"""Droits de l'interface web (docs/SECURITE-WEB.md) : Host, Origin, sessions, rôles, anti-falsification, actions confirmées,
console des missions et import en lecture seule. Chaque critère d'acceptation a ici au moins un test de refus."""
import http.client
import json
import os
import threading
import time
from unittest import mock

from fygo import webmissions as wm
from fygo.kbimport import KbImport
from fygo.web import make_server
from fygo.webauth import WebAuth
from tests.test_core import Base


class WebBase(Base):
    ui = {}

    def setUp(self):
        super().setUp()
        self.sys.cfg.raw["ui"] = dict(self.ui)
        self.srv = make_server(self.sys, port=0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.auth = WebAuth(self.sys.cfg, self.sys.store, self.port)

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def req(self, method, path, body=None, host=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": host or f"127.0.0.1:{self.port}", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            out = json.loads(raw)
        except ValueError:
            out = raw.decode()
        return r.status, out, dict(r.getheaders())

    def mission(self, status="pending", goal="Mission de test pour la console web"):
        cur = self.sys.store.execute("INSERT INTO missions(ts, goal, status) VALUES(?,?,?)", (time.time(), goal, status))
        return cur.lastrowid

    def refusals(self):
        return [json.loads(r["data"]) for r in self.sys.store.rows("SELECT data FROM events WHERE kind='ui_refused'")]


class TestPermanentDefenses(WebBase):
    def test_foreign_host_refused_and_logged(self):
        for host in ("evil.example:%d" % 1, "attaquant.test", f"127.0.0.1.nip.io:{self.port}"):
            code, out, _ = self.req("GET", "/api/missions", host=host)
            self.assertEqual(code, 421, host)
        self.assertEqual(self.req("GET", "/", host=f"localhost:{self.port}")[0], 200)
        self.assertTrue(any("Host" in r["raison"] for r in self.refusals()))

    def test_foreign_origin_post_refused(self):
        code, _, _ = self.req("POST", "/api/missions", {"goal": "x"}, headers={"Origin": "http://evil.example"})
        self.assertEqual(code, 403)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)

    def test_security_headers(self):
        _, _, h = self.req("GET", "/")
        self.assertEqual(h.get("X-Frame-Options"), "DENY")
        self.assertEqual(h.get("X-Content-Type-Options"), "nosniff")

    def test_non_json_post_refused(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/api/missions", body="goal=x", headers={"Host": f"127.0.0.1:{self.port}",
                                                                  "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 415)
        c.close()


class TestOffMode(WebBase):
    """Mode par défaut (production actuelle) : lectures inchangées, nouvelles actions refusées."""

    def test_reads_unchanged_and_new_actions_disabled(self):
        mid = self.mission()
        self.assertEqual(self.req("GET", "/api/missions")[0], 200)
        self.assertEqual(self.req("GET", f"/api/missions/{mid}")[0], 200)
        code, out, _ = self.req("POST", f"/api/missions/{mid}/annuler", {"motif": "essai", "confirmation": f"ANNULER {mid}"})
        self.assertEqual(code, 403)
        self.assertIn("désactivées", out["error"])
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "pending")
        self.assertEqual(self.req("POST", "/api/session", {"code": "x" * 30})[0], 403)
        self.assertEqual(self.req("GET", "/api/session")[1]["mode"], "off")


class TestSessionMode(WebBase):
    ui = {"auth": "session", "actions": True}

    def login(self, role):
        code = self.auth.new_code(role, "essai")
        st, out, h = self.req("POST", "/api/session", {"code": code})
        self.assertEqual(st, 200, out)
        cookie = h["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertIn("SameSite=Strict", h["Set-Cookie"])
        info = self.req("GET", "/api/session", headers={"Cookie": cookie})[1]
        return code, {"Cookie": cookie, "X-FYGO-CSRF": info["csrf"]}

    def test_private_api_requires_session_public_does_not(self):
        for p in ("/api/missions", "/api/events", "/api/status", "/api/missions/liste", "/api/import/bases"):
            self.assertEqual(self.req("GET", p)[0], 401, p)
        for p in ("/", "/api/version", "/missions", "/connexion"):
            self.assertEqual(self.req("GET", p)[0], 200, p)

    def test_code_single_use_and_bad_codes(self):
        code, h = self.login("test")
        self.assertEqual(self.req("POST", "/api/session", {"code": code})[0], 401)       # déjà utilisé
        self.assertEqual(self.req("POST", "/api/session", {"code": "a" * 32})[0], 401)   # inconnu
        self.assertEqual(self.req("POST", "/api/session", {"code": 12})[0], 400)
        late = self.auth.new_code("test")
        self.sys.store.execute("UPDATE web_codes SET expires=?", (time.time() - 1,))
        self.assertEqual(self.req("POST", "/api/session", {"code": late})[0], 401)        # expiré

    def test_role_permissions(self):
        mid = self.mission()
        _, t = self.login("test")
        self.assertEqual(self.req("GET", "/api/missions/liste", headers=t)[0], 200)
        st, out, _ = self.req("POST", f"/api/missions/{mid}/annuler", {"motif": "essai", "confirmation": f"ANNULER {mid}"}, headers=t)
        self.assertEqual(st, 403)
        self.assertIn("missions.annuler", out["error"])
        _, u = self.login("utilisateur")
        self.assertEqual(self.req("POST", f"/api/missions/{mid}/reprendre", {"confirmation": f"REPRENDRE {mid}"}, headers=u)[0], 403)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "pending")

    def test_csrf_and_confirmation_required_then_cancel_works(self):
        mid = self.mission()
        _, o = self.login("proprietaire")
        no_csrf = {"Cookie": o["Cookie"]}
        self.assertEqual(self.req("POST", f"/api/missions/{mid}/annuler", {"motif": "essai web", "confirmation": f"ANNULER {mid}"},
                                  headers=no_csrf)[0], 403)
        self.assertEqual(self.req("POST", f"/api/missions/{mid}/annuler", {"motif": "essai web", "confirmation": "oui"}, headers=o)[0], 400)
        st, out, _ = self.req("POST", f"/api/missions/{mid}/annuler", {"motif": "essai web", "confirmation": f"ANNULER {mid}"}, headers=o)
        self.assertEqual((st, out["status"]), (200, "cancelled"))
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='cancel_requested' AND mission_id=?", (mid,))
        self.assertIn("web (proprietaire", json.loads(ev[0]["data"])["by"])

    def test_revocation_and_expiry(self):
        _, o = self.login("proprietaire")
        self.assertEqual(self.req("GET", "/api/missions", headers=o)[0], 200)
        self.assertEqual(self.req("POST", "/api/session/fin", {}, headers=o)[0], 200)
        self.assertEqual(self.req("GET", "/api/missions", headers=o)[0], 401)
        _, o2 = self.login("proprietaire")
        self.sys.store.execute("UPDATE web_sessions SET expires=?", (time.time() - 1,))
        self.assertEqual(self.req("GET", "/api/missions", headers=o2)[0], 401)
        _, o3 = self.login("test")
        self.auth.revoke()
        self.assertEqual(self.req("GET", "/api/missions", headers=o3)[0], 401)

    def test_no_secret_in_journal(self):
        code, o = self.login("proprietaire")
        token = o["Cookie"].split("=", 1)[1]
        self.req("POST", "/api/missions/1/annuler", {"motif": "x"}, headers={"Cookie": o["Cookie"]})
        dump = json.dumps(self.sys.store.rows("SELECT * FROM events")) + json.dumps(self.sys.store.rows("SELECT * FROM web_sessions"))
        for secret in (code, token, o["X-FYGO-CSRF"]):
            self.assertNotIn(secret, dump)

    def test_propose_two_steps_through_systemd_only(self):
        _, o = self.login("proprietaire")
        st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Écrire un résumé de test"}, headers=o)
        self.assertEqual(out["etape"], "proposition")
        runs = []
        fake = lambda args, **k: runs.append(args) or mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(wm.shutil, "which", lambda n: "/usr/bin/systemd-run"), mock.patch.object(wm.subprocess, "run", fake):
            st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Écrire un résumé de test", "confirmation": True}, headers=o)
        self.assertEqual((st, out["etape"]), (200, "lancee"))
        self.assertEqual(runs[0][:2], ["systemd-run", "--user"])
        self.assertIn("Écrire un résumé de test", runs[0])
        with mock.patch.dict(os.environ, {"FYGO_CONFIG": "/x/essai.toml"}), mock.patch.object(wm.shutil, "which", lambda n: "/usr/bin/systemd-run"), \
                mock.patch.object(wm.subprocess, "run", fake):
            # V0.19 : objectif distinct — un lancement web identique dans les 120 s est refusé comme doublon
            self.req("POST", "/api/missions/proposer", {"objectif": "Écrire un second résumé de test", "confirmation": True}, headers=o)
        self.assertIn(f"--setenv=FYGO_CONFIG={self.sys.cfg.file}", runs[-1])
        with mock.patch.object(wm.shutil, "which", lambda n: None):
            st, out, _ = self.req("POST", "/api/missions/proposer", {"objectif": "Écrire un troisième résumé de test", "confirmation": True}, headers=o)
        self.assertEqual(st, 503)                                    # jamais d'exécution dans le processus de l'interface

    def test_legacy_launch_requires_session_in_session_mode(self):
        self.assertEqual(self.req("POST", "/api/missions", {"goal": "Mission historique"})[0], 401)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)


class TestRolesConfig(WebBase):
    def test_unknown_role_or_permission_refused(self):
        for bad in ({"admin": ["missions.lire"]}, {"test": ["missions.tout"]}):
            self.sys.cfg.raw["ui"] = {"roles": bad}
            with self.assertRaises(ValueError):
                WebAuth(self.sys.cfg, self.sys.store, 1)
        self.sys.cfg.raw["ui"] = {"auth": "ouvert"}
        with self.assertRaises(ValueError):
            WebAuth(self.sys.cfg, self.sys.store, 1)


class TestMissionConsole(WebBase):
    def test_resume_preview_changes_nothing(self):
        mid = self.mission("failed")
        before = self.sys.store.rows("SELECT COUNT(*) AS n FROM events")[0]["n"]
        p = wm.resume_preview(self.sys, mid)
        self.assertTrue(p["reprenable"])
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "failed")
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events")[0]["n"], before)
        self.assertFalse(wm.resume_preview(self.sys, self.mission("done"))["reprenable"])

    def test_resume_needs_explicit_confirmation(self):
        mid = self.mission("failed")
        with self.assertRaises(ValueError):
            wm.resume(self.sys, mid, False, "oui", "essai")
        with self.assertRaises(ValueError):
            wm.resume(self.sys, self.mission("done"), False, "REPRENDRE 2", "essai")

    def test_file_view_confined(self):
        mid = self.mission()
        ws = self.sys.orchestrator._ws(mid)
        ws.mkdir(parents=True)
        (ws / "rapport.md").write_text("# Rapport\nbonjour")
        (ws / "lien.md").symlink_to("/etc/hostname")
        self.assertIn("bonjour", wm.file_view(self.sys, mid, "rapport.md")["apercu"])
        for bad in ("../x", "/etc/passwd", "lien.md", "a/../../b", ""):
            with self.assertRaises(ValueError, msg=bad):
                wm.file_view(self.sys, mid, bad)
        self.assertEqual([f["chemin"] for f in wm.workspace_files(self.sys, mid)], ["rapport.md"])
        st, out, _ = self.req("GET", f"/api/missions/{mid}/fichier?chemin=../../fygo.db")
        self.assertEqual(st, 404)

    def test_detail_and_progress(self):
        mid = self.mission("running")
        self.sys.store.event("plan", {"steps": [{"role": "developer", "task": "a"}, {"role": "developer", "task": "b"}]}, mid)
        self.sys.store.event("step", {"n": 1, "role": "developer", "result": "fait"}, mid)
        self.sys.store.event("tool", {"tool": "fs_write", "verdict": "error", "output": "REFUSÉ", "args": {"path": "x"}}, mid, "developer")
        d = self.req("GET", f"/api/missions/{mid}")[1]
        self.assertEqual((d["progression"]["etapes_prevues"], d["progression"]["etapes_validees"], d["progression"]["pourcentage"]), (2, 1, 50))
        self.assertEqual(len(d["erreurs"]), 1)
        self.assertEqual(self.req("GET", "/api/missions/liste?statut=running")[1][0]["id"], mid)
        self.assertEqual(self.req("GET", "/api/missions/liste?statut=x;drop")[0], 400)


class TestImportReadOnly(WebBase):
    def test_scan_readonly_and_inbox_duplicates(self):
        self.sys.knowledge.create("docs", "base d'essai")
        ki = KbImport(self.sys)
        r = ki.scan("docs", log=False, create=False)                     # boîte absente : rien créé, rien journalisé
        self.assertEqual(r["fichiers"], 0)
        self.assertFalse((ki.inbox_root / "docs").exists())
        self.assertFalse(self.sys.store.rows("SELECT 1 FROM events WHERE kind='kb_import_scan'"))
        box = ki.inbox("docs")
        text = "Ceci est un document de test assez long pour être indexé correctement par FYGO. " * 3
        (box / "a.md").write_text(text)
        (box / "b.md").write_text(text)
        st, out, _ = self.req("GET", "/api/import/analyse?base=docs")
        self.assertEqual(st, 200)
        self.assertEqual(sorted(i["verdict"] for i in out["elements"]), ["doublon", "prêt"])
        self.assertTrue(out["elements"][0]["apercu"].startswith("Ceci est"))
        self.assertEqual(self.req("GET", "/api/import/analyse?base=inconnue")[0], 404)
        self.assertEqual(self.req("GET", "/api/import/documents?base=docs")[1], [])
        res = ki.apply("docs")
        self.assertEqual(sorted(x["resultat"] != "laissé dans la boîte" for x in res["resultats"]), [False, True])
        self.assertTrue((box / "b.md").exists() or (box / "a.md").exists())  # le doublon reste dans la boîte


if __name__ == "__main__":
    import unittest
    unittest.main()


class TestGuidedImport(WebBase):
    """Import guidé (V0.9) : dépôt, analyse, indexation choisie et confirmée, progression ; droits et refus."""
    ui = {"auth": "session", "actions": True}

    def login(self, role):
        code = self.auth.new_code(role, "essai")
        st, out, h = self.req("POST", "/api/session", {"code": code})
        cookie = h["Set-Cookie"].split(";")[0]
        return {"Cookie": cookie, "X-FYGO-CSRF": self.req("GET", "/api/session", headers={"Cookie": cookie})[1]["csrf"]}

    def deposit(self, h, name, data, base="essai-import", ctype="application/octet-stream"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.request("POST", f"/api/import/depot?base={base}&nom={name}", body=data,
                  headers={"Host": f"127.0.0.1:{self.port}", "Content-Type": ctype, **h})
        r = c.getresponse()
        out = json.loads(r.read() or b"{}")
        c.close()
        return r.status, out

    def test_deposit_analyse_index_flow(self):
        self.sys.knowledge.create("essai-import", "base de test")
        u, o = self.login("utilisateur"), self.login("proprietaire")
        text = ("Document de test de l'import guidé de FYGO : il décrit une procédure fictive en plusieurs étapes. " * 4).encode()
        self.assertEqual(self.deposit(u, "guide.md", text)[0], 200)
        st, out = self.deposit(u, "guide.md", text)                        # même nom : suffixé, jamais écrasé
        self.assertEqual(st, 200)
        self.assertTrue(out["renomme"])
        for name, data, why in (("x.exe", b"MZ", "type"), ("../evil.md", text, "nom"), (".cache.md", text, "nom"), ("vide.md", b"", "vide")):
            self.assertEqual(self.deposit(u, name, data)[0], 400, why)
        self.assertEqual(self.deposit(u, "a.md", text, ctype="application/json")[0], 415)
        self.assertEqual(self.deposit(u, "a.md", text, base="inconnue")[0], 400)
        self.assertEqual(self.deposit({"Cookie": u["Cookie"]}, "a.md", text)[0], 403)            # sans CSRF
        an = self.req("GET", "/api/import/analyse?base=essai-import", headers=u)[1]
        self.assertEqual(sorted(i["verdict"] for i in an["elements"]), ["doublon", "prêt"])
        ready = next(i["fichier"] for i in an["elements"] if i["verdict"] == "prêt")
        # l'utilisateur ne peut pas indexer ; le propriétaire doit confirmer exactement
        body = {"base": "essai-import", "fichiers": [ready], "confirmation": "INDEXER essai-import"}
        self.assertEqual(self.req("POST", "/api/import/indexer", body, headers=u)[0], 403)
        self.assertEqual(self.req("POST", "/api/import/indexer", {**body, "confirmation": "oui"}, headers=o)[0], 400)
        st, out, _ = self.req("POST", "/api/import/indexer", body, headers=o)
        self.assertEqual(st, 202)
        for _ in range(100):
            p = self.req("GET", f"/api/import/progression?tache={out['tache']}", headers=o)[1]
            if p["etat"] != "en cours":
                break
            time.sleep(0.1)
        self.assertEqual(p["etat"], "terminée", p)
        res = {x["fichier"]: x["resultat"] for x in p["resultat"]["resultats"]}
        self.assertNotIn(res[ready], ("laissé dans la boîte", "non choisi, laissé dans la boîte"))
        self.assertTrue(res[[k for k in res if k != ready][0]].startswith(("non choisi", "laissé")))   # le doublon reste
        self.assertEqual(len(p["faits"]), 1)
        self.assertEqual(len(self.sys.knowledge.documents("essai-import")), 1)
        dep = self.sys.store.rows("SELECT data FROM events WHERE kind='kb_import_deposit'")
        self.assertTrue(all("web (utilisateur" in json.loads(r["data"])["by"] for r in dep))

    def wait(self, tache, h):
        for _ in range(100):
            p = self.req("GET", f"/api/import/progression?tache={tache}", headers=h)[1]
            if p["etat"] != "en cours":
                return p
            time.sleep(0.1)
        return p

    def test_v012_version_registry_and_redirect(self):
        """V0.12 : nouvelle version indexée à côté sur acceptation explicite ; registre de provenance ; orientation ; exécutable refusé."""
        self.sys.knowledge.create("essai-import", "base de test")
        self.sys.knowledge.create("autre", "autre base")
        u, o = self.login("utilisateur"), self.login("proprietaire")
        v1 = ("Procédure fictive de rangement de l'atelier : chaque outil retourne sur son panneau après usage. " * 4).encode()
        v2 = v1 + "Ajout de la version 2 : les batteries se rechargent dans l'armoire ventilée.".encode()
        self.assertEqual(self.deposit(u, "rangement.md", v1)[0], 200)
        self.assertEqual(self.deposit(u, "facture.pdf", b"MZ\x90\x00" + b"\x00" * 60)[0], 400)            # exécutable déguisé
        body = {"base": "essai-import", "fichiers": ["rangement.md"], "confirmation": "INDEXER essai-import"}
        self.assertEqual(self.wait(self.req("POST", "/api/import/indexer", body, headers=o)[1]["tache"], o)["etat"], "terminée")
        self.assertEqual(self.deposit(u, "rangement.md", v2)[0], 200)
        an = self.req("GET", "/api/import/analyse?base=essai-import", headers=u)[1]
        self.assertEqual([i["verdict"] for i in an["elements"]], ["nouvelle version"])
        p = self.wait(self.req("POST", "/api/import/indexer", body, headers=o)[1]["tache"], o)                 # sans « accepter » : rien
        self.assertEqual(p["resultat"]["resultats"][0]["resultat"], "laissé dans la boîte")
        p = self.wait(self.req("POST", "/api/import/indexer", {**body, "accepter": ["nouvelle version"]}, headers=o)[1]["tache"], o)
        self.assertEqual(p["resultat"]["resultats"][0]["nom_indexe"], "rangement.v2.md")
        self.assertEqual(sorted(d["name"] for d in self.sys.knowledge.documents("essai-import")), ["rangement.md", "rangement.v2.md"])
        reg = self.req("GET", "/api/import/registre?base=essai-import", headers=u)[1]
        self.assertEqual([x["statut"] for x in reg], ["indexé", "indexé"])
        self.assertTrue(all(x["depose_par"].startswith("web (utilisateur") and len(x["sha256"]) == 64 for x in reg))
        self.assertEqual(self.req("GET", "/api/import/registre?base=inconnue", headers=u)[0], 404)
        self.assertEqual(self.deposit(u, "ailleurs.md", v1 + b" autre")[0], 200)
        mv = {"base": "essai-import", "fichier": "ailleurs.md", "vers": "autre"}
        self.assertEqual(self.req("POST", "/api/import/orienter", mv, headers={"Cookie": u["Cookie"]})[0], 403)  # sans CSRF
        self.assertEqual(self.req("POST", "/api/import/orienter", mv, headers=u)[0], 200)
        self.assertEqual(self.req("POST", "/api/import/orienter", mv, headers=u)[0], 400)                      # déjà parti
        self.assertEqual([i["fichier"] for i in self.req("GET", "/api/import/analyse?base=autre", headers=u)[1]["elements"]], ["ailleurs.md"])


class TestMissionJournal(WebBase):
    def test_journal_paginated(self):
        mid = self.mission("running")
        for i in range(5):
            self.sys.store.event("note", {"i": i, "texte": "x" * 900}, mid)
        j = self.req("GET", f"/api/missions/{mid}/journal?limite=2")[1]
        self.assertEqual(len(j["evenements"]), 2)
        self.assertLessEqual(max(len(e["data"]) for e in j["evenements"]), 600)
        seen = [e["id"] for e in j["evenements"]]
        while j["suite"]:
            j = self.req("GET", f"/api/missions/{mid}/journal?limite=2&apres={j['suite']}")[1]
            seen += [e["id"] for e in j["evenements"]]
        self.assertEqual(len(seen), len(set(seen)))
        self.assertEqual(len(seen), 5)
        self.assertEqual(self.req("GET", "/api/missions/999/journal")[0], 404)


class TestSlowClient(WebBase):
    def test_silent_client_is_disconnected_and_others_served(self):
        import socket
        self.assertEqual(self.srv.RequestHandlerClass.timeout, 30)
        self.srv.RequestHandlerClass.timeout = 1                        # même mécanisme, délai raccourci pour le test
        so = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        so.sendall(b"GET /api/version HTTP/1.1\r\nHost: x")              # en-têtes jamais terminés
        self.assertEqual(self.req("GET", "/api/version")[0], 200)       # les autres requêtes restent servies
        t0 = time.time()
        self.assertEqual(so.recv(1), b"")                               # le serveur ferme la connexion muette
        self.assertLess(time.time() - t0, 5)
        so.close()


class TestLegacyPages401(WebBase):
    ui = {"auth": "session"}

    def test_legacy_pages_redirect_on_401(self):
        for path in ("/dashboard", "/supervision", "/dashboard/veille", "/dashboard/decouvrir"):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
            c.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}"})
            r = c.getresponse()
            html = r.read().decode()
            c.close()
            self.assertEqual(r.status, 200, path)
            self.assertIn('location.href="/connexion"', html, path)
            self.assertLess(html.index('location.href="/connexion"'), html.index("<script", html.index("</script>")) if html.count("<script") > 1 else 10**9, path)


class TestLegacyPagesOff(WebBase):
    def test_no_injection_when_auth_off(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        c.request("GET", "/dashboard", headers={"Host": f"127.0.0.1:{self.port}"})
        self.assertNotIn('location.href="/connexion"', c.getresponse().read().decode())
        c.close()
