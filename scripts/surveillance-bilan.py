#!/usr/bin/env python3
"""Bilan d'observation de la surveillance (V0.18) — LECTURE SEULE de var/surveillance.db, sans LLM ni Claude.

Contenu : passages du collecteur (attendus, réalisés, manquants, échecs systemd), incidents (ouverts, résolus, durées,
contrôles instables = faux positifs probables), anomalies et événements regroupés, ressources (min, médiane, p95, max) et
coût du collecteur, rétention et taille de la base, propositions de seuils fondées sur les valeurs observées.

  python3 scripts/surveillance-bilan.py [--heures 24] [--depuis TIMESTAMP] [--ecrire]
--ecrire : enregistre aussi le bilan dans var/reports/surveillance-bilan-AAAAMMJJ-HHMM.md (seule écriture).
"""
import argparse
import json
import sqlite3
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def q(p, vals):
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(round(p * (len(v) - 1))))]


def f(x, nd=2):
    return "—" if x is None else f"{x:.{nd}f}".replace(".", ",")


def d(ts):
    return time.strftime("%d/%m %H:%M", time.localtime(ts)) if ts else "—"


def trous(runs, since, now, iv):
    """V0.20 : écarts > 1,5 intervalle entre passages, Y COMPRIS les bords (début de période → premier passage, dernier
    passage → maintenant) ; une période sans aucun passage est un seul trou couvrant toute la période."""
    ts = [r["ts"] for r in runs]
    if not ts:
        return [(since, now)]
    bornes = [since] + ts + [now]
    return [(bornes[i - 1], bornes[i]) for i in range(1, len(bornes)) if bornes[i] - bornes[i - 1] > 1.5 * iv]


def demarrages():
    """Démarrages de la machine connus du journal : [(premier, dernier)] en secondes, du plus ancien au plus récent."""
    try:
        out = subprocess.run(["journalctl", "--list-boots", "-o", "json", "--no-pager"], capture_output=True, text=True,
                             timeout=10).stdout
        return [(b["first_entry"] / 1e6, b["last_entry"] / 1e6) for b in json.loads(out or "[]")]
    except Exception:
        return []


def nature_trou(a, b, boots, premier=None):
    """Interruption volontaire ou incident : un trou qui contient la fin d'un démarrage et le début du suivant est un
    arrêt de la machine (attendu, pas un incident) ; sinon le collecteur s'est arrêté machine allumée (à examiner)."""
    if premier is not None and b <= premier + 1:
        return "surveillance pas encore en service (avant son tout premier passage)"
    for (f0, l0), (f1, _l1) in zip(boots, boots[1:]):
        if l0 < f1 and a <= f1 + 600 and b >= l0 - 600:
            return f"machine arrêtée du {d(l0)} au {d(f1)} (interruption attendue, pas un incident)"
    if boots and not any(f <= a <= l + 600 for f, l in boots):
        return "nature inconnue (journal des démarrages incomplet)"
    return "**collecteur interrompu machine allumée — à examiner**"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--heures", type=float, default=24)
    ap.add_argument("--depuis", type=float)
    ap.add_argument("--ecrire", action="store_true")
    a = ap.parse_args()
    from fygo.config import Config
    from fygo.surveillance import db_path
    from fygo.surveillance.collector import settings
    cfg = Config()
    s = settings(cfg.get)
    path = db_path(cfg)
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    now = time.time()
    since = a.depuis or now - a.heures * 3600
    iv = s["intervalle_s"]
    L = [f"# Bilan de la surveillance — {d(since)} → {d(now)} ({round((now - since) / 3600, 1)} h)", "",
         "Lecture seule de `var/surveillance.db`. Aucune réparation, aucune notification.", ""]

    # --- passages
    runs = [dict(r) for r in c.execute("SELECT * FROM runs WHERE ts >= ? ORDER BY ts", (since,))]
    first = runs[0]["ts"] if runs else None
    expected = int((now - (max(since, first) if first else since)) // iv) + (1 if first else 0)
    gaps = trous(runs, since, now, iv)
    missing = sum(max(0, int((b - a_) // iv) - 1) for a_, b in gaps) if gaps else 0
    boots = demarrages()
    premier = c.execute("SELECT MIN(ts) FROM runs").fetchone()[0]
    couverture = 1 - sum(b - a_ for a_, b in gaps) / max(1.0, now - since)
    sd = subprocess.run(["systemctl", "--user", "show", "fygo-surveillance.service", "-p", "Result,NRestarts,ExecMainStatus"],
                        capture_output=True, text=True).stdout.strip().replace("\n", ", ")
    failed = subprocess.run(["journalctl", "--user", "-u", "fygo-surveillance", "--since", f"@{int(since)}", "--no-pager", "-q",
                             "--grep", "Failed with result|status=[1-9]"], capture_output=True, text=True).stdout.strip().splitlines()
    L += ["## 1. Passages du collecteur", "",
          f"- Passages enregistrés : **{len(runs)}** ; attendus depuis le premier ≈ {expected} (un toutes les {iv // 60} min).",
          f"- Interruptions (écart > {1.5 * iv / 60:.1f} min, bords de la période compris) : **{len(gaps)}**, soit ≈ {missing} "
          f"passage(s) manquant(s) ; couverture de la période : **{round(100 * couverture)} %**."]
    for a_, b in gaps[:20]:
        L.append(f"  - {d(a_)} → {d(b)} ({round((b - a_) / 60)} min) — {nature_trou(a_, b, boots, premier)}")
    if couverture < 0.9:
        L.append(f"- **Période insuffisamment couverte ({round(100 * couverture)} %)** : l'absence d'incident ou de mesure sur les "
                 "parties non couvertes ne signifie PAS que le système était sain ; aucune conclusion sur ces parties.")
    L += [f"- Échecs systemd dans la période : {len(failed)} ; état actuel du service : {sd or 'inconnu'}.",
          f"- Horloge : {sum(1 for r in runs if r['note'] and 'horloge' in r['note'])} note(s) ; voir le contrôle `horloge:recul`.", ""]
    if runs:
        k = lambda key: [r[key] for r in runs if r[key] is not None]           # noqa: E731
        L += ["## 2. Coût du collecteur", "",
              "| Mesure | médiane | p95 | max |", "|---|---|---|---|",
              f"| durée (s) | {f(statistics.median(k('duree_s')), 3)} | {f(q(.95, k('duree_s')), 3)} | {f(max(k('duree_s')), 3)} |",
              f"| CPU (s) | {f(statistics.median(k('cpu_s')), 3)} | {f(q(.95, k('cpu_s')), 3)} | {f(max(k('cpu_s')), 3)} |",
              f"| mémoire max (Mio) | {f(statistics.median(k('rss_kio')) / 1024, 1)} | {f(q(.95, k('rss_kio')) / 1024, 1)} | {f(max(k('rss_kio')) / 1024, 1)} |",
              f"| lignes écrites | {f(statistics.median(k('ecritures')), 0)} | {f(q(.95, k('ecritures')), 0)} | {f(max(k('ecritures')), 0)} |",
              "", f"CPU cumulé sur la période : {f(sum(k('cpu_s')), 1)} s.", ""]

    # --- incidents
    inc = [dict(r) for r in c.execute("SELECT * FROM incidents WHERE derniere >= ? OR etat='ouvert' ORDER BY ouvert", (since,))]
    per = {}
    for i in inc:
        per.setdefault(i["controle"], []).append(i)
    L += ["## 3. Incidents", "", f"- {len(inc)} incident(s) : {sum(i['etat'] == 'ouvert' for i in inc)} ouvert(s), "
          f"{sum(i['etat'] == 'résolu' for i in inc)} résolu(s) ; critiques : {sum(i['niveau'] == 'critique' for i in inc)}.", ""]
    if inc:
        L += ["| N° | niveau | état | contrôle | ouvert | durée | occurrences | titre |", "|---|---|---|---|---|---|---|---|"]
        for i in inc[-40:]:
            dur = ((i["resolu"] or now) - i["ouvert"]) / 60
            L.append(f"| {i['id']} | {i['niveau']} | {i['etat']} | `{i['controle']}` | {d(i['ouvert'])} | {round(dur)} min | "
                     f"{i['occurrences']} | {i['titre'][:90]} |")
        L.append("")
    flaky = {k: v for k, v in per.items() if len(v) >= 3 or all(((x["resolu"] or now) - x["ouvert"]) < 2 * iv * 2 for x in v)}
    L += ["**Faux positifs probables** (≥ 3 incidents sur le même contrôle, ou incidents tous clos en moins de 20 min) :", ""]
    L += [f"- `{k}` : {len(v)} incident(s), durées {', '.join(str(round(((x['resolu'] or now) - x['ouvert']) / 60)) + ' min' for x in v)}"
          for k, v in flaky.items()] or ["- aucun"]
    L.append("")

    # --- anomalies actuelles et événements
    ctl = [dict(r) for r in c.execute("SELECT * FROM controles WHERE etat NOT IN ('ok') ORDER BY etat DESC, controle")]
    L += ["## 4. Contrôles non normaux au moment du bilan", ""]
    L += [f"- [{x['etat']}] `{x['controle']}` : {x['detail']} (depuis {d(x['depuis'])})" for x in ctl] or ["- aucun"]
    ev = [dict(r) for r in c.execute("SELECT service, gravite, message, occurrences, premiere, derniere FROM evenements WHERE derniere >= ? "
                                     "ORDER BY (gravite='critique') DESC, (gravite='avertissement') DESC, occurrences DESC LIMIT 25", (since,))]
    L += ["", "## 5. Événements regroupés (journal unifié, 25 premiers)", ""]
    L += [f"- [{e['gravite']}] {e['service']} × {e['occurrences']} ({d(e['premiere'])} → {d(e['derniere'])}) : {e['message'][:140]}"
          for e in ev] or ["- aucun"]

    # --- ressources et propositions de seuils
    S = s["seuils"]
    def series(m):
        return [r[0] for r in c.execute("SELECT valeur FROM mesures WHERE metrique=? AND ts >= ?", (m, since))]
    L += ["", "## 6. Ressources observées", "", "| Mesure | n | min | médiane | p95 | max |", "|---|---|---|---|---|---|"]
    mets = [r[0] for r in c.execute("SELECT DISTINCT metrique FROM mesures WHERE ts >= ? ORDER BY 1", (since,))]
    for m in mets:
        if m.startswith(("ressources.", "service.")) and not m.endswith("redemarrages"):
            v = series(m)
            L.append(f"| {m} | {len(v)} | {f(min(v))} | {f(statistics.median(v))} | {f(q(.95, v))} | {f(max(v))} |")
    sugg = []
    lat = {m: series(m) for m in mets if m.endswith(".latence_s")}
    for m, v in lat.items():
        p99 = q(.99, v)
        if p99 is not None and p99 > 0.7 * S["http_lent_s"]:
            sugg.append(f"`{m}` : p99 {f(p99)} s proche du seuil « lent » ({S['http_lent_s']} s) — seuil propre à ce service à envisager.")
        elif p99 is not None and len(v) >= 50:
            # V0.19 : ne proposer un seuil propre au service que s'il est nettement plus bas (≤ 60 % du seuil commun),
            # arrondi à 0,5 s, et seulement avec assez de mesures (≥ 50) ; sinon aucune proposition
            prop = max(0.5, round(5 * p99 * 2) / 2)
            if prop <= 0.6 * S["http_lent_s"]:
                sugg.append(f"`{m}` : p99 {f(p99, 3)} s sur {len(v)} mesures, seuil commun {S['http_lent_s']} s — un seuil propre de "
                            f"{f(prop, 1)} s (5 × p99) détecterait plus tôt une dégradation.")
    for m, lim, sens, lab in (("ressources.ram_disponible_gio", S["ram_dispo_avert_gio"], "min", "RAM disponible"),
                              ("ressources.swap_utilise_gio", S["swap_avert_gio"], "max", "swap"),
                              ("ressources.temp_cpu_c", S["temp_avert_c"], "max", "température CPU"),
                              ("ressources.temp_gpu_c", S["temp_avert_c"], "max", "température GPU"),
                              ("ressources.disque_libre_gio", S["disque_libre_avert_gio"], "min", "disque libre")):
        v = series(m)
        if not v:
            sugg.append(f"{lab} : aucune mesure sur la période — " + ("aucun passage du collecteur (période non couverte), "
                        "aucune conclusion possible." if not runs else "capteur absent ou en échec ?"))
            continue
        x = min(v) if sens == "min" else max(v)
        crossed = sum(1 for y in v if (y < lim if sens == "min" else y > lim))
        if crossed:
            sugg.append(f"{lab} : seuil {lim} franchi {crossed} fois (extrême {f(x)}) — vérifier s'il s'agit d'une vraie alerte.")
        else:
            sugg.append(f"{lab} : extrême observé {f(x)} pour un seuil de {lim} — {'marge confortable' if abs(x - lim) > 0.25 * lim else 'marge faible'}.")
    for k, v in flaky.items():
        sugg.append(f"`{k}` instable : relever le seuil ou les confirmations (`[surveillance.confirmations]`) après analyse.")
    L += ["", "## 7. Propositions de seuils (à valider, rien n'est modifié)", ""] + [f"- {x}" for x in sugg] + [""]

    # --- rétention et taille
    size = sum(p.stat().st_size for p in path.parent.glob(path.name + "*"))
    old = c.execute("SELECT MIN(ts) FROM mesures").fetchone()[0]
    L += ["## 8. Rétention et stockage", "",
          f"- Base : {f(size / 2**20, 2)} Mio (plafond {s['retention']['taille_max_mio']} Mio) ; mesures brutes : "
          f"{c.execute('SELECT COUNT(*) FROM mesures').fetchone()[0]} (la plus ancienne : {d(old)}) ; agrégats horaires : "
          f"{c.execute('SELECT COUNT(*) FROM mesures_h').fetchone()[0]} ; événements : {c.execute('SELECT COUNT(*) FROM evenements').fetchone()[0]}.",
          f"- Rétention : brutes {s['retention']['mesures_j']} j, horaires {s['retention']['agregats_j']} j, événements "
          f"{s['retention']['evenements_j']} j, incidents résolus {s['retention']['incidents_j']} j ; purge au plus une fois par heure.",
          f"- Permissions de la base : {oct(path.stat().st_mode & 0o777)}.", ""]
    out = "\n".join(L)
    print(out)
    if a.ecrire:
        rep = cfg.data_dir / "reports"
        rep.mkdir(parents=True, exist_ok=True)
        f_ = rep / time.strftime("surveillance-bilan-%Y%m%d-%H%M.md")
        f_.write_text(out)
        print(f"\n→ {f_}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
