"""V0.19 — Observatoire IA utile et vérifiable : émergence confirmée seulement par une croissance soutenue (pas un pic
unique), indicateur « potentiellement utile à FYGO » à critères explicites, statut « non qualifié » et catégories des
évolutions, couverture par assistant, lien direct et méthodologie résumée des classements, variations du cache séparées,
origine et vérification des prix, changements de conditions, fraîcheur par source, conservation des données en échec
sans requêtes répétées, audit chiffré de la qualité. Données SIMULÉES (transport factice), aucun accès réseau."""
import json
import sqlite3
import unittest

from fygo.intel import obs_analyse as A
from fygo.intel import observatoire as ob
from fygo.intel.obs_audit import audit_db, derives
from tests.test_v013_observatoire import DAY, T0, Base, repo, router


def serie(*etoiles, pas=DAY, t0=T0):
    return [(t0 + i * pas, s) for i, s in enumerate(etoiles)]


class Emergence(unittest.TestCase):
    def test_non_evaluable_sans_observations_suffisantes(self):
        e = A.emergence(serie(100, 200), T0 + 2 * DAY)
        self.assertEqual((e["etat"], e["observations"]), ("non évaluable", 2))
        self.assertIn("il en faut 3", e["note"])
        e = A.emergence(serie(100, 150, 200, 250), T0 + 4 * DAY)          # 4 jours, mais 3 j couverts < 7 j
        self.assertEqual(e["etat"], "non évaluable")

    def test_deux_collectes_le_meme_jour_comptent_une_fois(self):
        pts = serie(100, 110, 120, pas=3600) + [(T0 + 8 * DAY, 200)]
        self.assertEqual(A.emergence(pts, T0 + 8 * DAY)["observations"], 2)

    def test_soutenue_pic_isole_suspect_stable(self):
        now = T0 + 8 * DAY
        e = A.emergence(serie(1000, 1050, 1100, 1160, 1210, 1260, 1320, 1380, 1430), now)
        self.assertEqual((e["etat"], e["intervalles_en_hausse"], e["fenetre_jours"]), ("soutenue", "8/8", 30.0))
        self.assertEqual(e["suspect"], [])
        pic = A.emergence(serie(1000, 1001, 1002, 1003, 1900, 1901, 1902, 1903, 1904), now)
        self.assertEqual(pic["etat"], "pic isolé")
        self.assertTrue(pic["momentanee"])
        self.assertTrue(pic["suspect"])                                       # +897 étoiles (+89 %) en un jour
        self.assertEqual(A.emergence(serie(*[500] * 9), now)["etat"], "stable ou en baisse")

    def test_legitimite_exige_une_croissance_soutenue(self):
        ok = {"croissance_7j": {"absolue": 900, "relative_pct": 90.0}, "commits_30j": 80, "contributeurs": 12, "releases": 3}
        self.assertEqual(A.legitimacy(ok, 90.0, [])["verdict"], "émergence confirmée")          # V0.17 : sans série, inchangé
        now = T0 + 8 * DAY
        sout = A.emergence(serie(1000, 1100, 1210, 1320, 1430, 1540, 1650, 1760, 1900), now)
        self.assertEqual(A.legitimacy(ok, 90.0, [], sout)["verdict"], "émergence confirmée")
        pic = A.emergence(serie(1000, 1000, 1000, 1000, 1000, 1000, 1000, 1000, 1900), now)
        v = A.legitimacy(ok, 90.0, [], pic)
        self.assertNotEqual(v["verdict"], "émergence confirmée")
        self.assertIn("croissance soutenue sur plusieurs observations", v["criteres_non_remplis"])
        nev = A.emergence(serie(1000, 1900), now)
        self.assertEqual(A.legitimacy(ok, 90.0, [], nev)["verdict"], "données insuffisantes")


class UtileFygo(unittest.TestCase):
    def test_criteres_explicites_tous_exiges(self):
        m = {"nom": "a/b", "description": "local llm inference with Vulkan", "domaines": ["inférence"], "licence": "mit",
             "archive": False, "jours_depuis_push": 3}
        u = A.utile_fygo(m, ob.PERMISSIVE)
        self.assertTrue(u["utile"])
        self.assertEqual(u["themes"], ["inférence"])
        self.assertIn("vulkan", u["mots_cles"])
        for k, v in (("licence", "gpl-3.0"), ("archive", True), ("jours_depuis_push", 200), ("jours_depuis_push", None)):
            self.assertFalse(A.utile_fygo(dict(m, **{k: v}), ob.PERMISSIVE)["utile"], k)
        self.assertFalse(A.utile_fygo(dict(m, description="photo editor", domaines=["vision"]), ob.PERMISSIVE)["utile"])


class GitHubSerie(Base):
    def test_emergence_calculee_sur_les_collectes_quotidiennes(self):
        stars = {"n": 1000}
        self.net.routes["https://api.github.com/search/"] = lambda u, h: (200, {"x-ratelimit-remaining": "9", "x-ratelimit-resource": "search"},
                                                                         {"items": [repo("a/fast", stars["n"])]})
        for i in range(9):
            stars["n"] = 1000 + 100 * i
            self.o.collect(["github"])
            if i < 8:
                self.clock.t += DAY
        v = self.o.github()[0]
        self.assertEqual((v["emergence"]["etat"], v["emergence"]["observations"]), ("soutenue", 9))
        self.assertEqual(v["tendance"]["periode_jours"], 7)
        self.assertIsNotNone(v["tendance"]["intervalle_reel_jours"])
        self.assertTrue(v["utile_fygo"]["utile"])
        self.assertEqual(len(self.o.github(utile=True)), 1)
        self.assertIn("API GitHub", v["source"])


class Evolutions(Base):
    def test_statut_non_qualifie_et_annonce(self):
        q = ob.Observatoire.qualify
        self.assertEqual(q({"fournisseur": "openai", "titre": "Combatting adversarial distillation"})["statut"], "non qualifié")
        self.assertEqual(q({"fournisseur": "mistral", "titre": "Introducing Magistral 2"})["statut"], "annonce")
        self.assertEqual(q({"fournisseur": "openai", "titre": "GPT-6 is now available in ChatGPT"})["statut"], "disponible")

    def test_categories_citees_par_la_source(self):
        c = A.categories({"titre": "Introducing Tool Retrieval in the Gemini API", "resume": "agents can call tools"})
        self.assertEqual(c, ["agents", "outils"])
        self.assertNotIn("contexte", A.categories({"titre": "The Gemini app is now available on lower-memory Android devices."}))
        self.assertIn("contexte", A.categories({"titre": "Claude now supports a 1M token context window"}))
        v = {"type": "version API", "titre": "Mistral: Pixtral Large", "resume": "Ajouté… ; contexte 131072 jetons ; modalités text+image->text."}
        self.assertEqual(A.categories(v), ["multimodalité"])                  # le texte généré (« contexte ») n'est pas lu
        self.assertEqual(A.categories({"type": "version API", "titre": "Acme: M1", "resume": "contexte 8192 jetons ; modalités text->text."}), [])

    def test_couverture_par_assistant_jamais_inventee(self):
        self.net.routes = router(models=[{"id": "anthropic/claude-9", "name": "Anthropic: Claude 9", "context_length": 200000,
                                          "created": T0 - DAY, "pricing": {"prompt": "0.000003", "completion": "0.000015"}}])
        self.o.collect(["tarifs"])
        m = self.o.models()
        prod = {p["produit"]: p for p in m["produits"]}
        self.assertTrue(prod["Claude"]["etat_couverture"].startswith("intermédiaire seulement"))
        self.assertTrue(prod["Copilot"]["etat_couverture"].startswith("aucune entrée"))
        self.assertEqual(prod["Copilot"]["entrees"], 0)
        self.assertIn("non qualifié", m["statuts"])
        self.assertEqual(len(m["categories"]), 7)
        self.assertEqual(self.o.models(categorie="agents")["total"], 0)


class Classements(Base):
    def test_lien_direct_et_methodologie_par_tableau(self):
        d = {"benchmark": "lmarena", "tableau": "vision/overall", "systeme": "m1", "modele": "m1", "score": 1200.0, "rang": 1,
             "unite": "Elo", "date": "2026-11-19", "intervalle": [1190, 1210], "votes": 900}
        self.o.put("benchmarks", "lma:vision/overall:m1", d, source="LMArena — jeu de données public",
                   url="https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset", confidence="élevée", published=d["date"])
        r = self.o.ranking("vision")
        self.assertEqual(r["lien_classement"], "https://arena.ai/leaderboard/chat/vision")
        self.assertIn("Bradley-Terry", r["methodologie_resume"])
        self.assertEqual(r["publication"], "2026-11-19")
        mx = self.o.matrix()
        tab = next(t for dmn in mx["dimensions"] for t in dmn["tableaux"] if t["usage"] == "vision")
        self.assertEqual((tab["lien_classement"], tab["publication"]), ("https://arena.ai/leaderboard/chat/vision", "2026-11-19"))
        self.assertEqual(list(mx["par_benchmark"]), ["LMArena"])
        self.assertNotIn("score_global", json.dumps(mx))


class Tarifs(Base):
    def test_cache_compare_a_part_origine_et_verification(self):
        self.net.routes = router(models=[{"id": "acme/m1", "name": "Acme M1", "context_length": 8192,
                                          "pricing": {"prompt": "0.000001", "completion": "0.000002", "input_cache_read": "0.0000001"}}])
        self.o.collect(["tarifs"])
        self.clock.t += DAY
        self.net.routes = router(models=[{"id": "acme/m1", "name": "Acme M1", "context_length": 8192,
                                          "pricing": {"prompt": "0.000001", "completion": "0.000002", "input_cache_read": "0.00000005"}}])
        self.o.collect(["tarifs"])
        p = self.o.prices()[0]
        self.assertEqual(p["variation_precedent"], {"entree": 0.0, "sortie": 0.0})           # entrée / sortie : forme inchangée
        self.assertEqual(p["variation_cache_precedent"], {"cache_lecture": -50.0, "cache_ecriture": None})
        self.assertTrue(p["origine_prix"].startswith("intermédiaire"))
        self.assertTrue(p["verification"].startswith("non vérifié"))
        self.o.manual_path.write_text(json.dumps({"tarifs": [{"modele": "acme/m1", "entree": 1.0, "sortie": 2.0,
                                                              "url": "https://acme.example/pricing", "date": "2026-11-01"}]}))
        self.assertTrue(self.o.prices()[0]["verification"].startswith("concordant"))
        self.assertEqual(ob.simulate({"entree": 1, "sortie": 2}, 1, 1, 1)["nature"][:10], "estimation")

    def test_changements_de_conditions_conserves(self):
        self.o.collect(["tarifs"])                                                          # contexte 8192
        self.clock.t += DAY
        self.net.routes = router(models=[{"id": "acme/m1", "name": "Acme M1", "context_length": 32768,
                                          "pricing": {"prompt": "0.000001", "completion": "0.000002"}}])
        self.o.collect(["tarifs"])
        self.clock.t += DAY
        self.o.collect(["tarifs"])                                                          # rien ne change : l'historique reste
        p = self.o.prices()[0]
        self.assertEqual(p["versions"], 1)                                                  # prix inchangés : pas de version
        self.assertEqual([(c["champ"], c["avant"], c["apres"]) for c in p["changements_conditions"]], [("contexte", 8192, 32768)])
        self.clock.t += DAY                                                                 # publication d'un prix de cache
        self.net.routes = router(models=[{"id": "acme/m1", "name": "Acme M1", "context_length": 32768,
                                          "pricing": {"prompt": "0.000001", "completion": "0.000002", "input_cache_read": "0.0000001"}}])
        self.o.collect(["tarifs"])
        champs = [c["champ"] for c in self.o.prices()[0]["changements_conditions"]]
        self.assertEqual(champs, ["contexte", "cache_lecture"])


class Fiabilite(Base):
    def test_echec_conserve_les_donnees_sans_requetes_repetees(self):
        self.o.collect(["tarifs", "benchmarks"])
        avant = self.o.prices()
        self.clock.t += DAY
        for k in list(self.net.routes):
            self.net.routes[k] = (503, {}, b"")
        self.net.calls.clear()
        r = self.o.collect(["tarifs", "benchmarks"])
        self.assertEqual(r["etat"], "échec")
        urls = [u for u, _ in self.net.calls]
        self.assertEqual(len(urls), len(set(urls)))                                        # une seule requête par URL
        apres = self.o.prices()
        self.assertEqual([(x["modele"], x["entree"], x["validite"]) for x in apres], [(x["modele"], x["entree"], x["validite"]) for x in avant])
        f = self.o.freshness()["tarifs"]
        self.assertEqual([(s["nom"], s["etat"]) for s in f["sources"]], [("obs:tarifs:openrouter", "en échec")])
        self.assertIn("503", f["sources"][0]["erreur"])

    def test_source_en_retard_et_echeance_manquee(self):
        self.o.collect(["tarifs"])
        self.clock.t += 31 * 3600
        f = self.o.freshness()["tarifs"]
        self.assertEqual((f["sources"][0]["etat"], f["echeance_manquee"]), ("en retard", True))
        self.assertTrue(f["etat"].startswith("en retard"))
        self.clock.t += 20 * 3600
        self.assertTrue(self.o.freshness()["tarifs"]["etat"].startswith("ancien"))           # au-delà de 48 h : inchangé


class Audit(Base):
    def test_audit_chiffre_en_lecture_seule(self):
        self.o.collect(["tarifs", "github"])
        ro = sqlite3.connect(f"file:{self.db.path}?mode=ro", uri=True)
        a = audit_db(ro, self.clock())
        t = a["rubriques"]["tarifs"]
        self.assertEqual((t["entrees"], t["prix_non_verifies_aupres_du_fournisseur"], t["dates_futures"]), (1, 1, 0))
        self.assertEqual(a["rubriques"]["github"]["sources"]["en_echec"], [])
        self.assertIn("cache_lecture", t["champs_manquants"])
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("DELETE FROM obs_records")                                           # lecture seule effective
        with self.db._lock:                                                                 # connexion de l'instance (sqlite3.Row)
            self.assertEqual(audit_db(self.db.db, self.clock())["rubriques"], a["rubriques"])
        d = derives(self.o)
        self.assertTrue(d["fraicheur_par_source_exposee"])
        self.assertEqual(d["modeles"]["couverture_assistants"]["Copilot"]["entrees"], 0)


if __name__ == "__main__":
    unittest.main()


class LiensLMArena(unittest.TestCase):
    """Formes vérifiées le 24/11/2026 (Firefox, sitemap d'arena.ai)."""

    def test_categories(self):
        from fygo.intel.observatoire import lmarena_link
        self.assertEqual(lmarena_link("text/overall"), "https://arena.ai/leaderboard/chat/text")
        self.assertEqual(lmarena_link("text/coding"), "https://arena.ai/leaderboard/chat/text/coding")
        self.assertEqual(lmarena_link("text/math"), "https://arena.ai/leaderboard/chat/text/math")
        self.assertEqual(lmarena_link("text/hard_prompts"), "https://arena.ai/leaderboard/chat/text/hard-prompts")
        self.assertEqual(lmarena_link("vision/overall"), "https://arena.ai/leaderboard/chat/vision")
        self.assertEqual(lmarena_link("webdev/overall"), "https://arena.ai/leaderboard/code/webdev")
        self.assertEqual(lmarena_link("inconnu/x"), "https://arena.ai/leaderboard")
