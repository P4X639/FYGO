"""Simulation des politiques de mémoire GPU (V0.12) — rejoue des traces sans rien charger ni décharger.

Modèle du routeur llama-server (b12418, mesuré dans le journal de fygo-llm) :
- un modèle sert une requête à la fois (`parallel = 1`) : les suivantes font la queue ;
- un modèle inactif depuis `veille_s` s'endort : sa mémoire GPU est libérée, le réveil coûte un rechargement complet ;
- charger ou réveiller un modèle exige mémoire libre − besoin ≥ marge (`memory_margin_mib`) et au plus `models_max`
  instances ; sinon le routeur évince l'instance inactive la moins récemment utilisée (LRU), ou attend qu'une se libère ;
- une génération d'image (FYGO Creative) n'est connue du routeur que par la mémoire qu'elle occupe ; son contrôle
  d'admission exige mémoire GPU libre ≥ besoin déclaré + marge.

Approximation assumée : les demandes sont traitées dans leur ordre d'arrivée ; une image mise en file ne « voit » pas les
requêtes LLM arrivées pendant son attente (elle peut donc partir un peu trop tôt). Ce biais est commun à toutes les
stratégies comparées.
"""
from __future__ import annotations

import bisect
import random
import re
import statistics
from dataclasses import dataclass, field

from .resources import LOAD_S, choose_victims

# Mémoire GPU par modèle (Gio) : mesurée par processus (fdinfo DRM, VRAM + GTT, 20/11) quand le modèle était chargé
# (20b, embed, rerank) ; sinon estimation « effective » du routeur (GET /models), qui sous-estime de 0,2 à 1 Gio.
MEM_GIO = {"gpt-oss-20b": 12.5, "qwen3.6-35b-a3b": 21.3, "gpt-oss-120b": 59.7, "embed": 1.7, "rerank": 1.7, "qwen3.8-27b": 18.0}
TOTAL_GIO = 96.0
BASE_GIO = 1.3                   # bureau, routeur, pilotes : VRAM utilisée sans aucun modèle (mesuré, 20/11)
ROUTER_MARGIN_GIO = 16.0         # memory_margin_mib = 16384 (fygo.toml)
MODELS_MAX = 4
IMAGE = {"besoin": 8.0, "marge": 4.0, "occupe": 10.0, "duree_s": 33.0}   # Z-Image Turbo : 8 déclarés + 4 ; ≈ 4 VRAM + 6 GTT mesurés ; 32–34 s


@dataclass
class Strategy:
    nom: str
    veille_s: dict = field(default_factory=dict)       # modèle → délai de mise en veille ; « * » par défaut ; None = jamais
    lecteur_slots_s: float | None = None               # une lecture /slots toutes les N s repousse la veille des modèles chargés
    liberer_avant_image: bool = False                  # décharger des modèles inactifs pour une image
    file_image: bool = False                           # file d'attente au lieu d'un refus sec
    inactif_min_s: float = 120.0
    file_max_s: float = 1800.0
    tau_s: float = 900.0
    description: str = ""

    def sleep_after(self, m: str) -> float | None:
        if self.lecteur_slots_s is not None:
            return None
        return self.veille_s.get(m, self.veille_s.get("*", 900.0))


def strategies() -> list[Strategy]:
    return [
        Strategy("A. actuelle constatée", {"*": 900}, lecteur_slots_s=15,
                 description="veille 900 s, mais un portail ouvert lit /slots toutes les 15 s : les modèles chargés ne s'endorment plus ; refus sec"),
        Strategy("B. actuelle corrigée", {"*": 900}, description="veille 900 s effective (plus de lecture /slots) ; refus sec"),
        Strategy("C. veille agressive", {"*": 120}, description="veille 120 s pour tous les modèles ; refus sec"),
        Strategy("D. déchargement à la demande", {"*": 900}, liberer_avant_image=True, file_image=True,
                 description="veille 900 s ; avant une image, déchargement d'un modèle inactif (≥ 120 s) ; file d'attente sinon"),
        Strategy("E. adaptative", {"*": 900, "qwen3.6-35b-a3b": 300, "gpt-oss-120b": 300, "qwen3.8-27b": 300},
                 liberer_avant_image=True, file_image=True,
                 description="D + veille 300 s pour les modèles ≥ 18 Gio (rechargement 8 à 21 s), 900 s pour les petits"),
    ]


@dataclass
class Inst:
    state: str = "unloaded"            # loaded | sleeping | unloaded
    busy_until: float = 0.0
    last_end: float = -1e18
    last_use: float = -1e18
    asleep_at: float | None = None
    gone_at: float = -1e18             # dernière fois où sa mémoire a été libérée (veille, éviction, déchargement)


class Sim:
    def __init__(self, st: Strategy, mem=None, load=None, external=None):
        self.st = st
        self.external = list(external or [])               # [(début, fin, Gio)] : mémoire GPU hors routeur (banc, autre service)
        self.mem = {**MEM_GIO, **(mem or {})}
        self.load = {**LOAD_S, **(load or {})}
        self.inst: dict[str, Inst] = {}
        self.images: list[tuple[float, float]] = []          # (début, fin) des générations
        self.waits: list[float] = []
        self.waits_by: dict[str, list[float]] = {}
        self.c = {"chargements": 0, "reveils": 0, "evictions_lru": 0, "dechargements_image": 0, "rechargements_rapproches": 0,
                  "images": 0, "images_refusees": 0, "images_attente_s": [], "gio_h_inactifs": 0.0, "veilles": 0}

    # --- état -----------------------------------------------------------------------------------------------------
    def _close_idle(self, m: str, i: Inst, t_end: float) -> None:
        """Mémoire immobilisée par un modèle chargé sans servir, de sa dernière requête à `t_end`."""
        start = max(i.last_end, i.last_use)
        if t_end > start:
            self.c["gio_h_inactifs"] += self.mem.get(m, 10) * (t_end - start) / 3600

    def advance(self, t: float) -> None:
        for m, i in self.inst.items():
            if i.state != "loaded" or i.busy_until > t:
                continue
            delay = self.st.sleep_after(m)
            if delay is not None and i.last_end + delay <= t:
                ts = i.last_end + delay
                self._close_idle(m, i, ts)
                i.state, i.asleep_at, i.gone_at = "sleeping", ts, ts
                i.last_use = ts                       # la période inactive est comptée jusqu'ici
                self.c["veilles"] += 1

    def image_mem(self, t: float) -> float:
        return sum(IMAGE["occupe"] for a, b in self.images if a <= t < b)

    def used(self, t: float) -> float:
        return (BASE_GIO + sum(self.mem.get(m, 10) for m, i in self.inst.items() if i.state == "loaded") + self.image_mem(t)
                + sum(g for a, b, g in self.external if a <= t < b))

    def free(self, t: float) -> float:
        return TOTAL_GIO - self.used(t)

    def _next_event(self, t: float) -> float:
        cands = ([i.busy_until for i in self.inst.values() if i.busy_until > t] + [b for a, b in self.images if b > t]
                 + [x for a, b, _ in self.external for x in (a, b) if x > t])
        for m, i in self.inst.items():
            d = self.st.sleep_after(m)
            if i.state == "loaded" and d is not None and i.last_end + d > t:
                cands.append(i.last_end + d)
        return min(cands) if cands else t + 60.0

    def _evict(self, m: str, t: float, why: str) -> None:
        i = self.inst[m]
        if i.state == "loaded":
            self._close_idle(m, i, t)
        i.state, i.gone_at, i.asleep_at = "unloaded", t, None
        i.last_use = t
        self.c[why] += 1

    # --- requêtes ---------------------------------------------------------------------------------------------------
    def llm(self, t: float, m: str, d: float) -> float:
        self.advance(t)
        i = self.inst.setdefault(m, Inst())
        start = max(t, i.busy_until)
        if i.state != "loaded":
            need = self.mem.get(m, 10)
            for _ in range(100000):
                self.advance(start)
                count = sum(1 for x in self.inst.values() if x.state in ("loaded", "sleeping"))
                need_slot = i.state == "unloaded" and count >= MODELS_MAX
                need_mem = self.free(start) - need < ROUTER_MARGIN_GIO
                if not need_slot and not need_mem:
                    break
                # éviction LRU parmi les instances inactives ; pour de la mémoire, seule une instance éveillée en libère
                idle = [(max(x.last_end, x.last_use), n) for n, x in self.inst.items()
                        if n != m and x.busy_until <= start and (x.state == "loaded" or (need_slot and x.state == "sleeping"))]
                if idle:
                    self._evict(min(idle)[1], start, "evictions_lru")
                    continue
                start = self._next_event(start)
            if i.gone_at > -1e17 and start - i.gone_at < 600:
                self.c["rechargements_rapproches"] += 1
            self.c["reveils" if i.state == "sleeping" else "chargements"] += 1
            start += self.load.get(m, need * 0.4)
            i.state = "loaded"
            i.last_use = start
        else:
            self._close_idle(m, i, start)
            i.last_use = start
        end = start + d
        i.busy_until, i.last_end = end, end
        w = start - t
        self.waits.append(w)
        self.waits_by.setdefault(m, []).append(w)
        return w

    def image(self, t: float, dur: float | None = None) -> float | None:
        dur = dur or IMAGE["duree_s"]
        self.c["images"] += 1
        need = IMAGE["besoin"] + IMAGE["marge"]
        start = t
        deadline = t + (self.st.file_max_s if self.st.file_image else 0)
        while True:
            self.advance(start)
            busy_img = any(a <= start < b for a, b in self.images)
            free = self.free(start)
            if not busy_img and free >= need:
                break
            if not busy_img and self.st.liberer_avant_image:
                cands = [{"nom": n, "gio": self.mem.get(n, 10), "inactif_s": start - max(x.last_end, x.last_use), "cout_s": self.load.get(n, 4)}
                         for n, x in self.inst.items() if x.state == "loaded" and x.busy_until <= start
                         and start - x.last_end >= self.st.inactif_min_s]
                victims = choose_victims(cands, need - free, self.st.tau_s)
                if victims:
                    for v in victims:
                        self._evict(v["nom"], start, "dechargements_image")
                    continue
            if not self.st.file_image or start >= deadline:
                self.c["images_refusees"] += 1
                return None
            nxt = self._next_event(start)
            if self.st.liberer_avant_image:                 # instant où un modèle chargé devient « inactif depuis assez longtemps »
                ripe = [x.last_end + self.st.inactif_min_s for x in self.inst.values()
                        if x.state == "loaded" and x.last_end + self.st.inactif_min_s > start]
                nxt = min([nxt, *ripe])
            start = min(nxt, deadline)
        bisect.insort(self.images, (start, start + dur))
        self.c["images_attente_s"].append(start - t)
        return start - t

    def finish(self, t_end: float) -> dict:
        self.advance(t_end)
        for m, i in self.inst.items():
            if i.state == "loaded":
                self._close_idle(m, i, max(t_end, i.busy_until))
        w = sorted(self.waits)
        q = lambda p: round(w[min(len(w) - 1, int(p * (len(w) - 1)))], 2) if w else None     # noqa: E731
        att = self.c.pop("images_attente_s")
        return {"strategie": self.st.nom, "requetes_llm": len(w),
                "attente_llm_moyenne_s": round(statistics.mean(w), 3) if w else None, "attente_llm_p95_s": q(0.95),
                "attente_llm_p99_s": q(0.99), "attente_llm_max_s": q(1.0), "attente_llm_totale_s": round(sum(w), 1),
                "requetes_retardees": sum(1 for x in w if x > 0.5),
                **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in self.c.items()},
                "images_lancees": self.c["images"] - self.c["images_refusees"],
                "image_attente_moyenne_s": round(statistics.mean(att), 1) if att else None,
                "image_attente_max_s": round(max(att), 1) if att else None}


def run(trace: list[dict], st: Strategy, **kw) -> dict:
    """`trace` : [{t, type: "llm"|"image"|"externe", modele, duree_s, gio}] trié ou non ; « externe » = mémoire GPU occupée
    hors du routeur pendant `duree_s` (banc, instance d'essai)."""
    ext = [(e["t"], e["t"] + e["duree_s"], e["gio"]) for e in trace if e["type"] == "externe"]
    sim = Sim(st, external=ext, **kw)
    tr = sorted((e for e in trace if e["type"] != "externe"), key=lambda e: e["t"])
    for e in tr:
        if e["type"] == "image":
            sim.image(e["t"], e.get("duree_s"))
        else:
            sim.llm(e["t"], e["modele"], e["duree_s"])
    return sim.finish(tr[-1]["t"] + 3600 if tr else 0)


def compare(trace: list[dict], strats: list[Strategy] | None = None) -> list[dict]:
    return [run(trace, s) for s in (strats or strategies())]


# --- traces -----------------------------------------------------------------------------------------------------------
SPAWN = re.compile(r"spawning server instance with name=(\S+) on port (\d+)")
INST = re.compile(r"^\[(\d+)\] ")
TIMING = re.compile(r"\| task (\d+) \|\s+(prompt )?eval time =\s+([\d.]+) ms")


def trace_from_journal(lines, burst_gap_s: float = 1.0) -> list[dict]:
    """Requêtes réelles relues dans le journal de fygo-llm : modèles de conversation par `print_timing` (début = fin −
    lecture de l'invite − génération), embeddings et reclassement par rafales de `launch_slot_` (un lot = une requête)."""
    port_model, pending, out, bursts = {}, {}, [], {}
    for ts, msg in lines:
        s = SPAWN.search(msg)
        if s:
            port_model[s.group(2)] = s.group(1)
            continue
        i = INST.match(msg)
        if not i or i.group(1) not in port_model:
            continue
        m = port_model[i.group(1)]
        if m in ("embed", "rerank"):
            if "launch_slot_" in msg:
                b = bursts.get(m)
                if b and ts - b[1] <= burst_gap_s:
                    b[1] = ts
                else:
                    if b:
                        out.append({"t": b[0], "type": "llm", "modele": m, "duree_s": round(b[1] - b[0] + 0.05, 3)})
                    bursts[m] = [ts, ts]
            continue
        g = TIMING.search(msg)
        if not g:
            continue
        key = (i.group(1), g.group(1))
        ms = float(g.group(3))
        if g.group(2):
            pending[key] = ms
        else:
            tot = (pending.pop(key, 0.0) + ms) / 1000
            out.append({"t": round(ts - tot, 3), "type": "llm", "modele": m, "duree_s": round(tot, 3)})
    for m, b in bursts.items():
        out.append({"t": b[0], "type": "llm", "modele": m, "duree_s": round(b[1] - b[0] + 0.05, 3)})
    return sorted(out, key=lambda e: e["t"])


def inject_images(trace: list[dict], n: int, seed: int = 1, hours: tuple = (8, 23), tz_offset_h: float = 1.0) -> list[dict]:
    """Ajoute `n` générations d'image à des instants tirés au hasard (graine fixe) pendant les heures ouvrées de la trace."""
    if not trace:
        return trace
    rnd = random.Random(seed)
    t0, t1 = trace[0]["t"], trace[-1]["t"]
    out = list(trace)
    k = 0
    while k < n:
        t = rnd.uniform(t0, t1)
        h = ((t / 3600) + tz_offset_h) % 24
        if hours[0] <= h < hours[1]:
            out.append({"t": t, "type": "image", "duree_s": IMAGE["duree_s"]})
            k += 1
    return sorted(out, key=lambda e: e["t"])


def _session(rnd, t, model, n, gap=(20, 120), dur=(5, 20)):
    ev = []
    for _ in range(n):
        ev.append({"t": t, "type": "llm", "modele": model, "duree_s": round(rnd.uniform(*dur), 1)})
        t += rnd.uniform(*gap)
    return ev, t


def scenarios(seed: int = 7) -> dict[str, list[dict]]:
    """Scénarios synthétiques représentatifs (une journée chacun), construits à partir des durées mesurées."""
    rnd = random.Random(seed)
    day = 86400
    sc = {}
    # 1. conversation : 12 sessions gpt-oss-20b réparties sur la journée
    ev = []
    for k in range(12):
        e, _ = _session(rnd, 8 * 3600 + k * 3600 + rnd.uniform(0, 1800), "gpt-oss-20b", rnd.randint(3, 12))
        ev += e
    sc["conversation"] = ev
    # 2. RAG : questions documentaires (embeddings + reclassement + 20b), 40 sur la journée
    ev = []
    for k in range(40):
        t = 8 * 3600 + rnd.uniform(0, 14 * 3600)
        ev += [{"t": t, "type": "llm", "modele": "embed", "duree_s": 0.2},
               {"t": t + 0.3, "type": "llm", "modele": "rerank", "duree_s": 0.6},
               {"t": t + 1.0, "type": "llm", "modele": "gpt-oss-20b", "duree_s": round(rnd.uniform(10, 25), 1)}]
    sc["rag"] = ev
    # 3. données : 20 analyses (20b, réponses longues ; le calcul est sur CPU)
    sc["donnees"] = [{"t": 9 * 3600 + k * 1500 + rnd.uniform(0, 600), "type": "llm", "modele": "gpt-oss-20b",
                      "duree_s": round(rnd.uniform(20, 40), 1)} for k in range(20)]
    # 4. image après un modèle moyen : le cas réel de la V0.11 (qwen3.6 utilisé, puis images, chat 20b intercalé)
    ev = []
    for k in range(6):
        t0 = 9 * 3600 + k * 7200
        e, t = _session(rnd, t0, "qwen3.6-35b-a3b", rnd.randint(4, 10), dur=(10, 40))
        ev += e
        e, _ = _session(rnd, t + 120, "gpt-oss-20b", 4)
        ev += e
        for dt in (300, 1200, 2400):
            ev.append({"t": t + dt, "type": "image", "duree_s": IMAGE["duree_s"]})
    sc["image_apres_qwen"] = ev
    # 5. demandes simultanées : chat 20b + programmation qwen3.6 + mission 120b + rafale d'images, trois fois par jour
    ev = []
    for k in range(3):
        t0 = 10 * 3600 + k * 4 * 3600
        e, _ = _session(rnd, t0, "gpt-oss-20b", 15, gap=(10, 60))
        ev += e
        e, _ = _session(rnd, t0 + 30, "qwen3.6-35b-a3b", 8, gap=(30, 90), dur=(15, 45))
        ev += e
        e, _ = _session(rnd, t0 + 60, "gpt-oss-120b", 5, gap=(60, 180), dur=(30, 90))
        ev += e
        ev += [{"t": t0 + 90 + 40 * j, "type": "image", "duree_s": IMAGE["duree_s"]} for j in range(4)]
    sc["simultane"] = ev
    # 6. le cas réel du 20/11 : mission gpt-oss-120b, conversation 20b continue ; 5 min après le début de la mission un autre
    #    processus prend 8 Gio du GPU (banc, instance d'essai : le routeur ne le voit qu'à son prochain chargement) ; images
    #    pendant la mission, puis 3, 10, 30 et 90 min après sa fin
    ev = [{"t": 10 * 3600 + 300, "type": "externe", "duree_s": 10 * 3600, "gio": 8.0}]
    for k in range(20):                                      # Assistant documentaire : embeddings + reclassement + 20b
        t0 = 8 * 3600 + k * 1800
        ev += [{"t": t0 - 2, "type": "llm", "modele": "embed", "duree_s": 0.2},
               {"t": t0 - 1, "type": "llm", "modele": "rerank", "duree_s": 0.6}]
        e, _ = _session(rnd, t0, "gpt-oss-20b", 3)
        ev += e
    for k in range(2):
        t0 = 10 * 3600 + k * 5 * 3600
        ev += [{"t": t0 + 1.0, "type": "llm", "modele": "embed", "duree_s": 0.2}]
        e, t = _session(rnd, t0, "gpt-oss-120b", 10, gap=(60, 180), dur=(30, 90))
        ev += e
        ev += [{"t": t0 + 600, "type": "image", "duree_s": IMAGE["duree_s"]}]
        ev += [{"t": t + dt, "type": "image", "duree_s": IMAGE["duree_s"]} for dt in (180, 600, 1800, 5400)]
    sc["image_apres_mission_120b"] = ev
    # 7. journée mixte : tout à la fois, faible intensité
    mix = []
    for name in ("conversation", "rag", "donnees"):         # (le scénario 6 n'y entre pas : il a son propre occupant externe)
        mix += [dict(e) for e in sc[name][::2]]
    for k in range(3):
        e, t = _session(rnd, 14 * 3600 + k * 3 * 3600, "qwen3.6-35b-a3b", 5, dur=(10, 40))
        mix += e
    e, _ = _session(rnd, 16 * 3600, "gpt-oss-120b", 3, dur=(30, 90))
    mix += e
    mix += [{"t": 8 * 3600 + rnd.uniform(0, 14 * 3600), "type": "image", "duree_s": IMAGE["duree_s"]} for _ in range(10)]
    sc["journee_mixte"] = mix
    for v in sc.values():
        v.sort(key=lambda e: e["t"])
    assert all(e["t"] < day for v in sc.values() for e in v)
    return sc


def summary_table(results: dict[str, list[dict]], keys=None) -> str:
    keys = keys or ["attente_llm_moyenne_s", "attente_llm_p95_s", "attente_llm_max_s", "chargements", "reveils",
                    "rechargements_rapproches", "evictions_lru", "dechargements_image", "images", "images_refusees",
                    "image_attente_moyenne_s", "gio_h_inactifs"]
    L = []
    for sc, rows in results.items():
        L.append(f"\n## {sc}")
        L.append("| stratégie | " + " | ".join(keys) + " |")
        L.append("|---|" + "---|" * len(keys))
        for r in rows:
            L.append(f"| {r['strategie']} | " + " | ".join("—" if r.get(k) is None else str(r.get(k)) for k in keys) + " |")
    return "\n".join(L)

