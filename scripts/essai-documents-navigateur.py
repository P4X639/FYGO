#!/usr/bin/env python3
"""Parcours documentaire V0.12 dans un vrai navigateur (Firefox sans tête, Selenium de ~/upstream/venv-tools).

  FYGO_LOGIN_URL=… ~/upstream/venv-tools/bin/python scripts/essai-documents-navigateur.py URL BASE CORPUS SORTIE

URL : instance d'ESSAI (scripts/essai.py), jamais la production. FYGO_LOGIN_URL : lien de connexion à usage unique
(`fygo ui-login`), passé par l'environnement pour ne jamais être affiché. CORPUS : sortie de evals/doc_corpus.py.
Étapes : connexion → dépôt du lot 1 (18 fichiers) → analyse (verdicts, fiches) → orientation d'un fichier vers la base
proposée → indexation confirmée (« INDEXER BASE ») → contrôle qualité → dépôt du lot 2 (nouvelle version) → indexation
acceptée → registre. Captures pleine page dans SORTIE ; résumé JSON sur la sortie standard.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import os
import sys
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

url, base, corpus, out = sys.argv[1].rstrip("/"), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
o = Options()
o.add_argument("-headless")
d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
d.set_window_size(1400, 1200)
wait = WebDriverWait(d, 240)
report = {"etapes": []}


def shot(name):
    d.get_full_page_screenshot_as_file(str(out / f"{name}.png"))


def step(name, ok, **kw):
    report["etapes"].append({"etape": name, "ok": bool(ok), **kw})


def verdicts():
    wait.until(EC.presence_of_element_located((By.ID, "analyse")))
    return {r.get_attribute("data-fichier"): r.find_elements(By.TAG_NAME, "td")[3].text
            for r in d.find_elements(By.CSS_SELECTOR, "#analyse tr[data-fichier]")}


def wait_analysis():
    wait.until(lambda _: d.find_elements(By.ID, "analyse") or d.find_elements(By.CSS_SELECTOR, "#base .card.ko"))


def index(expected_name):
    d.find_element(By.ID, "indexer").click()
    wait.until(EC.alert_is_present())
    a = d.switch_to.alert
    a.send_keys(f"INDEXER {base}")
    a.accept()
    t0 = time.time()
    wait.until(lambda _: "Indexation terminée" in d.find_element(By.ID, "base").text or "Indexation échec" in d.find_element(By.ID, "base").text)
    dur = time.time() - t0
    time.sleep(1.5)                                      # rechargement de la vue après la fin
    wait_analysis()
    return dur


try:
    d.get(url + "/connexion#code=" + os.environ["FYGO_LOGIN_URL"].split("#code=", 1)[1])
    wait.until(lambda _: "/connexion" not in d.current_url)
    step("connexion", True, page=d.current_url.split("?")[0].replace(url, ""))
    d.get(f"{url}/import?base={base}")
    wait_analysis()
    files = sorted((corpus / "lot1").iterdir())
    d.find_element(By.CSS_SELECTOR, "input[type=file]").send_keys("\n".join(str(f) for f in files))
    d.find_element(By.XPATH, "//button[text()='Déposer']").click()
    t0 = time.time()
    wait.until(lambda _: len(d.find_elements(By.CSS_SELECTOR, "#analyse tr[data-fichier]")) >= len(files) - 1)
    dep = [e.text for e in d.find_elements(By.CSS_SELECTOR, "[role=status] div")]
    step("dépôt lot 1", len(dep) == len(files), fichiers=len(files), messages=dep, duree_s=round(time.time() - t0, 1))
    v = verdicts()
    step("analyse lot 1", True, verdicts=v)
    shot("01-analyse-lot1")
    for f in ("quantification-gguf.md", "plan-atelier-scanne.pdf", "notes-reunion-2026-10-bis.txt", "rapport-annuel.docx"):
        rows = d.find_elements(By.CSS_SELECTOR, f'#analyse tr[data-fichier="{f}"] summary')
        if rows:
            d.execute_script("arguments[0].scrollIntoView()", rows[0])
            rows[0].click()
    shot("02-fiches")
    fiche = {f: d.find_element(By.CSS_SELECTOR, f'#analyse tr[data-fichier="{f}"] details').text[:1500]
             for f in ("quantification-gguf.md", "plan-atelier-scanne.pdf") if d.find_elements(By.CSS_SELECTOR, f'#analyse tr[data-fichier="{f}"] details')}
    step("fiches", bool(fiche), extraits=fiche)
    btn = d.find_elements(By.XPATH, '//tr[@data-fichier="quantification-gguf.md"]//button[starts-with(text(), "Orienter vers")]')
    if btn:
        target = btn[0].text.replace("Orienter vers ", "")
        btn[0].click()
        wait.until(EC.alert_is_present())
        d.switch_to.alert.accept()                       # confirmation
        wait.until(EC.alert_is_present())
        msg = d.switch_to.alert.text
        d.switch_to.alert.accept()
        wait_analysis()
        time.sleep(1)
        step("orientation", "quantification-gguf.md" not in verdicts(), vers=target, message=msg)
    else:
        step("orientation", False, raison="aucun bouton « Orienter vers » pour quantification-gguf.md")
    checked = [c.get_attribute("data-fichier") for c in d.find_elements(By.CSS_SELECTOR, "input[type=checkbox][data-fichier]") if c.is_selected()]
    dur = index(base)
    res = d.find_element(By.ID, "base").text
    step("indexation lot 1", "Indexation terminée" in res, coches=checked, duree_s=round(dur, 1))
    shot("03-indexation-controle-qualite")
    qc = [li.text for li in d.find_elements(By.CSS_SELECTOR, "#base ul > li") if "contrôle qualité" in li.text]
    step("contrôle qualité", bool(qc) and all("conforme" in x for x in qc), resultats=qc)
    v2 = sorted((corpus / "lot2").iterdir())
    d.find_element(By.CSS_SELECTOR, "input[type=file]").send_keys("\n".join(str(f) for f in v2))
    d.find_element(By.XPATH, "//button[text()='Déposer']").click()
    wait.until(lambda _: "procedure-maintenance.docx" in verdicts())
    vv = verdicts()
    step("analyse lot 2", vv.get("procedure-maintenance.docx") == "nouvelle version", verdict=vv.get("procedure-maintenance.docx"))
    shot("04-nouvelle-version")
    for c in d.find_elements(By.CSS_SELECTOR, "input[type=checkbox][data-fichier]"):
        if c.get_attribute("data-fichier") == "procedure-maintenance.docx" and not c.is_selected():
            c.click()
        elif c.get_attribute("data-fichier") != "procedure-maintenance.docx" and c.is_selected():
            c.click()
    dur = index(base)
    res = d.find_element(By.ID, "base").text
    step("indexation nouvelle version", "procedure-maintenance.v2.docx" in res, duree_s=round(dur, 1))
    shot("05-registre")
    reg = [r.text for r in d.find_elements(By.XPATH, "//h3[starts-with(text(), 'Registre')]/following-sibling::div//tr")][:30]
    docs = [r.text for r in d.find_elements(By.XPATH, "//h3[starts-with(text(), 'Documents indexés')]/following-sibling::div//tr")][:30]
    step("registre et documents", any("v2 de procedure-maintenance.docx" in r for r in reg), registre=reg, documents=docs)
finally:
    report["captures"] = str(out)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    d.quit()
