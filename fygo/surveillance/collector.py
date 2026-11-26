"""Collecteur de la surveillance (V0.18) : un passage = lire, mesurer, contrôler, regrouper, corréler, puis s'arrêter.

Conçu pour une unité systemd « oneshot » (deploy/fygo-surveillance.timer, toutes les 5 min, NON installée sans accord du
propriétaire) ou un appel manuel : `python3 -m fygo surveillance collecte`. Aucun LLM, aucun appel Claude, aucune API
payante, aucun réseau hors boucle locale, aucun chargement de modèle, aucune réparation : la production n'est jamais
modifiée. Seule écriture : var/surveillance.db.

Niveaux : « information » (journal unifié seulement), « avertissement » et « critique » (contrôles pouvant ouvrir un
incident). Un contrôle dont la mesure est indisponible est « inconnu » : il n'ouvre ni ne clôt d'incident, et la valeur
absente n'est jamais remplacée par 0.
Anti-doublons : un seul incident ouvert par contrôle ; ouverture après N passages anormaux consécutifs (2 pour un
avertissement, 1 pour un critique), clôture après 2 passages normaux consécutifs (réglable).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import statistics
import time
from pathlib import Path
from types import SimpleNamespace

from . import probes
from .redact import redact
from .store import RETENTION, SurvDB

NIVEAUX = ("ok", "information", "avertissement", "critique")
GRAVE = ("avertissement", "critique")
SERVICES = {"fygo-llm": "http://127.0.0.1:8080/health", "fygo-ui": "http://127.0.0.1:8090/api/version",
            "fygo-chat-adapter": "http://127.0.0.1:8091/health", "fygo-chat": "http://127.0.0.1:8092/health",
            "fygo-search": "http://127.0.0.1:8888/healthz"}
MINUTEURS = {"fygo-backup": 26, "fygo-intel-collect": 26, "fygo-intel-synthesis": 26, "fygo-observatoire": 26,
             "fygo-surveillance": 0.25}                                   # âge maximal du dernier déclenchement, en heures
SEUILS = {"http_lent_s": 2.0, "http_delai_s": 5.0, "ram_dispo_avert_gio": 4.0, "ram_dispo_crit_gio": 2.0,
          "swap_avert_gio": 8.0, "disque_libre_avert_gio": 50.0, "disque_libre_crit_gio": 15.0, "temp_avert_c": 90.0,
          "temp_crit_c": 100.0, "vram_avert_pct": 92.0, "modele_inactif_s": 1800, "llm_erreurs_1h": 1,
          "redemarrages_24h": 3, "sauvegarde_avert_h": 30, "sauvegarde_crit_h": 54, "complete_avert_j": 8,
          "refus_1h": 30, "observatoire_marge_h": 6, "renvois_invalides_part": 0.05, "mission_longue_h": 6, "collecte_lente_s": 30, "regression_pts": 5.0}
# motif des journaux (insensible à la casse : journalctl --grep l'est quand le motif est en minuscules)
JOURNAL_GREP = r"error|erreur|exception|failed|échec|critical|fatal|panic|out of memory|\boom\b|warn|denied|refus"
# lignes sans valeur diagnostique : cadres de trace Python (la ligne finale « XxxError: … » est gardée), compteurs à zéro
BRUIT = re.compile(r'^\s*(Traceback \(most recent call last\):|File "[^"]+", line \d+|\^+\s*$)|"(erreurs?|errors?|echecs?)": 0\b')
LLM_GREP = "spawning server instance|launch_slot_|release: id|model loaded|handle_sleep|evicting|stopping model instance"
EVAL_FILES = ("autobase-eval.json", "assistant-validation.json", "chat-validation-v08.json", "chat-validation.json",
              "choice-validation.json")


def settings(cfg_get) -> dict:
    """Réglages [surveillance] de fygo.toml fusionnés avec les valeurs par défaut (tout est facultatif)."""
    raw = cfg_get("surveillance", {}) or {}
    return {"intervalle_s": int(raw.get("intervalle_s", 300)),
            "services": {**SERVICES, **(raw.get("services") or {})} if not raw.get("services_seuls") else dict(raw["services"]),
            "minuteurs": {**MINUTEURS, **(raw.get("minuteurs") or {})},
            "journaux": list(raw.get("journaux") or [*SERVICES, "fygo-backup", "fygo-intel-collect", "fygo-intel-synthesis",
                                                      "fygo-observatoire", "fygo-chat-mission"]),
            "seuils": {**SEUILS, **(raw.get("seuils") or {})},
            "confirmations": {"avertissement": 2, "critique": 1, **(raw.get("confirmations") or {})},
            "retour_normal": int(raw.get("retour_normal", 2)),
            "retention": {**RETENTION, **(raw.get("retention") or {})},
            "ntfy": {"actif": False, "niveau_min": "critique", "commande": "", **(raw.get("ntfy") or {})},
            "sauvegardes": str(raw.get("sauvegardes", "~/backups")),
            "systemd": raw.get("systemd", True), "depot": raw.get("depot")}


def F(controle, categorie, cible, etat, valeur=None, seuil=None, detail="", source="", impact="", diagnostic="") -> dict:
    return {"controle": controle, "categorie": categorie, "cible": cible, "etat": etat, "valeur": valeur, "seuil": seuil,
            "detail": detail, "source": source, "impact": impact, "diagnostic": diagnostic}


def fingerprint(service: str, message: str) -> str:
    """Empreinte d'une erreur : nombres, adresses, identifiants et chemins temporaires neutralisés (regroupement)."""
    m = message.lower()
    m = re.sub(r"0x[0-9a-f]+|\b[0-9a-f]{7,}\b", "H", m)
    m = re.sub(r"\d+([.,]\d+)?", "#", m)
    m = re.sub(r"/tmp/\S+|/proc/\S+", "/TMP", m)
    m = re.sub(r"\s+", " ", m).strip()[:200]
    return hashlib.sha1(f"{service}|{m}".encode()).hexdigest()[:16]


def gravity(message: str, priority: int | None) -> str:
    m = message.lower()
    if (priority is not None and priority <= 2) or re.search(r"critical|fatal|panic|out of memory|\boom\b|segfault|core dumped", m):
        return "critique"
    if (priority is not None and priority == 3) or re.search(r"error|erreur|traceback|exception|failed|échec|denied|refus", m):
        return "avertissement"
    return "information"


class RoStore:
    """Accès en lecture seule à fygo.db, avec l'interface `rows()` attendue par l'orchestrateur."""

    def __init__(self, conn):
        self.conn = conn

    def rows(self, sql, args=()):
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]


class Collector:
    def __init__(self, cfg, db: SurvDB, env: probes.Env | None = None, root: Path | None = None):
        self.cfg, self.db, self.env = cfg, db, env or probes.Env()
        self.s = settings(cfg.get)
        depot = self.s.get("depot")
        self.root = root or (Path(os.path.expanduser(depot)) if depot else Path(__file__).resolve().parents[2])
        self.data = cfg.data_dir

    # ------------------------------------------------------------------------------------------------ passage complet
    def run(self) -> dict:
        env, db = self.env, self.db
        t0, u0, c0 = time.perf_counter(), env.self_usage(), db.changes
        now = env.now()
        ctx = {"now": now, "m": {}, "f": [], "ev": [], "vues": {}, "notes": []}
        last = db.get_state("dernier_passage")
        clock_ok = True
        if last and now < last - 60:
            clock_ok = False
            ctx["f"].append(F("horloge:recul", "surveillance", "horloge système", "critique",
                              f"{time.strftime('%d/%m %H:%M:%S', time.localtime(now))}",
                              f"≥ dernier passage ({time.strftime('%d/%m %H:%M:%S', time.localtime(last))})",
                              f"l'horloge a reculé de {round(last - now)} s : mesures de ce passage NON enregistrées",
                              "horloge système", "historique et corrélations faussés", "timedatectl ; journalctl -b | grep -i time"))
        elif last and now - last > 3 * self.s["intervalle_s"]:
            ctx["ev"].append({"source": "surveillance", "service": "fygo-surveillance", "gravite": "information",
                              "message": f"période sans mesure : {round((now - last) / 60)} min entre deux passages",
                              "ts": now, "ref": "table runs de var/surveillance.db"})
        else:
            ctx["f"].append(F("horloge:recul", "surveillance", "horloge système", "ok", "monotone", "≥ dernier passage"))
        for name in ("services", "timers", "resources", "models", "rag", "observatoire", "missions", "security", "journals",
                     "app_events"):
            ts0 = time.perf_counter()
            try:
                getattr(self, "_" + name)(ctx)
            except Exception as e:                                          # noqa: BLE001 — une section ne bloque pas les autres
                ctx["f"].append(F(f"collecteur:{name}", "surveillance", name, "inconnu", None, None,
                                  f"lecture impossible : {type(e).__name__}: {redact(str(e), 160)}", "collecteur"))
            ctx.setdefault("durees", {})[name] = round(time.perf_counter() - ts0, 3)
        if clock_ok:
            db.add_measures(now, ctx["m"])
        self._events(ctx)
        opened = self._evaluate(ctx)
        for k, v in ctx["vues"].items():
            db.set_state("vue:" + k, v)
        dur = time.perf_counter() - t0
        u1 = env.self_usage()
        if clock_ok:
            db.set_state("dernier_passage", now)
        if now - (db.get_state("derniere_purge") or 0) > 3600:
            db.aggregate_hours(now)
            ctx["notes"].append({"purge": db.purge(now, self.s["retention"])})
            db.set_state("derniere_purge", now)
        notif = self._notify(opened)
        bad = sum(1 for f in ctx["f"] if f["etat"] in GRAVE)
        writes = db.changes - c0
        db.execute("INSERT INTO runs(ts, duree_s, cpu_s, rss_kio, ecritures, controles, anomalies, note) VALUES(?,?,?,?,?,?,?,?)",
                   (now, round(dur, 3), round(u1["cpu_s"] - u0["cpu_s"], 3), u1["rss_kio"], writes, len(ctx["f"]), bad,
                    json.dumps({"notes": ctx["notes"], "durees_s": ctx.get("durees"), "notifications": notif}, ensure_ascii=False, default=str)))
        db.commit()
        return {"date": now, "duree_s": round(dur, 3), "cpu_s": round(u1["cpu_s"] - u0["cpu_s"], 3), "rss_kio": u1["rss_kio"],
                "ecritures": writes + 1, "controles": len(ctx["f"]), "anomalies": bad, "incidents_ouverts": len(opened),
                "mesures": len(ctx["m"]), "horloge_ok": clock_ok, "notifications": notif}

    # ------------------------------------------------------------------------------------------------ services
    def _services(self, ctx):
        env, now, out = self.env, ctx["now"], {}
        head = env.git(self.root, "rev-parse", "--short", "HEAD")
        prev_head = self.db.get_state("depot:head")
        if head and prev_head and head != prev_head:
            self._deploy(now, "dépôt", "main", f"HEAD {prev_head} → {head}")
        if head:
            self.db.set_state("depot:head", head)
        S = self.s["seuils"]
        from concurrent.futures import ThreadPoolExecutor
        urls = {u: x for u, x in self.s["services"].items() if x}
        with ThreadPoolExecutor(max_workers=max(1, len(urls))) as pool:     # en parallèle : un service lent ne retarde pas les autres
            answers = dict(zip(urls, pool.map(lambda x: env.http(x, timeout=S["http_delai_s"]), urls.values())))
        for unit, url in self.s["services"].items():
            sd = env.systemd(unit + ".service") if self.s["systemd"] else {"ActiveState": "active", "SubState": "running"}
            row = {"service": unit, "systemd": None, "pid": None, "demarre": None, "redemarrages": None, "http": None,
                   "latence_s": None, "commit": None, "version": None, "memoire_mio": None}
            if not sd:
                ctx["f"].append(F(f"service:{unit}:systemd", "services", unit, "inconnu", None, "active (running)",
                                  "état systemd illisible", "systemctl --user show"))
            else:
                act, sub = sd.get("ActiveState"), sd.get("SubState")
                row["systemd"] = f"{act} ({sub})"
                pid = int(sd["MainPID"]) if str(sd.get("MainPID", "")).isdigit() and sd.get("MainPID") != "0" else None
                start = probes.systemd_ts(sd.get("ExecMainStartTimestamp"))
                nr = int(sd["NRestarts"]) if str(sd.get("NRestarts", "")).isdigit() else None
                row.update(pid=pid, demarre=start, redemarrages=nr)
                if str(sd.get("MemoryCurrent", "")).isdigit():
                    row["memoire_mio"] = round(int(sd["MemoryCurrent"]) / 2**20, 1)
                    ctx["m"][f"service.{unit}.memoire_mio"] = row["memoire_mio"]
                if nr is not None:
                    ctx["m"][f"service.{unit}.redemarrages"] = nr
                prev = self.db.get_state(f"svc:{unit}") or {}
                if prev and pid and (pid != prev.get("pid") or start != prev.get("demarre")):
                    auto = nr is not None and prev.get("nr") is not None and nr > prev["nr"]
                    self._deploy(now, "redémarrage", unit, ("automatique (systemd après un échec)" if auto else "manuel ou déploiement")
                                 + f" ; PID {prev.get('pid')} → {pid}")
                    ctx["ev"].append({"source": "systemd", "service": unit, "gravite": "avertissement" if auto else "information",
                                      "message": f"{unit} redémarré ({'automatiquement après un échec' if auto else 'manuel ou déploiement'})",
                                      "ts": now, "ref": f"journalctl --user -u {unit}.service --since @{int(now - 600)}"})
                if pid:
                    self.db.set_state(f"svc:{unit}", {"pid": pid, "demarre": start, "nr": nr})
                if act == "active" and sub == "running":
                    etat, det = "ok", "actif"
                elif act in ("activating", "reloading", "deactivating"):
                    etat, det = "avertissement", f"transition : {act} ({sub})"
                else:
                    etat, det = "critique", f"{act} ({sub}) ; Result={sd.get('Result', '?')}"
                ctx["f"].append(F(f"service:{unit}:systemd", "services", unit, etat, row["systemd"], "active (running)", det,
                                  "systemctl --user show", "service indisponible pour ses utilisateurs" if etat != "ok" else "",
                                  f"systemctl --user status {unit} ; journalctl --user -u {unit} -n 50"))
                # code chargé : commit antérieur au démarrage du processus (comme scripts/health-check.py)
                pstart = env.process_start(pid) if pid else None
                if pstart:
                    row["commit"] = env.git(self.root, "log", "-1", f"--before=@{int(pstart)}", "--format=%h")
                rs = self._restarts_24h(unit, nr, now)
                if rs is not None:
                    ctx["f"].append(F(f"service:{unit}:redemarrages", "services", unit,
                                      "avertissement" if rs >= S["redemarrages_24h"] else "ok", rs, f"< {S['redemarrages_24h']} en 24 h",
                                      f"{rs} redémarrage(s) automatique(s) en 24 h", "systemd NRestarts (historique)",
                                      "service instable", f"journalctl --user -u {unit} --since -24h | grep -i -E 'error|failed'"))
            if url:
                r = answers[unit]
                row["http"], row["latence_s"] = r.get("code"), r.get("latence_s") if r.get("code") else None
                if r.get("code"):
                    ctx["m"][f"service.{unit}.latence_s"] = r["latence_s"]
                if r.get("code") == 200 and unit == "fygo-ui":
                    try:
                        v = json.loads(r["corps"])
                        row["commit"], row["version"] = v.get("commit") or row["commit"], v.get("label")
                        prev_v = self.db.get_state("ui:commit")
                        if prev_v and v.get("commit") and v["commit"] != prev_v:
                            self._deploy(now, "déploiement", unit, f"code en service {prev_v} → {v['commit']}")
                        if v.get("commit"):
                            self.db.set_state("ui:commit", v["commit"])
                        ctx["vues"]["version"] = {k: v.get(k) for k in ("label", "production", "production_tag", "stable",
                                                                        "candidate_tag", "commit", "head", "problems")}
                    except (ValueError, TypeError):
                        pass
                code, lat = r.get("code"), r.get("latence_s")
                if code is None:
                    etat, det = "critique", f"injoignable ({r.get('erreur', '?')}) après {lat} s"
                elif code >= 500:
                    etat, det = "critique", f"réponse HTTP {code}"
                elif code != 200:
                    etat, det = "avertissement", f"réponse HTTP {code}"
                elif lat >= S["http_lent_s"]:
                    etat, det = "avertissement", f"lent : {lat:.2f} s"
                else:
                    etat, det = "ok", f"{lat * 1000:.0f} ms"
                ctx["f"].append(F(f"service:{unit}:api", "services", unit, etat, f"{code} en {lat:.3f} s" if code else None,
                                  f"200 en moins de {S['http_lent_s']} s", det, f"GET {url}",
                                  "API indisponible ou dégradée" if etat != "ok" else "",
                                  f"curl -s -o /dev/null -w '%{{http_code}} %{{time_total}}' {url} ; journalctl --user -u {unit} -n 50"))
            out[unit] = row
        ctx["vues"]["services"] = {"date": now, "depot_head": head, "services": out}

    def _restarts_24h(self, unit, nr, now):
        if nr is None:
            return None
        r = self.db.one("SELECT MIN(valeur) AS v FROM mesures WHERE metrique=? AND ts >= ?", (f"service.{unit}.redemarrages", now - 86400))
        return None if not r or r["v"] is None else max(0, int(nr - r["v"]))

    def _deploy(self, now, typ, service, detail):
        self.db.execute("INSERT INTO deploiements(ts, type, service, detail) VALUES(?,?,?,?)", (now, typ, service, detail))

    # ------------------------------------------------------------------------------------------------ minuteurs
    def _timers(self, ctx):
        env, now, out = self.env, ctx["now"], {}
        if not self.s["systemd"]:
            return
        for t, max_h in self.s["minuteurs"].items():
            sd = env.systemd(t + ".timer")
            installed = bool(sd) and sd.get("LoadState", "loaded") != "not-found" and sd.get("UnitFileState") not in ("", None)
            svc = env.systemd(t + ".service") if installed else {}
            last = probes.systemd_ts(sd.get("LastTriggerUSec")) if installed else None
            row = {"minuteur": t, "installe": installed, "actif": sd.get("ActiveState") if installed else None,
                   "active_au_demarrage": sd.get("UnitFileState") if installed else None, "dernier_declenchement": last,
                   "resultat": svc.get("Result"), "code_sortie": svc.get("ExecMainStatus"), "etat_service": svc.get("ActiveState")}
            out[t] = row
            if not installed:
                ctx["f"].append(F(f"minuteur:{t}", "minuteurs", t, "information", "non installé", "installé et actif",
                                  "minuteur non installé (activation soumise à l'accord du propriétaire)", "systemctl --user show"))
                continue
            if sd.get("ActiveState") != "active":
                etat, det = "avertissement", f"minuteur {sd.get('ActiveState')}"
            elif svc.get("Result") not in ("success", None, "") or (svc.get("ExecMainStatus") not in ("0", None, "")):
                etat, det = "avertissement", f"dernière exécution en échec : Result={svc.get('Result')}, code {svc.get('ExecMainStatus')}"
            elif last and max_h and now - last > max_h * 3600:
                etat, det = "avertissement", f"dernier déclenchement il y a {round((now - last) / 3600, 1)} h"
            else:
                etat, det = "ok", "actif ; dernière exécution réussie" if last else "actif ; pas encore déclenché"
            ctx["f"].append(F(f"minuteur:{t}", "minuteurs", t, etat, det, f"actif, exécution réussie, déclenché depuis moins de {max_h} h",
                              det, "systemctl --user show (minuteur et service)", "tâche planifiée non exécutée" if etat != "ok" else "",
                              f"systemctl --user list-timers {t}.timer ; journalctl --user -u {t}.service -n 30"))
        ctx["vues"]["minuteurs"] = out

    # ------------------------------------------------------------------------------------------------ ressources
    def _resources(self, ctx):
        env, m, S = self.env, ctx["m"], self.s["seuils"]
        mem = probes.meminfo(env.read("/proc/meminfo"))
        cur = probes.cpu_counters(env.read("/proc/stat"))
        cpu = probes.cpu_percent(self.db.get_state("cpu:compteurs"), cur)
        if cur:
            self.db.set_state("cpu:compteurs", list(cur))
        load = env.read("/proc/loadavg")
        m["ressources.cpu_pct"] = cpu
        m["ressources.charge_1min"] = float(load.split()[0]) if load else None
        for k in ("ram_disponible_gio", "swap_utilise_gio"):
            m[f"ressources.{k}"] = round(mem[k], 2) if k in mem else None
        gpu = {}
        for card in env.glob("/sys/class/drm", "card[0-9]"):
            dev = card / "device"
            vals = {k: env.read(dev / f"mem_info_{k}") for k in ("vram_total", "vram_used", "gtt_total", "gtt_used")}
            if all(v and v.strip().isdigit() for v in vals.values()):
                gpu = {k: int(v) / 2**30 for k, v in vals.items()}
                busy = env.read(dev / "gpu_busy_percent")
                gpu["activite_pct"] = float(busy) if busy and busy.strip().isdigit() else None
                break
        m["ressources.gpu_vram_utilisee_gio"] = round(gpu["vram_used"], 2) if gpu else None
        m["ressources.gpu_gtt_utilisee_gio"] = round(gpu["gtt_used"], 2) if gpu else None
        m["ressources.gpu_activite_pct"] = gpu.get("activite_pct") if gpu else None
        disk = env.disk(Path.home())
        m["ressources.disque_libre_gio"] = round(disk["libre"] / 2**30, 1) if disk else None
        sensors = {}
        for h in env.glob("/sys/class/hwmon", "hwmon*"):
            name = (env.read(h / "name") or "").strip()
            t = env.read(h / "temp1_input")
            if name in ("k10temp", "amdgpu", "nvme") and t and t.strip().lstrip("-").isdigit():
                key = {"k10temp": "temp_cpu_c", "amdgpu": "temp_gpu_c", "nvme": "temp_nvme_c"}[name]
                sensors.setdefault(key, round(int(t) / 1000, 1))
            if name == "amdgpu":
                p = env.read(h / "power1_average") or env.read(h / "power1_input")
                if p and p.strip().isdigit():
                    sensors.setdefault("puissance_gpu_w", round(int(p) / 1e6, 1))
        for k in ("temp_cpu_c", "temp_gpu_c", "temp_nvme_c", "puissance_gpu_w"):
            m[f"ressources.{k}"] = sensors.get(k)
        # contrôles
        rd = m["ressources.ram_disponible_gio"]
        ctx["f"].append(F("ressources:ram", "ressources", "RAM disponible", "inconnu" if rd is None else
                          "critique" if rd < S["ram_dispo_crit_gio"] else "avertissement" if rd < S["ram_dispo_avert_gio"] else "ok",
                          rd, f"≥ {S['ram_dispo_avert_gio']} Gio", f"{rd} Gio disponibles" if rd is not None else "illisible",
                          "/proc/meminfo", "risque d'échec de chargement de modèle et d'usage du swap", "free -g ; ps aux --sort=-rss | head"))
        sw = m["ressources.swap_utilise_gio"]
        ctx["f"].append(F("ressources:swap", "ressources", "swap utilisé", "inconnu" if sw is None else
                          "avertissement" if sw > S["swap_avert_gio"] else "ok", sw, f"≤ {S['swap_avert_gio']} Gio",
                          f"{sw} Gio en swap" if sw is not None else "illisible", "/proc/meminfo", "latences accrues",
                          "grep -i swap /proc/meminfo ; ps -eo pid,comm,rss --sort=-rss | head"))
        dl = m["ressources.disque_libre_gio"]
        ctx["f"].append(F("ressources:disque", "ressources", "espace disque libre (dossier personnel)", "inconnu" if dl is None else
                          "critique" if dl < S["disque_libre_crit_gio"] else "avertissement" if dl < S["disque_libre_avert_gio"] else "ok",
                          dl, f"≥ {S['disque_libre_avert_gio']} Gio", f"{dl} Gio libres" if dl is not None else "illisible",
                          "statvfs", "sauvegardes, journaux et bases bloqués si le disque se remplit", "du -sh ~/* | sort -h | tail"))
        for k, lab in (("temp_cpu_c", "température CPU (k10temp Tctl)"), ("temp_gpu_c", "température GPU (amdgpu)")):
            v = m[f"ressources.{k}"]
            ctx["f"].append(F(f"ressources:{k}", "ressources", lab, "inconnu" if v is None else
                              "critique" if v >= S["temp_crit_c"] else "avertissement" if v >= S["temp_avert_c"] else "ok",
                              v, f"< {S['temp_avert_c']} °C", f"{v} °C" if v is not None else "capteur absent", "sysfs hwmon",
                              "réduction de fréquence, instabilité", "sensors ; charge GPU en cours"))
        if gpu:
            pct = round(100 * gpu["vram_used"] / gpu["vram_total"], 1) if gpu["vram_total"] else None
            ctx["f"].append(F("ressources:vram", "ressources", "mémoire GPU (VRAM)", "inconnu" if pct is None else
                              "avertissement" if pct >= S["vram_avert_pct"] else "ok", pct, f"< {S['vram_avert_pct']} %",
                              f"{gpu['vram_used']:.1f} / {gpu['vram_total']:.1f} Gio", "sysfs amdgpu",
                              "chargement d'un modèle supplémentaire impossible", "python3 -m fygo resources"))
        ctx["vues"]["ressources"] = {"date": ctx["now"], "ram_totale_gio": round(mem.get("ram_totale_gio", 0), 2) or None,
                                     "swap_total_gio": round(mem.get("swap_total_gio", 0), 2) if mem else None,
                                     "gpu_vram_totale_gio": round(gpu["vram_total"], 1) if gpu else None,
                                     "gpu_gtt_totale_gio": round(gpu["gtt_total"], 1) if gpu else None,
                                     "disque_total_gio": round(disk["total"] / 2**30) if disk else None, "cpus": os.cpu_count(),
                                     "mesures": {k.split(".", 1)[1]: v for k, v in m.items() if k.startswith("ressources.")},
                                     "puissance_note": "puissance déclarée par le pilote amdgpu (power1_average) ; sur un APU son "
                                                       "périmètre (GPU seul ou boîtier) n'est pas documenté : indicatif"}

    # ------------------------------------------------------------------------------------------------ modèles
    def _models(self, ctx):
        from .. import resources as R
        env, now, S, m = self.env, ctx["now"], self.s["seuils"], ctx["m"]
        router = env.router_models(self.cfg)
        procs = env.llm_processes(int(self.cfg.get("llm_server.port", 8080)))
        ports = {i["port"]: a for a, i in procs.get("instances", {}).items() if i.get("port")}
        cur = self.db.get_state("journal:llm-activite-ts")
        entries, new = env.journal("fygo-llm", cur, "-24h", LLM_GREP, limit=3000)
        act = R.activity([(e["ts"], e["message"]) for e in entries], ports)
        known = self.db.get_state("modeles:activite") or {}
        for name, a in act.items():
            k = known.setdefault(name, {})
            for f in ("derniere_activite", "dernier_chargement", "derniere_veille", "dernier_reveil"):
                if a.get(f):
                    k[f] = max(a[f], k.get(f) or 0)
        self.db.set_state("modeles:activite", known)
        if new:
            self.db.set_state("journal:llm-activite-ts", new)
        rows, loaded = [], 0
        idle_lim = max(S["modele_inactif_s"], 2 * int(self.cfg.get("llm_server.sleep_idle_seconds", 900) or 900))
        for name, r in sorted((router or {}).items()):
            if name.startswith("_"):
                continue
            inst = procs.get("instances", {}).get(name, {})
            k = known.get(name, {})
            last = max([x for x in (k.get("derniere_activite"), k.get("dernier_chargement"), k.get("dernier_reveil")) if x], default=None)
            idle = round(now - last) if last else None
            rows.append({"nom": name, "etat": r["etat"], "gpu_mesure_gio": inst.get("gpu_gio"), "ram_gio": inst.get("ram_gio"),
                         "gpu_estime_gio": r.get("gpu_estime_gio"), "n_ctx": r.get("n_ctx"), "derniere_activite": k.get("derniere_activite"),
                         "derniere_veille": k.get("derniere_veille"), "inactif_depuis_s": idle})
            if inst.get("gpu_gio") is not None:
                m[f"modele.{name}.gpu_gio"] = inst["gpu_gio"]
            if r["etat"] == "loaded":
                loaded += 1
                etat = "inconnu" if idle is None else "avertissement" if idle > idle_lim else "ok"
                ctx["f"].append(F(f"modele:{name}:inactif", "modeles", name, etat, idle, f"≤ {idle_lim} s d'inactivité une fois chargé",
                                  f"chargé, inactif depuis {round(idle / 60)} min (mise en veille attendue après "
                                  f"{self.cfg.get('llm_server.sleep_idle_seconds', 900)} s)" if idle is not None else
                                  "chargé ; dernière activité inconnue (hors fenêtre du journal)",
                                  "GET /models (routeur) + journal fygo-llm", "mémoire GPU occupée inutilement",
                                  "python3 -m fygo resources ; journalctl --user -u fygo-llm | grep -E 'handle_sleep|launch_slot_' | tail"))
            else:
                ctx["f"].append(F(f"modele:{name}:inactif", "modeles", name, "ok", r["etat"], "veille ou déchargé si inactif",
                                  f"état {r['etat']}", "GET /models (routeur)"))
        if router and "_erreur" not in router:
            m["modeles.charges"] = loaded
        # performances réelles : appels enregistrés par FYGO (aucun appel n'est fait ici)
        perf = {}
        c = env.sqlite_ro(self.cfg.db_path)
        if c:
            try:
                rows_llm = c.execute("SELECT data FROM events WHERE kind='llm' AND ts >= ?", (now - 3600,)).fetchall()
                secs = [d.get("seconds") for d in (json.loads(r["data"]) for r in rows_llm) if isinstance(d.get("seconds"), (int, float))]
                tps = [d.get("tps") for d in (json.loads(r["data"]) for r in rows_llm) if isinstance(d.get("tps"), (int, float))]
                errs = c.execute("SELECT COUNT(*) FROM events WHERE kind='llm_error' AND ts >= ?", (now - 3600,)).fetchone()[0]
                m["llm.appels_1h"] = len(rows_llm)
                m["llm.latence_mediane_s"] = round(statistics.median(secs), 2) if secs else None
                m["llm.debit_moyen_tps"] = round(sum(tps) / len(tps), 1) if tps else None
                m["llm.erreurs_1h"] = errs
                last_err = c.execute("SELECT ts, data FROM events WHERE kind='llm_error' ORDER BY id DESC LIMIT 1").fetchone()
                perf = {"appels_1h": len(rows_llm), "latence_mediane_s": m["llm.latence_mediane_s"], "debit_moyen_tps": m["llm.debit_moyen_tps"],
                        "erreurs_1h": errs, "derniere_erreur": {"ts": last_err["ts"], "detail": redact(json.loads(last_err["data"]).get("error", ""), 200)}
                        if last_err else None,
                        "bancs": [dict(r) for r in c.execute(
                            "SELECT model, backend, test, ROUND(value,1) AS value, unit, ts FROM bench WHERE id IN "
                            "(SELECT MAX(id) FROM bench GROUP BY model, backend, test) ORDER BY model, backend, test LIMIT 40").fetchall()]}
                ctx["f"].append(F("llm:erreurs", "modeles", "inférence", "avertissement" if errs >= S["llm_erreurs_1h"] else "ok", errs,
                                  f"< {S['llm_erreurs_1h']} erreur(s) par heure", f"{errs} erreur(s) d'inférence en 1 h",
                                  "fygo.db (événements llm_error)", "réponses échouées", "python3 -m fygo report"))
            finally:
                c.close()
        ctx["vues"]["modeles"] = {"date": now, "routeur": "erreur : " + router["_erreur"] if "_erreur" in (router or {}) else "joignable",
                                  "moteur": f"llama-server (mode routeur, port {self.cfg.get('llm_server.port', 8080)}, profil "
                                            f"{self.cfg.get('llm_server.profile', '?')})",
                                  "veille_auto_s": self.cfg.get("llm_server.sleep_idle_seconds"), "modeles_max": self.cfg.get("llm_server.models_max"),
                                  "modeles": rows, "performances": perf,
                                  "note": "aucun modèle n'est chargé pour ce contrôle : GET /models et /health seulement"}

    # ------------------------------------------------------------------------------------------------ RAG et Assistant
    def _rag(self, ctx):
        env, now, m, S = self.env, ctx["now"], ctx["m"], self.s["seuils"]
        c = env.sqlite_ro(self.cfg.db_path)
        bases, errs, rag_stats = [], {}, None
        if c:
            try:
                has_kb = c.execute("SELECT 1 FROM sqlite_master WHERE name='kb_chunks'").fetchone()
                for b in (c.execute("SELECT k.name, (SELECT COUNT(*) FROM kb_docs d WHERE d.kb=k.name) AS docs, "
                                   "(SELECT COUNT(*) FROM kb_chunks x WHERE x.kb=k.name) AS chunks, "
                                   "(SELECT COUNT(*) FROM kb_chunks x WHERE x.kb=k.name AND x.embedding IS NOT NULL) AS embedded, "
                                   "(SELECT MAX(ts) FROM kb_docs d WHERE d.kb=k.name) AS updated FROM kb k ORDER BY k.name").fetchall() if has_kb else []):
                    bases.append(dict(b))
                for r in c.execute("SELECT kind, COUNT(*) AS n FROM events WHERE ts >= ? AND kind IN ('chat_rag','chat_assistant','kb_search') "
                                   "AND (json_extract(data,'$.error') IS NOT NULL OR json_extract(data,'$.erreur') IS NOT NULL) GROUP BY kind",
                                   (now - 86400,)).fetchall():
                    errs[r["kind"]] = r["n"]
                # V0.19 — renvois et latence des réponses RAG (24 h) : COMPTEURS seulement, jamais le texte des questions
                cit = c.execute("SELECT COUNT(*) AS n, SUM(json_array_length(json_extract(data,'$.invalid'))) AS invalides, "
                                "SUM(CASE WHEN json_array_length(json_extract(data,'$.cited')) = 0 THEN 1 ELSE 0 END) AS sans_renvoi, "
                                "SUM(json_array_length(json_extract(data,'$.cited'))) AS renvois "
                                "FROM events WHERE kind='chat_rag' AND ts >= ? AND json_valid(data)", (now - 86400,)).fetchone()
                ft = [r[0] for r in c.execute("SELECT json_extract(data,'$.first_token_s') FROM events WHERE kind='chat_rag' AND ts >= ? "
                                              "AND json_valid(data) AND json_extract(data,'$.first_token_s') IS NOT NULL", (now - 86400,))]
                # V0.23 (J6) — compteurs d'USAGE sur 24 h, jamais le contenu : conversations de l'Assistant, documents joints,
                # recherches web, missions lancées et terminées « done ». Historique 30 j par /api/surveillance/historique.
                u = {k: c.execute("SELECT COUNT(*) FROM events WHERE kind=? AND ts >= ?", (k, now - 86400)).fetchone()[0]
                     for k in ("chat_assistant", "chat_extraction", "chat_web")}
                mis = c.execute("SELECT COUNT(*) AS n, SUM(CASE WHEN status='done' THEN 1 ELSE 0 END) AS ok FROM missions WHERE ts >= ?",
                                (now - 86400,)).fetchone()
                ctx["usage"] = {"usage.conversations_24h": u["chat_assistant"], "usage.documents_24h": u["chat_extraction"],
                                "usage.web_24h": u["chat_web"], "usage.missions_24h": mis["n"], "usage.missions_done_24h": mis["ok"] or 0}
                rag_stats = {"reponses_24h": cit["n"], "renvois_invalides_24h": cit["invalides"] or 0,
                             "reponses_sans_renvoi_24h": cit["sans_renvoi"] or 0, "renvois_24h": cit["renvois"] or 0,
                             "premier_jeton_median_s": round(statistics.median(ft), 2) if ft else None}
            finally:
                c.close()
        for b in bases:
            m[f"rag.{b['name']}.extraits"] = b["chunks"]
            miss = (b["chunks"] or 0) - (b["embedded"] or 0)
            ctx["f"].append(F(f"rag:{b['name']}:vecteurs", "rag", b["name"], "avertissement" if miss > 0 else "ok", miss, "0 extrait sans vecteur",
                              f"{b['docs']} documents, {b['chunks']} extraits, {miss} sans vecteur", "fygo.db (kb_docs, kb_chunks)",
                              "recherche sémantique incomplète sur cette base", f"python3 -m fygo kb list ; réindexer la base {b['name']}"))
        m["rag.erreurs_recherche_24h"] = sum(errs.values()) if c else None
        m.update(ctx.pop("usage", {}))
        if rag_stats:
            n, inv = rag_stats["reponses_24h"], rag_stats["renvois_invalides_24h"]
            m["rag.reponses_24h"] = n
            if n:
                m["rag.renvois_invalides_24h"] = inv
                m["rag.reponses_sans_renvoi_24h"] = rag_stats["reponses_sans_renvoi_24h"]
                m["rag.premier_jeton_median_s"] = rag_stats["premier_jeton_median_s"]
            tot = rag_stats["renvois_24h"] + inv
            part = inv / tot if tot else None
            # information seulement : un renvoi invalide est retiré de la réponse par l'adaptateur, il ne trompe pas l'usager
            ctx["f"].append(F("rag:renvois_invalides", "rag", "renvois des réponses RAG (24 h)",
                              "information" if part is not None and n >= 5 and part > S["renvois_invalides_part"] else "ok",
                              inv if n else None, f"≤ {round(100 * S['renvois_invalides_part'])} % des renvois sur 24 h (≥ 5 réponses)",
                              f"{n} réponses RAG, {rag_stats['renvois_24h']} renvois valides, {inv} invalides, "
                              f"{rag_stats['reponses_sans_renvoi_24h']} réponses sans renvoi" if n else "aucune réponse RAG en 24 h",
                              "fygo.db (événements chat_rag : compteurs seulement)", "renvois inventés par le modèle, retirés à l'affichage",
                              "python3 -m chat.eval_form --answers ; evals/citation_check.py"))
        evals = []
        for name in EVAL_FILES:
            p = self.data / name
            st = env.stat(p)
            if not st:
                continue
            try:
                d = json.loads(env.read(p) or "")
            except ValueError:
                evals.append({"fichier": name, "date": st.st_mtime, "score": None, "detail": "illisible"})
                continue
            score, det = _score(d)
            evals.append({"fichier": name, "date": st.st_mtime, "score": score, "detail": det})
            if score is not None:
                key = "rag.eval." + name.removesuffix(".json")
                prev = self.db.get_state("eval:" + name)
                if prev and prev.get("date") != st.st_mtime:      # nouvelle évaluation : régression posée ou levée
                    self.db.set_state("regression:" + name, {"avant": prev, "apres": {"score": score, "date": st.st_mtime}}
                                      if score < prev["score"] - S["regression_pts"] else None)
                if not prev or prev.get("date") != st.st_mtime:
                    self.db.set_state("eval:" + name, {"score": score, "date": st.st_mtime})
                reg = self.db.get_state("regression:" + name)
                ctx["f"].append(F(f"rag:eval:{name}", "rag", name, "avertissement" if reg else "ok", score,
                                  f"pas de baisse de plus de {S['regression_pts']} points", (
                                      f"régression : {reg['avant']['score']} → {reg['apres']['score']}" if reg else f"score {score} %"),
                                  f"var/{name} (dernière évaluation enregistrée)", "qualité des réponses ou des renvois en baisse",
                                  "relancer l'évaluation correspondante et comparer les lignes en échec"))
                m[key] = score
        ctx["vues"]["rag"] = {"date": now, "bases": bases, "erreurs_recherche_24h": errs, "evaluations": evals, "reponses": rag_stats,
                              "note": "aucune recherche ni évaluation n'est lancée par la surveillance : derniers résultats enregistrés"}

    # ------------------------------------------------------------------------------------------------ Observatoire
    def _observatoire(self, ctx):
        from ..intel.observatoire import FREQUENCY, SECTIONS
        env, now = self.env, ctx["now"]
        c = env.sqlite_ro(self.data / "intel.db")
        if not c:
            ctx["f"].append(F("observatoire:base", "observatoire", "intel.db", "inconnu", None, None, "base absente", "var/intel.db"))
            return
        try:
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "obs_records" not in tables:
                return
            secs = {}
            for s, title in SECTIONS.items():
                src = [dict(r) for r in c.execute("SELECT name, last_ok, last_error, last_error_ts FROM sources WHERE name LIKE ?", (f"obs:{s}:%",))]
                ok = max((r["last_ok"] or 0 for r in src), default=0)
                err = [r for r in src if (r["last_error_ts"] or 0) > (r["last_ok"] or 0)]
                n = c.execute("SELECT COUNT(DISTINCT key) FROM obs_records WHERE section=?", (s,)).fetchone()[0]
                age_h = round((now - ok) / 3600, 1) if ok else None
                secs[s] = {"titre": title, "derniere_reussite": ok or None, "anciennete_h": age_h, "enregistrements": n,
                           "sources": len(src), "sources_en_echec": [{"nom": r["name"], "erreur": redact(r["last_error"], 160)} for r in err],
                           "frequence_j": FREQUENCY[s]}
                ctx["m"][f"observatoire.{s}.enregistrements"] = n
                # échéance manquée : fréquence + marge (aléa du minuteur, rattrapage au démarrage, durée de collecte) ; l'Observatoire
                # n'étiquette « ancien » qu'à 2 périodes (48 h × fréquence) : l'alerte précède cette étiquette d'une période
                lim = 24 * FREQUENCY[s] + self.s["seuils"]["observatoire_marge_h"]
                etat = "avertissement" if age_h is None or age_h > lim else "ok"
                ctx["f"].append(F(f"observatoire:{s}:fraicheur", "observatoire", title, etat, age_h, f"≤ {lim} h",
                                  "jamais collecté" if age_h is None else f"dernière réussite il y a {age_h} h" + (
                                      " (collecte attendue manquée ; « ancien » dans l'Observatoire au-delà de "
                                      f"{48 * FREQUENCY[s]} h)" if age_h > lim else ""), "intel.db (sources)",
                                  "données affichées périmées", "python3 -m fygo intel observatoire --resume"))
                ctx["f"].append(F(f"observatoire:{s}:sources", "observatoire", title, "information" if err else "ok", len(err),
                                  "0 source en échec", f"{len(err)} source(s) en échec sur {len(src)}", "intel.db (sources)"))
            colls = [dict(r) for r in c.execute("SELECT id, started, ended, status, requests, errors FROM obs_collects ORDER BY id DESC LIMIT 10")]
            for x in colls:
                x["errors"] = redact(x["errors"], 300)
            last = colls[0] if colls else None
            if last:
                ctx["f"].append(F("observatoire:derniere_collecte", "observatoire", "dernière collecte",
                                  "critique" if last["status"] == "échec" else "ok", last["status"], "« complet » ou « partiel »",
                                  f"collecte n° {last['id']} : {last['status']}", "intel.db (obs_collects)",
                                  "aucune donnée nouvelle", "journalctl --user -u fygo-observatoire -n 50"))
            quota = [r["name"] for r in (dict(x) for x in c.execute("SELECT name, last_error FROM sources WHERE name LIKE 'obs:%' AND last_error LIKE '%quota%'"))]
            ctx["vues"]["observatoire"] = {"date": now, "sections": secs, "collectes": colls,
                                           "quotas": {"sources_ayant_atteint_un_quota": quota,
                                                      "note": "les quotas GitHub ne sont lus que pendant une collecte (non conservés)"}}
            # contrôles de cohérence de l'Observatoire : au plus une fois par heure (lecture seule)
            if now - (self.db.get_state("observatoire:controle_ts") or 0) > 3600:
                try:
                    from ..intel.observatoire import Observatoire
                    ri = _RoIntel(self.data / "intel.db")
                    try:
                        an = Observatoire(ri, clock=lambda: now).controle()
                    finally:
                        ri._conn.close()
                    self.db.set_state("observatoire:controle", {"ts": now, "anomalies": len(an.get("anomalies", [])),
                                                                "par_type": _count(an.get("anomalies", []), "type"),
                                                                "enregistrements_controles": an.get("enregistrements")})
                except Exception as e:                                       # noqa: BLE001
                    self.db.set_state("observatoire:controle", {"ts": now, "erreur": f"{type(e).__name__}: {redact(str(e), 120)}"})
                self.db.set_state("observatoire:controle_ts", now)
            ctx["vues"]["observatoire"]["coherence"] = self.db.get_state("observatoire:controle")
        finally:
            c.close()

    # ------------------------------------------------------------------------------------------------ missions
    def _missions(self, ctx):  # noqa: C901
        from ..agents import Orchestrator
        env, now, S = self.env, ctx["now"], self.s["seuils"]
        c = env.sqlite_ro(self.cfg.db_path)
        if not c:
            return
        try:
            st = {r["status"]: r["n"] for r in c.execute("SELECT status, COUNT(*) AS n FROM missions GROUP BY status")}
            shim = SimpleNamespace(store=RoStore(c), guardian=SimpleNamespace(cfg=self.cfg), brain=SimpleNamespace(cfg=self.cfg))
            shim._ws = lambda mid: Orchestrator._ws(shim, mid)
            act = []
            for r in c.execute("SELECT id, goal, status, ts FROM missions WHERE status IN ('pending','running','suspended') ORDER BY id"):
                live = Orchestrator.liveness(shim, r["id"])
                pend = len(Orchestrator.pending_side_effects(shim, r["id"]))
                age_h = round((now - r["ts"]) / 3600, 1)
                act.append({"id": r["id"], "statut": r["status"], "processus": live, "objectif": redact(r["goal"], 100),
                            "age_h": age_h, "actions_a_confirmer": pend})
                if r["status"] == "running" and live != "vivante":
                    ctx["f"].append(F(f"mission:{r['id']}:orpheline", "missions", f"mission {r['id']}", "avertissement", live,
                                      "processus vivant pour une mission « en cours »", f"mission en cours sans processus ({live})",
                                      "fygo.db + verrou de la mission", "mission interrompue, ressources réservées",
                                      f"python3 -m fygo mission --resume {r['id']} (après vérification)"))
                elif r["status"] == "running" and (pr := _process(Orchestrator, shim, r["id"])).get("bloquee"):
                    # V0.19 : processus vivant mais muet au-delà du délai d'étape + marge (Orchestrator.process)
                    act[-1]["bloquee"] = True
                    ctx["f"].append(F(f"mission:{r['id']}:bloquee", "missions", f"mission {r['id']}", "avertissement", pr["inactive_s"],
                                      f"≤ {pr['seuil_blocage_s']} s sans événement", f"processus {pr['pid']} vivant mais muet depuis "
                                      f"{pr['inactive_s']} s", "fygo.db (événements) + verrou de la mission", "mission bloquée, ressources réservées",
                                      f"/missions → mission {r['id']} → journal ; python3 -m fygo mission --cancel {r['id']} si confirmé"))
                elif r["status"] == "running" and age_h > S["mission_longue_h"]:
                    ctx["f"].append(F(f"mission:{r['id']}:duree", "missions", f"mission {r['id']}", "avertissement", age_h,
                                      f"≤ {S['mission_longue_h']} h", f"en cours depuis {age_h} h", "fygo.db (missions)",
                                      "mission bloquée ou très longue", f"/missions → mission {r['id']} → journal"))
                if pend:
                    ctx["f"].append(F(f"mission:{r['id']}:confirmation", "missions", f"mission {r['id']}", "information", pend,
                                      "0", f"{pend} action(s) à confirmer avant reprise", "fygo.db (événements)"))
            errs = c.execute("SELECT COUNT(*) FROM events WHERE kind='mission_end' AND ts >= ? AND json_extract(data,'$.status')!='done'",
                             (now - 86400,)).fetchone()[0]
            res = c.execute("SELECT COUNT(*) FROM events WHERE kind IN ('mission_resume','resume_confirmed') AND ts >= ?", (now - 86400,)).fetchone()[0]
            ctx["m"]["missions.actives"] = len(act)
            ctx["vues"]["missions"] = {"date": now, "par_statut": st, "actives": act, "echecs_24h": errs, "reprises_24h": res,
                                       "orphelines": [a["id"] for a in act if a["statut"] == "running" and a["processus"] != "vivante"]}
        finally:
            c.close()

    # ------------------------------------------------------------------------------------------------ sécurité, sauvegardes
    def _security(self, ctx):
        env, now, S = self.env, ctx["now"], self.s["seuils"]
        c = env.sqlite_ro(self.cfg.db_path)
        refus = {}
        denied = 0
        if c:
            try:
                for r in c.execute("SELECT json_extract(data,'$.code') AS code, COUNT(*) AS n FROM events WHERE kind='ui_refused' AND ts >= ? "
                                   "GROUP BY 1", (now - 3600,)):
                    refus[str(r["code"])] = r["n"]
                denied = c.execute("SELECT COUNT(*) FROM events WHERE kind='tool' AND json_extract(data,'$.verdict')='denied' AND ts >= ?",
                                   (now - 86400,)).fetchone()[0]
            finally:
                c.close()
        nref = sum(refus.values())
        ctx["m"]["securite.refus_1h"] = nref if c else None
        ctx["f"].append(F("securite:refus", "securite", "interface web", "avertissement" if nref >= S["refus_1h"] else "ok", nref,
                          f"< {S['refus_1h']} refus par heure", f"refus d'accès en 1 h : {refus or 'aucun'}", "fygo.db (ui_refused)",
                          "tentatives d'accès répétées ou client mal configuré", "/api/events → ui_refused (chemins, codes)"))
        # sauvegardes
        bdir = Path(os.path.expanduser(self.s["sauvegardes"]))
        daily = [p for p in env.glob(bdir, "fygo-*.db") if not p.name.startswith("fygo-full")]
        full = [p for p in env.glob(bdir, "fygo-full-*") if (p / "MANIFEST.json").exists()]
        age = lambda p: (now - p.stat().st_mtime) / 3600                                   # noqa: E731
        d_last = max(daily, key=lambda p: p.stat().st_mtime) if daily else None
        f_last = max(full, key=lambda p: p.stat().st_mtime) if full else None
        dh = round(age(d_last), 1) if d_last else None
        ctx["m"]["sauvegarde.age_h"] = dh
        ctx["f"].append(F("sauvegarde:quotidienne", "sauvegardes", "sauvegarde quotidienne de fygo.db", "critique" if dh is None or dh > S["sauvegarde_crit_h"]
                          else "avertissement" if dh > S["sauvegarde_avert_h"] else "ok", dh, f"≤ {S['sauvegarde_avert_h']} h",
                          f"dernière : {d_last.name} il y a {dh} h" if d_last else "aucune sauvegarde trouvée", f"{bdir}/fygo-*.db",
                          "perte de données en cas d'incident", "systemctl --user status fygo-backup.timer ; journalctl --user -u fygo-backup -n 20"))
        fh = round(age(f_last) / 24, 1) if f_last else None
        verif = None
        if f_last:
            try:
                man = json.loads((f_last / "MANIFEST.json").read_text())
                verif = man.get("verification") or man.get("verifie")
            except (OSError, ValueError):
                pass
        ctx["f"].append(F("sauvegarde:complete", "sauvegardes", "sauvegarde complète (scripts/fygo-snapshot.py)",
                          "avertissement" if fh is None or fh > S["complete_avert_j"] else "ok", fh, f"≤ {S['complete_avert_j']} jours",
                          f"dernière : {f_last.name} ({fh} j)" if f_last else "aucune", f"{bdir}/fygo-full-*",
                          "restauration complète impossible ou ancienne", "python3 -I scripts/fygo-snapshot.py puis --verify DOSSIER"))
        # retour arrière : la dernière étiquette prod-avant-* existe et est un ancêtre de HEAD
        tags = (env.git(self.root, "tag", "-l", "prod-avant-*", "--sort=-creatordate") or "").split()
        anc = None
        if tags:
            anc = env.run(["git", "-C", str(self.root), "merge-base", "--is-ancestor", tags[0], "HEAD"]) is not None
        ctx["f"].append(F("retour_arriere:etiquette", "sauvegardes", "retour arrière Git", "ok" if tags and anc else "avertissement",
                          tags[0] if tags else None, "étiquette prod-avant-* ancêtre de HEAD",
                          f"{tags[0]} disponible" if tags and anc else "aucune étiquette de retour arrière utilisable", "git tag",
                          "retour arrière du code non documenté", "git tag -l 'prod-avant-*'"))
        ctx["vues"]["securite"] = {"date": now, "refus_1h": refus, "refus_guardian_24h": denied,
                                   "sauvegarde_quotidienne": {"fichier": d_last.name, "age_h": dh} if d_last else None,
                                   "sauvegarde_complete": {"dossier": f_last.name, "age_j": fh, "verification": verif} if f_last else None,
                                   "controle_integrite": self.db.get_state("integrite") or {"etat": "non enregistré",
                                                                                           "note": "lancer : python3 -I scripts/fygo-snapshot.py --verify DOSSIER ; "
                                                                                                   "puis python3 -m fygo surveillance integrite DOSSIER pour l'enregistrer"},
                                   "retour_arriere": {"etiquette": tags[0] if tags else None, "ancetre_de_head": anc},
                                   "note": "aucun mot de passe, jeton, clé ou cookie n'est lu ni affiché"}

    # ------------------------------------------------------------------------------------------------ journaux systemd
    def _journals(self, ctx):
        if not self.s["systemd"]:
            return
        env, now = self.env, ctx["now"]
        future = 0
        for unit in self.s["journaux"]:
            cur = self.db.get_state(f"journal-ts:{unit}")
            entries, new = env.journal(unit, cur, "-24h", JOURNAL_GREP, limit=400)
            for e in entries:
                if BRUIT.search(e["message"]):
                    continue
                if e["ts"] > now + 300:
                    future += 1
                ctx["ev"].append({"source": "journald", "service": unit, "gravite": gravity(e["message"], e["priorite"]),
                                  "message": e["message"], "ts": e["ts"],
                                  "ref": f"journalctl --user -u {unit} --since @{int(e['ts']) - 1} --until @{int(e['ts']) + 1}"})
            if new:
                self.db.set_state(f"journal-ts:{unit}", new)
                if new > now + 300:                                          # reprise datée du futur : signalée jusqu'au rattrapage
                    future = max(future, 1)
        ctx["f"].append(F("horloge:journaux", "surveillance", "horodatage des journaux", "avertissement" if future else "ok", future,
                          "aucune entrée datée de plus de 5 min dans le futur", f"{future} entrée(s) datée(s) dans le futur",
                          "journald", "chronologie et corrélations faussées", "timedatectl"))

    # ------------------------------------------------------------------------------------------------ événements applicatifs
    def _app_events(self, ctx):
        env, now = self.env, ctx["now"]
        c = env.sqlite_ro(self.cfg.db_path)
        if c:
            try:
                last = self.db.get_state("fygo:dernier_evenement")
                if last is None:
                    r = c.execute("SELECT MIN(id) FROM events WHERE ts >= ?", (now - 86400,)).fetchone()[0]
                    last = (r or c.execute("SELECT COALESCE(MAX(id),0)+1 FROM events").fetchone()[0]) - 1
                q = ("SELECT id, ts, kind, actor, data FROM events WHERE id > ? AND (kind IN ('ui_error','llm_error','ui_refused','mcp_error',"
                     "'budget_refused','tool_call_cut','resume_blocked') OR (kind='mission_end' AND json_extract(data,'$.status')!='done') "
                     "OR (kind='tool' AND json_extract(data,'$.verdict') IN ('denied','error'))) ORDER BY id LIMIT 2000")
                top = last
                for r in c.execute(q, (last,)):
                    d = json.loads(r["data"] or "{}")
                    top = max(top, r["id"])
                    kind = r["kind"]
                    if kind == "ui_error":
                        msg, g, svc = f"erreur interne de l'interface : {d.get('type')} sur {d.get('chemin')}", "avertissement", "fygo-ui"
                    elif kind == "ui_refused":
                        msg, g, svc = f"accès refusé {d.get('code')} sur {d.get('chemin')} : {d.get('raison')}", "information", "fygo-ui"
                    elif kind == "llm_error":
                        msg, g, svc = f"erreur d'inférence ({d.get('model')}) : {d.get('error')}", "avertissement", "fygo-llm"
                    elif kind == "mission_end":
                        msg, g, svc = f"mission terminée en {d.get('status')}", "avertissement", "missions"
                    elif kind == "tool":
                        msg, g, svc = f"outil {d.get('tool')} : {d.get('verdict')}", "information", "guardian"
                    else:
                        msg, g, svc = f"{kind} : {d.get('error') or d.get('detail') or ''}", "avertissement", r["actor"] or "fygo"
                    ctx["ev"].append({"source": "fygo.db", "service": svc, "gravite": g, "message": msg, "ts": r["ts"],
                                      "ref": f"fygo.db events id={r['id']} (kind={kind})", "type": kind})
                self.db.set_state("fygo:dernier_evenement", top)
            finally:
                c.close()
        ic = env.sqlite_ro(self.data / "intel.db")
        if ic:
            try:
                if ic.execute("SELECT 1 FROM sqlite_master WHERE name='obs_collects'").fetchone():
                    last = self.db.get_state("observatoire:derniere_collecte_lue")
                    if last is None:
                        last = (ic.execute("SELECT COALESCE(MAX(id),0) FROM obs_collects").fetchone()[0] or 0) - 1
                    top = last
                    for r in ic.execute("SELECT id, started, status, errors FROM obs_collects WHERE id > ? ORDER BY id", (last,)):
                        top = max(top, r["id"])
                        ctx["ev"].append({"source": "intel.db", "service": "fygo-observatoire",
                                          "gravite": "critique" if r["status"] == "échec" else "information",
                                          "message": f"collecte de l'Observatoire : {r['status']}", "ts": r["started"],
                                          "ref": f"intel.db obs_collects id={r['id']}"})
                    self.db.set_state("observatoire:derniere_collecte_lue", top)
            finally:
                ic.close()

    # ------------------------------------------------------------------------------------------------ regroupement
    def _events(self, ctx):
        for e in ctx["ev"]:
            msg = redact(e["message"], 300)
            fp = fingerprint(e["service"], msg)
            cur = self.db.one("SELECT id, occurrences, premiere, derniere FROM evenements WHERE empreinte=?", (fp,))
            if cur:
                self.db.execute("UPDATE evenements SET occurrences=occurrences+1, derniere=MAX(derniere, ?), premiere=MIN(premiere, ?), "
                                "message=?, ref=?, gravite=? WHERE id=?", (e["ts"], e["ts"], msg, e["ref"], e["gravite"], cur["id"]))
            else:
                self.db.execute("INSERT INTO evenements(empreinte, source, service, gravite, message, premiere, derniere, occurrences, ref) "
                                "VALUES(?,?,?,?,?,?,?,1,?)", (fp, e["source"], e["service"], e["gravite"], msg, e["ts"], e["ts"], e["ref"]))

    # ------------------------------------------------------------------------------------------------ contrôles → incidents
    def _evaluate(self, ctx) -> list[dict]:
        now, opened = ctx["now"], []
        conf, back = self.s["confirmations"], self.s["retour_normal"]
        for f in ctx["f"]:
            prev = self.db.one("SELECT * FROM controles WHERE controle=?", (f["controle"],)) or {}
            bad, good = prev.get("consecutifs") or 0, prev.get("ok_consecutifs") or 0
            if f["etat"] in GRAVE:
                bad, good = bad + 1, 0
            elif f["etat"] == "ok":
                bad, good = 0, good + 1
            depuis = prev.get("depuis") if prev.get("etat") == f["etat"] else now
            vals = (f["categorie"], f["cible"], f["etat"], _s(f["valeur"]), _s(f["seuil"]), redact(f["detail"], 300), f["source"],
                    f["impact"], f["diagnostic"], now, depuis, bad, good)
            self.db.execute("INSERT INTO controles(controle, categorie, cible, etat, valeur, seuil, detail, source, impact, diagnostic, ts, "
                            "depuis, consecutifs, ok_consecutifs) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(controle) DO UPDATE SET "
                            "categorie=excluded.categorie, cible=excluded.cible, etat=excluded.etat, valeur=excluded.valeur, seuil=excluded.seuil, "
                            "detail=excluded.detail, source=excluded.source, impact=excluded.impact, diagnostic=excluded.diagnostic, ts=excluded.ts, "
                            "depuis=excluded.depuis, consecutifs=excluded.consecutifs, ok_consecutifs=excluded.ok_consecutifs", (f["controle"], *vals))
            inc = self.db.one("SELECT * FROM incidents WHERE controle=? AND etat='ouvert'", (f["controle"],))
            if inc and f["etat"] in GRAVE:
                self.db.execute("UPDATE incidents SET derniere=?, occurrences=occurrences+1, niveau=?, mesure=?, titre=? WHERE id=?",
                                (now, f["etat"], _s(f["valeur"]), f"{f['cible']} : {redact(f['detail'], 200)}", inc["id"]))
            elif inc and f["etat"] == "ok" and good >= back:
                self.db.execute("UPDATE incidents SET etat='résolu', resolu=? WHERE id=?", (now, inc["id"]))
                ctx["ev"].append({"source": "surveillance", "service": f["cible"], "gravite": "information",
                                  "message": f"incident résolu : {inc['titre']}", "ts": now, "ref": f"incident n° {inc['id']}"})
            elif not inc and f["etat"] in GRAVE and bad >= conf.get(f["etat"], 1):
                first = now if bad <= 1 else (prev.get("depuis") or now)
                ctxt = self._correlate(first, f)
                cur = self.db.execute("INSERT INTO incidents(controle, categorie, niveau, titre, ouvert, derniere, occurrences, etat, mesure, seuil, "
                                      "source, impact, diagnostic, contexte) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                      (f["controle"], f["categorie"], f["etat"], f"{f['cible']} : {redact(f['detail'], 200)}", first, now, bad,
                                       "ouvert", _s(f["valeur"]), _s(f["seuil"]), f["source"], f["impact"], f["diagnostic"],
                                       json.dumps(ctxt, ensure_ascii=False, default=str)))
                opened.append({"id": cur.lastrowid, "niveau": f["etat"], "titre": f"{f['cible']} : {f['detail']}"})
        # contrôles disparus (mission terminée, modèle retiré…) : incident clos, ligne retirée — sauf si une section a échoué
        if not any(f["controle"].startswith("collecteur:") and f["etat"] == "inconnu" for f in ctx["f"]):
            seen = {f["controle"] for f in ctx["f"]}
            for c in self.db.rows("SELECT controle FROM controles WHERE ts < ?", (now,)):
                if c["controle"] in seen:
                    continue
                for inc in self.db.rows("SELECT id, titre FROM incidents WHERE controle=? AND etat='ouvert'", (c["controle"],)):
                    self.db.execute("UPDATE incidents SET etat='résolu', resolu=?, titre=? WHERE id=?",
                                    (now, inc["titre"] + " (condition disparue)", inc["id"]))
                    ctx["ev"].append({"source": "surveillance", "service": c["controle"].split(":")[1] if ":" in c["controle"] else "",
                                      "gravite": "information", "message": f"incident résolu : {inc['titre']} (condition disparue)",
                                      "ts": now, "ref": f"incident n° {inc['id']}"})
                self.db.execute("DELETE FROM controles WHERE controle=?", (c["controle"],))
        if ctx["ev"]:                                       # événements « incident résolu » ajoutés ci-dessus
            tail = [e for e in ctx["ev"] if e["source"] == "surveillance" and e["message"].startswith("incident résolu")]
            ctx["ev"] = tail
            self._events(ctx)
        return opened

    def _correlate(self, first: float, f: dict) -> dict:
        dep = self.db.rows("SELECT ts, type, service, detail FROM deploiements WHERE ts BETWEEN ? AND ? ORDER BY ts", (first - 1800, first + 300))
        inc = self.db.rows("SELECT id, controle, niveau, titre, ouvert FROM incidents WHERE ouvert BETWEEN ? AND ? AND controle != ?",
                           (first - 900, first + 900, f["controle"]))
        ev = self.db.rows("SELECT service, gravite, message, occurrences, derniere, ref FROM evenements WHERE derniere BETWEEN ? AND ? "
                          "AND gravite != 'information' ORDER BY occurrences DESC LIMIT 5", (first - 1800, first + 300))
        return {"deploiements_ou_redemarrages": dep, "incidents_proches": inc, "evenements_proches": ev}

    # ------------------------------------------------------------------------------------------------ ntfy (préparé, inactif)
    def _notify(self, opened: list[dict]) -> dict:
        n = self.s["ntfy"]
        lvl = NIVEAUX.index(n.get("niveau_min", "critique")) if n.get("niveau_min") in NIVEAUX else 3
        todo = [o for o in opened if NIVEAUX.index(o["niveau"]) >= lvl]
        if not todo:
            return {"a_notifier": 0}
        if not n.get("actif") or not n.get("commande"):
            return {"a_notifier": len(todo), "envoyees": 0, "raison": "notifications ntfy inactives (accord du propriétaire requis)"}
        sent = 0
        for o in todo:                                                    # message sans détail sensible : niveau + titre expurgé
            msg = notification_text(o)
            if self.env.run([*str(n["commande"]).split(), msg], timeout=10) is not None:
                sent += 1
                self.db.execute("UPDATE incidents SET notifie=1 WHERE id=?", (o["id"],))
        return {"a_notifier": len(todo), "envoyees": sent}


def notification_text(o: dict) -> str:
    return redact(f"FYGO surveillance — {o['niveau']} : {o['titre']}", 180)


def _s(v):
    return None if v is None else str(v)


def _count(items, key):
    out = {}
    for i in items:
        out[i.get(key)] = out.get(i.get(key), 0) + 1
    return out


def _score(d) -> tuple[float | None, str]:
    """Score en % d'un fichier d'évaluation enregistré (formats hétérogènes) ; None si non reconnu."""
    if not isinstance(d, dict):
        return None, "format non reconnu"
    if isinstance(d.get("passed"), (int, float)) and d.get("total"):
        return round(100 * d["passed"] / d["total"], 1), f"{d['passed']} / {d['total']} réussis"
    if isinstance(d.get("chosen_ok"), (int, float)) and d.get("questions"):
        return round(100 * d["chosen_ok"] / d["questions"], 1), f"base choisie juste {d['chosen_ok']} / {d['questions']}"
    sm = d.get("summary")
    if isinstance(sm, dict):
        for k in ("ok", "passed", "reussis"):
            if isinstance(sm.get(k), (int, float)) and sm.get("total"):
                return round(100 * sm[k] / sm["total"], 1), f"{sm[k]} / {sm['total']}"
    return None, "score non lisible dans ce format"


class _RoConn:
    """Connexion en lecture seule : le schéma et les migrations de l'Observatoire deviennent sans effet (la base de
    production n'est jamais modifiée par la surveillance)."""

    def __init__(self, conn):
        self.conn = conn

    def executescript(self, sql):
        return None

    def execute(self, sql, args=()):
        if sql.lstrip().split(None, 1)[0].upper() not in ("SELECT", "PRAGMA", "WITH"):
            return self.conn.execute("SELECT 1 WHERE 0")
        return self.conn.execute(sql, args)

    def commit(self):
        return None


def _RoIntel(path: Path):
    """IntelDB en lecture seule pour Observatoire.controle() : mode=ro, schéma et migrations sans effet."""
    import sqlite3
    import threading
    from ..intel.db import IntelDB

    class RoIntel(IntelDB):
        def __init__(self, p):                                       # noqa: D401 — pas d'appel au constructeur (il écrit)
            self.path = p
            self._conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self.db = _RoConn(self._conn)
            self._lock = threading.RLock()

        def execute(self, sql, args=()):
            raise PermissionError("lecture seule")
    return RoIntel(path)


def _process(orch, shim, mid) -> dict:
    """État réel du processus d'une mission (V0.19), sans jamais faire échouer la section."""
    try:
        return orch.process(shim, mid) if hasattr(orch, "process") else {}
    except Exception:                                                        # noqa: BLE001
        return {}
