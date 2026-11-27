#!/usr/bin/env python3
"""V0.24 (chantier E) — captures de l'interface candidate sur l'essai isolé (evals/v024_essai_identite.sh) : portail d'essai
(:8098) vu par l'administrateur et par un compte utilisateur, à largeur ordinateur (1366 px) et mobile (390 px), et Open WebUI
d'essai (:8088) avec le bandeau de navigation commune. Firefox sans affichage (Selenium, ~/upstream/venv-tools).

  ~/upstream/venv-tools/bin/python -I evals/v024_captures.py docs/captures-v024      (hors bac à sable)
Les sessions viennent du vrai parcours : `/portail` écrit dans Open WebUI → lien à usage unique → session du portail.
"""
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

E = Path.home() / "experiments" / "essais" / "v024id"
OP, UP = 8088, 8098
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)


def post(port, path, body, headers=None):
    r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode(),
                               {"Content-Type": "application/json", **(headers or {})}, method="POST")
    with urllib.request.urlopen(r, timeout=120) as f:
        return json.load(f), dict(f.headers)


def owui_token(u):
    pw = (E / "var" / f"pass-{u}").read_text().strip()
    return post(OP, "/api/v1/auths/signin", {"email": f"essai-{u}@fygo.local", "password": pw})[0]["token"]


def portal_cookie(tok):
    out, _ = post(OP, "/api/chat/completions", {"model": "fygo-assistant", "stream": False, "messages": [{"role": "user", "content": "/portail"}]},
                  {"Authorization": "Bearer " + tok})
    code = re.search(r"#code=([A-Za-z0-9_-]{20,})", out["choices"][0]["message"]["content"]).group(1)
    _, h = post(UP, "/api/session", {"code": code}, {"Origin": f"http://127.0.0.1:{UP}"})
    name, val = h["Set-Cookie"].split(";")[0].split("=", 1)
    return name, val


def browser(w, h):
    o = Options()
    o.add_argument("-headless")
    o.set_preference("intl.accept_languages", "fr-FR, fr")
    d = webdriver.Firefox(options=o, service=Service(os.environ.get("GECKODRIVER", "/snap/bin/geckodriver")))
    d.set_window_size(w, h)
    return d


SIZES = {"ordinateur": (1366, 900), "mobile": (390, 844)}
shots = []
for who in ("admin", "u1"):
    tok = owui_token(who)
    name, val = portal_cookie(tok)
    for size, (w, h) in SIZES.items():
        d = browser(w, h)
        try:
            d.get(f"http://127.0.0.1:{UP}/connexion")
            d.add_cookie({"name": name, "value": val, "path": "/", "httpOnly": True, "sameSite": "Strict"})
            for page, slug in (("/", "portail"), ("/import", "documents")):
                d.get(f"http://127.0.0.1:{UP}{page}")
                time.sleep(4)
                f = OUT / f"{slug}-{who}-{size}.png"
                d.save_screenshot(str(f))
                shots.append(f.name)
        finally:
            d.quit()
    for size, (w, h) in SIZES.items():
        d = browser(w, h)
        try:
            d.get(f"http://127.0.0.1:{OP}/auth")
            time.sleep(3)
            ver = json.load(urllib.request.urlopen(f"http://127.0.0.1:{OP}/api/config", timeout=20))["version"]
            d.execute_script("localStorage.setItem('token', arguments[0]); localStorage.setItem('locale', 'fr-FR');"
                             "localStorage.setItem('version', arguments[1]);", tok, ver)
            d.get(f"http://127.0.0.1:{OP}/")
            time.sleep(6)
            f = OUT / f"chat-{who}-{size}.png"
            d.save_screenshot(str(f))
            shots.append(f.name)
        finally:
            d.quit()
print(json.dumps(shots, ensure_ascii=False))
