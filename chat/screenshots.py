#!/usr/bin/env python3
"""Captures d'écran de l'interface réelle (Firefox sans affichage piloté par Selenium).

Usage (hors bac à sable) :
    OWUI_TOKEN=… ~/upstream/venv-tools/bin/python chat/screenshots.py <dossier de sortie>
Chaque capture est une vraie conversation : la question part vers l'adaptateur et le RAG de FYGO.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.firefox.service import Service

UI = os.environ.get("OWUI_URL", "http://127.0.0.1:8092")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from chat.owui_session import token as _session  # noqa: E402
TOKEN = _session()                                     # OWUI_TOKEN, sinon compte de test (chat/owui_session.py)
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)
VERSION = json.load(urllib.request.urlopen(UI + "/api/config", timeout=20))["version"]


def browser(width: int, height: int):
    o = Options()
    o.add_argument("-headless")
    o.set_preference("intl.accept_languages", "fr-FR, fr")
    d = webdriver.Firefox(options=o, service=Service(os.environ.get("GECKODRIVER", "/snap/bin/geckodriver")))
    d.set_window_size(width, height)
    return d


def login(d, theme: str):
    d.get(UI + "/auth")
    time.sleep(3)
    # `version` : évite la fenêtre « Quoi de neuf » qui masquerait la conversation
    d.execute_script("localStorage.setItem('token', arguments[0]); localStorage.setItem('locale', 'fr-FR'); localStorage.setItem('theme', arguments[1]);"
                     "localStorage.setItem('version', arguments[2]);", TOKEN, theme, VERSION)


def dismiss(d):
    """Ferme la fenêtre « Quoi de neuf » du premier passage (sinon elle masque la conversation)."""
    d.execute_script("for (const b of document.querySelectorAll('button')) if (b.textContent.includes('allons-y')) b.click();")
    time.sleep(1)


def converse(d, model: str, question: str, wait: float = 120):
    d.get(UI + "/")
    time.sleep(5)
    dismiss(d)
    d.get(f"{UI}/?models={quote(model)}&q={quote(question)}")
    time.sleep(6)
    sent = d.execute_script("const b = document.querySelector('#send-message-button') || document.querySelector('button[type=submit]');"
                            "if (b) { b.click(); return true } return false")       # le paramètre q remplit la saisie sans l'envoyer
    if not sent:
        d.find_element(By.CSS_SELECTOR, "#chat-input").send_keys(Keys.ENTER)
    end = time.time() + wait
    while time.time() < end:                    # la réponse est finie quand son bloc « Sources » ou l'abstention est affiché
        time.sleep(3)
        body = d.find_element(By.TAG_NAME, "body").text
        if "base interrogée" in body or "bases interrogées" in body or "sans renvoi vérifiable" in body or "ne permettent pas de répondre" in body:
            break
    time.sleep(4)


def shot(d, name: str):
    d.save_screenshot(str(OUT / name))
    print(name, flush=True)


if "--v08" in sys.argv:                # V0.8, lots A et B : point d'entrée, sélecteur, FYGO s'explique lui-même, choix des bases
    d = browser(1440, 1000)
    try:
        login(d, "light")
        d.get(UI + "/")
        time.sleep(6)
        dismiss(d)
        shot(d, "11-accueil-assistant-par-defaut.png")
        for sel in ("button[aria-label*='odèle']", "button[id^='model-selector']"):
            found = d.find_elements(By.CSS_SELECTOR, sel)
            if found:
                d.execute_script('arguments[0].click()', found[0])
                time.sleep(2)
                break
        shot(d, "12-selecteur-v08.png")
        q = "Comment ajouter une nouvelle base documentaire pour le RAG ?"
        converse(d, "fygo-assistant", q, wait=180)
        time.sleep(20)                                   # l'assistant n'affiche pas « bases interrogées » : marge fixe
        shot(d, "13-assistant-question-administration.png")
        d.execute_script("window.scrollTo(0, document.body.scrollHeight); for (const e of document.querySelectorAll('*')) if (e.scrollHeight > e.clientHeight + 50) e.scrollTop = e.scrollHeight;")
        time.sleep(2)
        shot(d, "14-assistant-sources-et-actions.png")
        converse(d, "fygo-rag", q)
        d.execute_script("window.scrollTo(0, document.body.scrollHeight); for (const e of document.querySelectorAll('*')) if (e.scrollHeight > e.clientHeight + 50) e.scrollTop = e.scrollHeight;")
        time.sleep(2)
        shot(d, "15-rag-choix-des-bases.png")
    finally:
        d.quit()
    sys.exit(0)

if "--assistant" in sys.argv:          # captures de FYGO Assistant seulement (ADR-055)
    d = browser(1440, 1000)
    try:
        login(d, "light")
        converse(d, "fygo-assistant", "Quels skills exécutables puis-je utiliser ? Puis teste le skill normalisation-typographique sur ses cas de test.")
        shot(d, "09-assistant-actions.png")
        converse(d, "fygo-assistant", "Confie aux agents cette tâche : écris resume.md avec deux phrases sur functools.cache, chacune suivie du renvoi exact "
                                      "de l'extrait de la base python-docs.")
        shot(d, "10-assistant-proposition.png")
    finally:
        d.quit()
    sys.exit(0)

d = browser(1440, 1000)
try:
    d.get(UI + "/auth")
    time.sleep(6)
    shot(d, "01-connexion.png")
    login(d, "light")
    d.get(UI + "/")
    time.sleep(5)
    dismiss(d)
    shot(d, "00-accueil-suggestions.png")
    converse(d, "fygo-rag:python-docs", "Comment fonctionne une compréhension de liste ? Donne un exemple.")
    shot(d, "02-reponse-sourcee-clair.png")
    d.execute_script("window.scrollTo(0, document.body.scrollHeight); for (const e of document.querySelectorAll('*')) if (e.scrollHeight > e.clientHeight + 50) e.scrollTop = e.scrollHeight;")
    time.sleep(2)
    shot(d, "03-sources-clair.png")
    link = d.execute_script("const a = [...document.querySelectorAll('a')].find(a => a.href.includes('/extrait/')); return a ? a.href : null;")
    d.get(UI + "/")
    time.sleep(5)
    for sel in ("button[aria-label*='odèle']", "button[id^='model-selector']"):
        found = d.find_elements(By.CSS_SELECTOR, sel)
        if found:
            d.execute_script('arguments[0].click()', found[0])
            time.sleep(2)
            break
    shot(d, "04-choix-base-et-modele.png")
    if link:
        d.get(link)
        time.sleep(2)
        shot(d, "05-extrait-verifiable.png")
    login(d, "dark")
    converse(d, "fygo-rag", "@inference-locale @defi-inference Quelle option de llama-server fixe le nombre de couches placées sur le GPU ?")
    shot(d, "06-deux-bases-sombre.png")
    d.get(UI + "/")
    time.sleep(5)
    d.execute_script("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'k', ctrlKey: true, bubbles: true}));")
    time.sleep(2)
    shot(d, "07-historique-sombre.png")
finally:
    d.quit()

d = browser(420, 900)
try:
    login(d, "light")
    converse(d, "fygo-rag:ia-recherche", "Quel score BLEU le grand modèle Transformer obtient-il en traduction anglais-allemand sur WMT 2014 ?")
    shot(d, "08-mobile.png")
finally:
    d.quit()
