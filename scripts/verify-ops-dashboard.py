"""Vérification réelle de la section « Exploitation » du dashboard dans Firefox sans tête (lecture seule).
Usage : python3 scripts/verify-ops-dashboard.py [BASE] [capture.png] — BASE par défaut : instance d'essai 127.0.0.1:8099."""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import sys, time
from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.common.by import By

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8099"
PNG = sys.argv[2] if len(sys.argv) > 2 else "var/reports/captures/dashboard-exploitation.png"
o = Options(); o.add_argument("-headless")
d = webdriver.Firefox(options=o, service=Service("/snap/bin/geckodriver")); d.set_window_size(1280, 1400)
ok = True
try:
    d.get(BASE + "/dashboard")
    d.execute_script("window.__err=[];window.addEventListener('error',e=>window.__err.push(String(e.message)));")
    time.sleep(8)
    for tid, need in (("opst", 1), ("opsm", 2), ("opsr", 2), ("opsc", 2), ("opse", 1)):
        n = len(d.find_elements(By.CSS_SELECTOR, f"#{tid} .tile, #{tid} tr"))
        good = n >= need; ok &= good
        print(("OK  " if good else "KO  ") + f"#{tid} : {n} éléments")
    head = d.find_element(By.ID, "head").text
    good = "indisponibles" not in head; ok &= good
    print(("OK  " if good else "KO  ") + "en-tête : " + head[:120])
    errs = d.execute_script("return window.__err")
    print(("OK  " if not errs else "KO  ") + f"erreurs JavaScript : {errs}"); ok &= not errs
    sec = d.find_element(By.ID, "s-ops"); d.execute_script("arguments[0].scrollIntoView()", sec); time.sleep(1)
    sec.screenshot(PNG); print("capture :", PNG)
finally:
    d.quit()
sys.exit(0 if ok else 1)
