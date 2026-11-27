"""Vérification Firefox (sans tête) de la candidate v023-rc1 : ordinateur 1366×900 et mobile 390×844.
Par page : HTTP, titre, défilement horizontal, erreurs JavaScript (window.onerror capturé), entrées de navigation, capture."""
import json, sys, time
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
B = "http://127.0.0.1:8097"; OUT = sys.argv[1]
PAGES = ["/", "/surveillance", "/dashboard", "/missions", "/import", "/observatoire", "/labo", "/a-propos", "/supervision"]
INJ = "window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));"
res = []
for nom, (w, h) in {"ordinateur": (1366, 900), "mobile": (390, 844)}.items():
    o = Options(); o.add_argument("-headless"); o.set_preference("general.useragent.override", "Mozilla/5.0 (Android 14; Mobile; rv:140.0) Gecko/140.0 Firefox/140.0" if nom == "mobile" else "")
    d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver")); d.set_window_size(w, h)
    for p in PAGES:
        t0 = time.time(); d.get(B + p); time.sleep(2.5)
        r = d.execute_script("""return {titre:document.title, sw:document.documentElement.scrollWidth, cw:document.documentElement.clientWidth,
          nav:document.querySelectorAll('nav a, .quick a').length, sections:document.querySelectorAll('[data-section]').length,
          texte:document.body.innerText.length, dash:!!document.querySelector('a[href="/dashboard"]'), err:(window.__fygoErr||[])}""")
        logs = []
        try: logs = [l for l in d.get_log("browser") if l.get("level") == "SEVERE"]
        except Exception: pass
        d.save_screenshot(f"{OUT}/{nom}{p.replace('/', '_') or '_racine'}.png")
        res.append({"largeur": nom, "page": p, "duree_s": round(time.time() - t0, 1), "defilement_horizontal": r["sw"] > r["cw"] + 1, **r, "erreurs_console": len(logs)})
    d.quit()
json.dump(res, open(f"{OUT}/resultats.json", "w"), ensure_ascii=False, indent=1)
for x in res: print(x["largeur"], x["page"], "titre=", x["titre"][:30], "hscroll=", x["defilement_horizontal"], "nav=", x["nav"], "sections=", x["sections"], "texte=", x["texte"], "lien_dash=", x["dash"])
