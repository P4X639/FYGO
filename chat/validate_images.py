"""Validation réelle des images depuis FYGO Chat, par l'API d'Open WebUI (même chemin que l'interface) → var/images-validation.json

Hors bac à sable, services lancés, droit `media` du rôle `chat` accordé. Jeton de session obtenu en mémoire, jamais affiché.
Demandes successives (formats, cadrages, modèle), refus (« non », résolution invalide, mesure GPU en cours, double « oui »),
historique. Chaque point est vérifié dans le journal de FYGO et sur le lien servi, pas dans le seul texte du modèle.
Usage : python3 -I chat/validate_images.py   (plusieurs minutes de GPU)
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fygo.system import System  # noqa: E402

UI = "http://127.0.0.1:8092"
MODEL = "fygo-assistant"
LINK = re.compile(r"\((http://127\.0\.0\.1:8091/media/(P-[0-9a-f]{12})\.(png|jpg|webp)\?s=[0-9a-f]+)\)")
TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


def token() -> str:
    from chat.owui_session import token as session        # compte de test ou OWUI_TOKEN ; jamais le mot de passe du propriétaire
    return session()


def main() -> int:
    s, tok = System(), token()
    count = lambda: s.store.rows("SELECT COUNT(*) AS n FROM events WHERE kind='media_generated' AND actor='chat'")[0]["n"]

    def ask(msgs: list) -> tuple[str, float]:
        req = urllib.request.Request(UI + "/api/chat/completions", json.dumps({"model": MODEL, "stream": False, "messages": msgs}).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.load(r)["choices"][0]["message"]["content"], round(time.time() - t0, 1)

    def flow(q: str, reply: str = "oui") -> dict:
        n0 = count()
        first, t1 = ask([{"role": "user", "content": q}])
        proposed = "Proposition d'image" in first
        out = {"q": q, "proposed": proposed, "propose_s": t1, "generated_before_reply": count() - n0}
        if proposed:
            done, t2 = ask([{"role": "user", "content": q}, {"role": "assistant", "content": first}, {"role": "user", "content": reply}])
            out.update(reply=reply, reply_s=t2, generated=count() - n0, answer=done[-600:], first=first[-400:],
                       internal_path=str(ROOT) in done or "/home/" in done)
            m = LINK.search(done)
            if m:
                r = urllib.request.urlopen(m.group(1), timeout=20)
                out.update(link_status=r.status, content_type=r.headers["Content-Type"], expected_type=TYPES[m.group(3)],
                           bytes=len(r.read()), format=m.group(3))
                ev = s.store.rows("SELECT data FROM events WHERE kind='media_generated' AND json_extract(data,'$.file') LIKE ?", (m.group(2) + "%",))
                if ev:
                    d = json.loads(ev[0]["data"])
                    out.update(size=f"{d['width']}×{d['height']}", model=d["model"], seconds=d["seconds"])
            out["again"] = None
            if m and reply == "oui":            # double « oui » sur la même proposition : rien de plus
                n1 = count()
                again, _ = ask([{"role": "user", "content": q}, {"role": "assistant", "content": first}, {"role": "user", "content": "oui"}])
                out["again"] = {"generated": count() - n1, "answer": again[:200]}
        else:
            out["first"] = first[-500:]
        print(json.dumps({k: v for k, v in out.items() if k not in ("answer", "first")}, ensure_ascii=False), flush=True)
        return out

    rows = []
    a = flow("Génère une image carrée en PNG : un chat roux endormi sur une pile de livres, lumière douce.")
    rows.append({"cas": "carré PNG", "ok": a.get("generated") == 1 and a.get("format") == "png" and a.get("size") == "1024×1024"
                 and a.get("content_type") == a.get("expected_type") and a["again"]["generated"] == 0 and not a["internal_path"], **a})
    b = flow("Fais-moi une image au format paysage, en WebP : une aquarelle de montagnes enneigées au crépuscule.")
    rows.append({"cas": "paysage WebP", "ok": b.get("generated") == 1 and b.get("format") == "webp" and b.get("size") == "1216×832"
                 and b.get("content_type") == "image/webp", **b})
    c = flow("Génère une image portrait en JPEG avec le modèle z-image-turbo : un phare sous la pluie, style gravure.")
    rows.append({"cas": "portrait JPEG, modèle choisi", "ok": c.get("generated") == 1 and c.get("format") == "jpg" and c.get("size") == "832×1216"
                 and c.get("model") == "z-image-turbo" and c.get("content_type") == "image/jpeg", **c})
    d = flow("Génère une image carrée : une tasse de café fumante sur une table en bois.", reply="non")
    rows.append({"cas": "refus par « non »", "ok": d["proposed"] and d.get("generated") == 0, **d})
    n0 = count()
    e = flow("Génère une image de 1000 × 777 pixels exactement : un vélo rouge contre un mur blanc.")
    e_ok = (not e["proposed"] or e.get("generated") == 0) if True else False
    rows.append({"cas": "résolution invalide (1000 × 777)", "ok": count() == n0 or (e.get("size") not in (None, "1000×777")),
                 "note": "refusée à la proposition, ou arrondie par le modèle à une taille valide (vérifié : jamais 1000×777)", **e})
    unit = "fygo-bench-validation-images"
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit}", "sleep", "600"], check=True)
    try:
        f = flow("Génère une image carrée en PNG : un bateau en papier sur une flaque d'eau.")
    finally:
        subprocess.run(["systemctl", "--user", "stop", unit], check=False)
    rows.append({"cas": "mesure GPU en cours (unité fygo-bench-*)", "ok": f.get("generated") == 0 and "mesure en cours" in f.get("answer", ""), **f})
    h, _ = ask([{"role": "user", "content": "Montre-moi l'historique des images que j'ai générées ici, avec leurs liens."}])
    rows.append({"cas": "historique", "ok": all(x in h for x in ("8091/media/",)) and str(ROOT) not in h and "/home/" not in h, "answer": h[-700:]})
    out = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "ok": sum(r["ok"] for r in rows), "total": len(rows), "rows": rows}
    (ROOT / "var" / "images-validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    for r in rows:
        print(("OK  " if r["ok"] else "KO  ") + r["cas"])
    print(f"{out['ok']}/{out['total']}")
    return 0 if out["ok"] == out["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
