#!/usr/bin/env python3
"""Mutations ciblées (docs/SECURITE-ADVERSARIALE.md §5) : neutralise un contrôle à la fois dans une COPIE du dépôt et vérifie
que tests/test_securite_adversariale.py échoue. Usage : depuis un clone jetable — python3 scripts/mutations-securite.py SORTIE.json"""
import json, signal, subprocess, sys, re
from pathlib import Path

# V0.22 (audit « aucune écriture ») : `--help` lançait les mutations EN PLACE (fichier de sortie « --help ») ; tuée en cours
# (délai, SIGTERM), elle pouvait laisser un contrôle de sécurité neutralisé dans le code. Désormais : un seul argument qui
# n'est pas une option, jamais dans le dépôt de production, et restauration garantie sur SIGTERM / SIGINT / SIGHUP.
ROOT = Path(__file__).resolve().parent.parent
if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
    print(__doc__)
    sys.exit(0 if sys.argv[1:2] in (["-h"], ["--help"]) else 2)
if ROOT == (Path.home() / "workspace" / "fygo-os").resolve() or Path.cwd().resolve() != ROOT:
    sys.exit("refus : à lancer depuis la racine d'un clone jetable, jamais dans ~/workspace/fygo-os")


def _stop(signum, frame):
    raise SystemExit(128 + signum)                   # déclenche le « finally » qui restaure le fichier muté


for _sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(_sig, _stop)
M = [
 ("M1 Host hors boucle locale", "fygo/webauth.py", 'if (headers.get("Host") or "").lower() not in self.hosts:', 'if False:'),
 ("M2 Origin étrangère", "fygo/webauth.py", 'if o is not None and o.lower() not in self.origins:', 'if False:'),
 ("M3 Referer étranger", "fygo/webauth.py", '            if origin not in self.origins:', '            if False:'),
 ("M4 jeton CSRF", "fygo/webauth.py", 'if not hmac.compare_digest(headers.get("X-FYGO-CSRF") or "", s.csrf):', 'if False:'),
 ("M5 permission du rôle (écriture)", "fygo/webauth.py", '''            raise AuthError(401, "session requise")
        if not s.can(perm):
            raise AuthError(403, f"permission « {perm} » absente du rôle {s.role}")
        if not hmac''', '''            raise AuthError(401, "session requise")
        if not hmac'''),
 ("M6 Content-Type exact", "fygo/webauth.py", 'return (ctype or "").split(";", 1)[0].strip().lower() == "application/json"', 'return "application/json" in (ctype or "")'),
 ("M7 en-têtes répétés", "fygo/webauth.py", 'if len(get_all(h) or []) > 1:', 'if False:'),
 ("M8 cookie ambigu", "fygo/webauth.py", 'return found[0] if len(found) == 1 else None', 'return found[0] if found else None'),
 ("M9 cookie propre au port", "fygo/webauth.py", 'self.cookie_name = f"{COOKIE}_{port}"', 'self.cookie_name = COOKIE'),
 ("M10 chaîne de requête hors du journal", "fygo/webauth.py", 'path.split("?", 1)[0].split("#", 1)[0][:120]', 'path[:120]'),
 ("M11 session révoquée", "fygo/webauth.py", 'if not r or r[0]["revoked"] or', 'if not r or'),
 ("M12 session expirée", "fygo/webauth.py", 'r[0]["expires"] < time.time() or r[0]["role"]', 'False or r[0]["role"]'),
 ("M13 code à usage unique", "fygo/webauth.py", '            self.store.execute("DELETE FROM web_codes WHERE hash=?", (h,))\n', ''),
 ("M14 veille : permission + CSRF", "fygo/web.py", 'auth.write(self.headers, "veille.ecrire", actions_required=False)', 'auth.read(self.headers, "missions.lire")'),
 ("M15 Content-Length validé", "fygo/web.py", 'if not raw.isdigit() or len(raw) > 12:', 'if False:'),
 ("M16 séparateur « -- » de l'objectif", "fygo/webmissions.py", '["--", goal]', '[goal]'),
 ("M17 fichiers cachés", "fygo/webmissions.py", 'return any(part.startswith(".") for part in rel.parts)', 'return ".git" in rel.parts'),
 ("M18 liens physiques", "fygo/webmissions.py", '    if p.stat().st_nlink > 1:', '    if False:'),
 ("M19 aperçu borné", "fygo/webmissions.py", '''    with open(p, "rb") as f:                           # jamais plus que la limite en mémoire
        raw = f.read(MAX_PREVIEW)''', '''    raw = p.read_bytes()[:MAX_PREVIEW]'''),
 ("M20 algorithme HS256 seul", "chat/identity.py", 'if h.get("alg") != "HS256":', 'if False:'),
 ("M21 nbf / iat futurs", "chat/identity.py", 'p[claim] - leeway > t', 'False'),
 ("M22 durée de vie maximale", "chat/identity.py", 'if p["exp"] - t > MAX_LIFETIME + leeway or (_num(p.get("iat")) and p["exp"] - p["iat"] > MAX_LIFETIME):', 'if False:'),
 ("M23 en-tête et charge objets", "chat/identity.py", 'if not isinstance(h, dict) or not isinstance(p, dict):', 'if False:'),
 ("M24 expiration", "chat/identity.py", 'or p["exp"] + leeway < t:', ':'),
]
out = []
for name, f, a, b in M:
    p = Path(f); s = p.read_text()
    assert s.count(a) == 1, (name, s.count(a))
    p.write_text(s.replace(a, b))
    try:
        r = subprocess.run([sys.executable, "-m", "unittest", "tests.test_securite_adversariale"], capture_output=True, text=True, timeout=600)
        failed = sorted({re.sub(r" \(.*", "", l.split(": ", 1)[1]) for l in r.stderr.splitlines() if l.startswith(("FAIL: ", "ERROR: "))})
        out.append({"mutation": name, "fichier": f, "detectee": r.returncode != 0, "tests_en_echec": failed})
    finally:
        p.write_text(s)
    print(name, out[-1]["detectee"], len(out[-1]["tests_en_echec"]), flush=True)
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1))
