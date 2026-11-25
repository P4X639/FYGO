"""API de consultation de la surveillance (V0.18) — LECTURE SEULE : var/surveillance.db ouverte en mode=ro.

Aucune requête ne déclenche de collecte, de réparation ni d'appel au modèle. Les vues renvoient l'état enregistré par le
dernier passage du collecteur, avec son ancienneté : si le collecteur ne tourne plus, la page le dit (« données
périmées ») au lieu d'afficher un état vert figé.
"""
from __future__ import annotations

import csv
import io
import json
import statistics
import time

from .redact import redact, redact_obj
from .store import SurvDB

ORDER = {"critique": 3, "avertissement": 2, "information": 1, "ok": 0, "inconnu": -1}
SECTIONS = {"services": ("services", "minuteurs"), "ressources": ("ressources",), "modeles": ("modeles",), "rag": ("rag",),
            "observatoire": ("observatoire", "minuteurs"), "missions": ("missions",), "securite": ("securite", "sauvegardes")}
PERIODES = {"24h": 86400, "7j": 7 * 86400, "30j": 30 * 86400}
# V0.19 — nature de l'information affichée : « réelle » = mesurée directement à ce passage ; « déduite » = inférée (journaux,
# compteurs historiques, dernier fichier d'évaluation, horloge) ; « ancienne » = contrôle non rafraîchi depuis plus de 3
# passages ; « indisponible » = état inconnu ou valeur absente (jamais 0).
DEDUITES = ("modele:", "horloge:", "mission", "rag:eval:", "llm:")
DEDUITE_SUFFIXES = (":redemarrages",)
# contrôle → mesure historisée correspondante (lien « historique ») ; seulement si la mesure existe dans la base
METRIQUE = {"ressources:disque": "ressources.disque_libre_gio", "ressources:ram": "ressources.ram_disponible_gio",
            "ressources:swap": "ressources.swap_utilise_gio", "ressources:temp_cpu_c": "ressources.temp_cpu_c",
            "ressources:temp_gpu_c": "ressources.temp_gpu_c", "ressources:vram": "ressources.gpu_vram_utilisee_gio",
            "llm:erreurs": "llm.erreurs_1h", "securite:refus": "securite.refus_1h", "sauvegarde:quotidienne": "sauvegarde.age_h"}
RECURRENT_7J = 3                                     # incidents sur le même contrôle en 7 jours → « récurrent »


def metric_of(controle: str) -> str | None:
    if controle in METRIQUE:
        return METRIQUE[controle]
    parts = controle.split(":")
    if parts[0] == "service" and len(parts) == 3:
        return {"api": f"service.{parts[1]}.latence_s", "redemarrages": f"service.{parts[1]}.redemarrages"}.get(parts[2])
    if parts[0] == "rag" and parts[1] == "eval" and len(parts) == 3:
        return "rag.eval." + parts[2].removesuffix(".json")
    if parts[0] == "observatoire" and len(parts) == 3 and parts[2] == "fraicheur":
        return f"observatoire.{parts[1]}.enregistrements"
    return None


def _loads(v):
    try:
        return json.loads(v) if v else None
    except ValueError:
        return None


class View:
    def __init__(self, db: SurvDB, interval_s: int = 300, clock=time.time):
        self.db, self.interval, self.clock = db, interval_s, clock

    def state(self, key):
        r = self.db.one("SELECT valeur FROM etat WHERE cle=?", (key,))
        return _loads(r["valeur"]) if r else None

    def freshness(self) -> dict:
        last = self.db.one("SELECT ts, duree_s, cpu_s, rss_kio, ecritures FROM runs ORDER BY id DESC LIMIT 1")
        now = self.clock()
        if not last:
            return {"dernier_passage": None, "anciennete_s": None, "perimee": True, "etat": "aucune mesure : collecteur jamais exécuté"}
        age = now - last["ts"]
        stale = age > 3 * self.interval
        return {"dernier_passage": last["ts"], "anciennete_s": round(age), "perimee": stale, "dernier": last,
                "etat": f"données périmées : dernier passage il y a {round(age / 60)} min (collecteur arrêté ?)" if stale else "à jour"}

    def controls(self, categories=None) -> list[dict]:
        rows = self.db.rows("SELECT * FROM controles ORDER BY categorie, controle")
        rows = [r for r in rows if not categories or r["categorie"] in categories]
        now = self.clock()
        known = set(self.metrics())
        rec = self.recurrences()
        for r in rows:
            r["nature"], r["nature_detail"] = self.nature(r, now)
            m = metric_of(r["controle"])
            r["metrique"] = m if m in known else None
            r["incidents_7j"] = rec.get(r["controle"], 0)
            r["recurrent"] = r["incidents_7j"] >= RECURRENT_7J
        return rows

    def nature(self, c: dict, now: float) -> tuple[str, str]:
        if c.get("etat") == "inconnu" or c.get("valeur") in (None, ""):
            return "indisponible", "aucune valeur mesurée à ce passage (jamais comptée comme 0)"
        if c.get("ts") and now - c["ts"] > 3 * self.interval:
            return "ancienne", f"non rafraîchie depuis {round((now - c['ts']) / 60)} min"
        k = c["controle"]
        if k.startswith(DEDUITES) or k.endswith(DEDUITE_SUFFIXES):
            return "déduite", "inférée des journaux, de compteurs ou du dernier résultat enregistré"
        return "réelle", "mesurée directement au dernier passage"

    def recurrences(self, days: float = 7) -> dict:
        return {r["controle"]: r["n"] for r in self.db.rows("SELECT controle, COUNT(*) AS n FROM incidents WHERE ouvert >= ? GROUP BY controle",
                                                              (self.clock() - days * 86400,))}

    def false_positives(self, days: float = 7) -> list[dict]:
        """Faux positifs probables : contrôle récurrent (≥ 3 incidents en 7 j) ou incidents tous clos en moins de 4 passages."""
        rows = self.db.rows("SELECT controle, niveau, ouvert, resolu, etat FROM incidents WHERE ouvert >= ? ORDER BY ouvert",
                            (self.clock() - days * 86400,))
        per = {}
        for r in rows:
            per.setdefault(r["controle"], []).append(r)
        out = []
        for k, v in per.items():
            short = [x for x in v if x["resolu"] and x["resolu"] - x["ouvert"] < 4 * self.interval]
            if len(v) >= RECURRENT_7J or (short and len(short) == len(v)):
                out.append({"controle": k, "incidents": len(v), "courts": len(short),
                            "motif": "récurrent" if len(v) >= RECURRENT_7J else "incidents tous clos en moins de 4 passages",
                            "durees_min": [round(((x["resolu"] or self.clock()) - x["ouvert"]) / 60) for x in v]})
        return out

    def incidents(self, etat: str | None = None, limit: int = 100, categories=None) -> list[dict]:
        rec = self.recurrences()
        q, a = "SELECT * FROM incidents", []
        if etat in ("ouvert", "résolu"):
            q += " WHERE etat=?"
            a.append(etat)
        rows = self.db.rows(q + " ORDER BY (etat='ouvert') DESC, derniere DESC LIMIT ?", (*a, min(max(limit, 1), 500)))
        now = self.clock()
        out = []
        for r in rows:
            if categories and r["categorie"] not in categories:
                continue
            r["contexte"] = _loads(r["contexte"])
            r["duree_s"] = round((r["resolu"] or now) - r["ouvert"])
            r["incidents_7j"] = rec.get(r["controle"], 0)
            r["recurrent"] = r["incidents_7j"] >= RECURRENT_7J
            out.append(r)
        return out

    # ------------------------------------------------------------------------------------------------ vue générale
    def overview(self) -> dict:
        fr = self.freshness()
        ctl = self.controls()
        inc = self.incidents("ouvert")
        worst = max((ORDER[i["niveau"]] for i in inc), default=0)
        # V0.20 (résilience) : une ABSENCE de données n'est jamais un état sain. Passage récent mais contrôles absents, ou
        # majoritairement non mesurés / non rafraîchis (section du collecteur en échec, bus systemd injoignable au démarrage…)
        # → « inconnu », sauf incident critique ouvert, qui reste affiché comme tel.
        measured = sum(1 for c in ctl if c["nature"] in ("réelle", "déduite"))
        motif = ""
        if fr["perimee"]:
            glob, motif = "inconnu", fr["etat"]
        elif not ctl or measured * 2 < len(ctl):
            glob = "critique" if worst == 3 else "inconnu"
            motif = (f"couverture insuffisante : {measured} contrôle(s) mesuré(s) au dernier passage sur {len(ctl)}"
                     if ctl else "aucun contrôle enregistré")
        else:
            glob = {3: "critique", 2: "avertissement"}.get(worst, "ok")
        svc = self.state("vue:services") or {}
        up = [u for u, r in (svc.get("services") or {}).items() if (r.get("systemd") or "").startswith("active") and r.get("http") == 200]
        down = [u for u in (svc.get("services") or {}) if u not in up]
        anomalies = sorted([c for c in ctl if c["etat"] in ("avertissement", "critique")], key=lambda c: -c["ts"])[:15]
        res_crit = [c for c in ctl if c["categorie"] == "ressources" and c["etat"] in ("avertissement", "critique")]
        coll = [c for c in ctl if (c["controle"].startswith("minuteur:") or c["controle"] == "observatoire:derniere_collecte")
                and c["etat"] in ("avertissement", "critique")]
        runs = self.db.rows("SELECT ts, duree_s, cpu_s, rss_kio, ecritures, anomalies FROM runs ORDER BY id DESC LIMIT 12")
        return {"etat_global": glob, "motif_etat": motif, "fraicheur": fr, "services_actifs": up, "services_indisponibles": down,
                "incidents_ouverts": inc, "dernieres_anomalies": anomalies, "ressources_critiques": res_crit,
                "collectes_en_echec": coll, "version": self.state("vue:version"),
                "ressources": (self.state("vue:ressources") or {}).get("mesures"),
                "controles": {"total": len(ctl), **{k: sum(1 for c in ctl if c["etat"] == k) for k in ORDER}},
                "collecteur": {"derniers_passages": runs, "cout_moyen": _avg_cost(runs)},
                "natures": {k: sum(1 for c in ctl if c["nature"] == k) for k in ("réelle", "déduite", "ancienne", "indisponible")},
                "recurrents": [c for c in ctl if c["recurrent"]], "faux_positifs_probables": self.false_positives(),
                "deploiements": self.db.rows("SELECT ts, type, service, detail FROM deploiements ORDER BY ts DESC LIMIT 10")}

    def section(self, name: str) -> dict:
        cats = SECTIONS[name]
        vue = {"services": {"services": self.state("vue:services"), "minuteurs": self.state("vue:minuteurs")},
               "observatoire": {**(self.state("vue:observatoire") or {}),
                                "minuteur": (self.state("vue:minuteurs") or {}).get("fygo-observatoire")}}.get(name) or self.state("vue:" + name)
        ctl = self.controls(cats)
        if name == "observatoire":
            ctl = [c for c in ctl if c["categorie"] == "observatoire" or c["controle"] == "minuteur:fygo-observatoire"]
        if name == "services":
            ev = self.db.rows("SELECT service, COUNT(*) AS groupes, SUM(occurrences) AS occurrences, MAX(derniere) AS derniere FROM evenements "
                              "WHERE gravite != 'information' AND derniere >= ? GROUP BY service", (self.clock() - 86400,))
            vue = {**vue, "erreurs_24h": {r["service"]: r for r in ev}}
        return {"section": name, "fraicheur": self.freshness(), "vue": vue, "controles": ctl,
                "incidents": self.incidents(None, 50, cats)}

    # ------------------------------------------------------------------------------------------------ journal unifié
    def events(self, q: str = "", service: str = "", gravite: str = "", periode: str = "24h", limit: int = 200) -> dict:
        now = self.clock()
        since = now - PERIODES.get(periode, 86400)
        sql, a = "SELECT * FROM evenements WHERE derniere >= ?", [since]
        if service:
            sql += " AND service = ?"
            a.append(service[:60])
        if gravite in ("information", "avertissement", "critique"):
            sql += " AND gravite = ?"
            a.append(gravite)
        if q:
            sql += " AND message LIKE ? ESCAPE '\\'"
            a.append("%" + q[:100].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        rows = self.db.rows(sql + " ORDER BY derniere DESC LIMIT ?", (*a, min(max(limit, 1), 1000)))
        dep = self.db.rows("SELECT ts, type, service, detail FROM deploiements WHERE ts >= ?", (since - 900,))
        for r in rows:
            r["statut"] = "actif" if now - r["derniere"] < 3600 else "ancien"
            r["correlation"] = [d for d in dep if abs(d["ts"] - r["premiere"]) <= 600 and (d["service"] in (r["service"], "main"))]
        services = [x["service"] for x in self.db.rows("SELECT DISTINCT service FROM evenements ORDER BY service")]
        return {"periode": periode, "total": len(rows), "evenements": rows, "services": services,
                "note": "erreurs identiques regroupées (empreinte) ; `ref` indique comment retrouver le journal source"}

    # ------------------------------------------------------------------------------------------------ historique
    def metrics(self) -> list[str]:
        return [r["metrique"] for r in self.db.rows("SELECT DISTINCT metrique FROM mesures UNION SELECT DISTINCT metrique FROM mesures_h "
                                                    "ORDER BY 1")]

    def history(self, metric: str, periode: str = "24h") -> dict:
        now = self.clock()
        span = PERIODES.get(periode, 86400)
        since = now - span
        if periode == "24h":
            pts = [(r["ts"], r["valeur"]) for r in self.db.rows("SELECT ts, valeur FROM mesures WHERE metrique=? AND ts >= ? ORDER BY ts",
                                                                 (metric, since))]
            step = self.interval
        else:
            rows = self.db.rows("SELECT heure, moy, mini, maxi FROM mesures_h WHERE metrique=? AND heure >= ? ORDER BY heure",
                                (metric, int(since // 3600)))
            pts = [(r["heure"] * 3600 + 1800, r["moy"]) for r in rows]
            step = 3600
            if not pts:                                   # agrégats pas encore calculés : mesures brutes ramenées à l'heure
                raw = self.db.rows("SELECT CAST(ts/3600 AS INTEGER) AS h, AVG(valeur) AS v FROM mesures WHERE metrique=? AND ts >= ? "
                                   "GROUP BY h ORDER BY h", (metric, since))
                pts = [(r["h"] * 3600 + 1800, r["v"]) for r in raw]
        gaps, series = [], []
        prev = None
        for t, v in pts:
            if prev is not None and t - prev > 2.5 * step:
                gaps.append({"debut": prev, "fin": t, "duree_s": round(t - prev)})
                series.append([prev + step, None])                # rupture explicite : jamais une valeur 0 inventée
            series.append([t, v])
            prev = t
        if pts and now - pts[-1][0] > 2.5 * step:
            gaps.append({"debut": pts[-1][0], "fin": now, "duree_s": round(now - pts[-1][0]), "en_cours": True})
        if not pts:
            gaps.append({"debut": since, "fin": now, "duree_s": span, "en_cours": True})
        vals = [v for _, v in pts]
        stats = None
        anomalie = None
        if vals:
            med = statistics.median(vals)
            mad = statistics.median([abs(v - med) for v in vals]) if len(vals) > 2 else 0
            stats = {"n": len(vals), "min": min(vals), "max": max(vals), "mediane": round(med, 3), "derniere": vals[-1]}
            if len(vals) >= 12 and mad > 0 and abs(vals[-1] - med) / (1.4826 * mad) > 4:
                anomalie = {"valeur": vals[-1], "mediane": round(med, 3), "ecart_robuste": round(abs(vals[-1] - med) / (1.4826 * mad), 1),
                            "regle": "dernière valeur à plus de 4 écarts robustes (MAD) de la médiane de la période"}
        deps = self.db.rows("SELECT ts, type, service, detail FROM deploiements WHERE ts >= ? AND type IN ('déploiement','dépôt','redémarrage') "
                            "ORDER BY ts", (since,))
        compare = []
        for d in deps[-5:]:
            before = [v for t, v in pts if d["ts"] - 6 * 3600 <= t < d["ts"]]
            after = [v for t, v in pts if d["ts"] < t <= d["ts"] + 6 * 3600]
            compare.append({**d, "moyenne_avant_6h": round(sum(before) / len(before), 3) if before else None,
                            "moyenne_apres_6h": round(sum(after) / len(after), 3) if after else None,
                            "mesures_avant": len(before), "mesures_apres": len(after)})
        return {"metrique": metric, "periode": periode, "pas_s": step, "points": series, "periodes_sans_mesure": gaps,
                "statistiques": stats, "anomalie": anomalie, "avant_apres_deploiement": compare,
                "note": "une période sans mesure est une rupture de la courbe, jamais une valeur nulle"}

    # ------------------------------------------------------------------------------------------------ export expurgé
    def export(self, kind: str, fmt: str, periode: str = "7j") -> tuple[str, str]:
        if kind == "incidents":
            rows = self.incidents(None, 500)
            for r in rows:
                r["contexte"] = json.dumps(r["contexte"], ensure_ascii=False) if fmt == "csv" else r["contexte"]
        else:
            rows = self.events(periode=periode, limit=1000)["evenements"]
            for r in rows:
                r.pop("correlation", None)
        rows = redact_obj(rows, 2000)
        if fmt == "json":
            return "application/json", json.dumps({"type": kind, "exporte": self.clock(), "expurge": True, "lignes": rows}, ensure_ascii=False,
                                                  default=str, indent=1)
        buf = io.StringIO()
        if rows:
            w = csv.DictWriter(buf, fieldnames=list(rows[0]), extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: _csv_safe(v) for k, v in r.items()})
        return "text/csv", buf.getvalue()


def _csv_safe(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s           # pas de formule exécutée à l'ouverture dans un tableur


def _avg_cost(runs):
    if not runs:
        return None
    k = lambda f: round(sum(r[f] or 0 for r in runs) / len(runs), 3)          # noqa: E731
    return {"duree_s": k("duree_s"), "cpu_s": k("cpu_s"), "rss_kio": max(r["rss_kio"] or 0 for r in runs), "ecritures": k("ecritures"),
            "passages": len(runs)}


def efficiency_report(root=None) -> dict:
    """Bilan d'efficacité des chantiers (mission 12 h, V0.19) : fichier versionné docs/V019-EFFICACITE.json, rédigé à partir
    de mesures réelles ; chaque valeur porte sa nature (« mesuré », « estimé », « indisponible »). Absent → dit tel quel."""
    from pathlib import Path
    base = Path(root) if root else Path(__file__).resolve().parents[2]
    files = sorted(base.glob("docs/V0*-EFFICACITE.json"))
    if not files:
        return {"disponible": False, "message": "aucun bilan d'efficacité publié dans docs/"}
    try:
        d = json.loads(files[-1].read_text())
    except ValueError as e:
        return {"disponible": False, "message": f"bilan illisible : {e}"}
    return {"disponible": True, "fichier": str(files[-1].relative_to(base)), **redact_obj(d)}


def handle_get(cfg, path: str, q: dict) -> tuple:
    """Routes /api/surveillance/* (GET seulement). Renvoie (code, corps[, type, en-têtes])."""
    from .collector import settings
    s = settings(cfg.get)
    p = cfg.get("surveillance.base") or str(cfg.data_dir / "surveillance.db")
    try:
        v = View(SurvDB(p, readonly=True), s["intervalle_s"])
    except FileNotFoundError:
        return 200, {"etat_global": "inconnu", "fraicheur": {"perimee": True, "etat": "aucune mesure : collecteur jamais exécuté "
                                                                                       "(python3 -m fygo surveillance collecte)"}}
    arg = lambda k, d="": (q.get(k, [d])[0] or d)[:200]                                   # noqa: E731
    sub = path.removeprefix("/api/surveillance/").strip("/")
    if sub in ("", "vue"):
        return 200, v.overview()
    if sub in SECTIONS:
        return 200, v.section(sub)
    if sub == "evenements":
        lim = arg("limite", "200")
        return 200, v.events(arg("q"), arg("service"), arg("gravite"), arg("periode", "24h"), int(lim) if lim.isdigit() else 200)
    if sub == "incidents":
        return 200, v.incidents(arg("etat") or None, 200)
    if sub == "faux-positifs":
        return 200, v.false_positives(float(arg("jours", "7")) if arg("jours", "7").replace(".", "", 1).isdigit() else 7)
    if sub == "efficacite":
        return 200, efficiency_report()
    if sub == "metriques":
        return 200, v.metrics()
    if sub == "historique":
        m = arg("metrique")
        if not m:
            return 400, {"error": "paramètre « metrique » requis"}
        per = arg("periode", "24h")
        if per not in PERIODES:
            return 400, {"error": "période : 24h, 7j ou 30j"}
        return 200, v.history(m, per)
    if sub == "export":
        kind, fmt = arg("type", "evenements"), arg("format", "json")
        if kind not in ("evenements", "incidents") or fmt not in ("json", "csv"):
            return 400, {"error": "type : evenements|incidents ; format : json|csv"}
        ctype, body = v.export(kind, fmt, arg("periode", "7j"))
        return 200, body, ctype, {"Content-Disposition": f'attachment; filename="fygo-surveillance-{kind}.{fmt}"'}
    return 404, {"error": "introuvable"}


__all__ = ["View", "handle_get", "redact"]
