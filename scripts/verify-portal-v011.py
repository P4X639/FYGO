"""Vérification réelle du portail V0.11 dans Firefox sans tête, sur une instance d'ESSAI (lecture seule, aucune action).

Bureau (1400 px) et mobile (390 px) : chaque carte affiche état vérifié, disponibilité, code, autorisation, limites ;
aucun lien « Ouvrir / Voir » ni accès rapide vers un service qui n'est pas vérifié actif ; une fonction désactivée l'est
visiblement ; recherche par intention (formulations imposées) et réponse honnête « aucun service » ; pas de défilement
horizontal ; « À propos de FYGO » joignable. Captures dans DOSSIER.

  ~/upstream/venv-tools/bin/python scripts/verify-portal-v011.py http://127.0.0.1:8096 DOSSIER
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import sys
import time
import urllib.request
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

BASE, OUT = sys.argv[1].rstrip("/"), Path(sys.argv[2])
if not any(BASE.endswith(f":{p}") for p in (8096, 8097, 8098, 8099)):
    sys.exit("refus : instance d'essai seulement (ports 8096 à 8099)")
OUT.mkdir(parents=True, exist_ok=True)
API = json.loads(urllib.request.urlopen(BASE + "/api/portal", timeout=60).read())
BY = {s["id"]: s for s in API["services"]}
INTENTS = {"analyser un Excel": "analyse-donnees", "modifier une image": "creative-edition",
           "reprendre une mission": "missions-reprise", "poser une question sur mes documents": "fygo-chat",
           "générer une image": "creative", "suivre la santé du système": "tableau-de-bord"}
ok = True


def check(cond, msg):
    global ok
    ok &= bool(cond)
    print(("OK  " if cond else "KO  ") + msg)


def search(d, q):
    box = d.find_element(By.ID, "q")
    box.clear()
    box.send_keys(q)
    for _ in range(40):                                   # attend la réponse du serveur (Recherche… disparaît)
        time.sleep(0.25)
        txt = d.find_element(By.ID, "intent").text
        if txt and "Recherche…" not in txt:
            break
    return [c.get_attribute("data-id") for c in d.find_elements(By.CSS_SELECTOR, "#out article.card")], d.find_element(By.ID, "intent").text


o = Options()
o.add_argument("-headless")
d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
try:
    for label, (w, h) in (("bureau", (1400, 1000)), ("mobile", (390, 844))):
        print(f"--- {label} ({w} px)")
        d.set_window_size(w, h)
        d.get(BASE + "/")
        d.execute_script("window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));")
        time.sleep(5)
        cards = d.find_elements(By.CSS_SELECTOR, "#out article.card")
        ids = [c.get_attribute("data-id") for c in cards]
        check(set(ids) == set(BY), f"{len(set(ids))} cartes pour {len(BY)} services de l'API")
        bad_links, missing = [], []
        for c in cards:
            sid, txt = c.get_attribute("data-id"), c.text
            for a in c.find_elements(By.CSS_SELECTOR, "a.open"):
                if BY[sid]["etat"] != "actif":
                    bad_links.append(sid)
            for k in ("État vérifié", "Disponibilité", "Code", "Autorisation", "Limites"):
                if k not in txt and not (k == "État vérifié" and not BY[sid]["detail"]):
                    missing.append(f"{sid}:{k}")
        check(not bad_links, f"aucun lien vers un service non vérifié actif ({len(d.find_elements(By.CSS_SELECTOR, '#out a.open'))} liens, tous actifs) {bad_links}")
        check(not missing, f"champs affichés sur chaque carte {missing[:5]}")
        dis = d.find_element(By.CSS_SELECTOR, '#out article[data-id="analyse-donnees-chat"]')
        check("Désactivé" in dis.text and "data_analyse" in dis.text and not dis.find_elements(By.CSS_SELECTOR, "a.open"),
              "analyse-donnees-chat : « Désactivé », outil data_analyse présent, pas de lien")
        cli = d.find_element(By.CSS_SELECTOR, '#out article[data-id="analyse-donnees"]')
        check("ligne de commande" in cli.text.lower() and "python3 -m fygo data analyse" in cli.text, "analyse-donnees : utilisable en ligne de commande, commande affichée")
        quick = d.find_elements(By.CSS_SELECTOR, ".quick a[data-id]")
        check(all((a.get_attribute("href") is not None) == (BY[a.get_attribute("data-id")]["etat"] == "actif") for a in quick),
              "accès rapides : lien si et seulement si le service est vérifié actif : "
              + ", ".join(f"{a.get_attribute('data-id')}={'lien' if a.get_attribute('href') else 'sans lien'}" for a in quick))
        sw, iw = d.execute_script("return [document.documentElement.scrollWidth, window.innerWidth]")
        check(sw <= iw, f"pas de défilement horizontal ({sw} ≤ {iw})")
        d.save_screenshot(str(OUT / f"portail-{label}.png"))
        for q, exp in INTENTS.items():
            got, _ = search(d, q)
            check(got[:1] == [exp], f"« {q} » → {', '.join(got[:3])} (attendu en premier : {exp})")
            if q == "analyser un Excel":
                d.save_screenshot(str(OUT / f"intention-{label}.png"))
        for q in ("comparer deux PDF", "réserver un billet de train"):
            got, txt = search(d, q)
            check(not got and "Aucun service ne correspond" in txt, f"« {q} » → aucune carte ; message : {txt.replace(chr(10), ' ')[:160]}")
        d.save_screenshot(str(OUT / f"aucun-service-{label}.png"))
        errs = d.execute_script("return window.__err")
        check(not errs, f"aucune erreur JavaScript {errs}")
        d.get(BASE + "/a-propos")
        time.sleep(3)
        body = d.find_element(By.TAG_NAME, "body").text
        check("À propos de FYGO" in body and "euille de route" in body and "rchitecture" in body,
              "À propos de FYGO : page servie (architecture, feuille de route)")
finally:
    d.quit()
print("RÉSULTAT :", "tout est conforme" if ok else "ÉCARTS")
sys.exit(0 if ok else 1)
