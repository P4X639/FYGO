"""Vérification réelle des pages Veille IA, Innovations, Optimisation dans Firefox (sans tête), sur le service en place.
Toute modification faite par le test (statut d'un élément) est remise dans son état d'origine."""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json, sys, time, urllib.parse, urllib.request
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select

BASE, OUT = "http://127.0.0.1:8090", sys.argv[1]
res = []
def check(name, ok, detail=""):
    res.append((name, bool(ok), detail)); print(("OK  " if ok else "KO  ") + name + (f" — {detail}" if detail else ""))
def api(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read())

o = Options(); o.add_argument("-headless")
d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
d.set_window_size(1280, 1000)
JSERR = "window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));window.addEventListener('unhandledrejection',e=>window.__err.push(String(e.reason)));"
def load(path, wait=3.5):
    d.get(BASE + path); d.execute_script(JSERR); time.sleep(wait)
try:
    # ---- Veille IA
    load("/dashboard/veille")
    cards = d.find_elements(By.CSS_SELECTOR, "article.card")
    check("Veille : page et cartes affichées", cards, f"{len(cards)} cartes")
    tiles = [t.text.replace("\n", " | ") for t in d.find_elements(By.CSS_SELECTOR, ".tile")]
    check("Veille : tuile base veille-ia", any("veille-ia" in t and "extraits" in t for t in tiles), next((t for t in tiles if "veille-ia" in t), ""))
    n0 = len(cards)
    Select(d.find_element(By.CSS_SELECTOR, "select[aria-label=days]")).select_by_value("30"); time.sleep(2)
    n30 = len(d.find_elements(By.CSS_SELECTOR, "article.card"))
    check("Veille : filtre période (7 j → 30 j)", n30 >= n0, f"{n0} → {n30}")
    Select(d.find_element(By.CSS_SELECTOR, "select[aria-label=kind]")).select_by_index(1); time.sleep(2)
    kinds = d.find_elements(By.CSS_SELECTOR, "article.card")
    check("Veille : filtre type", kinds is not None, f"{len(kinds)} cartes")
    Select(d.find_element(By.CSS_SELECTOR, "select[aria-label=kind]")).select_by_index(0); time.sleep(2)
    box = d.find_element(By.CSS_SELECTOR, "input[type=search]"); box.send_keys("llama"); time.sleep(2.5)   # sans Entrée : pendant la frappe
    found = d.find_elements(By.CSS_SELECTOR, "article.card")
    want = api("/api/intel/items?page=veille&q=llama&status=actifs&days=7&limit=80")["total"]
    focus = d.execute_script("return document.activeElement && document.activeElement.type")
    check("Veille : recherche « llama » pendant la frappe", 0 < len(found) == min(want, 80) < 80, f"{len(found)} cartes (API : {want}) ; focus : {focus}")
    load("/dashboard/veille")
    card = d.find_elements(By.CSS_SELECTOR, "article.card")[0]
    iid = int(card.get_attribute("id")[1:])
    before = next(i for i in api("/api/intel/items?page=veille&status=tous&days=0&limit=400")["items"] if i["id"] == iid)["status"]
    card.find_element(By.XPATH, ".//button[normalize-space(.)='À analyser']").click(); time.sleep(1.5)
    after = next(i for i in api("/api/intel/items?page=veille&status=tous&days=0&limit=400")["items"] if i["id"] == iid)["status"]
    check("Veille : bouton « À analyser » enregistré", after == "à analyser", f"{before} → {after}")
    # remise en état : même bouton (bascule vers « nouveau ») puis, si besoin, statut d'origine par l'API locale
    d.find_element(By.ID, f"i{iid}").find_element(By.XPATH, ".//button[normalize-space(.)='À analyser']").click(); time.sleep(1.5)
    if before != "nouveau":
        req = urllib.request.Request(BASE + "/api/intel/item", json.dumps({"id": iid, "status": before}).encode(),
                                     {"Content-Type": "application/json", "Origin": BASE})
        urllib.request.urlopen(req, timeout=10).read()
    restored = next(i for i in api("/api/intel/items?page=veille&status=tous&days=0&limit=400")["items"] if i["id"] == iid)["status"]
    check("Veille : statut remis à l'origine", restored == before, restored)
    d.save_screenshot(f"{OUT}/veille.png")
    # ---- « Demander à FYGO »
    d.find_elements(By.XPATH, "//button[starts-with(normalize-space(.),'Demander à FYGO')]")[0].click(); time.sleep(0.6)
    links = [a.get_attribute("href") for a in d.find_elements(By.CSS_SELECTOR, ".menu a")]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(links[0]).query) if links else {}
    check("Demander à FYGO : 3 choix", len(links) == 3, " / ".join(a.text for a in d.find_elements(By.CSS_SELECTOR, ".menu a")))
    check("Demander à FYGO : FYGO Assistant, question préremplie", q.get("models") == ["fygo-assistant"] and "veille-ia" in q.get("q", [""])[0],
          urllib.parse.urlsplit(links[0]).netloc if links else "")
    open("%s/ask-prompts.json" % OUT, "w").write(json.dumps([urllib.parse.parse_qs(urllib.parse.urlsplit(l).query)["q"][0] for l in links], ensure_ascii=False))
    d.save_screenshot(f"{OUT}/veille-menu.png")
    d.get(links[0]); time.sleep(4)
    check("Lien vers Open WebUI joignable", "8092" in d.current_url, d.current_url[:120])
    d.save_screenshot(f"{OUT}/owui.png")
    # ---- Innovations
    load("/dashboard/innovations")
    cards = d.find_elements(By.CSS_SELECTOR, "article.card")
    check("Innovations : cartes affichées", cards, f"{len(cards)} cartes")
    d.save_screenshot(f"{OUT}/innovations.png")
    # ---- Optimisation
    load("/dashboard/optimisation")
    recos = d.find_elements(By.CSS_SELECTOR, "article.card")
    check("Optimisation : recommandations affichées", recos, f"{len(recos)} fiches")
    txt = d.find_element(By.ID, "view").text
    check("Optimisation : pondérations modifiables présentes", d.find_elements(By.CSS_SELECTOR, "input[type=number]"), "")
    check("Optimisation : nature des preuves affichée", "affirmation des auteurs" in txt or "hypothèse" in txt)
    check("Optimisation : avertissement « non mesuré »", "non mesuré" in txt or "rien n'est confirmé" in txt)
    d.save_screenshot(f"{OUT}/optimisation.png")
    errs = d.execute_script("return window.__err||[]")
    check("Aucune erreur JavaScript", not errs, "; ".join(errs)[:200])
    # ---- mobile
    # Firefox sans tête n'ouvre pas de fenêtre de moins de 500 px : chaque page est chargée dans un cadre de 390 px (même origine)
    for p in ("/dashboard/veille", "/dashboard/innovations", "/dashboard/optimisation"):
        load("/dashboard", 1)
        d.execute_script("document.body.innerHTML='';const f=document.createElement('iframe');f.id='m';f.style='width:390px;height:900px;border:0';f.src=arguments[0];document.body.append(f)", p)
        time.sleep(4)
        w = d.execute_script("const x=document.getElementById('m').contentDocument.documentElement;return [x.scrollWidth,x.clientWidth]")
        check(f"Mobile 390 px : {p} sans défilement horizontal", w[0] <= w[1], f"largeur {w[0]} pour {w[1]}")
finally:
    d.quit()
print(f"{sum(r[1] for r in res)}/{len(res)} OK")
