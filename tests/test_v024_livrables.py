"""V0.24 (chantier B) — fichiers téléchargeables produits depuis le chat (`chat/livrables.py`).

Risques visés : outil offert sans le réglage ; nombre inventé par le modèle (texte, titre, tableau recopié, faux résultats
injectés dans les arguments) ; valeur perdue ou tronquée à l'écriture ; fichier d'un autre compte ; lien falsifié ou
expiré ; fichier gardé au-delà de 24 h ou après « supprime mes documents » ; injection de formule dans un tableur."""
import json
import os
import re
import time
import urllib.error
import urllib.request
import zipfile
from io import BytesIO
from pathlib import Path

os.environ["FYGO_CHAT_MISSIONS"] = "thread"

from chat import livrables as L
from chat import tools as T
from tests.fake import tool_call
from tests.test_chat_assistant import AssistantCase

ROOT = Path(__file__).resolve().parent.parent
VENTES = ROOT / "evals" / "docspace_demo" / "ventes.csv"
GEN = Path(os.path.expanduser(L.PYTHON)).exists()
R1 = json.dumps({"fichier": "ventes.csv", "resultat": {"colonnes": ["region", "somme(unites)"],
                                                        "lignes": [["Nord", 330], ["Sud", 215.5], ["Est", 1164.25]]}})


def link_of(text: str) -> str:
    return re.search(r"(http://127\.0\.0\.1:\d+/livrable/[0-9a-f]{16}/[0-9a-f]{24}\.\w+\?e=\d+&s=[0-9a-f]{32})", text).group(1)


def get(url: str):
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), {}


def xlsx_text(data: bytes) -> str:
    z = zipfile.ZipFile(BytesIO(data))
    return " ".join(z.read(n).decode() for n in z.namelist() if n.startswith("xl/"))


class LivCase(AssistantCase):
    def enable(self, on=True):
        self.sys.cfg.raw.setdefault("chat", {})["livrables"] = on
        self.sys.cfg.raw["chat"]["outils_donnees"] = on

    def tools_seen(self) -> set:
        last = [r for r in self.fake.requests if "FYGO Assistant" in r["messages"][0]["content"]][-1]
        return {t["function"]["name"] for t in last.get("tools") or []}


class TestDefaut(LivCase):
    def test_desactive_par_defaut(self):
        self.talk(("user", "Bonjour"))
        self.assertFalse({"produire_fichier", "document_tableaux"} & self.tools_seen())
        self.script = [tool_call("produire_fichier", {"format": "csv", "titre": "x", "sections": []}), {"content": "Refusé."}]
        self.assertIn("`produire_fichier` — refusé", self.talk(("user", "Fais un CSV")))
        self.assertEqual(get(self.url + "/livrable/" + "0" * 16 + "/" + "0" * 24 + ".csv?e=9999999999&s=" + "0" * 32)[0], 404)

    def test_sortie_des_outils_de_donnees_inchangee_sans_reglage(self):
        self.sys.cfg.raw.setdefault("chat", {})["outils_donnees"] = True
        self.script = [tool_call("data_query", {"fichier": str(VENTES), "operation": "groupby", "by": ["region"],
                                                "agg": ["somme:unites"]}), {"content": "Fini."}]
        self.talk(("user", "Unités par région dans ventes.csv"))
        tool_msgs = [m for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertNotIn("produire_fichier", tool_msgs[0]["content"])


class TestControleNombres(LivCase):
    def test_tableau_recopie_refuse(self):
        with self.assertRaisesRegex(L.Refus, "ne se recopient pas"):
            L.resolve({"format": "xlsx", "titre": "T", "sections": [{"tableaux": [{"colonnes": ["a"], "lignes": [[1]]}]}]}, [R1])

    def test_nombre_invente_dans_le_texte(self):
        with self.assertRaisesRegex(L.Refus, "999"):
            L.resolve({"format": "docx", "titre": "Ventes", "sections": [{"texte": "Le Nord fait 330 et le total 999.",
                                                                          "tableaux": [{"resultat": 1}]}]}, [R1])
        with self.assertRaisesRegex(L.Refus, "2027"):
            L.resolve({"format": "docx", "titre": "Ventes 2027", "sections": [{"tableaux": [{"resultat": 1}]}]}, [R1])

    def test_arrondi_d_affichage_admis(self):
        spec = L.resolve({"format": "docx", "titre": "Ventes", "sections": [{"texte": "Est : 1164,3 unités ; Sud 215,5.",
                                                                             "tableaux": [{"resultat": "R1"}]}]}, [R1])
        self.assertEqual(spec["sections"][0]["tableaux"][0]["lignes"][2], ["Est", 1164.25])

    def test_resultat_inconnu(self):
        with self.assertRaisesRegex(L.Refus, "inconnu"):
            L.resolve({"format": "csv", "titre": "T", "sections": [{"tableaux": [{"resultat": 2}]}]}, [R1])
        with self.assertRaisesRegex(L.Refus, "aucun"):
            L.resolve({"format": "csv", "titre": "T", "sections": [{"tableaux": [{"resultat": 1}]}]}, [])

    def test_comparaison_sans_nouveau_nombre(self):
        r2 = json.dumps({"resultat": {"colonnes": ["region", "somme(unites)"], "lignes": [["Nord", 330], ["Sud", 200], ["Ouest", 7]]}})
        t = L.resolve({"format": "xlsx", "titre": "Comparaison", "sections": [{"tableaux": [{"comparer": [1, 2], "cle": "region"}]}]},
                      [R1, r2])["sections"][0]["tableaux"][0]
        self.assertEqual(t["colonnes"], ["region", "somme(unites) (A)", "somme(unites) (B)", "statut"])
        self.assertEqual([r[-1] for r in t["lignes"]], ["identique", "différent", "absent de B", "absent de A"])
        nums = {v for r in t["lignes"] for v in r if isinstance(v, (int, float))}
        self.assertTrue(nums <= {330, 215.5, 1164.25, 200, 7})

    def test_tableaux_de_document_et_nombres_longs(self):
        doc = json.dumps({"fichier": "scan.pdf", "tableaux": [{"colonnes": ["Article", "Total"], "lignes": [["Toner", "1 123,20"]],
                                                                "titre": "scan · tableau A"}], "lignes_texte": ["x"]})
        tabs = L.tables_of(json.loads(doc))
        self.assertEqual((tabs[0]["titre"], tabs[0]["colonnes"]), ("scan · tableau A", ["Article", "Total"]))
        self.assertEqual(L.nombres("93,33333333333333 | 2026-01 | A4"), [93.33333333333333])   # essai C03
        r = json.dumps({"resultat": {"colonnes": ["u", "p"], "lignes": [[150, 9.5]]}})
        data, relu, cells = L.generate(L.resolve({"format": "csv", "titre": "T", "sections": [{"tableaux": [{"resultat": 1}]}]}, [r]),
                                       self.sys.cfg, self.sys.guardian)
        self.assertEqual(L.hors_resultats(relu, L.autorises([r])), [])                         # essai C08 : « 150,9.5 »

    def test_tableaux_texte_ocr_et_markdown(self):
        tabs, other = L.tableaux_texte("Titre\n| a | b |\n|---|---|\n| 1 | 2,5 |\n\nArticle | Total\nToner | 1 123,20\nfin")
        self.assertEqual(tabs[0], {"colonnes": ["a", "b"], "lignes": [["1", "2,5"]]})
        self.assertEqual(tabs[1], {"colonnes": ["Article", "Total"], "lignes": [["Toner", "1 123,20"]]})
        self.assertEqual(other, ["Titre", "fin"])
        tabs, _ = L.tableaux_texte("|  |  |\n| --- | --- |\n| Article | Total |\n| Toner | 1 123,20 |")      # essai C15
        self.assertEqual(tabs[0]["colonnes"], ["Article", "Total"])
        self.assertEqual(L._num("1 123,20"), 1123.2)
        self.assertEqual(L._num("92,4 %"), "92,4 %")


class TestEcriture(LivCase):
    def spec(self, fmt):
        return L.resolve({"format": fmt, "titre": "Ventes par région", "sections": [
            {"titre": "Synthèse", "texte": "Le Nord totalise 330 unités.", "tableaux": [{"resultat": 1, "titre": "Par région"}]}]}, [R1])

    def test_csv_et_pdf_sans_tiers(self):
        for fmt in ("csv", "pdf"):
            data, relu, _ = L.generate(self.spec(fmt), self.sys.cfg, self.sys.guardian)
            self.assertEqual(L.fidelite(self.spec(fmt), relu, []), [], fmt)
            self.assertEqual(L.hors_resultats(relu, L.autorises([R1]) + L.labels(self.spec(fmt))), [], fmt)
        self.assertTrue(data.startswith(b"%PDF-1.4"))

    def test_csv_injection_de_formule(self):
        r = json.dumps({"resultat": {"colonnes": ["nom"], "lignes": [["=HYPERLINK(\"x\")"], ["+cmd"], ["-3"]]}})
        data, _, _ = L.generate(L.resolve({"format": "csv", "titre": "T", "sections": [{"tableaux": [{"resultat": 1}]}]}, [r]),
                                self.sys.cfg, self.sys.guardian)
        txt = data.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", txt)
        self.assertIn("'+cmd", txt)
        self.assertIn("\r\n-3\r\n", txt)                       # nombre négatif intact

    def test_fidelite_detecte_une_valeur_perdue(self):
        spec = self.spec("docx")
        self.assertEqual(L.fidelite(spec, "Nord 330 Sud 215,5 Est", []), [1164.25])

    def test_formats_isoles(self):
        if not GEN:
            self.skipTest("venv-docling absent")
        for fmt in ("xlsx", "docx", "pptx"):
            data, relu, cells = L.generate(self.spec(fmt), self.sys.cfg, self.sys.guardian)
            self.assertEqual(L.fidelite(self.spec(fmt), relu, cells), [], fmt)
            self.assertTrue(zipfile.is_zipfile(BytesIO(data)), fmt)
        self.assertIn(1164.25, [v for _, v in cells] if fmt == "xlsx" else [1164.25])


class TestDepot(LivCase):
    def test_cloisonnement_liens_expiration_suppression(self):
        d = L.Depot(Path(self.tmp.name) / "liv", "clé", ttl_h=24, lien_s=3600)
        na, nb = d.save("alice", "csv", b"a", {"titre": "A"}), d.save("bob", "csv", b"b", {"titre": "B"})
        ua, _ = d.link("http://h", "alice", na)
        ub, _ = d.link("http://h", "bob", nb)
        oa, ob = L.owner_id("alice"), L.owner_id("bob")
        q = lambda u: dict(x.split("=") for x in u.split("?")[1].split("&"))   # noqa: E731
        self.assertEqual(d.load(oa, na, q(ua)["e"], q(ua)["s"])[0], b"a")
        self.assertIsNone(d.load(ob, na, q(ub)["e"], q(ub)["s"]))            # fichier d'alice avec le lien de bob
        self.assertIsNone(d.load(oa, na, q(ub)["e"], q(ub)["s"]))
        self.assertIsNone(d.load(oa, na, int(q(ua)["e"]) + 1, q(ua)["s"]))  # échéance modifiée
        self.assertIsNone(d.load(oa, "../" + na, q(ua)["e"], q(ua)["s"]))
        self.assertIsNone(d.load(oa, na, q(ua)["e"], q(ua)["s"], now=time.time() + 3601))   # lien expiré
        st = os.stat(d.root / oa / na)
        self.assertEqual(st.st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(d.root / oa).st_mode & 0o777, 0o700)
        self.assertEqual(d.forget("alice"), 1)
        self.assertIsNone(d.load(oa, na, q(ua)["e"], q(ua)["s"]))
        self.assertTrue((d.root / ob / nb).exists())                          # bob intact
        self.assertEqual(d.purge(now=time.time() + 24 * 3600 + 1), 1)
        self.assertFalse((d.root / ob / nb).exists())


class TestBoutEnBout(LivCase):
    def setUp(self):
        super().setUp()
        self.enable()

    def test_donnees_puis_fichier_puis_telechargement(self):
        self.assertTrue({"produire_fichier", "document_tableaux"} <= (self.talk(("user", "Bonjour")) and self.tools_seen()))
        q = {"fichier": str(VENTES), "operation": "groupby", "by": ["region"], "agg": ["somme:unites"]}
        fichier = {"format": "csv", "titre": "Unités par région",
                   "sections": [{"tableaux": [{"resultat": 1}]}],
                   "_resultats": [json.dumps({"resultat": {"colonnes": ["x"], "lignes": [[123456]]}})]}   # injection ignorée
        self.script = [tool_call("data_query", q), tool_call("produire_fichier", fichier, "c2"), {"content": "Voici le fichier."}]
        self.talk(("user", "Fais-moi un CSV des unités par région de ventes.csv"))
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("[Résultat R1 — utilisable par produire_fichier", tool_msgs[0])
        out = json.loads(tool_msgs[1])
        code, data, headers = get(out["lien"])
        self.assertEqual(code, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))
        truth = json.loads(T._data_query(self.adapter.assistant, q, ""))["resultat"]["lignes"]
        txt = data.decode("utf-8-sig")
        self.assertNotIn("123456", txt)
        for region, total in truth:
            self.assertIn(f"{region},{total}", txt)
        bad = out["lien"].replace("&s=", "&s=0")[:-1]
        self.assertEqual(get(bad)[0], 404)
        ev = self.sys.store.rows("SELECT data FROM events WHERE kind='tool' AND json_extract(data,'$.tool')='produire_fichier'")
        self.assertNotIn("_resultats", ev[-1]["data"])
        # « supprime mes documents » (chemin documents désactivé) : le fichier disparaît, le lien ne marche plus
        self.assertIn("1 fichier(s)", self.talk(("user", "supprime mes documents")))
        self.assertEqual(get(out["lien"])[0], 404)

    def test_texte_invente_refuse_par_l_outil(self):
        self.script = [tool_call("data_query", {"fichier": str(VENTES), "operation": "groupby", "by": ["region"], "agg": ["somme:unites"]}),
                       tool_call("produire_fichier", {"format": "pdf", "titre": "Rapport", "sections": [
                           {"texte": "Croissance de 42,7 % attendue.", "tableaux": [{"resultat": 1}]}]}, "c2"),
                       {"content": "Impossible."}]
        text = self.talk(("user", "Rapport PDF de ventes.csv"))
        self.assertIn("`produire_fichier` — erreur", text)
        tool_msgs = [m["content"] for m in self.fake.requests[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("42.7", tool_msgs[1])
        self.assertFalse(list((self.sys.cfg.path("data", "var") / "chat-livrables").glob("*/*.pdf")))
