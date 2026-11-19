"""Extrait les mêmes chiffres des sorties de `fygo data` pour comparaison avec verification_independante.txt."""
import json
import os

os.chdir(os.path.dirname(os.path.abspath(__file__)))
r = json.load(open("rapport-llamacpp/rapport.json"))["resultats"]
prof, gb = r[0], r[1]
sup = next(c for c in prof["resultat"]["colonnes"] if c["nom"] == "supported")
print("ops : n =", prof["provenance"]["total_enregistrements"], "type supported =", sup["type"], "somme =", sup["somme"],
      "moyenne =", repr(sup["moyenne"]), "écart-type =", repr(sup["ecart_type"]))
print("ops : 3 premiers groupes op_name (compte, somme, moyenne) =", gb["resultat"]["lignes"][:3], "; groupes =", gb["resultat"]["groupes"])
print("ops : supported →", json.load(open("llamacpp-groupby-supported.json"))["resultat"]["lignes"])
print("ops : non supportés par op_name →", open("llamacpp-non-supportes-par-op.csv").read().split()[1:])
u = json.load(open("rapport-ubuntu/rapport.json"))["resultats"][0]
c = {x["nom"]: x for x in u["resultat"]["colonnes"]}
print("ubu : created.min =", c["created"]["min"], "release.max =", c["release"]["max"], "eol-legacy.max =", c["eol-legacy"]["max"],
      "eol-server.compte =", c["eol-server"]["compte"], "lignes courtes =", u["resultat"]["anomalies"]["structure"]["lignes_courtes"]["compte"])
lts = json.load(open("ubuntu-lts-encore-maintenues.json"))["resultat"]["colonnes"]
print("ubu : LTS encore maintenues au 2026-11-19 =", sorted(v for v, _ in next(x for x in lts if x["nom"] == "version")["valeurs_frequentes"]))
if os.path.exists("charge-200k.md"):
    print("200k :", open("charge-200k.md").read().strip())
