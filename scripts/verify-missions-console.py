"""Vérification réelle de la console des missions V0.10 dans Firefox sans tête, sur une instance d'ESSAI en mode session.
Lecture seule : connexion par code, liste, détail (livrables, suspension, estimation), proposition SANS confirmation
(estimation affichée, rien n'est lancé), bandeau des fins de mission ; captures.

  FYGO_CONFIG=~/experiments/essais/NOM/fygo.toml ~/upstream/venv-tools/bin/python scripts/verify-missions-console.py \
      http://127.0.0.1:8099 MISSION_ID DOSSIER_CAPTURES
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import os
import sys
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fygo.system import System  # noqa: E402
from fygo.webauth import WebAuth  # noqa: E402

if "/experiments/essais/" not in os.environ.get("FYGO_CONFIG", ""):
    sys.exit("refus : instance d'essai seulement")
BASE, MID, OUT = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)
s = System()
port = int(BASE.rsplit(":", 1)[1])
code = WebAuth(s.cfg, s.store, port).new_code("test", "vérification console V0.10")
o = Options()
o.add_argument("-headless")
d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
d.set_window_size(1400, 2200)
ok = True


def check(cond, msg):
    global ok
    ok &= bool(cond)
    print(("OK  " if cond else "KO  ") + msg)


try:
    d.get(f"{BASE}/connexion#code={code}")
    time.sleep(4)
    d.get(f"{BASE}/missions?id={MID}")
    d.execute_script("window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));")
    time.sleep(6)
    rows = d.find_elements(By.CSS_SELECTOR, "#list tr")
    check(len(rows) > 1, f"liste : {len(rows) - 1} missions")
    det = d.find_element(By.ID, "detail").text.lower()
    check(f"mission n° {MID}" in det, "détail affiché")
    check("livrables" in det and "emplacement" in det, "livrables et emplacement affichés")
    notices = d.find_element(By.ID, "notices").text
    check("dernières fins de mission" in notices.lower(), "bandeau des fins de mission : " + notices.replace("\n", " | ")[:200])
    d.save_screenshot(str(OUT / "console-detail.png"))
    ta = d.find_element(By.CSS_SELECTOR, "#propose textarea")
    ta.send_keys("Analyse les documents du dossier donnees/ et écris synthese.md (vérification de la console, non lancée)")
    d.find_element(By.CSS_SELECTOR, "#propose input").send_keys("cas1-documents")
    n0 = s.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"]
    btn = [b for b in d.find_elements(By.CSS_SELECTOR, "#propose button") if b.text == "Proposer"][0]
    btn.click()
    time.sleep(4)
    prop = d.find_element(By.ID, "propose").text
    check("Durée estimée" in prop and "Modèles retenus" in prop, "estimation affichée avant lancement : " + prop.replace("\n", " | ")[:300])
    check(s.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"] == n0, "proposition : aucune mission créée")
    d.find_element(By.ID, "propose").screenshot(str(OUT / "console-proposition.png"))
    errs = d.execute_script("return window.__err")
    check(not errs, f"erreurs JavaScript : {errs}")
finally:
    d.quit()
sys.exit(0 if ok else 1)
