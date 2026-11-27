"""V0.25 — fichiers téléchargeables demandés dans le chat (`chat/livrables_chat.py`), sans les outils de données.

Risques visés : demande de fichier mal reconnue (fausse alerte ou oubli) ; exécution de code venu du modèle (formule
libre, appel, attribut) ; nombre inventé (texte, cellule, constante de formule) ; calcul faux ; formule Excel absente ou
fausse ; format non activé servi quand même ; outils de données activés par effet de bord ; lien d'un autre compte."""
import ast
import json
import os
import re
import zipfile
from io import BytesIO
from pathlib import Path

from chat import livrables as L
from chat import livrables_chat as C
from tests.test_chat_assistant import AssistantCase
from tests.test_v024_livrables import get, link_of

GEN = Path(os.path.expanduser(L.PYTHON)).exists()
COLS = ["Article", "Quantité", "Prix unitaire"]


class TestReconnaissance(AssistantCase):
    def test_demandes_et_faux_amis(self):
        oui = {"Fais-moi un Excel des ventes": "xlsx", "Rédige un rapport Word structuré sur la sauvegarde": "docx",
               "Convertis ce tableau en CSV": "csv", "Prépare une présentation PowerPoint de 5 diapositives": "pptx",
               "Mets cette réponse dans un PDF": "pdf", "Génère un fichier xlsx avec ces données": "xlsx"}
        for q, f in oui.items():
            self.assertEqual(C.format_demande(q), f, q)
        for q in ("Résume ce PDF", "Fais-moi un résumé de ce PDF", "Comment créer un fichier Excel en Python ?",
                  "Quel est le format PDF ?", "Écris un script pandas qui produit un Excel", "Bonjour"):
            self.assertIsNone(C.format_demande(q), q)


class TestGrammaire(AssistantCase):
    def test_formules_refusees(self):
        ok = [240.0, 4.85, 20.0]
        for f in ("__import__('os').system('id')", "Quantité ** 2", "abs(Quantité)", "Quantité.real", "Inconnue * 2",
                  "Quantité * 7", "lambda: 1", "Quantité if 1 else 2", "", "Quantité; 1"):
            with self.assertRaises(C.Refus, msg=f):
                C.compiler(f, COLS, ok)

    def test_formule_admise_calcul_et_excel(self):
        arbre, used = C.compiler("Quantité × Prix unitaire * (1 + 20/100)", COLS, [240.0, 4.85, 20.0])
        self.assertEqual(used, {1, 2})
        self.assertAlmostEqual(C.evaluer(arbre, ["Ramettes", 240, 4.85]), 240 * 4.85 * 1.2)
        self.assertEqual(C.excel(arbre, 2), "((B2*C2)*(1+(20/100)))")
        with self.assertRaises(ArithmeticError):
            C.evaluer(C.compiler("Quantité / Prix unitaire", COLS, [])[0], ["x", 1, 0])
        self.assertFalse([n for n in ast.walk(arbre) if isinstance(n, ast.Call)])


class TestConstruction(AssistantCase):
    def contenu(self, **t):
        tab = {"colonnes": COLS, "lignes": [["Ramettes", 240, "4,85"], ["Toner", 18, 62.4]]} | t
        return {"titre": "Commande", "sections": [{"titre": "Détail", "texte": "Commande du service.", "tableau": tab}]}

    def test_calculs_et_total_faits_par_fygo(self):
        spec, calc, ht, hb = C.construire("xlsx", self.contenu(calculs=[{"colonne": "Montant", "formule": "Quantité * Prix unitaire"}],
                                                               total=["Quantité", "Montant"]), [240, 4.85, 18, 62.4])
        t = spec["sections"][0]["tableaux"][0]
        self.assertEqual(t["colonnes"], COLS + ["Montant"])
        self.assertEqual(t["lignes"][0][3], 1164)
        self.assertEqual(t["lignes"][1][3], 1123.2)
        self.assertEqual(t["lignes"][-1], ["Total", 258, "", 2287.2])
        self.assertEqual(t["formules"]["3"]["excel"], ["(B2*C2)", "(B3*C3)"])
        self.assertEqual(t["total"], {"1": "SUM(B2:B3)", "3": "SUM(D2:D3)"})
        self.assertEqual((ht, hb), ([], []))
        self.assertEqual(C.pour_fidelite(spec)["sections"][0]["tableaux"][0]["lignes"][0][3], "=(B2*C2)")

    def test_nombres_hors_sources(self):
        _, _, ht, hb = C.construire("docx", self.contenu(), [240, 4.85, 18])
        self.assertEqual(hb, [62.4])
        c = self.contenu()
        c["sections"][0]["texte"] = "Budget de 9 999 euros."
        self.assertEqual(C.construire("docx", c, [240, 4.85, 18, 62.4])[2], [9999.0])

    def test_montant_en_euros_lu_comme_nombre(self):
        spec = C.construire("xlsx", self.contenu(lignes=[["Personnel", "48 200 euros", 1], ["Locaux", "12 600 €", 1]],
                                                 total=["Quantité"]), [48200, 12600, 1])[0]
        self.assertEqual(spec["sections"][0]["tableaux"][0]["lignes"][0][1], 48200)

    def test_ligne_total_du_modele_retiree_et_formule_seulement_si_calculable(self):
        c = self.contenu(lignes=[["Ramettes", 240, 4.85], ["Toner", 18, ""], ["Total", "", ""]],
                         calculs=[{"colonne": "Montant", "formule": "Quantité * Prix unitaire"}], total=["Montant"])
        t = C.construire("xlsx", c, [240, 4.85, 18])[0]["sections"][0]["tableaux"][0]
        self.assertEqual([r[0] for r in t["lignes"]], ["Ramettes", "Toner", "Total"])
        self.assertEqual(t["formules"]["3"]["excel"], ["(B2*C2)", None])
        self.assertEqual(t["lignes"][-1][3], 1164)

    def test_csv_un_tableau(self):
        c = self.contenu()
        c["sections"].append(dict(c["sections"][0]))
        with self.assertRaises(C.Refus):
            C.construire("csv", c, [240, 4.85, 18, 62.4])


class LivChat(AssistantCase):
    def setUp(self):
        self.contenus = []
        super().setUp()
        self.sys.cfg.raw.setdefault("chat", {})["livrables"] = True
        self.sys.cfg.raw["chat"]["livrables_formats"] = ["csv", "pdf", "xlsx", "docx", "pptx"]

    def reply(self, p):
        if "CONTENU d'un fichier" in p["messages"][0]["content"]:
            return {"content": json.dumps(self.contenus.pop(0)) if self.contenus else "pas de JSON"}
        return super().reply(p)


class TestParcoursChat(LivChat):
    DEMANDE = ("Fais-moi un CSV de la commande : Ramettes 240 à 4,85 ; Toner 18 à 62,40. "
               "Ajoute le montant (quantité × prix) et le total.")
    TAB = {"colonnes": COLS, "lignes": [["Ramettes", 240, 4.85], ["Toner", 18, 62.4]],
           "calculs": [{"colonne": "Montant", "formule": "Quantité * Prix unitaire"}], "total": ["Montant"]}

    def test_csv_bout_en_bout_sans_outils_de_donnees(self):
        self.contenus = [{"titre": "Commande", "sections": [{"tableau": self.TAB}]}]
        out = self.talk(("user", self.DEMANDE))
        self.assertNotIn("outils_donnees", json.dumps(self.sys.cfg.raw["chat"]))
        code, data, headers = get(link_of(out))
        self.assertEqual(code, 200, out)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        txt = data.decode("utf-8-sig")
        self.assertIn("Ramettes,240,4.85,1164", txt)
        self.assertIn("Total,,,2287.2", txt)
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='chat_livrable'")
        self.assertEqual(json.loads(ev[-1]["data"])["issue"], "ok")
        self.assertIn("1 fichier(s)", self.talk(("user", "supprime mes documents")))
        self.assertEqual(get(link_of(out))[0], 404)

    def test_nombre_invente_relance_puis_refus(self):
        faux = {"titre": "Commande", "sections": [{"tableau": {"colonnes": COLS, "lignes": [["Ramettes", 250, 4.85]]}}]}
        self.contenus = [faux, faux]
        out = self.talk(("user", self.DEMANDE))
        self.assertIn("Je n'ai pas créé le fichier", out)              # V0.28 (A3) : message en langage courant
        self.assertIn("250", out)
        self.assertIn("n'invente jamais un chiffre", out)
        self.assertNotIn("/livrable/", out)

    def test_relance_corrige(self):
        faux = {"titre": "Commande", "sections": [{"tableau": {"colonnes": COLS, "lignes": [["Ramettes", 250, 4.85]]}}]}
        self.contenus = [faux, {"titre": "Commande", "sections": [{"tableau": self.TAB}]}]
        self.assertIn("/livrable/", self.talk(("user", self.DEMANDE)))

    def test_format_non_active_et_desactivation(self):
        self.sys.cfg.raw["chat"]["livrables_formats"] = ["pdf"]
        self.assertIn("n'est pas activé", self.talk(("user", self.DEMANDE)))
        self.sys.cfg.raw["chat"]["livrables"] = False
        self.assertNotIn("/livrable/", self.talk(("user", self.DEMANDE)))

    def test_pdf_texte_libre_signale_non_verifie(self):
        self.contenus = [{"titre": "Sauvegardes", "sections": [{"titre": "Règle", "texte": "Garder 3 copies.", "points": ["Hors site"]}]}] * 2
        out = self.talk(("user", "Rédige un rapport PDF sur les sauvegardes"))
        self.assertIn("/livrable/", out)
        self.assertIn("non vérifiés", out)
        code, data, _ = get(link_of(out))
        self.assertTrue(data.startswith(b"%PDF"))
        from fygo.datalivrable import read_pdf
        self.assertIn("Hors site", json.dumps(read_pdf(data)["texte"], ensure_ascii=False))

    def test_formats_isoles_formules_excel(self):
        if not GEN:
            self.skipTest("venv-docling absent")
        for fmt in ("xlsx", "docx", "pptx"):
            self.contenus = [{"titre": "Commande", "sections": [{"titre": "Détail", "texte": "Commande.", "points": ["Urgent"],
                                                                 "tableau": self.TAB}]}]
            out = self.talk(("user", self.DEMANDE.replace("un CSV", {"xlsx": "un Excel", "docx": "un document Word",
                                                                      "pptx": "une présentation PowerPoint"}[fmt])))
            if "bwrap" in out or "isol" in out:
                self.skipTest("bwrap indisponible ici (bac à sable imbriqué)")
            code, data, _ = get(link_of(out))
            self.assertEqual(code, 200, out)
            z = zipfile.ZipFile(BytesIO(data))
            self.assertFalse([n for n in z.namelist() if n.endswith(".bin") or "vba" in n.lower()], fmt)
            xml = " ".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xml"))
            if fmt == "xlsx":
                self.assertIn("<f>(B2*C2)</f>", xml)
                self.assertIn("<f>SUM(D2:D3)</f>", xml)
            else:
                self.assertIn("1164", xml)
                self.assertIn("2287", xml)
                self.assertIn("Urgent", xml)
            self.assertFalse(re.search(r"vbaProject|<f>(?!\(B|\(B3|SUM)", xml), fmt)
