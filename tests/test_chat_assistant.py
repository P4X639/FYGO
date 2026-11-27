"""FYGO Assistant (chat/assistant.py) : outils réellement disponibles, droits du rôle chat, journal, approbation humaine."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

os.environ["FYGO_CHAT_MISSIONS"] = "thread"      # jamais d'unité systemd réelle depuis les tests

from tests.fake import tool_call
from tests.test_chat_adapter import AdapterCase


class AssistantCase(AdapterCase):
    """M1-C (M1-R1) : par défaut, le PARCOURS DE PRODUCTION — profil versionné `chat/profil.py` (rc5), exactement les
    variables de l'unité `fygo-chat-adapter`. Une classe qui teste le parcours de base (repli nommé, sans profil) le
    déclare : `PARCOURS = "base"`. L'implémentation réellement servie est vérifiée à chaque test (`assistant_servi`)."""
    PARCOURS = "production"

    def setUp(self):
        import os
        from unittest import mock
        from chat.profil import profil
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FYGO_CHAT_", "FYGO_CITE_"))}
        if self.PARCOURS != "manuel":                    # « manuel » : la classe compose ses variables ; aucun remplacement
            if self.PARCOURS == "production":            # de l'environnement (sa restauration réintroduirait les variables)
                env.update(profil())
            else:
                assert self.PARCOURS == "base", self.PARCOURS
            env.setdefault("FYGO_CHAT_MISSIONS", os.environ.get("FYGO_CHAT_MISSIONS", "thread"))
            self._env = mock.patch.dict(os.environ, env, clear=True)
            self._env.start()
            self.addCleanup(self._env.stop)
        self.script = []
        super().setUp()
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp"]
        self.fake.responder = self.reply

    def reply(self, p):
        sysmsg = p["messages"][0]["content"]
        if "FYGO Assistant" in sysmsg:
            return self.script.pop(0) if self.script else {"content": "Terminé."}
        if "planificateur" in sysmsg:
            return {"content": json.dumps([{"role": "developer", "task": "écrire"}])}
        if "relecteur" in sysmsg:
            return {"content": "VERDICT: OK"}
        return {"content": "fait"}

    def assistant_servi(self) -> str:
        return type(self.adapter.assistant).__name__

    def talk(self, *turns, model="fygo-assistant"):
        msgs = [{"role": r, "content": c} for r, c in turns]
        code, out = self.call("/v1/chat/completions", {"model": model, "messages": msgs})
        self.assertEqual(code, 200, out)
        return json.loads(out)["choices"][0]["message"]["content"]


class TestParcoursDeProduction(AssistantCase):
    def test_les_tests_exercent_le_parcours_de_production(self):     # M1-C (M1-R1)
        from chat.profil import profil
        import os
        self.assertEqual(self.assistant_servi(), "AssistantExp")
        for k, v in profil().items():
            self.assertEqual(os.environ.get(k), v, k)


class TestParcoursDeBase(AssistantCase):
    PARCOURS = "base"

    def test_le_repli_nomme_sert_l_implementation_de_base(self):
        self.assertEqual(self.assistant_servi(), "Assistant")


class TestAssistant(AssistantCase):
    def test_listed_and_unknown_model_refused(self):
        # profil de production (V0.28, 40-modeles.conf) : sélecteur simplifié, les variantes ne sont plus listées
        ids = [m["id"] for m in json.loads(self.call("/v1/models")[1])["data"]]
        self.assertEqual(os.environ.get("FYGO_CHAT_MODELES"), "simple")
        self.assertIn("fygo-assistant", ids)
        self.assertIn("fygo-fast", ids)
        self.assertNotIn("fygo-assistant/small", ids)
        with mock.patch.dict(os.environ, {"FYGO_CHAT_MODELES": "complet"}):     # liste complète, demandée explicitement
            ids = [m["id"] for m in json.loads(self.call("/v1/models")[1])["data"]]
        self.assertIn("fygo-assistant", ids)
        self.assertIn("fygo-assistant/small", ids)
        self.assertEqual(self.ask("fygo-assistant/sim-expert", "x")[0], 404)

    def test_catalogue_and_kb_search_are_real_and_logged(self):
        self.script = [tool_call("fygo_catalogue", {"section": "bases"}), tool_call("kb_search", {"query": "port par défaut", "kb": "alpha"}, "c2"),
                       {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
        text = self.talk(("user", "Quel est le port par défaut ?"))
        self.assertIn("Le port est 8080", text)
        self.assertIn("**Actions exécutées**", text)
        self.assertIn("`kb_search` — ok (`alpha`)", text)
        tool_msgs = [m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn('"nom": "alpha"', tool_msgs[0]["content"])                 # le catalogue lit les vraies bases
        self.assertIn("8080", tool_msgs[1]["content"])                           # extrait réellement retrouvé
        ev = self.sys.store.rows("SELECT actor, data FROM events WHERE kind='tool'")
        self.assertEqual({(e["actor"], json.loads(e["data"])["tool"]) for e in ev}, {("chat", "fygo_catalogue"), ("chat", "kb_search")})
        kb = [json.loads(e["data"]) for e in ev if json.loads(e["data"])["tool"] == "kb_search"][0]
        self.assertEqual(kb["renvois"], re.findall(r"\[[\w.-]+ · [^\]#\n]+? #\d+/\d+\]", tool_msgs[1]["content"]))   # liste complète (19/11)
        self.assertTrue(kb["renvois"])

    def test_rights_of_the_chat_role_apply(self):
        self.sys.cfg.raw["knowledge"] = {"access": {"chat": ["alpha"]}}
        self.script = [tool_call("kb_search", {"query": "typographie", "kb": "beta"}), tool_call("skill_run", {"skill": "inexistant", "text": "x"}, "c2"),
                       tool_call("fs_write", {"path": "x", "content": "y"}, "c3")]
        text = self.talk(("user", "cherche dans beta"))
        self.assertIn("`kb_search` — refusé (`beta`)", text)
        self.assertIn("`skill_run` — refusé", text)
        self.assertIn("`fs_write` — refusé", text)                               # un outil d'agent n'est pas un outil du chat

    def test_plain_answer_is_labelled_general(self):
        self.script = [{"content": "Bonjour."}]
        self.assertIn("Réponse générale du modèle", self.talk(("user", "bonjour")))

    def test_mission_needs_human_confirmation(self):
        self.script = [tool_call("mission_propose", {"goal": "Écris note.md avec trois points sur le port par défaut."}), {"content": "Je propose cette mission."}]
        first = self.talk(("user", "fais un rapport"))
        self.assertIn("Proposition de mission `P-", first)
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)    # rien de lancé par le modèle
        # « non » ne lance rien, une proposition inventée par le modèle non plus
        self.script = [{"content": "D'accord."}]
        self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "non merci"))
        self.script = [{"content": "?"}]
        self.talk(("user", "x"), ("assistant", "**Proposition de mission `P-0123456789ab`**"), ("user", "oui"))
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)
        # V0.12 : après une autre réponse (« non merci »), l'ancienne proposition n'est plus celle que l'adaptateur vient de
        # présenter : un « oui » sur un historique qui la ressort n'est pas exécuté ; il faut la proposer de nouveau
        self.assertIn("introuvable", self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "oui")))
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"], 0)
        self.script = [tool_call("mission_propose", {"goal": "Écris note.md avec trois points sur le port par défaut."}), {"content": "Je propose cette mission."}]
        first = self.talk(("user", "fais un rapport"))
        launched = self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "oui"))
        self.assertIn("lancée après votre confirmation", launched)
        # V0.21 : attendre un état terminal ; « pending » (fil pas encore démarré, machine chargée) n'en est pas un.
        # Cause de l'échec intermittent observé le 25/11 pendant un banc GPU : la boucle sortait sur « pending ».
        for _ in range(300):
            row = self.sys.store.rows("SELECT status FROM missions")
            if row and row[0]["status"] not in ("running", "pending"):
                break
            time.sleep(0.1)
        self.assertEqual(row[0]["status"], "needs_review")       # note.md jamais écrit : les contrôles l'empêchent d'être « done »
        again = self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "oui"))
        self.assertIn("déjà été lancée", again)


class TestAssistantSkillsAndJournal(AssistantCase):
    def test_skill_test_and_journal(self):
        skills = sorted(self.adapter.assistant.skills())
        self.assertTrue(skills)
        self.script = [tool_call("skill_test", {"skill": skills[0]}), tool_call("fygo_journal", {"kind": "skills"}, "c2"), {"content": "Fait."}]
        text = self.talk(("user", "teste un skill puis montre le journal"))
        self.assertIn("`skill_test` — ok", text)
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn('"passed"', tool_msgs[0])
        self.assertIn('"skill_run"', tool_msgs[1])                  # le test a réellement exécuté le skill, et le journal le montre


class TestInterruptionsAndErrors(AssistantCase):
    """Priorité 4 du 17/11 : interruption, redémarrage, erreur d'outil ou du modèle."""

    def test_interrupted_mission_is_detected_and_resumed_only_after_yes(self):
        mid = self.sys.store.mission_create("Écris note.md avec trois points.")
        self.sys.store.execute("UPDATE events SET ts=ts-7200 WHERE mission_id=?", (mid,))
        self.sys.store.execute("UPDATE missions SET status='running' WHERE id=?", (mid,))
        self.sys.store.execute("INSERT INTO events(ts, kind, mission_id, actor, data) VALUES (?, 'mission_start', ?, 'orchestrator', ?)",
                               (time.time() - 7200, mid, json.dumps({"goal": "Écris note.md avec trois points.", "workspace": str(self.sys.cfg.workspace / f"mission-{mid}")})))
        st = self.adapter.assistant.status(mid)
        self.assertIn("aucun événement depuis", st["interrompue"])          # tuée lors d'un redémarrage : plus « en cours »
        self.script = [tool_call("mission_resume", {"id": mid}), {"content": "Je propose de reprendre la mission."}]
        first = self.talk(("user", f"reprends la mission {mid}"))
        self.assertIn("**Proposition de mission `P-", first)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "running")   # rien avant « oui »
        launched = self.talk(("user", f"reprends la mission {mid}"), ("assistant", first), ("user", "oui"))
        self.assertIn(f"Reprise de la mission n° {mid} lancée", launched)        # une mission interrompue ne bloque pas le lancement
        for _ in range(100):
            if self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"] != "running":
                break
            time.sleep(0.1)
        kinds = [e["kind"] for e in self.sys.store.events(mid)]
        self.assertIn("mission_resume", kinds)
        self.assertIn("chat_mission", kinds)

    def test_suspended_mission_cannot_be_confirmed_from_chat(self):
        mid = self.sys.store.mission_create("Écris note.md avec trois points.")
        self.sys.store.event("plan", {"steps": [{"role": "developer", "task": "écrire"}]}, mid, "planner")
        self.sys.store.event("tool", {"tool": "fs_write", "risk": "write", "verdict": "ok", "args": {"path": "note.md"}}, mid, "developer")
        self.assertEqual(self.sys.orchestrator.resume(mid)["status"], "suspended")
        self.script = [tool_call("mission_resume", {"id": mid}), {"content": "Elle est suspendue."}]
        self.talk(("user", f"reprends la mission {mid}"))
        tool_msgs = [m["content"] for r in self.fake.requests for m in r["messages"] if m["role"] == "tool"]
        self.assertTrue(any("--confirm" in t and "ne peut pas confirmer" in t for t in tool_msgs))
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='chat_proposal'")[0]["n"], 0)
        self.assertEqual(self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"], "suspended")

    def test_running_mission_still_blocks_a_new_launch(self):
        mid = self.sys.store.mission_create("mission vivante")
        self.sys.store.execute("UPDATE missions SET status='running' WHERE id=?", (mid,))
        self.sys.store.event("llm", {"model": "small"}, mid, "developer")                  # activité récente
        self.script = [tool_call("mission_propose", {"goal": "Écris rapport.md : trois idées."}), {"content": "Confirmez."}]
        first = self.talk(("user", "rapport"))
        self.assertIn(f"La mission n° {mid} est en cours", self.talk(("user", "rapport"), ("assistant", first), ("user", "oui")))

    def test_model_failure_mid_answer_is_reported_with_actions_done(self):
        calls = {"n": 0}

        def reply(p):
            calls["n"] += 1
            if calls["n"] == 1:
                return tool_call("fygo_catalogue", {"section": "bases"})
            raise ConnectionError("serveur de modèles arrêté")
        self.fake.responder = reply
        text = self.talk(("user", "quelles bases ?"))
        self.assertIn("a échoué", text)
        self.assertIn("`fygo_catalogue` — ok", text)                              # ce qui a été fait reste listé
        self.assertTrue(self.sys.store.rows("SELECT 1 FROM events WHERE kind='chat_error'"))

    def test_tool_error_is_shown_to_the_model_and_the_user(self):
        self.script = [tool_call("pipeline_run", {"pipeline": "inexistant", "text": "x"}), tool_call("mission_status", {"id": "abc"}, "c2"),
                       {"content": "Ces deux actions ont échoué."}]
        text = self.talk(("user", "lance le pipeline inexistant"))
        self.assertIn("`pipeline_run` — refusé", text)
        self.assertIn("`mission_status` — erreur", text)
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertTrue(tool_msgs[1].startswith("ERREUR: ValueError"))


class TestDocumentsCatalogue(AssistantCase):
    def test_documents_section_lists_real_documents_within_rights(self):
        self.sys.cfg.raw["knowledge"] = {"access": {"chat": ["alpha"]}}
        self.script = [tool_call("fygo_catalogue", {"section": "documents"}), tool_call("fygo_catalogue", {"section": "documents", "base": "beta"}, "c2"),
                       {"content": "alpha contient a.md."}]
        text = self.talk(("user", "Quels documents sont dans mes bases ?"))
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn('"nom": "a.md"', tool_msgs[0])
        self.assertNotIn("b.md", tool_msgs[0])
        self.assertTrue(tool_msgs[1].startswith("REFUSÉ"))                      # base non autorisée
        self.assertIn("`fygo_catalogue` — refusé", text)


class TestImagesFromChat(AssistantCase):
    """Préparation des images depuis le chat : droit `media` (Guardian), confirmation obligatoire, admission GPU au moment de générer."""

    def setUp(self):
        super().setUp()
        self.generated = []
        cr = self.sys.creative
        cr.enabled = lambda: True
        self.admit = {"ok": True, "reasons": [], "model": "z-image-turbo", "need_gb": 8.0, "margin_gb": 4.0, "vram_free_gb": 50.0}
        cr.admission = lambda task="txt2img", model=None: dict(self.admit)

        def generate(task, prompt, out_dir, *, name="image.png", **kw):
            (Path(out_dir) / name).write_bytes(b"\x89PNG fausse image")
            self.generated.append(prompt)
            return {"file": name, "model": "z-image-turbo", "license": "Apache-2.0", "width": 1024, "height": 1024, "seed": 42,
                    "seconds": 1.0, "sha256": "0" * 64, "path": str(Path(out_dir) / name), "log_tail": ""}
        cr.generate = generate

    def propose(self):
        self.script = [tool_call("image_propose", {"prompt": "a lighthouse at dawn"}), {"content": "Je propose cette image. Confirmez-vous ?"}]
        return self.talk(("user", "Dessine un phare à l'aube"))

    def test_without_media_right_nothing_is_offered_or_run(self):
        names = [t["function"]["name"] for t in self.adapter.assistant.tools()]
        self.assertNotIn("image_propose", names)                                 # rôle chat = kb, mcp : pas d'image
        text = self.propose()
        self.assertIn("`image_propose` — refusé", text)
        self.assertEqual(self.generated, [])

    def test_confirmation_then_generation_with_signed_link(self):
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp", "media"]
        first = self.propose()
        self.assertIn("**Proposition d'image `P-", first)
        self.assertEqual(self.generated, [])                                     # rien avant « oui »
        done = self.talk(("user", "Dessine un phare à l'aube"), ("assistant", first), ("user", "oui"))
        self.assertEqual(self.generated, ["a lighthouse at dawn"])
        link = re.search(r"\((http://[^)]+/media/(P-[0-9a-f]{12}\.png)\?s=[0-9a-f]+)\)", done)
        self.assertTrue(link, done)
        self.assertEqual(urllib.request.urlopen(link.group(1).replace(self.adapter.public, self.url)).read(), b"\x89PNG fausse image")
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{self.url}/media/{link.group(2)}?s=000000000000000000000000")
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='media_generate'")
        self.assertEqual(len(ev), 1)                                             # passé par Guardian, journalisé
        again = self.talk(("user", "Dessine un phare à l'aube"), ("assistant", first), ("user", "oui"))
        self.assertIn("déjà été lancée", again)
        self.assertEqual(len(self.generated), 1)

    def test_resources_refused_at_confirmation_time(self):
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp", "media"]
        first = self.propose()
        self.admit = {"ok": False, "reasons": ["mémoire GPU libre insuffisante : 3.0 Gio pour 12 nécessaires (8 + marge 4)"]}
        done = self.talk(("user", "Dessine un phare à l'aube"), ("assistant", first), ("user", "oui"))
        self.assertIn("non générée", done)
        self.assertIn("carte graphique est occupée", done)              # V0.28 (M6-R13) : raison simple ; détail dans l'évènement
        self.assertIn("en essai", done)
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='chat_media_refused'")
        self.assertIn("mémoire GPU libre insuffisante", ev[-1]["data"])
        self.assertEqual(self.generated, [])

    def test_refusal_shows_resource_proposal_not_executed(self):
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp", "media"]
        first = self.propose()
        self.admit = {"ok": False, "reasons": ["mémoire GPU libre insuffisante : 10.2 Gio pour 12 nécessaires (8 + marge 4)"],
                      "proposition": {"decision": "liberer_puis_lancer", "mode": "proposition", "execute": False, "actions": [
                          {"modele": "gpt-oss-120b", "inactif_depuis_s": 4680, "cout_rechargement_s": 21.1, "execute": False}]}}
        done = self.talk(("user", "Dessine un phare à l'aube"), ("assistant", first), ("user", "oui"))
        self.assertIn("non générée", done)
        self.assertIn("sans l'exécuter, de décharger gpt-oss-120b (inactif depuis 78 min", done)
        self.assertEqual(self.generated, [])


class TestAdmission(AssistantCase):
    def test_admission_reads_gpu_ram_and_busy_units(self):
        from fygo import compute, creative
        cr = creative.Creative(self.sys.cfg, self.sys.store)
        cr.enabled = lambda: True
        cr.pick = lambda task, model=None: {"name": "m", "memory_gb": 8}
        orig = compute.system_status
        try:
            compute.system_status = lambda: {"vram_total_gb": 96.0, "vram_used_gb": 90.0, "ram_available_gb": 30.0}
            r = cr.admission()
            self.assertFalse(r["ok"])
            self.assertIn("mémoire GPU libre insuffisante : 6.0 Gio pour 12 nécessaires", r["reasons"][0])
            self.assertIn("proposition", r)                                       # V0.12 : refus accompagné d'une proposition…
            self.assertFalse(r["proposition"].get("execute"))                     # … jamais exécutée
            compute.system_status = lambda: {"vram_total_gb": 96.0, "vram_used_gb": 40.0, "ram_available_gb": 30.0}
            self.sys.cfg.raw.setdefault("creative", {})["busy_units"] = []
            self.assertTrue(cr.admission()["ok"])
            compute.system_status = lambda: {"vram_total_gb": 96.0, "vram_used_gb": 40.0, "ram_available_gb": 5.0}
            self.assertIn("RAM disponible insuffisante", cr.admission()["reasons"][0])
            compute.system_status = lambda: {"ram_available_gb": 30.0}
            self.assertIn("illisible", cr.admission()["reasons"][0])                # prudence : sans mesure, pas de génération
        finally:
            compute.system_status = orig


class TestImageChoicesAndHistory(TestImagesFromChat):
    # tests de la classe parente : exécutés là-bas, pas une seconde fois ici (le droit media est accordé dans setUp)
    test_without_media_right_nothing_is_offered_or_run = test_confirmation_then_generation_with_signed_link = None
    test_resources_refused_at_confirmation_time = None

    def setUp(self):
        super().setUp()
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp", "media"]
        self.sys.creative.models = lambda: {"z-image-turbo": {"name": "z-image-turbo", "tasks": ["txt2img"], "ready": True, "license": "Apache-2.0", "memory_gb": 8}}

    def run_image(self, args):
        self.script = [tool_call("image_propose", args), {"content": "Confirmez-vous ?"}]
        first = self.talk(("user", "image"))
        return first, (self.talk(("user", "image"), ("assistant", first), ("user", "oui")) if "Proposition d'image" in first else "")

    def test_format_frame_and_download(self):
        first, done = self.run_image({"prompt": "a red fox", "format": "webp", "cadrage": "paysage"})
        self.assertIn("1216 × 832 en WEBP", first)
        link = re.search(r"\((http://[^)]+/media/P-[0-9a-f]{12}\.webp\?s=[0-9a-f]+)&dl=1\)", done)
        self.assertTrue(link, done)
        r = urllib.request.urlopen(link.group(1).replace(self.adapter.public, self.url) + "&dl=1")
        self.assertEqual(r.headers["Content-Type"], "image/webp")
        self.assertIn("attachment", r.headers["Content-Disposition"])

    def test_invalid_size_or_model_refused_before_confirmation(self):
        first, _ = self.run_image({"prompt": "a red fox", "width": 1000, "height": 777})
        self.assertIn("`image_propose` — erreur", first)
        first, _ = self.run_image({"prompt": "a red fox", "model": "inconnu"})
        self.assertIn("`image_propose` — erreur", first)
        first, _ = self.run_image({"prompt": "a red fox", "format": "gif"})
        self.assertIn("`image_propose` — erreur", first)
        self.assertEqual(self.generated, [])

    def test_history_has_links_but_no_internal_paths(self):
        self.sys.store.event("media_generated", {"file": "P-0123456789ab.png", "model": "z-image-turbo", "license": "Apache-2.0", "prompt": "a fox",
                                                 "width": 1024, "height": 1024, "seconds": 20.0}, None, "chat")
        h = self.adapter.assistant.history()
        self.assertEqual(h[0]["description"], "a fox")
        self.assertIn("/media/P-0123456789ab.png?s=", h[0]["lien"])
        self.assertNotIn(str(self.sys.cfg.base), json.dumps(h))


class TestCitesAndProgress(AssistantCase):
    def test_assistant_cites_are_clickable(self):
        self.script = [tool_call("kb_search", {"query": "port par défaut", "kb": "alpha"}), {"content": "Le port est 8080 [alpha · a.md #1/1]."}]
        out = self.talk(("user", "Quel est le port par défaut ?"))
        self.assertRegex(out, r"\[alpha · a\.md #1/1\]\(http://[^)]+/extrait/\d+\?s=[0-9a-f]+\)")
        self.assertIn("**Sources citées**", out)

    def test_mission_progress_is_read_in_the_journal(self):
        st = self.sys.store
        mid = st.mission_create("objectif de test assez long")
        a = self.adapter.assistant
        self.assertEqual(a.progress(mid, "running"), "planification en cours")
        st.event("plan", {"steps": [{"role": "librarian"}, {"role": "developer"}, {"role": "writer"}]}, mid)
        st.event("step", {"n": 1}, mid)
        self.assertEqual(a.progress(mid, "running"), "étape 2 / 3 en cours (1 terminée)")
        st.event("step", {"n": 2}, mid)
        st.event("step", {"n": 3}, mid)
        self.assertEqual(a.progress(mid, "running"), "3 / 3 étapes faites, contrôles automatiques en cours")
        st.event("checks", {"checks": []}, mid)
        self.assertIn("relecture en cours", a.progress(mid, "running"))
        self.assertEqual(a.progress(mid, "done"), "done — 3 étapes sur 3")

    def test_consulted_extracts_are_shown_even_when_the_model_cites_nothing(self):
        self.script = [tool_call("kb_search", {"query": "port par défaut", "kb": "alpha"}), {"content": "Le port est 8080."}]
        out = self.talk(("user", "Quel est le port par défaut ?"))
        self.assertIn("Extraits consultés par le modèle (il ne les a pas recopiés", out)
        self.assertRegex(out, r"\[alpha · a\.md #1/1\]\(http://[^)]+/extrait/\d+\?s=[0-9a-f]+\)")


class TestProposalJournal(AssistantCase):
    """19/11 : une proposition aboutie (mission, reprise, image) laisse UNE ligne « tool » corrélée — sans doublon ni contenu."""

    def tool_rows(self, tool):
        return [dict(r, data=json.loads(r["data"])) for r in self.sys.store.rows(
            "SELECT id, mission_id, actor, data FROM events WHERE kind='tool' AND json_extract(data,'$.tool')=?", (tool,))]

    def proposal(self, pid):
        return json.loads(self.sys.store.rows("SELECT data FROM events WHERE kind='chat_proposal' AND json_extract(data,'$.id')=?", (pid,))[0]["data"])

    def assert_lean(self, d, *absent):
        self.assertEqual(set(d) - {"tool", "risk", "verdict", "outcome", "proposal", "mission", "user"}, set(), d)
        blob = json.dumps(d, ensure_ascii=False)
        for s in (self.adapter.key, *absent):                                # ni clé, ni objectif, ni texte de l'utilisateur
            self.assertNotIn(s, blob)

    def test_mission_proposal_is_logged_once_and_correlated(self):
        goal = "Écris note.md avec trois points sur le port par défaut."
        self.script = [tool_call("mission_propose", {"goal": goal}), {"content": "Je propose cette mission."}]
        first = self.talk(("user", "fais un rapport"))
        pid = re.search(r"`(P-[0-9a-f]{12})`", first).group(1)
        rows = self.tool_rows("mission_propose")
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual((r["actor"], r["mission_id"]), ("chat", None))         # journal du chat, pas celui d'une mission
        self.assertEqual((r["data"]["verdict"], r["data"]["outcome"], r["data"]["proposal"], r["data"]["mission"]), ("ok", "proposed", pid, None))
        self.assert_lean(r["data"], goal, "fais un rapport")
        self.assertEqual(self.proposal(pid)["goal"], goal)                      # événement existant inchangé : l'objectif y reste
        acts = json.loads(self.sys.store.rows("SELECT data FROM events WHERE kind='chat_assistant' ORDER BY id DESC LIMIT 1")[0]["data"])["actions"]
        self.assertEqual(acts, [{"tool": "mission_propose", "verdict": f"proposée ({pid})"}])
        self.talk(("user", "fais un rapport"), ("assistant", first), ("user", "oui"))
        launch = json.loads(self.sys.store.rows("SELECT data FROM events WHERE kind='chat_mission'")[0]["data"])
        self.assertEqual(launch["proposal"], pid)                               # proposition → mission par le même identifiant
        mid = launch["mission"]
        for _ in range(100):
            if self.sys.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"] != "running":
                break
            time.sleep(0.1)
        mine = [e for e in self.sys.store.events(mid, 2000) if e["kind"] in ("tool", "chat_proposal")]
        self.assertFalse([e for e in mine if e["data"].get("tool") == "mission_propose" or e["kind"] == "chat_proposal"])
        self.assertEqual(len(self.tool_rows("mission_propose")), 1)             # « oui » n'ajoute pas de seconde ligne

    def test_resume_proposal_carries_the_mission(self):
        mid = self.sys.store.mission_create("Écris note.md avec trois points.")
        self.sys.store.execute("UPDATE missions SET status='failed' WHERE id=?", (mid,))
        self.script = [tool_call("mission_resume", {"id": mid}), {"content": "Je propose de reprendre."}]
        first = self.talk(("user", f"reprends la mission {mid}"))
        pid = re.search(r"`(P-[0-9a-f]{12})`", first).group(1)
        [r] = self.tool_rows("mission_resume")
        self.assertEqual(r["mission_id"], None)
        self.assertEqual((r["data"]["proposal"], r["data"]["mission"], r["data"]["outcome"]), (pid, mid, "proposed"))
        self.assertEqual(self.proposal(pid)["resume"], mid)
        self.assert_lean(r["data"], "Écris note.md")
        self.assertFalse([e for e in self.sys.store.events(mid) if e["kind"] == "tool"])   # rien dans le journal de la mission

    def test_refusals_and_errors_keep_their_former_shape(self):
        self.script = [tool_call("mission_resume", {"id": 999}), tool_call("mission_propose", {"goal": "court"}, "c2"), {"content": "?"}]
        self.talk(("user", "reprends la mission 999"))
        for tool in ("mission_resume", "mission_propose"):
            [r] = self.tool_rows(tool)
            self.assertEqual(r["data"]["verdict"], "error")
            self.assertIn("args", r["data"])                                    # forme antérieure conservée
            self.assertNotIn("proposal", r["data"])
        self.assertEqual(self.sys.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='chat_proposal'")[0]["n"], 0)

    def test_image_proposal_does_not_copy_the_description(self):
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp", "media"]
        cr = self.sys.creative
        cr.enabled = lambda: True
        cr.admission = lambda task="txt2img", model=None: {"ok": True, "reasons": [], "model": "z-image-turbo"}
        cr.check_size = lambda w, h: None
        self.script = [tool_call("image_propose", {"prompt": "a lighthouse at dawn"}), {"content": "Confirmez-vous ?"}]
        first = self.talk(("user", "Dessine un phare"))
        pid = re.search(r"`(P-[0-9a-f]{12})`", first).group(1)
        [r] = self.tool_rows("image_propose")
        self.assertEqual((r["data"]["proposal"], r["data"]["mission"], r["mission_id"]), (pid, None, None))
        self.assert_lean(r["data"], "lighthouse", "Dessine un phare")
        self.assertEqual(self.proposal(pid)["prompt"], "a lighthouse at dawn")


class TestImageEditFromChat(AssistantCase):
    """V0.10 : « ajoute des fleurs » sur l'image précédente = modification versionnée (media_edit), jamais une régénération ;
    original conservé ; outil désactivé par défaut ([creative.edit] chat)."""

    def setUp(self):
        super().setUp()
        import shutil, stat
        from fygo.creative import Creative
        from fygo.creative_edit import write_mask
        d = Path(self.tmp.name) / "engine"
        d.mkdir()
        fake = d / "sd-cli"                                              # moteur factice : recopie l'image d'entrée, ou écrit un PNG
        self.png = Path(self.tmp.name) / "base.png"
        write_mask(self.png, 512, 512, [(0, 0, 64, 64)])
        fake.write_text("#!/bin/sh\nwhile [ $# -gt 0 ]; do case $1 in -o) out=$2;; -i) inp=$2;; esac; shift; done\n"
                        f"if [ -n \"$inp\" ]; then cat \"$inp\" > \"$out\"; else cat {self.png} > \"$out\"; fi\n")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        (d / "w.gguf").write_text("x")
        self.sys.cfg.raw["creative"] = {"enabled": True, "edit": {"chat": True}, "engines": {"fake": {"bin": str(fake)}}, "models": {
            "m1": {"engine": "fake", "tasks": ["txt2img", "img2img", "inpaint", "outpaint", "upscale"], "license": "Apache-2.0",
                   "memory_gb": 4, "width": 512, "height": 512, "files": {"diffusion-model": str(d / "w.gguf")}}}}
        cr = Creative(self.sys.cfg, self.sys.store)
        cr._sandbox = lambda *a, **k: []
        cr.admission = lambda task="txt2img", model=None: {"ok": True, "reasons": [], "model": "m1", "need_gb": 4.0, "margin_gb": 4.0, "vram_free_gb": 50.0}
        self.sys.creative = self.sys.guardian.creative = cr
        media = Path(self.tmp.name) / "media"
        self.adapter.media_dir = lambda: media                          # jamais le var/ du dépôt
        self.sys.cfg.raw["guardian"]["roles"]["chat"] = ["kb", "mcp", "media"]

    def first_image(self):
        self.script = [tool_call("image_propose", {"prompt": "a white sheep in a meadow", "width": 512, "height": 512}), {"content": "Confirmez-vous ?"}]
        first = self.talk(("user", "Dessine un mouton blanc dans un pré"))
        done = self.talk(("user", "Dessine un mouton blanc dans un pré"), ("assistant", first), ("user", "oui"))
        self.assertIn("Image générée", done)
        return first, done, re.search(r"(P-[0-9a-f]{12})\.png", done).group(1)

    def test_edit_previous_image_keeps_original_and_versions(self):
        first, done, src = self.first_image()
        orig = (self.adapter.media_dir() / f"{src}.png").read_bytes()
        self.script = [tool_call("media_edit", {"prompt": "a white sheep in a meadow full of flowers", "operation": "inpaint", "zone": "bas"}),
                       {"content": "Je propose de modifier l'image. Confirmez-vous ?"}]
        hist = [("user", "Dessine un mouton blanc dans un pré"), ("assistant", first), ("user", "oui"), ("assistant", done)]
        prop = self.talk(*hist, ("user", "ajoute des fleurs"))
        self.assertIn(f"Modifier l'image {src} (original conservé", prop)
        self.assertNotIn("Image modifiée", prop)                                 # rien avant « oui »
        out = self.talk(*hist, ("user", "ajoute des fleurs"), ("assistant", prop), ("user", "oui"))
        self.assertIn("Image **modifiée**", out)
        self.assertIn(f"opération **inpaint** sur l'image {src} (conservée), version v1 issue de v0", out)
        new = re.search(r"/media/(P-[0-9a-f]{12}\.png)\?s=", out).group(1)
        self.assertNotEqual(new, f"{src}.png")
        self.assertEqual((self.adapter.media_dir() / f"{src}.png").read_bytes(), orig)        # source intacte
        proj = self.adapter.media_dir() / "edits" / src.lower()
        self.assertEqual(sorted(p.name for p in proj.iterdir()), ["compare.html", "history.json", "v0.png", "v1-mask.png", "v1.png"])
        ops = [json.loads(e["data"])["tool"] for e in self.sys.store.rows("SELECT data FROM events WHERE kind='tool'")]
        self.assertEqual(ops.count("media_generate"), 1)                          # une seule génération : la première image
        self.assertIn("media_edit", ops)
        # deuxième modification, sur l'image modifiée : même projet, version v2 issue de v1
        pid2 = new[:-4]
        self.script = [tool_call("media_edit", {"prompt": "same, golden hour", "operation": "variant", "force": 0.3, "image": pid2}),
                       {"content": "Confirmez-vous ?"}]
        p2 = self.talk(("user", "rends-la plus chaude"))
        o2 = self.talk(("user", "rends-la plus chaude"), ("assistant", p2), ("user", "oui"))
        self.assertIn("version v2 issue de v1", o2)
        self.assertIn("force 0.3", o2)
        h = self.adapter.assistant.history()
        self.assertEqual(sum("modification (inpaint)" in x["description"] for x in h), 1)
        self.assertEqual(len(h), 3)                                              # l'original et ses deux modifications

    def test_disabled_by_default_and_needs_a_previous_image(self):
        self.sys.cfg.raw["creative"]["edit"] = {}
        self.assertNotIn("media_edit", [t["function"]["name"] for t in self.adapter.assistant.tools()])
        self.sys.cfg.raw["creative"]["edit"] = {"chat": True}
        self.script = [tool_call("media_edit", {"prompt": "add flowers"}), {"content": "Il n'y a pas d'image à modifier."}]
        text = self.talk(("user", "ajoute des fleurs"))
        self.assertIn("aucune image précédente", json.dumps([m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"], ensure_ascii=False))
        self.assertNotIn("Proposition d'image", text)
