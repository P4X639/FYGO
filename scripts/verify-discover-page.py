"""Vérification réelle de la page « Découvrir FYGO » dans Firefox sans tête (bureau 1280 px, mobile 390 px via iframe)."""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json, sys, time, urllib.parse, urllib.request
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By

BASE, OUT = "http://127.0.0.1:8090", sys.argv[1]
res = []
def check(name, ok, detail=""):
    res.append((name, bool(ok), detail)); print(("OK  " if ok else "KO  ") + name + (f" — {detail}" if detail else ""))
def api(path):
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read())
def js(s, *a): return d.execute_script(s, *a)

truth = api("/api/discover"); dash = api("/api/dashboard"); ver = api("/api/version")
o = Options(); o.add_argument("-headless")
d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
d.set_window_size(1280, 1000)
try:
    d.get(BASE + "/dashboard/decouvrir"); time.sleep(3)
    sub = d.find_element(By.ID, "sub").text
    check("chargement des données réelles", ver["label"] in sub, sub[:120])
    toc = [a.text for a in d.find_elements(By.CSS_SELECTOR, "#toc a")]
    check("sommaire : 9 rubriques", len(toc) == 9, " | ".join(toc))
    idc = d.find_element(By.ID, "idcard").text
    check("fiche d'identité visible dès l'ouverture", js("const r=document.getElementById('idcard').getBoundingClientRect();return r.top<window.innerHeight"), "")
    check("fiche : version stable = source", ver["stable"] in idc and (ver.get("stable_tag") or "") in idc)
    check("fiche : dépôt distant « Non renseigné »", "Non renseigné" in idc)
    lic = truth["identite"]["licence"]["valeur"]                               # celle que déclare le dépôt (ADR-085)
    check(f"fiche : licence « {lic} »", lic in idc)
    check("fiche : dernier commit = Git", truth["identite"]["dernier_commit"]["hash"] in idc, truth["identite"]["dernier_commit"]["hash"])
    now = d.find_element(By.ID, "now").text.replace("\n", " | ")
    nkb = len(dash["v02"]["knowledge"])
    check("« En ce moment » : nombre de bases = dashboard", f"Bases de connaissances | {nkb}" in now, now[:200])
    rows = d.find_elements(By.CSS_SELECTOR, "#feat tr")
    check("tableau des fonctions = docs/V0.2.md", len(rows) - 1 == len(truth["fonctions_v02"]), f"{len(rows)-1} lignes")
    sim = [r.text for r in rows if "simul" in r.text.lower()]
    simok = all(r.find_element(By.CSS_SELECTOR, ".st").get_attribute("class").endswith("sim") for r in rows[1:] if "simul" in r.find_elements(By.TAG_NAME, "td")[1].text.lower())
    check("aucune fonction simulée affichée comme opérationnelle", simok, f"{len(sim)} lignes simulées")
    tl = d.find_elements(By.CSS_SELECTOR, "#timeline > li")
    exp = len(truth["histoire"]["etiquettes"]) + len(truth["histoire"]["versions"]) + len(truth["histoire"]["directives"])
    check("histoire : chronologie (étiquettes + versions + directives)", len(tl) == exp, f"{len(tl)}/{exp}")
    days = d.find_elements(By.CSS_SELECTOR, "#days > div")
    check("histoire : commits par jour", len(days) == len(truth["histoire"]["commits_par_jour"]), f"{len(days)} jours")
    roles = d.find_element(By.ID, "roles").text
    check("histoire : rôle du propriétaire et de l'assistant", "propriétaire" in roles and "assistant IA" in roles and str(truth["identite"]["commits"]) in roles)
    check("architecture : modèles = dashboard", len(d.find_elements(By.CSS_SELECTOR, "#models tr")) - 1 == len(dash["models"]))
    check("développement : composants = dashboard", len(d.find_elements(By.CSS_SELECTOR, "#comps tr")) - 1 == len(dash["components"]))
    gi = d.find_element(By.ID, "gitinfo").text
    check("développement : chemin local, branche", truth["identite"]["depot_local"] in gi and truth["identite"]["branche"] in gi)
    g = d.find_elements(By.CSS_SELECTOR, "#guidebody > details")
    check("guide : rubriques de docs/GUIDE.md", len(g) == len(truth["guide"]) == 11, f"{len(g)}")
    rm = d.find_elements(By.CSS_SELECTOR, "#rm details li")
    check("feuille de route : éléments", len(rm) == sum(len(m["items"]) for m in dash["roadmap"]), f"{len(rm)}")
    asks = d.find_elements(By.CSS_SELECTOR, ".ask button")
    check("« Demander à FYGO » dans chaque rubrique et chaque procédure", len(asks) == 8 + len(truth["guide"]), f"{len(asks)}")
    # bouton : URL ouverte (window.open intercepté)
    js("window.__open=[];window.open=(u)=>{window.__open.push(u)}")
    sec = d.find_element(By.ID, "presentation")
    inp = sec.find_element(By.CSS_SELECTOR, ".ask input"); inp.send_keys("Pourquoi local ?")
    sec.find_element(By.CSS_SELECTOR, ".ask button").click(); time.sleep(.3)
    u = js("return window.__open[0]||''")
    q = urllib.parse.parse_qs(urllib.parse.urlparse(u).query)
    check("Demander à FYGO : FYGO Assistant + rubrique + fygo-docs", u.startswith(truth["assistant"]) and q.get("models") == ["fygo-assistant"]
          and "Présentation" in q["q"][0] and "fygo-docs" in q["q"][0] and "Pourquoi local ?" in q["q"][0], u[:110])
    # FAQ : filtre
    nf = len(d.find_elements(By.CSS_SELECTOR, "#faq details"))
    fq = d.find_element(By.ID, "fq"); fq.send_keys("ROCm"); time.sleep(.4)
    nf2 = len(d.find_elements(By.CSS_SELECTOR, "#faq details"))
    check("FAQ : filtre", nf == len(truth["faq"]) and 1 <= nf2 < nf, f"{nf} → {nf2}")
    fq.clear(); fq.send_keys(" ")
    # recherche documentaire
    dq = d.find_element(By.ID, "dq"); dq.send_keys("comment restaurer une sauvegarde"); d.find_element(By.ID, "dgo").click(); time.sleep(4)
    hits = d.find_elements(By.CSS_SELECTOR, "#dres .card")
    check("recherche dans fygo-docs", hits, " | ".join(h.find_element(By.TAG_NAME, "b").text[:50] for h in hits[:3]))
    # ouverture d'un document depuis un résultat
    if hits:
        hits[0].find_element(By.TAG_NAME, "a").click(); time.sleep(1)
        dv = d.find_element(By.ID, "docview")
        check("lecture d'un document de la base", dv.is_displayed() and len(d.find_element(By.ID, "dvb").text) > 200, d.find_element(By.ID, "dvt").text)
        d.find_element(By.ID, "dvx").click()
    # liens internes
    links = sorted({a.get_attribute("href") for a in d.find_elements(By.CSS_SELECTOR, "a[href^='http://127.0.0.1:8090']")})
    bad = []
    for l in links:
        try:
            urllib.request.urlopen(l.split("#")[0], timeout=10)
        except Exception as e:
            bad.append(f"{l} {e}")
    check("liens vers le dashboard", not bad, f"{len(links)} liens" + (" ; " + "; ".join(bad) if bad else ""))
    over = js("return document.documentElement.scrollWidth>window.innerWidth")
    check("bureau : pas de défilement horizontal", not over)
    d.execute_script("document.documentElement.style.scrollBehavior='auto';window.scrollTo(0,0)"); time.sleep(1)
    d.save_screenshot(f"{OUT}/decouvrir-bureau.png")
    js("document.getElementById('histoire').scrollIntoView()"); time.sleep(1.2); d.save_screenshot(f"{OUT}/decouvrir-histoire.png")
    js("document.getElementById('aide').scrollIntoView()"); time.sleep(1.2); d.save_screenshot(f"{OUT}/decouvrir-aide.png")
    # mobile : iframe de 390 px (Firefox sans tête n'accepte pas de fenêtre plus étroite que 500 px)
    d.get(BASE + "/dashboard/decouvrir"); time.sleep(1)
    js("document.body.innerHTML='<iframe id=f src=\"/dashboard/decouvrir\" width=390 height=844 style=\"border:0\"></iframe>'"); time.sleep(4)
    d.switch_to.frame(d.find_element(By.ID, "f"))
    over = js("return [document.documentElement.scrollWidth, window.innerWidth]")
    wide = js("return [...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.right>window.innerWidth+1&&!e.closest('.scroll,pre')}).slice(0,5).map(e=>e.tagName+'.'+e.className+'#'+e.id)")
    check("mobile 390 px : pas de défilement horizontal", over[0] <= over[1] and not wide, f"{over} {wide}")
    check("mobile : fiche d'identité en haut", js("return document.getElementById('identite').getBoundingClientRect().top<700"))
    d.switch_to.default_content(); d.set_window_size(520, 1000); time.sleep(.5)
    d.save_screenshot(f"{OUT}/decouvrir-mobile.png")
finally:
    d.quit()
print(f"{sum(ok for _, ok, _ in res)}/{len(res)} contrôles réussis")
json.dump([{"controle": n, "ok": ok, "detail": det} for n, ok, det in res], open(f"{OUT}/verification.json", "w"), ensure_ascii=False, indent=1)
