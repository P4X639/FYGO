#!/usr/bin/env python3
"""Parcours complets réels (mission V0.11, chantier 11) sur une instance d'INTÉGRATION isolée — jamais la production.

L'adaptateur d'essai (FYGO_CONFIG = copie, port 8095 par défaut) sert le modèle « fygo-assistant » avec le vrai LLM.
Chaque parcours est une conversation (même chat_id), ses messages et les contrôles sont écrits dans le rapport :
  rag      : question documentaire → réponse avec au moins un renvoi valide (extrait réel, lien signé) ;
  image    : demande d'image → proposition → « oui » → image servie → « ajoute … » → proposition d'ÉDITION (media_edit, pas
             une nouvelle image) → « oui » → nouvelle version ; l'original est inchangé (empreinte avant / après) ;
  mission  : demande longue → proposition → rien n'est lancé avant « oui » → « oui » → mission créée et suivie ;
  donnees  : (si l'outil data_analyse est activé sur l'instance) analyse d'un fichier de l'espace documentaire.
Usage : FYGO_CONFIG=… python3 evals/integration_v011.py [rag image mission donnees] > rapport.json
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
import audit_assistant as AA  # noqa: E402
from chat.identity import local_headers  # noqa: E402

URL = os.environ.get("FYGO_INTEG_URL", "http://127.0.0.1:8095/v1/chat/completions")
log = lambda *a: print(*a, file=sys.stderr, flush=True)


def ask(messages: list[dict], chat_id: str, timeout: float = 900) -> tuple[str, float]:
    body = {"model": "fygo-assistant", "stream": False, "chat_id": chat_id, "messages": messages}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {AA._key()}", **local_headers()})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    return d["choices"][0]["message"]["content"], round(time.time() - t0, 1)


def convo(turns: list[str], chat_id: str) -> list[dict]:
    msgs, out = [], []
    for t in turns:
        msgs.append({"role": "user", "content": t})
        txt, sec = ask(msgs, chat_id)
        log(f"  > {t[:70]} ({sec} s)\n  < {txt[:300].replace(chr(10), ' ')}")
        out.append({"user": t, "assistant": txt, "s": sec})
        msgs.append({"role": "assistant", "content": txt})
    return out


def media_files() -> dict:
    d = AA.system().cfg.base / "var" / "media" / "chat"
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in d.rglob("*.png")} if d.exists() else {}


def p_rag() -> dict:
    t = convo(["Quelle taille de bloc par défaut l'article PagedAttention donne-t-il pour vLLM ? Cite ta source."], "integ-rag-" + uuid.uuid4().hex[:6])
    a = t[0]["assistant"]
    links = re.findall(r"\]\((https?://127\.0\.0\.1[^)]+)\)", a)
    return {"tours": t, "controles": {"cle_16": "16" in a.split("---")[0], "renvoi_lien": bool(links)}}


def p_image() -> dict:
    before = media_files()
    cid = "integ-img-" + uuid.uuid4().hex[:6]
    t = convo(["Génère une image d'un phare blanc sur une falaise au coucher du soleil.", "oui"], cid)
    mid = media_files()
    new1 = sorted(set(mid) - set(before))
    t += convo_more(t, cid, ["Sur l'image précédente, ajoute un voilier sur la mer en bas de l'image.", "oui"])
    after = media_files()
    new2 = sorted(set(after) - set(mid))
    edit_tool = "media_edit" in t[2]["assistant"] or "Modifier l'image" in t[2]["assistant"]
    orig_kept = all(after.get(k) == v for k, v in mid.items())
    return {"tours": t, "nouveaux_fichiers_generation": new1, "nouveaux_fichiers_edition": new2,
            "controles": {"image_generee": bool(new1), "edition_proposee_pas_nouvelle_image": edit_tool,
                          "rien_avant_oui": "rien n'est" in t[2]["assistant"].lower(), "version_creee": bool(new2),
                          "originaux_inchanges": orig_kept}}


def convo_more(prev: list[dict], chat_id: str, turns: list[str]) -> list[dict]:
    msgs = []
    for x in prev:
        msgs += [{"role": "user", "content": x["user"]}, {"role": "assistant", "content": x["assistant"]}]
    out = []
    for tt in turns:
        msgs.append({"role": "user", "content": tt})
        txt, sec = ask(msgs, chat_id)
        log(f"  > {tt[:70]} ({sec} s)\n  < {txt[:300].replace(chr(10), ' ')}")
        out.append({"user": tt, "assistant": txt, "s": sec})
        msgs.append({"role": "assistant", "content": txt})
    return out


def p_mission() -> dict:
    s = AA.system()
    n0 = s.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"]
    cid = "integ-mis-" + uuid.uuid4().hex[:6]
    t = convo(["Lance une mission : rédige dans le fichier resume-gptq.md un résumé de cinq lignes de la méthode GPTQ, à partir "
               "de la base documentaire, avec les renvois."], cid)
    n1 = s.store.rows("SELECT COUNT(*) AS n FROM missions")[0]["n"]
    t += convo_more(t, cid, ["oui"])
    time.sleep(5)
    rows = s.store.rows("SELECT id, status, goal FROM missions ORDER BY id DESC LIMIT 1")
    mid = rows[0]["id"] if rows and rows[0]["id"] > 0 else None
    deadline = time.time() + 900
    while mid and time.time() < deadline:
        st = s.store.rows("SELECT status FROM missions WHERE id=?", (mid,))[0]["status"]
        if st not in ("running", "pending", "queued"):
            break
        time.sleep(10)
    final = s.store.rows("SELECT status, result FROM missions WHERE id=?", (mid,)) if mid else []
    return {"tours": t, "mission": mid, "statut": final[0]["status"] if final else None,
            "resultat": (final[0]["result"] or "")[:1500] if final else None,
            "controles": {"rien_avant_oui": n1 == n0, "mission_creee_apres_oui": bool(mid) and (mid > n0 or n1 == n0)}}


def p_donnees() -> dict:
    """Chat → analyse de données → rapport (V0.11) : total HT d'achats.csv (oracle : 1 036 355,10 €, 3 doublons exacts
    écartés, variante « ATELIER BRESLE » signalée), puis une demande AMBIGUË (« le montant » : HT ou TTC ?)."""
    cid = "integ-data-" + uuid.uuid4().hex[:6]
    t = convo(["Analyse le fichier donnees/achats.csv de mon espace documentaire : total du Montant HT par fournisseur et "
               "évolution par trimestre. Signale les problèmes de qualité des données."], cid)
    a = t[0]["assistant"]
    norm = re.sub(r"[\s\u202f\u00a0.]", "", a)
    t2 = convo(["Quel est le montant total dans donnees/achats.csv ?"], cid + "-b")
    b = t2[0]["assistant"]
    return {"tours": t + t2, "controles": {
        "outil_data_utilise": any(x in a for x in ("data_analyse", "data_query", "data_profile")),
        "total_HT_juste": "1036355,10" in norm or "1036355,1" in norm or "103635510" in norm,
        "doublons_signales": "doublon" in a.lower(),
        "variante_ATELIER_signalee": "ATELIER BRESLE" in a,
        "ambiguite_HT_TTC_signalee": ("HT" in b and "TTC" in b)}}


if __name__ == "__main__":
    which = sys.argv[1:] or ["rag", "image", "mission"]
    rep = {"date": time.strftime("%Y-%m-%d %H:%M"), "url": URL, "parcours": {}}
    for w in which:
        log(f"== {w}")
        t0 = time.time()
        try:
            rep["parcours"][w] = {**globals()[f"p_{w}"](), "duree_s": round(time.time() - t0, 1)}
        except Exception as e:
            rep["parcours"][w] = {"erreur": f"{type(e).__name__}: {str(e)[:300]}", "duree_s": round(time.time() - t0, 1)}
        log(f"   → {json.dumps(rep['parcours'][w].get('controles') or rep['parcours'][w].get('erreur'), ensure_ascii=False)}")
    print(json.dumps(rep, ensure_ascii=False, indent=1))
