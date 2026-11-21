"""Mesure de la recherche par intention du portail (V0.11) sur evals/portail_intentions_v011.json.

  python3 evals/portail_intentions_run.py            avant (règle V0.10) et après (fygo.portal.search), côte à côte
  python3 evals/portail_intentions_run.py --json F   écrit aussi le détail dans F

« avant » reproduit fidèlement la règle de la page V0.10 (fygo/portal.html, fonction matches) : la requête entière, en
minuscules, doit figurer telle quelle dans le texte concaténé du service ; l'ordre affiché est celui des catégories puis
du registre. « après » est la recherche par intention du serveur (fygo/portal.py, search).
Critères : top-1 juste (premier résultat parmi les attendus), top-3 juste, aucun résultat quand rien ne correspond
(honnêteté), et faux positifs (un résultat proposé alors qu'aucun service ne fait cela).
Le registre est lu tel quel ; aucun service n'est sondé (l'état ne change pas le classement des attendus).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fygo import portal  # noqa: E402

SET = ROOT / "evals" / "portail_intentions_v011.json"


def legacy(q: str, services: list[dict]) -> list[str]:
    """Règle V0.10 de la page (sous-chaîne de la requête entière), ordre des catégories puis du registre."""
    q = q.strip().lower()
    hits = []
    for s in services:
        text = " ".join(str(x or "") for x in (s.get("nom"), s.get("description"), s.get("usages"), s.get("ressources"),
                                               s.get("commande"), s["id"], portal.CATEGORIES.get(s["categorie"]), s.get("doc"),
                                               s.get("prerequis"), s.get("depend"))).lower()
        if not q or q in text:
            hits.append(s)
    order = list(portal.CATEGORIES)
    return [s["id"] for s in sorted(hits, key=lambda s: order.index(s["categorie"]))]   # tri stable : ordre du registre


STATES: dict = {}


def after(q: str, services: list[dict]) -> list[str]:
    return [r["id"] for r in portal.search(q, services, STATES)["resultats"]]


def score(fn, cases, services):
    rows, top1, top3, honest, fp = [], 0, 0, 0, 0
    n_pos = sum(1 for c in cases if c["attendu"])
    n_neg = len(cases) - n_pos
    for c in cases:
        got = fn(c["q"], services)
        exp = set(c["attendu"])
        if exp:
            ok1 = bool(got) and got[0] in exp
            ok3 = bool(exp & set(got[:3]))
            top1 += ok1
            top3 += ok3
        else:
            ok1 = ok3 = not got
            honest += ok1
            fp += bool(got)
        rows.append({"id": c["id"], "q": c["q"], "attendu": c["attendu"], "obtenu": got[:5], "nb": len(got), "top1": ok1, "top3": ok3})
    return {"top1": top1, "top3": top3, "positifs": n_pos, "honnetes": honest, "negatifs": n_neg, "faux_positifs": fp,
            "global": top1 + honest, "total": len(cases), "detail": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json")
    ap.add_argument("--jeu", default=str(SET), help="jeu d'intentions (défaut : %(default)s)")
    a = ap.parse_args(argv)
    cases = json.loads(Path(a.jeu).read_text())["intentions"]
    services, rejected = portal.load()
    if rejected:
        print("registre : rejets", rejected)
    from fygo.config import Config
    # états : réglages lus dans fygo.toml (fonctions désactivées) ; sondes réseau et systemd neutralisées (mesure reproductible)
    portal._units, portal._http, portal._version = (lambda n: {}), (lambda u: (False, "non sondé")), (lambda u: None)
    STATES.update(portal.probe(services, "eval", cfg=Config()))
    res = {"avant": score(legacy, cases, services)}
    if hasattr(portal, "search"):
        res["apres"] = score(after, cases, services)
    print(f"{len(cases)} intentions, {len(services)} services")
    for k, r in res.items():
        print(f"\n== {k} : top-1 {r['top1']}/{r['positifs']} · top-3 {r['top3']}/{r['positifs']} · « aucun service » juste "
              f"{r['honnetes']}/{r['negatifs']} · faux positifs {r['faux_positifs']} · global {r['global']}/{r['total']}")
        for d in r["detail"]:
            mark = "ok " if d["top1"] else "ÉCHEC"
            print(f"  {mark} {d['id']} « {d['q']} » → {', '.join(d['obtenu'][:3]) or '(aucun)'}"
                  f"{' (+' + str(d['nb'] - 3) + ')' if d['nb'] > 3 else ''} · attendu {', '.join(d['attendu']) or 'aucun'}")
    if a.json:
        Path(a.json).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
