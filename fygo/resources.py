"""Gestionnaire de ressources GPU (V0.12, EXPÉRIMENTAL) — inventaire réel, prévision, politique en mode PROPOSITION.

Lecture seule de la machine :
- routeur llama-server : `GET /models` uniquement (état et mémoire estimée par modèle). JAMAIS `GET /slots` : l'essai
  isolé `scripts/essai-veille.py` montre que cette lecture est transmise à l'instance du modèle et repousse sa mise en veille
  (docs/V012-RESSOURCES.md § 2) ;
- processus : `/proc/<pid>/cmdline` (alias, port, fichier du modèle), `/proc/<pid>/status` (mémoire résidente),
  `/proc/<pid>/fdinfo/*` (mémoire GPU attribuée au processus par le pilote amdgpu : `drm-memory-vram`, `drm-memory-gtt`) ;
- sysfs amdgpu : `mem_info_vram_used/total`, `mem_info_gtt_used/total` ;
- journal de fygo-llm : dernière activité de chaque instance (`launch_slot_`, `release`, veille, réveil, chargement).

Rien ici ne charge, ne décharge ni ne modifie un modèle. Une proposition de déchargement décrit la requête qui le ferait
(`POST /models/unload`) mais ne l'envoie pas : la décision appartient au propriétaire.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GIB = 2**30

# Coûts de chargement mesurés (médianes du journal de fygo-llm, 13 au 20/11, scripts/charge-modeles.py, docs/V011-ROUTAGE.md).
# Le réveil après mise en veille recharge les poids : même coût (réveils mesurés : 20b 4,05 s, qwen3.6 8,3 s, embed 0,67 s).
LOAD_S = {"gpt-oss-20b": 4.0, "qwen3.6-35b-a3b": 8.0, "gpt-oss-120b": 21.1, "embed": 0.7, "rerank": 1.0}
LOAD_S_PER_GIB = 0.4          # à défaut de mesure : ≈ 0,35 à 0,4 s par Gio d'après les trois mesures ci-dessus

# Politique recommandée (docs/V012-RESSOURCES.md § 5) : paramètres par défaut, surchargés par [resources] dans fygo.toml.
DEFAULTS = {
    "unload_min_idle_s": 120,          # un modèle utilisé il y a moins de 2 min n'est jamais proposé au déchargement
    "queue_max_s": 1800,               # une image attend au plus 30 min qu'une ressource se libère, puis est refusée
    "reuse_tau_s": 900,                # décroissance de la probabilité de réutilisation (score de conservation)
    "journal_window": "24 hours ago",
}

SPAWN = re.compile(r"spawning server instance with name=(\S+) on port (\d+)")
INST = re.compile(r"^\[(\d+)\] ")
ACTIVITY = ("launch_slot_", "release: id", "print_timing")


def _f(x, nd=2):
    return None if x is None else round(x, nd)


# --- lectures de la machine -----------------------------------------------------------------------------------------
def gpu_memory(sys_root: str = "/sys/class/drm") -> dict:
    """Mémoire GPU (sysfs amdgpu), en Gio : VRAM (réservée au GPU) et GTT (mémoire système prêtée au GPU)."""
    for card in sorted(Path(sys_root).glob("card[0-9]")):
        dev = card / "device"
        try:
            g = {k: int((dev / f"mem_info_{k}").read_text()) for k in ("vram_total", "vram_used", "gtt_total", "gtt_used")}
        except (OSError, ValueError):
            continue
        return {"carte": card.name, **{f"{k}_gio": round(v / GIB, 2) for k, v in g.items()},
                "vram_libre_gio": round((g["vram_total"] - g["vram_used"]) / GIB, 2)}
    return {}


def ram(proc_root: str = "/proc") -> dict:
    try:
        with open(f"{proc_root}/meminfo") as fh:
            mem = {l.split(":")[0]: int(l.split()[1]) for l in fh if ":" in l}
        return {"totale_gio": round(mem["MemTotal"] / 2**20, 2), "disponible_gio": round(mem["MemAvailable"] / 2**20, 2),
                "swap_utilise_gio": round((mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)) / 2**20, 2)}
    except (OSError, KeyError, ValueError):
        return {}


def _kib(v: str) -> int:
    """« 12 KiB » / « 2048 KiB » / « 3 MiB » → octets."""
    n, *u = v.split()
    mult = {"": 1, "B": 1, "KiB": 2**10, "MiB": 2**20, "GiB": 2**30}.get(u[0] if u else "", 1)
    return int(n) * mult


def drm_memory(pid: int | str, proc_root: str = "/proc") -> dict:
    """Mémoire GPU attribuée par le pilote à un processus (fdinfo DRM, un client compté une fois) : {vram, gtt} en octets."""
    seen, out = set(), {"vram": 0, "gtt": 0}
    for fd in Path(f"{proc_root}/{pid}/fdinfo").glob("*"):
        try:
            txt = fd.read_text()
        except OSError:
            continue
        if "drm-client-id" not in txt:
            continue
        kv = {l.split(":", 1)[0].strip(): l.split(":", 1)[1].strip() for l in txt.splitlines() if ":" in l}
        cid = (kv.get("drm-pdev"), kv.get("drm-client-id"))
        if cid in seen:
            continue
        seen.add(cid)
        for k in ("vram", "gtt"):
            v = kv.get(f"drm-memory-{k}") or kv.get(f"drm-resident-{k}")
            if v:
                try:
                    out[k] += _kib(v)
                except ValueError:
                    pass
    return out


def _arg(argv: list[str], *names: str) -> str | None:
    for i, a in enumerate(argv):
        if a in names and i + 1 < len(argv):
            return argv[i + 1]
    return None


def processes(port: int = 8080, proc_root: str = "/proc") -> dict:
    """Routeur llama-server écoutant sur `port` et ses instances (processus enfants), avec leur mémoire mesurée."""
    procs = {}
    for d in Path(proc_root).iterdir():
        if not d.name.isdigit():
            continue
        try:
            argv = (d / "cmdline").read_bytes().split(b"\0")
            argv = [a.decode(errors="replace") for a in argv if a]
            if not argv or os.path.basename(argv[0]) != "llama-server":
                continue
            st = {l.split(":")[0]: l.split(":", 1)[1].strip() for l in (d / "status").read_text().splitlines() if ":" in l}
        except OSError:
            continue
        kb = lambda k: int(st.get(k, "0 kB").split()[0]) * 1024          # noqa: E731
        procs[int(d.name)] = {"pid": int(d.name), "ppid": int(st.get("PPid", "0")), "argv": argv,
                              "port": _arg(argv, "--port"), "alias": _arg(argv, "--alias"), "fichier": _arg(argv, "--model", "-m"),
                              "rss": kb("VmRSS"), "rss_anon": kb("RssAnon"), "swap": kb("VmSwap")}
    router = next((p for p in procs.values() if p["port"] == str(port) and "--models-preset" in p["argv"]), None)
    inst = {}
    if router:
        for p in procs.values():
            if p["ppid"] == router["pid"] and p["alias"]:
                mem = drm_memory(p["pid"], proc_root)
                inst[p["alias"]] = {"pid": p["pid"], "port": p["port"], "fichier": os.path.basename(p["fichier"] or ""),
                                    "vram_gio": round(mem["vram"] / GIB, 2), "gtt_gio": round(mem["gtt"] / GIB, 2),
                                    "gpu_gio": round((mem["vram"] + mem["gtt"]) / GIB, 2),
                                    "ram_gio": round(p["rss_anon"] / GIB, 2), "swap_gio": round(p["swap"] / GIB, 2)}
    return {"routeur": {"pid": router["pid"], "port": port} if router else None, "instances": inst}


def gpu_processes(proc_root: str = "/proc", exclude: set | None = None, min_gio: float = 0.25) -> list[dict]:
    """Autres consommateurs du GPU (bancs, instances d'essai, génération d'image, bureau) : fdinfo DRM de chaque processus
    lisible ; ceux du routeur sont exclus. Explique la mémoire « hors modèles » que le routeur ne réserve pas."""
    out = []
    for d in Path(proc_root).iterdir():
        if not d.name.isdigit() or int(d.name) in (exclude or set()):
            continue
        try:
            mem = drm_memory(d.name, proc_root)
            if (mem["vram"] + mem["gtt"]) / GIB < min_gio:
                continue
            comm = (d / "comm").read_text().strip()
        except OSError:
            continue
        out.append({"pid": int(d.name), "commande": comm, "vram_gio": round(mem["vram"] / GIB, 2), "gtt_gio": round(mem["gtt"] / GIB, 2)})
    return sorted(out, key=lambda x: -(x["vram_gio"] + x["gtt_gio"]))


def router_models(cfg, timeout: float = 2.0) -> dict:
    """État de chaque modèle d'après le routeur : `GET /models` SEULEMENT (lecture ; jamais /slots, jamais d'écriture)."""
    base, key = cfg.endpoint("local")
    root = base.rstrip("/").removesuffix("/v1")
    req = urllib.request.Request(root + "/models", headers={"Authorization": f"Bearer {key}"} if key else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except Exception as e:                                   # noqa: BLE001
        return {"_erreur": f"routeur injoignable : {type(e).__name__}"}
    out = {}
    for m in data.get("data", []):
        mem = m.get("memory") or {}
        eff = mem.get("effective") or mem.get("max") or {}
        dev = sum(x.get("model", 0) + x.get("context", 0) + x.get("compute", 0) for x in eff.get("devices", []) if x.get("kind") == "device")
        out[m["id"]] = {"etat": (m.get("status") or {}).get("value", "inconnu"),
                        "gpu_estime_gio": round(dev / GIB, 2) if dev else None, "n_ctx": eff.get("n_ctx")}
    return out


def journal_lines(since: str, unit: str = "fygo-llm", full: bool = False):
    """Lignes utiles du journal (horodatage unix, message) ; filtrées par journalctl pour rester rapide. Lecture seule.
    `full` : ajoute les mesures de durée des requêtes (`print_timing`), pour rejouer une trace."""
    pat = "spawning server instance|sleeping state|model loaded|launch_slot_|release: id|evicting|stopping model instance"
    if full:
        pat += "|eval time ="
    try:
        p = subprocess.run(["journalctl", "--user", "-u", unit, "--since", since, "--no-pager", "-o", "short-unix", "--grep", pat],
                           capture_output=True, text=True, timeout=300 if full else 60, errors="replace")
    except (OSError, subprocess.SubprocessError):
        return []
    rx = re.compile(r"^(\d+\.\d+) \S+ [^:]+: (.*)$")
    return [(float(m.group(1)), m.group(2)) for m in map(rx.match, p.stdout.splitlines()) if m]


def activity(lines, ports: dict[str, str] | None = None) -> dict:
    """Dernière activité par modèle d'après le journal. `ports` : port → modèle déjà connu (processus vivants), car la ligne
    de création d'une instance peut être plus ancienne que la fenêtre lue."""
    port_model = dict(ports or {})
    out: dict[str, dict] = {}
    for ts, msg in lines:
        s = SPAWN.search(msg)
        if s:
            port_model[s.group(2)] = s.group(1)
            continue
        i = INST.match(msg)
        if not i or i.group(1) not in port_model:
            continue
        r = out.setdefault(port_model[i.group(1)], {})
        if any(a in msg for a in ACTIVITY):
            r["derniere_activite"] = ts
        elif "model loaded" in msg:
            r["dernier_chargement"] = ts
        elif "handle_sleep: server is entering" in msg:
            r["derniere_veille"] = ts
        elif "handle_sleep: server is exiting" in msg:
            r["dernier_reveil"] = ts
    return out


# --- inventaire -----------------------------------------------------------------------------------------------------
def load_cost(name: str, gpu_gio: float | None = None) -> tuple[float, str]:
    if name in LOAD_S:
        return LOAD_S[name], "mesuré (journal fygo-llm, médiane)"
    return round((gpu_gio or 10) * LOAD_S_PER_GIB, 1), "estimé (0,4 s par Gio)"


def settings(cfg) -> dict:
    return {**DEFAULTS, **(cfg.get("resources", {}) or {})}


def inventory(cfg, *, now: float | None = None, router: dict | None = None, procs: dict | None = None,
              journal: list | None = None, gpu: dict | None = None, mem: dict | None = None, others: list | None = None) -> dict:
    """Inventaire réel : modèles chargés, mémoire mesurée et estimée, inactivité, coût de rechargement. Les paramètres
    permettent d'imposer un état (tests) ; sinon tout est lu sur la machine."""
    now = time.time() if now is None else now
    s = settings(cfg)
    port = int(cfg.get("llm_server.port", 8080))
    idle_limit = float(cfg.get("llm_server.sleep_idle_seconds", 900))
    router = router_models(cfg) if router is None else router
    procs = processes(port) if procs is None else procs
    gpu = gpu_memory() if gpu is None else gpu
    mem = ram() if mem is None else mem
    ports = {v["port"]: k for k, v in procs.get("instances", {}).items() if v.get("port")}
    if others is None:
        mine = {v["pid"] for v in procs.get("instances", {}).values()} | {(procs.get("routeur") or {}).get("pid")}
        others = gpu_processes(exclude=mine)
    act = activity(journal_lines(s["journal_window"]) if journal is None else journal, ports)
    names = sorted(set(k for k in router if not k.startswith("_")) | set(procs.get("instances", {})))
    models, constats = [], []
    for n in names:
        r, p, a = router.get(n, {}), procs.get("instances", {}).get(n), act.get(n, {})
        etat = r.get("etat") or ("processus présent" if p else "inconnu")
        last = a.get("derniere_activite")
        cost, src = load_cost(n, r.get("gpu_estime_gio"))
        m = {"nom": n, "etat": etat, "pid": p and p["pid"], "gpu_mesure_gio": p and p["gpu_gio"], "vram_gio": p and p["vram_gio"],
             "gtt_gio": p and p["gtt_gio"], "ram_processus_gio": p and p["ram_gio"], "gpu_estime_gio": r.get("gpu_estime_gio"),
             "derniere_activite": last, "inactif_depuis_s": max(0, round(now - last)) if last else None,
             "fenetre_journal": s["journal_window"], "cout_rechargement_s": cost, "source_cout": src}
        if etat == "loaded" and last and now - last > idle_limit + 120:
            m["anomalie"] = (f"chargé et inactif depuis {round((now - last) / 60)} min, au-delà de la mise en veille "
                             f"({idle_limit:g} s) : une lecture répétée de /slots (portail, conseil) peut la repousser")
            constats.append(f"{n} : {m['anomalie']}")
        if etat == "loaded" and not last:
            m["inactif_depuis_s"] = None
            m["note"] = f"aucune activité dans la fenêtre du journal ({s['journal_window']}) : inactif depuis plus longtemps, ou journal illisible"
        if etat in ("sleeping", "unloaded") and p and p["ram_gio"] >= 1:
            constats.append(f"{n} : en veille mais {p['ram_gio']} Gio de mémoire système encore résidente (cache d'invites)")
        models.append(m)
    used_models = sum(m["gpu_mesure_gio"] or 0 for m in models)
    gpu_used = (gpu.get("vram_used_gio") or 0) + (gpu.get("gtt_used_gio") or 0) if gpu else None
    return {"date": now, "lecture_seule": True, "mode": "proposition",
            "sources": ["GET /models (routeur, lecture)", "/proc (processus, fdinfo DRM)", "sysfs amdgpu", "journal fygo-llm"],
            "routeur": {"port": port, "pid": (procs.get("routeur") or {}).get("pid"), "erreur": router.get("_erreur")},
            "gpu": gpu, "ram": mem, "modeles": models, "autres_processus_gpu": others,
            "totaux": {"gpu_modeles_gio": round(used_models, 2),
                       "gpu_utilise_gio": _f(gpu_used),
                       "gpu_hors_modeles_gio": _f(gpu_used - used_models) if gpu_used is not None else None},
            "politique": {k: s[k] for k in ("unload_min_idle_s", "queue_max_s")} | {"sleep_idle_seconds": idle_limit},
            "constats": constats}


# --- prévision ------------------------------------------------------------------------------------------------------
def predict(cfg, op: str, inv: dict) -> dict:
    """Besoin mémoire d'une opération AVANT de la lancer. `op` : `llm:MODELE` (ou le nom seul), `rag[:MODELE]`,
    `image[:MODELE]`, `video[:MODELE]`, `donnees`. Retourne la mémoire GPU supplémentaire nécessaire (ce qui est déjà
    chargé et éveillé ne coûte rien) et le temps de chargement attendu."""
    kind, _, arg = op.partition(":")
    byname = {m["nom"]: m for m in inv.get("modeles", [])}

    def llm(name):
        m = byname.get(name, {})
        if m.get("etat") == "loaded":
            return 0.0, 0.0, f"{name} déjà chargé"
        est = m.get("gpu_estime_gio")
        if est is None:
            spec = cfg.models().get(name)
            f = cfg.path("models", "~/models") / spec.file if spec and spec.file else None
            est = round(f.stat().st_size / GIB * 1.1 + 1, 2) if f and f.exists() else None
        if est is None:
            raise ValueError(f"modèle inconnu ou sans estimation : {name}")
        cost, _ = load_cost(name, est)
        return est, cost, f"{name} {'en veille' if m.get('etat') == 'sleeping' else 'non chargé'} : {est} Gio (estimation du routeur), {cost} s"

    default_chat = str(cfg.get("resources.default_chat", "gpt-oss-20b"))
    if kind in ("image", "video"):
        from .creative import Creative
        cr = Creative(cfg, None)
        task = "txt2vid" if kind == "video" else "txt2img"
        specs = cr.cfg.get("creative.models", {}) or {}
        cands = [(n, m) for n, m in specs.items() if task in (m.get("tasks") or []) and (not arg or n == arg)]
        if not cands:
            raise ValueError(f"aucun modèle multimédia pour {kind}" + (f" ({arg})" if arg else ""))
        name, spec = min(cands, key=lambda x: float(x[1].get("memory_gb", 99)))
        need, margin = float(spec.get("memory_gb", 8)), float(cfg.get("creative.gpu_margin_gb", 4))
        return {"operation": op, "gpu_gio": need + margin, "ram_gio": need + margin, "chargement_s": 0.0,
                "detail": [f"{name} : {need:g} Gio déclarés + marge {margin:g} (contrôle d'admission de FYGO Creative)"],
                "regle": "mémoire GPU libre ET RAM disponible ≥ besoin + marge"}
    if kind == "rag":
        parts = [llm("embed"), llm("rerank"), llm(arg or default_chat)]
    elif kind == "donnees":
        parts = [llm(arg or default_chat)]           # les calculs sont faits par le code (CPU) ; le modèle explique
    elif kind == "llm":
        parts = [llm(arg)]
    else:
        parts = [llm(op)]
    return {"operation": op, "gpu_gio": round(sum(p[0] for p in parts), 2), "ram_gio": 0.0,
            "chargement_s": round(sum(p[1] for p in parts), 1), "detail": [p[2] for p in parts],
            "regle": "routeur : mémoire libre après chargement ≥ marge (memory_margin_mib), sinon éviction LRU d'un modèle inactif"}


# --- politique ------------------------------------------------------------------------------------------------------
def keep_score(idle_s: float, reload_s: float, gio: float, tau: float) -> float:
    """Valeur de conservation par Gio libéré : coût de rechargement × probabilité de réutilisation prochaine
    (décroissance exponentielle avec l'inactivité). Plus le score est bas, plus le modèle est bon à décharger."""
    return reload_s * math.exp(-max(idle_s, 0.0) / tau) / max(gio, 0.1)


def choose_victims(cands: list[dict], need_gio: float, tau: float = 900.0) -> list[dict]:
    """Modèles à décharger pour libérer `need_gio` : `cands` = [{nom, gio, inactif_s, cout_s}] (déjà filtrés : chargés,
    inactifs depuis assez longtemps, non occupés). Un seul modèle suffisant si possible (celui au plus faible coût attendu),
    sinon ajout glouton par score croissant. Liste vide si même tout décharger ne suffit pas."""
    if need_gio <= 0:
        return []
    for c in cands:
        c["score"] = keep_score(c["inactif_s"], c["cout_s"], c["gio"], tau)
    single = [c for c in cands if c["gio"] >= need_gio]
    if single:
        return [min(single, key=lambda c: c["score"] * c["gio"])]
    out, freed = [], 0.0
    for c in sorted(cands, key=lambda c: c["score"]):
        out.append(c)
        freed += c["gio"]
        if freed >= need_gio:
            return out
    return []


def propose(cfg, op: str, inv: dict | None = None) -> dict:
    """Décision en MODE PROPOSITION pour lancer `op` maintenant : lancer, libérer puis lancer (déchargements proposés,
    NON exécutés), mettre en file d'attente, ou refuser. Rien n'est envoyé au routeur."""
    inv = inventory(cfg) if inv is None else inv
    s = settings(cfg)
    need = predict(cfg, op, inv)
    gpu = inv.get("gpu") or {}
    free = gpu.get("vram_libre_gio")
    out = {"operation": op, "mode": "proposition", "execute": False, "besoin": need, "vram_libre_gio": free, "actions": [], "raisons": []}
    if free is None:
        out.update(decision="refuser", raisons=["mémoire GPU illisible : aucune décision sans mesure"])
        return out
    margin = 0.0 if op.split(":")[0] in ("image", "video") else float(cfg.get("llm_server.memory_margin_mib", 0)) / 1024
    missing = round(need["gpu_gio"] + margin - free, 2)
    ram_av = (inv.get("ram") or {}).get("disponible_gio")
    if need["ram_gio"] and ram_av is not None and ram_av < need["ram_gio"]:
        out["raisons"].append(f"RAM disponible {ram_av} Gio < {need['ram_gio']:g} nécessaires : le contrôle d'admission refuserait aussi "
                              "pour la RAM (un modèle en veille garde son cache d'invites en mémoire système)")
    if missing <= 0 and not out["raisons"]:
        out.update(decision="lancer", raisons=[f"{free} Gio libres ≥ {need['gpu_gio'] + margin:g} nécessaires"])
        return out
    if missing <= 0:
        out["decision"] = "attendre"
        return out
    cands = [{"nom": m["nom"], "gio": m.get("gpu_mesure_gio") or m.get("gpu_estime_gio") or 0, "inactif_s": m["inactif_depuis_s"],
              "cout_s": m["cout_rechargement_s"]}
             for m in inv.get("modeles", []) if m.get("etat") == "loaded" and m.get("inactif_depuis_s") is not None
             and m["inactif_depuis_s"] >= float(s["unload_min_idle_s"])]
    victims = choose_victims(cands, missing, float(s["reuse_tau_s"]))
    base, _ = cfg.endpoint("local")
    root = base.rstrip("/").removesuffix("/v1")
    if victims:
        for v in victims:
            out["actions"].append({"action": "decharger", "modele": v["nom"], "libere_gio": v["gio"], "inactif_depuis_s": v["inactif_s"],
                                   "cout_rechargement_s": v["cout_s"], "execute": False,
                                   "requete": f"POST {root}/models/unload {{\"model\": \"{v['nom']}\"}} — NON ENVOYÉE (proposition)"})
        out.update(decision="liberer_puis_lancer")
        out["raisons"].append(f"il manque {missing} Gio ; déchargement proposé de {', '.join(v['nom'] for v in victims)} "
                              f"(inactifs, rechargement {sum(v['cout_s'] for v in victims):g} s au prochain usage)")
    else:
        out.update(decision="attendre", attente_max_s=s["queue_max_s"])
        out["raisons"].append(f"il manque {missing} Gio et aucun modèle chargé n'est inactif depuis {s['unload_min_idle_s']} s : "
                              f"file d'attente (au plus {s['queue_max_s']} s) au lieu d'un refus")
    return out


def describe(p: dict | None) -> str:
    """Une phrase lisible pour une proposition (message de refus du chat, journal)."""
    if not p or p.get("erreur") or not p.get("decision"):
        return ""
    if p["decision"] == "liberer_puis_lancer":
        acts = ", ".join(f"{a['modele']} (inactif depuis {round((a.get('inactif_depuis_s') or 0) / 60)} min, "
                         f"rechargement {a['cout_rechargement_s']:g} s)" for a in p.get("actions", []))
        return (f"Le gestionnaire de ressources propose, sans l'exécuter, de décharger {acts} : décision de l'administrateur "
                "(`fygo resources proposer image`).")
    if p["decision"] == "attendre":
        return "Aucun modèle n'est inactif depuis assez longtemps pour être déchargé : réessayez dans quelques minutes."
    return ""


_CACHE: dict = {}


def cached_snapshot(cfg, ttl: float = 20.0) -> dict:
    """Instantané gardé `ttl` s : plusieurs pages ouvertes ne multiplient ni les lectures du journal ni celles du routeur."""
    hit = _CACHE.get(id(cfg))
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    snap = snapshot(cfg)
    _CACHE[id(cfg)] = (time.time(), snap)
    return snap


def snapshot(cfg) -> dict:
    """Charge utile de `GET /api/ressources` : inventaire réel + proposition pour une image (lecture seule)."""
    inv = inventory(cfg)
    try:
        img = propose(cfg, "image", inv)
    except Exception as e:                                   # noqa: BLE001
        img = {"erreur": f"{type(e).__name__}: {str(e)[:150]}"}
    return {**inv, "proposition_image": img}


# --- ligne de commande ------------------------------------------------------------------------------------------------
def add_parser(sub) -> None:
    p = sub.add_parser("resources", help="ressources GPU (EXPÉRIMENTAL, lecture seule) : etat ; prevoir OP ; proposer OP ; simuler")
    p.add_argument("action", choices=["etat", "prevoir", "proposer", "simuler"])
    p.add_argument("operation", nargs="?", default="image", help="llm:MODELE, rag[:MODELE], image[:MODELE], video, donnees")
    p.add_argument("--depuis", default=None, help="simuler : rejoue aussi le journal réel de fygo-llm depuis cette date (« 2026-11-13 »)")
    p.add_argument("--images", type=int, default=24, help="simuler : générations d'image ajoutées à la trace du journal (graine fixe)")
    p.add_argument("--json", action="store_true", help="sortie JSON")


def _text_inventory(inv: dict) -> str:
    g = inv.get("gpu") or {}
    L = [f"GPU : {g.get('vram_used_gio')} / {g.get('vram_total_gio')} Gio VRAM utilisés, {g.get('vram_libre_gio')} libres ; "
         f"GTT {g.get('gtt_used_gio')} / {g.get('gtt_total_gio')} Gio. RAM disponible {(inv.get('ram') or {}).get('disponible_gio')} Gio.",
         f"Routeur : port {inv['routeur']['port']}, pid {inv['routeur']['pid']}" + (f" — {inv['routeur']['erreur']}" if inv['routeur']['erreur'] else ""),
         "", f"{'modèle':18s} {'état':10s} {'GPU mesuré':>10s} {'estimé':>7s} {'RAM proc':>8s} {'inactif':>9s} {'recharge':>8s}"]
    for m in inv["modeles"]:
        idle = "—" if m["inactif_depuis_s"] is None else (f"{m['inactif_depuis_s'] // 60} min" if m["inactif_depuis_s"] >= 60 else f"{m['inactif_depuis_s']} s")
        L.append(f"{m['nom'][:18]:18s} {m['etat'][:10]:10s} {str(m['gpu_mesure_gio'] if m['gpu_mesure_gio'] is not None else '—'):>10s} "
                 f"{str(m['gpu_estime_gio'] or '—'):>7s} {str(m['ram_processus_gio'] if m['ram_processus_gio'] is not None else '—'):>8s} "
                 f"{idle:>9s} {m['cout_rechargement_s']:>6.1f} s")
    t = inv["totaux"]
    L.append(f"\nModèles : {t['gpu_modeles_gio']} Gio GPU ; hors modèles du routeur : {t['gpu_hors_modeles_gio']} Gio (bureau, autres processus).")
    for c in inv["constats"]:
        L.append("constat : " + c)
    return "\n".join(L)


def cli(a) -> int:
    from .config import Config
    cfg = Config()
    if a.action == "simuler":
        from . import ressim
        res = {k: ressim.compare(v) for k, v in ressim.scenarios().items()}
        if a.depuis:
            tr = ressim.trace_from_journal(journal_lines(a.depuis, full=True))
            res[f"journal réel depuis {a.depuis} + {a.images} images"] = ressim.compare(ressim.inject_images(tr, a.images))
        print(json.dumps(res, ensure_ascii=False, indent=1) if a.json else
              "SIMULATION (aucun modèle chargé ni déchargé)\n" + ressim.summary_table(res))
        return 0
    inv = inventory(cfg)
    if a.action == "etat":
        print(json.dumps(inv, ensure_ascii=False, indent=1) if a.json else _text_inventory(inv))
    elif a.action == "prevoir":
        print(json.dumps(predict(cfg, a.operation, inv), ensure_ascii=False, indent=1))
    else:
        r = propose(cfg, a.operation, inv)
        if a.json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f"PROPOSITION (rien n'est exécuté) pour « {a.operation} » : {r['decision']}")
            for x in r["raisons"]:
                print("  - " + x)
            for x in r["actions"]:
                print(f"  → {x['action']} {x['modele']} : libère {x['libere_gio']} Gio, inactif depuis {x['inactif_depuis_s']} s, "
                      f"rechargement {x['cout_rechargement_s']} s ; {x['requete']}")
    return 0
