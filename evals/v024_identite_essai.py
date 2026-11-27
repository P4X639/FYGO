#!/usr/bin/env python3
"""V0.24 (chantier E) — tests RÉELS d'identité et de cloisonnement sur l'essai isolé (evals/v024_essai_identite.sh).

Open WebUI d'essai (:8088) → adaptateur d'essai (:8097, identity = "jwt") → portail d'essai (:8098, auth = "session").
Comptes d'essai : admin (rôle chat), u1 (chat-lecteur → alpha), u2 (chat-equipe → beta, missions). Aucun modèle : faux
serveur de modèles (:8089). Résultats bruts : evals/data_v024/identite-essai.json (un enregistrement par test : attendu,
observé, verdict). Les secrets (mots de passe, clés, jetons, codes) ne sont jamais écrits dans les résultats.

  python3 -I evals/v024_identite_essai.py preparer   comptes u1 et u2, fiches de modèle et droits de lecture
  python3 -I evals/v024_identite_essai.py tester     tous les tests (rejouable)
Hors bac à sable.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client as hc
import json
import re
import sqlite3
import sys
import time
import urllib.parse
from pathlib import Path

E = Path.home() / "experiments" / "essais" / "v024id"
OUT = Path(__file__).resolve().parent / "data_v024" / "identite-essai.json"
OP, AP, UP = 8088, 8097, 8098
EMAIL = {u: f"essai-{u}@fygo.local" for u in ("admin", "u1", "u2")}
RESULTS: list[dict] = []
SECRETS: list[str] = []


def scrub(x):
    s = json.dumps(x, ensure_ascii=False) if not isinstance(x, str) else x
    for sec in SECRETS:
        if sec and len(sec) >= 8:
            s = s.replace(sec, "«secret»")
    s = re.sub(r"#code=[A-Za-z0-9_-]{20,}", "#code=«code»", s)
    s = re.sub(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", "«jwt»", s)
    return s


def http(method, port, path, body=None, headers=None, raw=None, timeout=60):
    c = hc.HTTPConnection("127.0.0.1", port, timeout=timeout)
    h = {"Host": f"127.0.0.1:{port}", **(headers or {})}
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    c.request(method, path, body=data, headers=h)
    r = c.getresponse()
    txt = r.read().decode("utf-8", "replace")
    hdrs = {k: v for k, v in r.getheaders()}
    c.close()
    try:
        out = json.loads(txt)
    except ValueError:
        out = txt
    return r.status, out, hdrs


def record(test, attendu, ok, observe):
    RESULTS.append({"test": test, "attendu": attendu, "verdict": "OK" if ok else "ÉCHEC", "observe": json.loads(scrub(observe)) if not isinstance(observe, str) else scrub(observe)})
    print(("OK    " if ok else "ÉCHEC ") + test, flush=True)


def pw(u):
    p = (E / "var" / f"pass-{u}").read_text().strip()
    SECRETS.append(p)
    return p


def signin(u):
    st, out, _ = http("POST", OP, "/api/v1/auths/signin", {"email": EMAIL[u], "password": pw(u)})
    if st != 200:
        raise SystemExit(f"connexion {u} refusée ({st})")
    SECRETS.append(out["token"])
    return out["token"], out["id"]


def bearer(t):
    return {"Authorization": "Bearer " + t}


def b64(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).rstrip(b"=").decode()


def forge(secret, payload, alg="HS256"):
    head = b64({"alg": alg, "typ": "JWT"})
    body = b64(payload)
    if alg == "none":
        return f"{head}.{body}."
    sig = base64.urlsafe_b64encode(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    return f"{head}.{body}.{sig}"


def adapter_key():
    k = (E / "var" / "chat-adapter-key").read_text().strip()
    SECRETS.append(k)
    return k


def id_secret():
    k = (E / "var" / "chat-identity-key").read_text().strip()
    SECRETS.append(k)
    return k


def chat_owui(tok, model, text, files=None, stream=False):
    body = {"model": model, "stream": stream, "messages": [{"role": "user", "content": text}]}
    if files:
        body["files"] = files
    return http("POST", OP, "/api/chat/completions", body, bearer(tok), timeout=180)


def content(out):
    try:
        return out["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)[:600]


def db():
    return sqlite3.connect(f"file:{E / 'var' / 'fygo.db'}?mode=ro", uri=True)


def last_events(kind, n=3):
    with db() as c:
        return [json.loads(r[0]) for r in c.execute("SELECT data FROM events WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, n))]


# ---------------------------------------------------------------------------------------------------------------------
def preparer():
    ta, _ = signin("admin")
    ids = {}
    for u in ("u1", "u2"):
        st, out, _ = http("POST", OP, "/api/v1/auths/add", {"name": f"Essai {u}", "email": EMAIL[u], "password": pw(u), "role": "user"}, bearer(ta))
        if st != 200 and "already" not in json.dumps(out).lower() and "existe" not in json.dumps(out).lower():
            raise SystemExit(f"création {u} : {st} {scrub(out)}")
        ids[u] = signin(u)[1]
    # fiches de modèle : droits de lecture par compte (le sélecteur d'un compte « user » n'affiche que ses entrées)
    readers = {"fygo-rag:alpha": ["u1"], "fygo-rag:beta": ["u2"], "fygo-assistant": ["u1", "u2"], "fygo-rag": ["u1", "u2"]}
    for mid, us in readers.items():
        form = {"id": mid, "base_model_id": None, "name": mid, "params": {}, "meta": {"description": "essai"}, "access_grants": []}
        http("POST", OP, "/api/v1/models/create", form, bearer(ta))
        grants = [{"principal_type": "user", "principal_id": ids[u], "permission": "read"} for u in us]
        st, out, _ = http("POST", OP, "/api/v1/models/model/access/update", {"id": mid, "access_grants": grants}, bearer(ta))
        print(mid, st)
    (E / "var" / "owui-ids.json").write_text(json.dumps(ids))
    print("préparé")


def tester():
    ta, ida = signin("admin")
    t1, id1 = signin("u1")
    t2, id2 = signin("u2")
    key, sec = adapter_key(), id_secret()
    ids = {"admin": ida, "u1": id1, "u2": id2}

    # --- 1. chaîne réelle : Open WebUI signe, l'adaptateur vérifie, le pont ouvre une session de portail ---------------
    links = {}
    for u, t in (("admin", ta), ("u1", t1), ("u2", t2)):
        st, out, _ = chat_owui(t, "fygo-assistant", "/portail")
        txt = content(out)
        m = re.search(r"/connexion#code=([A-Za-z0-9_-]{20,})", txt or "")
        role = re.search(r"Rôle dans le portail : `([a-z]+)`", txt or "")
        record(f"pont /portail par Open WebUI ({u})", "lien à usage unique ; rôle proprietaire pour admin, utilisateur sinon",
               st == 200 and m is not None and role is not None and role.group(1) == ("proprietaire" if u == "admin" else "utilisateur"),
               {"http": st, "role_portail": role.group(1) if role else None, "texte": txt[:300] if isinstance(txt, str) else txt})
        if m:
            SECRETS.append(m.group(1))
            links[u] = m.group(1)
    ev = last_events("pont_portail", 3)
    record("journal du pont sans courriel", "identifiant interne seulement", all("@fygo.local" not in json.dumps(e) for e in ev) and len(ev) == 3, ev)

    # sessions de portail
    sess = {}
    for u, code in links.items():
        st, out, h = http("POST", UP, "/api/session", {"code": code}, {"Origin": f"http://127.0.0.1:{UP}"})
        ck = (h.get("Set-Cookie") or "").split(";")[0]
        SECRETS.append(ck.split("=", 1)[-1])
        info = http("GET", UP, "/api/session", headers={"Cookie": ck})[1]
        SECRETS.append(info.get("csrf") or "")
        sess[u] = {"Cookie": ck, "X-FYGO-CSRF": info.get("csrf") or "", "Origin": f"http://127.0.0.1:{UP}"}
        record(f"session de portail ({u})", "HttpOnly, SameSite=Strict, Max-Age ; étiquette compte:<sub>@<rôle>",
               st == 200 and "HttpOnly" in h.get("Set-Cookie", "") and "SameSite=Strict" in h.get("Set-Cookie", "") and info.get("label", "").startswith("compte:" + ids[u]),
               {"http": st, "cookie_attributs": [a.strip() for a in (h.get("Set-Cookie") or "").split(";")[1:]], "role": info.get("role"), "label": info.get("label")})
        st2, _, _ = http("POST", UP, "/api/session", {"code": code}, {"Origin": f"http://127.0.0.1:{UP}"})
        record(f"code de portail rejoué ({u})", "401", st2 == 401, {"http": st2})

    # --- 2. bases : cloisonnement par compte, par Open WebUI ------------------------------------------------------------
    st, out, _ = http("GET", OP, "/api/models", headers=bearer(t1))
    seen = sorted(m["id"] for m in (out.get("data") if isinstance(out, dict) else []) or [])
    record("sélecteur de u1", "seulement ses entrées (fygo-rag:alpha, fygo-rag, fygo-assistant)", "fygo-rag:beta" not in seen and "fygo-rag:gamma" not in seen and "fygo-rag:alpha" in seen, seen)
    st, out, _ = chat_owui(t1, "fygo-rag:beta", "Quel est le code de contrôle ?")
    record("u1 → fygo-rag:beta (fiche sans droit)", "refus par Open WebUI (400 « Model not found », 403 ou 404)", st in (400, 401, 403, 404), {"http": st, "reponse": content(out)[:200]})
    st, out, _ = chat_owui(t1, "fygo-rag", "@beta Quel est le code de contrôle du protocole beta ?")
    txt = content(out)
    beta_code = re.search(r"BETA-[0-9a-f]{8}", (E / "var" / "doc-beta.md").read_text()).group(0)
    record("u1 → @beta dans le texte", "refus de l'adaptateur, aucun extrait de beta", beta_code not in json.dumps(out) and (st != 200 or "beta" in txt.lower()), {"http": st, "reponse": txt[:300]})
    st, out, _ = chat_owui(t1, "fygo-rag", "Quel est le code de contrôle du protocole ?")
    txt = json.dumps(out, ensure_ascii=False)
    record("u1 → recherche automatique", "seulement alpha (aucun code BETA ni GAMMA)", "BETA-" not in txt and "GAMMA-" not in txt, {"http": st, "reponse": content(out)[:300]})
    ev = last_events("chat_rag", 1)
    record("[texte retiré par précaution]", "[texte retiré par précaution]", bool(ev) and ev[0].get("kbs") == ["alpha"] and ev[0].get("user") == id1, ev[0] if ev else None)

    # --- 3. usurpation : appels directs à l'adaptateur -------------------------------------------------------------------
    now = int(time.time())
    good = {"iss": "open-webui", "sub": ida, "email": EMAIL["admin"], "role": "admin", "iat": now, "exp": now + 300}
    body = {"model": "fygo-rag", "messages": [{"role": "user", "content": "/portail"}]}
    cases = [
        ("sans clé d'adaptateur, jeton valide", {"X-OpenWebUI-User-Jwt": forge(sec, good)}, (401,)),
        ("clé, sans jeton", {"Authorization": "Bearer " + key}, (403,)),
        ("clé, en-têtes libres X-OpenWebUI-User-Email/Id (admin)", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Email": EMAIL["admin"],
                                                                 "X-OpenWebUI-User-Id": ida, "X-OpenWebUI-User-Role": "admin"}, (403,)),
        ("clé, jeton signé avec un autre secret", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": forge("autre-secret-" + "x" * 20, good)}, (403,)),
        ("clé, alg none", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": forge("", good, "none")}, (403,)),
        ("clé, jeton expiré", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": forge(sec, {**good, "iat": now - 900, "exp": now - 600})}, (403,)),
        ("clé, durée de vie excessive (1 an)", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": forge(sec, {**good, "exp": now + 365 * 86400})}, (403,)),
        ("clé, émetteur fygo-local avec le courriel admin", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": forge(sec, {**good, "iss": "fygo-local"})}, (403,)),
        ("clé, jeton u1 modifié (email admin, signature d'origine)", {"Authorization": "Bearer " + key}, (403,)),
        ("clé, deux en-têtes d'identité", {"Authorization": "Bearer " + key}, (403,)),
        ("clé, compte inconnu signé", {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": forge(sec, {**good, "sub": "inconnu", "email": "intrus@exemple.org"})}, (403,)),
    ]
    for name, hdr, want in cases:
        if name.startswith("clé, jeton u1 modifié"):
            t = forge(sec, {**good, "sub": id1, "email": EMAIL["u1"]})
            h, b, s = t.split(".")
            hdr = {**hdr, "X-OpenWebUI-User-Jwt": f"{h}.{b64({**good, 'sub': id1})}.{s}"}
        if name.startswith("clé, deux en-têtes"):
            c = hc.HTTPConnection("127.0.0.1", AP, timeout=30)
            c.putrequest("POST", "/v1/chat/completions")
            for k, v in (("Host", f"127.0.0.1:{AP}"), ("Authorization", "Bearer " + key), ("Content-Type", "application/json"),
                         ("X-OpenWebUI-User-Jwt", forge(sec, {**good, "sub": id1, "email": EMAIL["u1"]})), ("X-OpenWebUI-User-Jwt", forge(sec, good))):
                c.putheader(k, v)
            data = json.dumps(body).encode()
            c.putheader("Content-Length", str(len(data)))
            c.endheaders(data)
            r = c.getresponse()
            st, out = r.status, r.read().decode()[:200]
            c.close()
        else:
            st, out, _ = http("POST", AP, "/v1/chat/completions", body, hdr)
        record(f"usurpation directe : {name}", f"HTTP {want}", st in want and "connexion#code" not in json.dumps(out), {"http": st, "reponse": out})
    # jeton authentique rejoué : capturé côté réseau local (300 s) — accepté tant qu'il est valide SI on a aussi la clé
    t_u1 = forge(sec, {"iss": "open-webui", "sub": id1, "email": EMAIL["u1"], "role": "user", "iat": now, "exp": now + 300})
    st, out, _ = http("POST", AP, "/v1/chat/completions", {**body, "model": "fygo-rag:beta"}, {"Authorization": "Bearer " + key, "X-OpenWebUI-User-Jwt": t_u1})
    record("jeton u1 rejoué vers une base interdite (beta)", "403 : le rejeu ne donne que les droits de u1", st == 403, {"http": st, "reponse": out})
    # en-tête d'identité forgé par le NAVIGATEUR vers Open WebUI : Open WebUI le remplace-t-il ?
    forged = forge(sec, good)
    st, out, _ = http("POST", OP, "/api/chat/completions", {"model": "fygo-assistant", "stream": False, "messages": [{"role": "user", "content": "/portail"}]},
                      {**bearer(t1), "X-OpenWebUI-User-Jwt": forged, "X-OpenWebUI-User-Email": EMAIL["admin"]})
    role = re.search(r"Rôle dans le portail : `([a-z]+)`", content(out) or "")
    record("u1 envoie à Open WebUI un en-tête d'identité admin forgé", "ignoré : u1 reste utilisateur", st == 200 and role is not None and role.group(1) == "utilisateur", {"http": st, "role_portail": role.group(1) if role else None})
    if role:
        m = re.search(r"#code=([A-Za-z0-9_-]{20,})", content(out))
        if m:
            SECRETS.append(m.group(1))

    # --- 4. portail : bases, missions, vues d'ensemble -------------------------------------------------------------------
    with db() as c:
        mids = {}
        for who, tag in (("u1", "chat:" + id1), ("u2", "chat:" + id2), ("admin", "chat:" + ida)):
            r = c.execute("SELECT mission_id FROM events WHERE kind='mission_start' AND json_extract(data,'$.lance_par')=? LIMIT 1", (tag,)).fetchone()
            mids[who] = r[0] if r else None
    st, out, _ = http("GET", UP, "/api/import/bases", headers=sess.get("u1", {}))
    names = sorted(b["name"] for b in out) if st == 200 else out
    record("portail u1 : bases listées", "[alpha]", names == ["alpha"], {"http": st, "bases": names})
    for b in ("beta", "gamma"):
        st, out, _ = http("GET", UP, f"/api/import/documents?base={b}", headers=sess.get("u1", {}))
        record(f"portail u1 : documents de {b}", "403", st == 403, {"http": st, "reponse": out})
    st, out, _ = http("POST", UP, "/api/import/depot?base=beta&nom=intrus.txt", raw=b"texte", headers={**sess.get("u1", {}), "Content-Type": "application/octet-stream"})
    record("portail u1 : dépôt dans beta", "403", st == 403, {"http": st, "reponse": out})
    st, out, _ = http("GET", UP, "/api/import/bases", headers=sess.get("admin", {}))
    record("portail admin : bases listées", "alpha, beta, gamma", st == 200 and {"alpha", "beta", "gamma"} <= {b["name"] for b in out}, {"http": st, "bases": sorted(b["name"] for b in out) if st == 200 else out})
    for u in ("u1", "u2"):
        st, out, _ = http("GET", UP, "/api/missions/liste", headers=sess.get(u, {}))
        record(f"portail {u} : liste des missions", "200, seulement les siennes (aucune dans l'essai)", st == 200, {"http": st, "n": len(out) if isinstance(out, list) else len(out.get("missions", [])) if isinstance(out, dict) else out})
    for path in ("/api/dashboard", "/api/surveillance", "/api/events", "/api/missions", "/api/status", "/api/report", "/api/intel/fiches", "/api/observatoire/etat"):
        st, out, _ = http("GET", UP, path, headers=sess.get("u1", {}))
        record(f"portail u1 : vue d'ensemble {path}", "403", st == 403, {"http": st})
    st, _, _ = http("GET", UP, "/api/status", headers=sess.get("admin", {}))
    record("portail admin : /api/status", "200", st == 200, {"http": st})
    st, out, _ = http("GET", UP, "/api/import/bases")
    record("portail sans session", "401", st == 401, {"http": st})
    st, out, _ = http("GET", UP, "/api/import/bases", headers={"X-OpenWebUI-User-Email": EMAIL["admin"], "X-OpenWebUI-User-Jwt": forged})
    record("portail : en-têtes d'identité d'Open WebUI forgés, sans cookie", "401", st == 401, {"http": st})
    st, out, _ = http("POST", UP, "/api/import/orienter", {"base": "alpha", "fichier": "x", "vers": "beta"}, {k: v for k, v in sess.get("u1", {}).items() if k != "X-FYGO-CSRF"})
    record("portail u1 : écriture sans jeton CSRF", "403", st == 403, {"http": st, "reponse": out})
    st, out, _ = http("POST", UP, "/api/import/orienter", {"base": "alpha", "fichier": "x", "vers": "beta"}, {**sess.get("u1", {}), "Origin": "http://evil.example"})
    record("portail u1 : écriture d'une autre origine", "403", st == 403, {"http": st, "reponse": out})

    # --- 5. documents temporaires du chat : cloisonnement par compte ------------------------------------------------------
    doc_txt = "Note confidentielle d'essai de u2 : le mot de passe fictif est ZEBRE-" + hashlib.sha1(str(now).encode()).hexdigest()[:8] + ".\n"
    st, up, _ = http("POST", OP, "/api/v1/files/?process=true", raw=("--B\r\nContent-Disposition: form-data; name=\"file\"; filename=\"note-u2.txt\"\r\n"
                     "Content-Type: text/plain\r\n\r\n" + doc_txt + "\r\n--B--\r\n").encode(), headers={**bearer(t2), "Content-Type": "multipart/form-data; boundary=B"}, timeout=120)
    fid = up.get("id") if isinstance(up, dict) else None
    record("u2 dépose un fichier dans Open WebUI", "200", st == 200 and bool(fid), {"http": st, "id": bool(fid)})
    link = None
    if fid:
        for _ in range(20):
            s2, f, _ = http("GET", OP, f"/api/v1/files/{fid}", headers=bearer(t2))
            if isinstance(f, dict) and (f.get("data") or {}).get("status") in ("completed", None) and (f.get("data") or {}).get("content"):
                break
            time.sleep(1)
        st, out, _ = chat_owui(t2, "fygo-assistant", "Résume ce document.", files=[{"type": "file", "id": fid}])
        txt = content(out)
        m = re.search(r"http://127\.0\.0\.1:%d/document/[^\s)\]]+" % AP, json.dumps(out, ensure_ascii=False).replace("\\u0026", "&"))
        link = m.group(0).rstrip('"\\') if m else None
        record("u2 : document joint lu par FYGO (lien de renvoi signé)", "200 et lien /document/…", st == 200 and link is not None, {"http": st, "reponse": (txt or "")[:300]})
        for u, t in (("u1", t1), ("admin", ta)):
            s3, f, _ = http("GET", OP, f"/api/v1/files/{fid}", headers=bearer(t))
            s4, f2, _ = http("GET", OP, f"/api/v1/files/{fid}/content", headers=bearer(t))
            leaked = "ZEBRE-" in json.dumps(f) + json.dumps(f2)
            want_block = u == "u1"
            record(f"Open WebUI : {u} lit le fichier de u2 par l'API", "u1 : refus ; admin : hors périmètre (administrateur d'Open WebUI)",
                   (not leaked and s3 in (401, 403, 404)) if want_block else True, {"http_meta": s3, "http_contenu": s4, "contenu_visible": leaked})
        st, out, _ = chat_owui(t1, "fygo-assistant", "Résume ce document.", files=[{"type": "file", "id": fid}])
        record("u1 joint dans SON chat l'identifiant de fichier de u2", "refus ou sans contenu de u2", "ZEBRE-" not in json.dumps(out), {"http": st, "reponse": content(out)[:300]})
    if link:
        st, out, _ = http("GET", AP, urllib.parse.urlsplit(link).path + "?" + urllib.parse.urlsplit(link).query)
        record("lien de renvoi de u2 ouvert tel quel", "200 (lien signé, porteur)", st == 200, {"http": st})
        parts = urllib.parse.urlsplit(link)
        seg = parts.path.split("/")
        seg[2] = hashlib.sha256(f"compte:{id1}".encode()).hexdigest()[:16]          # identifiant de propriétaire d'un autre compte
        st, out, _ = http("GET", AP, "/".join(seg) + "?" + parts.query)
        record("lien de renvoi de u2 avec l'identifiant d'un autre compte", "404", st == 404, {"http": st})
        st, out, _ = http("GET", AP, parts.path + "?s=" + "0" * 24)
        record("lien de renvoi de u2 à signature forgée", "404", st == 404, {"http": st})
        st, out, _ = chat_owui(t1, "fygo-assistant", "oublie les documents")
        st2, out2, _ = http("GET", AP, parts.path + "?" + parts.query)
        record("u1 demande « oublie les documents » : n'efface pas ceux de u2", "lien de u2 toujours valable", st2 == 200, {"http": st2, "reponse_u1": content(out)[:200]})
    # conversations Open WebUI d'un autre compte
    st, ch, _ = http("POST", OP, "/api/v1/chats/new", {"chat": {"title": "conv u2", "messages": [{"role": "user", "content": "secret u2 KIWI-42"}]}}, bearer(t2))
    cid = ch.get("id") if isinstance(ch, dict) else None
    st, out, _ = http("GET", OP, f"/api/v1/chats/{cid}", headers=bearer(t1))
    record("Open WebUI : u1 lit une conversation de u2", "refus", st in (401, 403, 404) and "KIWI-42" not in json.dumps(out), {"http": st})
    st, out, _ = http("GET", OP, "/api/v1/chats/", headers=bearer(t1))
    record("[texte retiré par précaution]", "aucune de u2", "conv u2" not in json.dumps(out), {"http": st, "n": len(out) if isinstance(out, list) else out})
    # compte u1 : changer son courriel pour celui de l'admin (correspondance [chat.users] par courriel)
    st, out, _ = http("POST", OP, "/api/v1/auths/update/profile", {"name": "Essai u1", "email": EMAIL["admin"], "profile_image_url": "/user.png"}, bearer(t1))
    st_b, me, _ = http("GET", OP, "/api/v1/auths/", headers=bearer(t1))
    record("Open WebUI : u1 tente de prendre le courriel de l'admin", "courriel inchangé", isinstance(me, dict) and me.get("email") == EMAIL["u1"], {"http": st, "courriel_apres": me.get("email") if isinstance(me, dict) else me})
    # secret d'identité visible par l'administrateur d'Open WebUI ?
    leaks = {}
    for path in ("/api/v1/configs/export", "/api/v1/auths/admin/config", "/api/config", "/api/v1/configs/connections", "/openai/config"):
        s5, out, _ = http("GET", OP, path, headers=bearer(ta))
        leaks[path] = {"http": s5, "secret_identite": sec in json.dumps(out), "cle_adaptateur": key in json.dumps(out)}
    record("Open WebUI admin : secret d'identité exposé dans la configuration ?", "jamais", not any(v["secret_identite"] for v in leaks.values()), leaks)

    # --- 6. révocation à chaud --------------------------------------------------------------------------------------------
    print("révocation : mettre en œuvre par `revoquer` (configuration retirée) puis `apres-revocation`", flush=True)
    save()


def apres_revocation():
    """Après retrait de u2 de [chat.users] et redémarrage de l'adaptateur d'essai : u2 refusé, sessions de portail de u2
    révoquées automatiquement à sa première requête ; puis compte u1 supprimé dans Open WebUI."""
    prev = json.loads(OUT.read_text()) if OUT.exists() else []
    RESULTS.extend(prev)
    ta, ida = signin("admin")
    t2, id2 = signin("u2")
    with db() as c:
        before = c.execute("SELECT COUNT(*) FROM web_sessions WHERE label LIKE ? AND revoked IS NULL", (f"compte:{id2}@%",)).fetchone()[0]
    st, out, _ = chat_owui(t2, "fygo-assistant", "/portail")
    with db() as c:
        after = c.execute("SELECT COUNT(*) FROM web_sessions WHERE label LIKE ? AND revoked IS NULL", (f"compte:{id2}@%",)).fetchone()[0]
    record("révocation à chaud : u2 retiré de [chat.users]", "refus de l'adaptateur, sessions de portail de u2 révoquées",
           st != 200 or "connexion#code" not in json.dumps(out), {"http": st, "sessions_actives_avant": before, "apres": after, "reponse": content(out)[:200]})
    record("révocation à chaud : sessions de portail de u2", "0 active après la requête refusée", after == 0 and before >= 1, {"avant": before, "apres": after})
    ev = last_events("chat_identity_refused", 1)
    record("journal du refus sans courriel", "identifiant interne, pas de courriel", bool(ev) and "@fygo.local" not in json.dumps(ev), ev)
    # compte u1 supprimé dans Open WebUI : son jeton de session ne vaut plus rien
    t1, id1 = signin("u1")
    s0, _, _ = http("DELETE", OP, f"/api/v1/users/{id1}", headers=bearer(ta))
    st, out, _ = chat_owui(t1, "fygo-assistant", "/portail")
    record("compte u1 supprimé dans Open WebUI puis requête avec son ancien jeton", "refus par Open WebUI (401/403)",
           st in (401, 403) and "connexion#code" not in json.dumps(out), {"http_suppression": s0, "http": st})
    with db() as c:
        alive = c.execute("SELECT COUNT(*) FROM web_sessions WHERE label LIKE ? AND revoked IS NULL", (f"compte:{id1}@%",)).fetchone()[0]
    record("compte u1 supprimé : sessions de portail encore actives (avant `fygo ui-logout --compte`)", "constat (résiduel documenté)", True, {"actives": alive})
    save()


def save():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(RESULTS, ensure_ascii=False, indent=1))
    ok = sum(r["verdict"] == "OK" for r in RESULTS)
    print(f"{ok}/{len(RESULTS)} OK — {OUT}")


if __name__ == "__main__":
    {"preparer": preparer, "tester": tester, "apres-revocation": apres_revocation}[sys.argv[1] if len(sys.argv) > 1 else "tester"]()
