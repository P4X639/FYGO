"""V0.17 — Observatoire IA : critères d'acceptation de docs/V017-CRITERES.md (collecte en échec, signaux GitHub séparés,
tendance datée, légitimité, détails des assistants, matrice des classements, comparabilité des prix, recommandations)."""
import unittest
from pathlib import Path

from fygo.intel import obs_analyse as A
from fygo.intel import observatoire as ob
from tests.test_v013_observatoire import DAY, T0, Base, repo, router

ROOT = Path(__file__).resolve().parents[1]
NOW = T0


class Collecte(Base):
    def test_echec_total_partiel_et_donnees_conservees(self):
        self.o.collect(["tarifs", "github"])
        self.clock.t += 2 * DAY
        self.net.routes = {}                                                   # panne réseau : tout échoue
        r = self.o.collect(["tarifs", "github"])
        self.assertEqual(r["etat"], "échec")
        self.assertEqual(len(self.o.prices()), 1)                              # dernières données valides conservées
        self.assertEqual(len(self.o.github()), 1)
        self.net.routes = {k: v for k, v in router().items() if "openrouter" in k}
        self.assertEqual(self.o.collect(["tarifs", "github"])["etat"], "partiel")   # une rubrique aboutit

    def test_code_de_sortie_non_nul_sur_echec(self):
        src = (ROOT / "fygo/__main__.py").read_text(encoding="utf-8")
        self.assertIn('if res.get("etat") == "échec":', src)
        self.assertIn("sys.exit(1)", src.split('if res.get("etat") == "échec":')[1][:200])


class GitHub(Base):
    def test_domaines_demandes(self):
        for d in ("LLM", "agents", "RAG", "inférence", "vision", "multimodal", "sécurité", "évaluation", "outils développeurs"):
            self.assertIn(d, ob.GH_DOMAINS)

    def test_signaux_separes_jamais_zero_par_defaut(self):
        s = A.signals({"etoiles": 100}, NOW, None, None, {"score": 50, "raisons": []})
        self.assertEqual(set(s), {"popularite_absolue", "croissance_recente", "activite", "frequence_versions", "maturite",
                                  "maintenance", "pertinence"})
        self.assertEqual(s["activite"]["etat"], A.NA)
        self.assertIsNone(s["frequence_versions"]["valeur"])
        self.assertEqual(s["croissance_recente"]["etat"], A.TENDANCE_NA)
        self.assertEqual(A.release_cadence({"releases": 3}, NOW)["etat"], A.NA)          # compté, dates non conservées
        self.assertEqual(A.release_cadence({"releases": 0, "dates_releases": []}, NOW)["valeur"], 0)
        c = A.release_cadence({"releases": 3, "dates_releases": ["2026-11-01T00:00:00Z", "2026-10-02T00:00:00Z",
                                                                  "2026-09-02T00:00:00Z"]}, NOW)
        self.assertEqual((c["etat"], c["valeur"], c["versions_lues"]), ("disponible", 30.0, 3))

    def test_tendance_seulement_avec_historique_date(self):
        self.net.routes = router(gh=[repo("a/fast", 3000)])
        self.o.collect(["github"])
        self.assertEqual(self.o.github_trends()["etat"], A.TENDANCE_NA)
        self.assertEqual(self.o.github()[0]["tendance"]["etat"], A.TENDANCE_NA)
        self.clock.t += 8 * DAY
        self.net.routes = router(gh=[repo("a/fast", 3600)])
        self.o.collect(["github"])
        t = self.o.github_trends()
        self.assertEqual(t["etat"], "disponible")
        self.assertEqual(t["resultats"][0]["tendance"]["absolue"], 600)
        self.assertEqual(t["resultats"][0]["tendance"]["relative_pct"], 20.0)
        v = self.o.github()[0]
        self.assertEqual(v["signaux"]["frequence_versions"]["etat"], A.NA)      # 1 release lue, sans date : pas d'intervalle
        self.assertIn("dates_releases", v)

    def test_croissance_seule_jamais_confirmee(self):
        g = {"absolue": 5000, "relative_pct": 250.0}
        hype = {"etoiles": 7000, "croissance_7j": g, "croissance_30j": g, "commits_30j": 1, "contributeurs": 1, "releases": 0}
        v = A.legitimacy(hype, 20.0, [])
        self.assertEqual(v["verdict"], "à confirmer : popularité sans activité suffisante")
        self.assertIn("contributeurs (≥ 5)", v["criteres_non_remplis"])
        self.assertEqual(A.legitimacy(dict(hype, commits_30j=None), None, [])["verdict"], "données insuffisantes")
        ok = dict(hype, commits_30j=80, contributeurs=40, releases=5)
        self.assertEqual(A.legitimacy(ok, 90.0, [])["verdict"], "émergence confirmée")
        self.assertNotEqual(A.legitimacy(ok, 90.0, ["nom identique à x/y"])["verdict"], "émergence confirmée")


class Assistants(unittest.TestCase):
    def test_offre_pays_plateforme_tarif_verification(self):
        d = {"type": "application", "titre": "Voice mode now available to ChatGPT Plus and Pro users in the EU",
             "resume": "Rolling out on iOS and Android; usage limits doubled."}
        x = A.assistant_details(d, "annonce:x")
        self.assertEqual(x["offres"], ["plus", "pro"])
        self.assertEqual(x["pays"], ["Union européenne"])
        self.assertEqual(x["plateformes"], ["iOS", "Android"])
        self.assertTrue(x["tarif_ou_limite"])
        self.assertIn("affirmation du fournisseur", x["verification"])
        self.assertEqual(x["nature_produit"], "fonctionnalité d'application (produit grand public)")
        y = A.assistant_details({"type": "modèle", "titre": "Gemini 3 Pro is here"}, "annonce:y")   # « Pro » nom de modèle
        self.assertEqual((y["offres"], y["pays"], y["tarif_ou_limite"]), (["non précisé"], ["non précisé"], False))
        self.assertIn("catalogue", A.assistant_details({"type": "version API", "titre": "x"}, "x")["verification"])
        self.assertIn("Hugging Face", A.assistant_details({"type": "modèle", "titre": "q"}, "hf:Qwen/q")["verification"])


class Classements(Base):
    def test_matrice_par_dimension_sans_score_global(self):
        m = self.o.matrix()
        self.assertEqual([d["dimension"] for d in m["dimensions"]],
                         ["raisonnement", "programmation", "connaissances", "multimodal", "qualité conversationnelle",
                          "performances d'inférence", "coût"])
        for d in m["dimensions"]:
            for t in d["tableaux"]:
                for k in ("benchmark", "publication", "methodologie", "reserves", "nature", "lien"):
                    self.assertIn(k, t)
        self.assertNotIn("global", repr(m).replace("aucun classement global", ""))
        self.assertIn("mesure locale FYGO", m["natures"])
        self.assertTrue(any("déclaration du fournisseur" in n for n in m["natures"]))
        self.assertEqual(self.o.compare("x")["positions"], [])                  # requête trop courte : rien


class Tarifs(Base):
    def test_variation_seulement_entre_observations_comparables(self):
        self.assertIsNone(A.comparable({"devise": "USD", "unite": "M"}, {"devise": "USD", "unite": "M"}))
        self.assertEqual(A.comparable({"devise": "EUR", "unite": "M"}, {"devise": "USD", "unite": "M"}), "devises différentes")
        self.assertEqual(A.comparable({}, {"prix_statut": "non publié"}), "prix non publié en jetons")
        self.assertIn("non valide", A.comparable({}, {}, "retiré"))
        self.o.collect(["tarifs"])
        self.clock.t += DAY
        self.o.put("tarifs", "acme/m1", {"fournisseur": "acme", "entree": 2.0, "sortie": 4.0, "devise": "EUR",
                                         "unite": "par million de jetons"}, source="OpenRouter — API publique des modèles",
                   url="https://openrouter.ai/acme/m1", confidence="moyenne")
        p = self.o.prices()[0]
        self.assertEqual(p["variation_precedent"], {"entree": None, "sortie": None})
        self.assertEqual(p["variation_precedent_note"], "devises différentes")
        self.assertEqual(p["categorie_offre"], "API payante")

    def test_categorie_offre(self):
        self.assertEqual(A.price_category({"entree": 0, "sortie": 0}, True), "offre gratuite déclarée")
        self.assertEqual(A.price_category({"entree": None, "sortie": None, "prix_statut": "x"}, False), "non publié en jetons")
        self.assertEqual(A.price_category({"entree": None, "sortie": 1}, False), "prix non publié")


class Recommandations(Base):
    def test_fiche_complete_et_aucune_action(self):
        self.net.routes = router(gh=[repo("a/rag-local", 4000, description="local RAG with llama.cpp and vulkan", topics=["rag"])])
        self.o.collect(["github"])
        calls, n = len(self.net.calls), self.db.one("SELECT COUNT(*) AS n FROM obs_records")["n"]
        r = self.o.recommendations()
        self.assertEqual((len(self.net.calls), self.db.one("SELECT COUNT(*) AS n FROM obs_records")["n"]), (calls, n))
        x = r["recommandations"][0]
        for k in ("interet", "compatibilite", "maturite", "benefice", "risques", "cout", "effort", "validation", "priorite", "action"):
            self.assertIn(k, x)
        self.assertIn("vulkan", x["compatibilite"]["materielle"])
        self.assertIn("0,4 × intérêt", x["priorite"]["calcul"])
        self.assertTrue(any("émergence" in z for z in x["risques"]))           # pas d'historique : jamais « confirmée »
        self.assertIn("aucune installation", r["statut"])

    def test_cuda_seul_signale(self):
        v = {"nom": "x/y", "description": "fast CUDA kernels for NVIDIA GPUs", "domaines": ["optimisation GPU"],
             "pertinence": {"score": 80, "raisons": []}, "licence": "mit", "langage": "C++", "maintenance": 70, "maturite": 60,
             "legitimite": {"verdict": "émergence confirmée"}, "anomalies": []}
        x = A.recommendation(v)
        self.assertTrue(x["compatibilite"]["materielle"].startswith("risque"))
        self.assertIn("dépendance CUDA probable", x["risques"])


if __name__ == "__main__":
    unittest.main()
