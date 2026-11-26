"""Vérification réelle du portail V0.12 dans Firefox sans tête, sur une instance d'ESSAI (lecture seule, aucune action).

Bureau (1400 px) et mobile : Firefox sans tête ne descend pas sous 500 px de fenêtre et ignore layout.css.devPixelsPerPx ;
un iframe est refusé (X-Frame-Options: DENY, voulu). La fenêtre d'affichage est donc fixée à 390 × 844 px CSS par WebDriver
BiDi (browsingContext.setViewport) : vraies requêtes média, vraie mise en page à 390 px ; pas d'écran tactile ni d'agent
utilisateur mobile (émulation de largeur seulement) :
- quinze sections dans l'ordre de l'API ; chaque chiffre affiché = la valeur de /api/portal (ou « non lu » et la raison) ;
- chaque service d'une section et chaque carte affiche l'état public de l'API ; « Ouvrir » si et seulement si l'API donne
  une adresse, et seulement pour un service vérifié actif ; aucune carte hors de l'API ;
- navigation aller-retour : depuis le portail vers chaque page de fygo-ui liée, puis retour par le lien « Portail » de la
  page ; les autres pages de fygo-ui (labo, connexion, veille…) ouvertes directement, retour par leur lien ;
- Open WebUI (:8092, service tiers de production) : lien vérifié, page NON ouverte (aucune requête vers la production) ;
- pas de défilement horizontal, aucune erreur JavaScript. Captures dans DOSSIER.

  ~/upstream/venv-tools/bin/python scripts/verify-portal-v012.py http://127.0.0.1:8096 DOSSIER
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
PUB = API["etats_publics"]
OTHER_PAGES = ["/dashboard", "/supervision", "/missions", "/import", "/labo", "/connexion", "/a-propos", "/dashboard/veille",
               "/dashboard/innovations", "/dashboard/optimisation", "/dashboard/inventaire", "/dashboard/bancs"]
ok = True


def check(cond, msg):
    global ok
    ok &= bool(cond)
    print(("OK  " if cond else "KO  ") + msg)


def driver(mobile: bool):
    o = Options()
    o.add_argument("-headless")
    o.enable_bidi = True
    d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver"))
    d.set_window_size(1400, 1000)
    if mobile:   # fenêtre plancher 500 px : la fenêtre d'affichage est réduite à 390 × 844 par WebDriver BiDi
        d.get("about:blank")
        d.browsing_context.set_viewport(context=d.current_window_handle, viewport={"width": 390, "height": 844})
    return d


def goto(d, path):
    d.get(BASE + path)


def here(d):
    return d.current_url


def shot(d, name, full=False):
    if full:
        try:
            return d.get_full_page_screenshot_as_file(str(OUT / name))
        except Exception as e:
            return print("    (capture pleine page impossible :", type(e).__name__, ")")
    d.save_screenshot(str(OUT / name))


def portal(d):
    goto(d, "/")
    d.execute_script("window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));")
    for _ in range(60):
        time.sleep(0.25)
        if d.find_elements(By.CSS_SELECTOR, "#sections article.sec"):
            break
    time.sleep(0.5)


def click(d, a):
    d.execute_script("arguments[0].scrollIntoView({block:'center'})", a)
    time.sleep(0.2)
    try:
        a.click()
    except Exception:                                     # élément recouvert : clic par le navigateur (même effet de navigation)
        d.execute_script("arguments[0].click()", a)


def back_to_portal(d, path):
    """Sur une page de fygo-ui : trouve le lien vers « / » (statique ou construit par ui.js), le clique, vérifie le portail."""
    for _ in range(40):
        time.sleep(0.25)
        links = [a for a in d.find_elements(By.CSS_SELECTOR, 'a[href="/"]') if a.is_displayed()]
        if links:
            break
    if not links:
        return False, "aucun lien visible vers le portail"
    label = links[0].text.strip()
    click(d, links[0])
    for _ in range(40):
        time.sleep(0.25)
        if here(d).rstrip("/") == BASE and d.find_elements(By.CSS_SELECTOR, "#sections article.sec"):
            return True, label
    return False, f"retour non abouti ({here(d)})"


for label, mobile in (("bureau", False), ("mobile", True)):
    d = driver(mobile)
    try:
        portal(d)
        API = json.loads(urllib.request.urlopen(BASE + "/api/portal", timeout=60).read())   # même fenêtre de cache que la page
        BY = {s["id"]: s for s in API["services"]}
        iw = d.execute_script("return window.innerWidth")
        print(f"--- {label} : largeur CSS de la fenêtre = {iw} px")
        if mobile:
            check(iw == 390, f"émulation mobile effective (largeur CSS {iw} px, fenêtre d'affichage BiDi)")
        secs = d.find_elements(By.CSS_SELECTOR, "#sections article.sec")
        check([s.get_attribute("data-section") for s in secs] == [x["id"] for x in API["sections"]],
              f"{len(secs)} sections, dans l'ordre de l'API : " + ", ".join(x["titre"] for x in API["sections"]))
        check(len(secs) == len(API["sections"]) == 15, "sections affichées avant comparaison des chiffres")
        bad_fig, bad_state, bad_link = [], [], []
        for el_, x in zip(secs, API["sections"]):
            shown = [f.find_element(By.TAG_NAME, "b").text for f in el_.find_elements(By.CSS_SELECTOR, ".fig")]
            want = ([str(API["compte_public"][k]) for k in PUB] if x["id"] == "vue-generale" else []) + \
                   [str(f["valeur"]) if f["valeur"] is not None else (f.get("erreur") or "non lu") for f in x["chiffres"]]
            if shown != want:
                bad_fig.append(f"{x['id']}: {shown} ≠ {want}")
            for li, i in zip(el_.find_elements(By.CSS_SELECTOR, "ul.svcs li"), x["services"]):
                if li.get_attribute("data-id") != i["id"] or li.find_element(By.CSS_SELECTOR, ".b").text != PUB[i["etat_public"]]:
                    bad_state.append(i["id"])
                has = bool(li.find_elements(By.CSS_SELECTOR, "a.go"))
                if has != bool(i.get("url")) or (has and BY[i["id"]]["etat"] != "actif"):
                    bad_link.append(i["id"])
        check(not bad_fig, f"chiffres affichés = valeurs de /api/portal ({sum(len(x['chiffres']) for x in API['sections'])} chiffres) {bad_fig[:3]}")
        check(not bad_state, f"état public de chaque service de section = API {bad_state[:5]}")
        check(not bad_link, f"« Ouvrir » si et seulement si vérifié actif ({len(d.find_elements(By.CSS_SELECTOR, '#sections a.go'))} liens) {bad_link[:5]}")
        cards = d.find_elements(By.CSS_SELECTOR, "#out article.card")
        check({c.get_attribute("data-id") for c in cards} == set(BY), f"{len(cards)} cartes = {len(BY)} services de l'API (aucune carte inventée)")
        wrong = [c.get_attribute("data-id") for c in cards
                 if c.find_element(By.CSS_SELECTOR, ".badges .b").text != PUB[BY[c.get_attribute("data-id")]["etat_public"]]]
        check(not wrong, f"état public affiché sur chaque carte {wrong[:5]}")
        sw = d.execute_script("return document.documentElement.scrollWidth")
        check(sw <= iw, f"pas de défilement horizontal ({sw} ≤ {iw})")
        shot(d, f"portail-{label}.png")
        d.execute_script("document.getElementById('sec-modeles').scrollIntoView()")
        time.sleep(0.3)
        shot(d, f"sections-{label}.png")
        errs = d.execute_script("return window.__err")
        check(not errs, f"aucune erreur JavaScript au chargement {errs}")
        # sections masquées pendant une recherche par intention, réaffichées ensuite
        box = d.find_element(By.ID, "q")
        box.send_keys("analyser un Excel")
        time.sleep(2)
        hidden = not d.find_elements(By.CSS_SELECTOR, "#sections article.sec")
        first = [c.get_attribute("data-id") for c in d.find_elements(By.CSS_SELECTOR, "#out article.card")][:1]
        box.clear()
        box.send_keys(" ")
        box.clear()
        d.execute_script("const q=document.getElementById('q');q.dispatchEvent(new Event('input'))")
        time.sleep(1)
        check(hidden and first == ["analyse-donnees"] and d.find_elements(By.CSS_SELECTOR, "#sections article.sec"),
              f"recherche « analyser un Excel » : sections masquées, {first} en premier, sections réaffichées")
        # Open WebUI : lien présent, page non ouverte
        ow = [a.get_attribute("href") for a in d.find_elements(By.CSS_SELECTOR, '#sections a.go') if ":8092" in a.get_attribute("href")]
        check(ow == ["http://127.0.0.1:8092/"] if BY["fygo-chat"]["etat"] == "actif" else not ow,
              f"Open WebUI : lien {'présent' if ow else 'absent'} selon l'état vérifié ({BY['fygo-chat']['etat']}) ; page non ouverte (production)")
        # aller-retour depuis le portail par chaque lien « Ouvrir » vers une page de fygo-ui
        hrefs = sorted({a.get_attribute("href") for a in d.find_elements(By.CSS_SELECTOR, "#sections a.go") if a.get_attribute("href").startswith(BASE)})
        seen = set()
        for h in hrefs:
            portal(d)
            a = next(x for x in d.find_elements(By.CSS_SELECTOR, "#sections a.go") if x.get_attribute("href") == h)
            click(d, a)
            time.sleep(1.2)
            path = here(d)[len(BASE):]
            arrived = path.split("#")[0] == h[len(BASE):].split("#")[0]
            okb, how = back_to_portal(d, path)
            seen.add(h[len(BASE):].split("#")[0])
            check(arrived and okb, f"aller {h[len(BASE):]} puis retour au portail par « {how} »")
        for p in OTHER_PAGES:
            if p in seen:
                continue
            goto(d, p)
            time.sleep(1.2)
            okb, how = back_to_portal(d, p)
            check(okb, f"page {p} ouverte directement, retour au portail par « {how} »")
        for p in ("/missions", "/dashboard"):                  # captures : le lien de retour en haut de page
            goto(d, p)
            time.sleep(1.5)
            shot(d, f"retour-{p.strip('/')}-{label}.png")
    finally:
        d.quit()
print("RÉSULTAT :", "tout est conforme" if ok else "ÉCARTS")
sys.exit(0 if ok else 1)
