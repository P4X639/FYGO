"""Vérification réelle de la page /missions V0.12 dans Firefox sans tête, sur une instance d'ESSAI (mode session) :
plan à approuver (étapes, droits, outils, empreinte, bouton), actions en attente de confirmation (constat), plan et
progression, étape courante, résultats, erreurs ; une approbation avec une confirmation fausse est refusée ; un compte
« utilisateur » ne voit pas les missions des autres ; case « présenter le plan » ; captures.

  FYGO_CONFIG=~/experiments/essais/NOM/fygo.toml ~/upstream/venv-tools/bin/python scripts/verify-missions-v012.py \
      http://127.0.0.1:8097 ID_PLAN ID_INTERROMPUE ID_FINIE ID_REELLE DOSSIER_CAPTURES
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
BASE, PLAN, INT, FIN, REEL, OUT = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), Path(sys.argv[6])
OUT.mkdir(parents=True, exist_ok=True)
s = System()
auth = WebAuth(s.cfg, s.store, int(BASE.rsplit(":", 1)[1]))
o = Options()
o.add_argument("-headless")
ok = True


def check(cond, msg):
    global ok
    ok &= bool(cond)
    print(("OK  " if cond else "KO  ") + msg, flush=True)


def browser(role, label):
    d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
    d.set_window_size(1400, 2600)
    d.get(f"{BASE}/connexion#code={auth.new_code(role, label)}")
    time.sleep(4)
    return d


def open_mission(d, mid):
    d.get(f"{BASE}/missions?id={mid}")
    d.execute_script("window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));")
    time.sleep(5)
    return d.find_element(By.ID, "detail").text.lower()        # titres en capitales par la feuille de style


d = browser("proprietaire", "propriétaire (vérification V0.12)")
try:
    det = open_mission(d, PLAN)
    fp = s.orchestrator.plan_state(PLAN)["vue"]["empreinte"]
    check("plan à approuver" in det, "plan à approuver affiché")
    check(d.find_element(By.ID, "plan-empreinte").text == fp, f"empreinte affichée = {fp}")
    rows = d.find_elements(By.CSS_SELECTOR, "#plan-a-approuver tr")
    check(len(rows) >= 3, f"tableau du plan : {len(rows) - 1} ligne(s) (étapes + relecteur)")
    check("fs_write" in det and "write" in det, "outils et droits sensibles visibles")
    check("plan à approuver avant toute action" in det, "cause de la suspension")
    d.save_screenshot(str(OUT / "v012-plan-a-approuver.png"))
    d.find_element(By.ID, "approuver").click()
    time.sleep(1)
    a = d.switch_to.alert
    a.send_keys(f"APPROUVER {PLAN + 1000}")
    a.accept()
    time.sleep(2)
    check("Refusé" in d.find_element(By.ID, "detail").text, "confirmation fausse refusée")
    check(not s.store.rows("SELECT 1 FROM events WHERE mission_id=? AND kind='plan_approved'", (PLAN,)), "aucune approbation enregistrée")
    check(not d.execute_script("return window.__err"), "aucune erreur JavaScript (plan)")

    det = open_mission(d, INT)
    check("actions en attente de confirmation" in det, "actions en attente de confirmation affichées")
    check("effet présent" in det, "constat « effet présent » affiché")
    check("interrompue" in det, "étape interrompue dans le plan")
    [b for b in d.find_elements(By.TAG_NAME, "button") if b.text == "Vérifier la reprise"][0].click()
    time.sleep(3)
    det = d.find_element(By.ID, "detail").text.lower()
    check("constat : effet présent" in det and "j'ai vérifié" in det, "aperçu de reprise : constat et case de vérification")
    d.save_screenshot(str(OUT / "v012-actions-a-confirmer.png"))

    det = open_mission(d, FIN)
    check("plan et progression" in det and "faite" in det, "plan et progression (étape faite)")
    check("étapes validées" in det and "résultat" in det, "résultats intermédiaires et résultat final")
    d.save_screenshot(str(OUT / "v012-mission-finie.png"))

    det = open_mission(d, REEL)
    check(f"mission n° {REEL}" in det and "plan et progression" in det, "mission réelle (vrai modèle) : plan et progression")
    d.save_screenshot(str(OUT / "v012-mission-reelle.png"))

    vp = d.find_element(By.ID, "valider-plan")
    check(vp.is_selected(), "case « présenter le plan avant toute action » cochée par défaut")
    check(not d.execute_script("return window.__err"), "aucune erreur JavaScript")
finally:
    d.quit()

d = browser("utilisateur", "alice (vérification V0.12)")
try:
    open_mission(d, FIN)
    n = len(d.find_elements(By.CSS_SELECTOR, "#list tr.click"))
    check(n == 0, f"compte « utilisateur » : {n} mission visible (aucune de lui)")
    check("inconnue" in d.find_element(By.ID, "detail").text, "détail d'une mission d'un autre : « inconnue »")
    d.save_screenshot(str(OUT / "v012-utilisateur-cloisonne.png"))
finally:
    d.quit()
sys.exit(0 if ok else 1)
