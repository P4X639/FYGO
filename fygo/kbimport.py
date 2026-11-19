"""Import documentaire en deux temps (V0.8, 19/11, EXPÉRIMENTAL) : dépôt → analyse (sans rien indexer) → indexation approuvée.

Pourquoi : aujourd'hui, ajouter un document à une base demande `fygo kb add BASE CHEMIN` avec un chemin exact, sans
contrôle préalable. Ici, on dépose des fichiers dans une boîte par base, `var/kb-inbox/<base>/` ; une interface (fygo-ui, à
venir) n'aura qu'à y écrire. Puis :

1. `scan(base)` — LECTURE SEULE : pour chaque fichier, type, taille, empreinte, conversion d'essai (convertisseurs isolés de
   `fygo.ingest`), et un verdict : `prêt`, `doublon` (même contenu déjà dans la base), `déjà indexé`, `homonyme` (un autre
   document du même nom existe déjà : ses renvois seraient ambigus), `suspect` (motifs d'injection de consignes dans le
   texte), ou `refusé` (type non pris en charge, trop gros, lien symbolique, vide). Rien n'est indexé ni déplacé.
2. `apply(base, ...)` — sur décision humaine : seuls les fichiers `prêt` (plus `homonyme` ou `suspect` si l'humain l'accepte
   explicitement) sont **déplacés** dans `var/kb-files/<base>/` (emplacement stable : la source enregistrée par la base ne
   change plus) puis indexés par `Knowledge.add` (incrémental : rien n'est réindexé). Les autres restent dans la boîte.
   Rien n'est jamais supprimé.

Droits et cloisonnement : la base doit exister ; seul le propriétaire (ligne de commande) importe ; chaque base a sa propre
boîte (un fichier ne peut viser qu'une base) ; les chemins sortant de la boîte et les liens symboliques sont refusés.
Journal : `kb_import_scan` et `kb_import` (noms de fichiers, verdicts, nombres d'extraits — jamais le contenu).
"""
from __future__ import annotations

import hashlib
import shutil
import time
from pathlib import Path

from .ingest import TEXT, convert
from .mcp_client import injection_signals

ACCEPTED = TEXT | {".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".odt"}
MAX_BYTES = 30 * 2**20


class KbImport:
    def __init__(self, system):
        self.s = system
        var = system.cfg.path("data", "var")
        self.inbox_root, self.files_root = var / "kb-inbox", var / "kb-files"

    def inbox(self, base: str, create: bool = True) -> Path:
        self.s.knowledge.info(base)                         # base inconnue → erreur, avant toute création de dossier
        if "/" in base or base.startswith("."):
            raise ValueError(f"nom de base invalide : {base}")
        p = self.inbox_root / base
        if create:
            p.mkdir(parents=True, exist_ok=True)
        return p

    def _verdict(self, base: str, f: Path, docs: list[dict]) -> dict:
        d = {"fichier": f.name, "octets": None, "type": f.suffix.lower() or "(sans extension)"}
        if f.is_symlink():
            return d | {"verdict": "refusé", "raison": "lien symbolique"}
        d["octets"] = f.stat().st_size
        if d["type"] not in ACCEPTED:
            return d | {"verdict": "refusé", "raison": f"type non pris en charge ({d['type']})"}
        if d["octets"] == 0:
            return d | {"verdict": "refusé", "raison": "fichier vide"}
        if d["octets"] > MAX_BYTES:
            return d | {"verdict": "refusé", "raison": f"trop gros (> {MAX_BYTES // 2**20} Mio)"}
        sha = hashlib.sha256(f.read_bytes()).hexdigest()
        d["sha256"] = sha[:16]
        same = [x for x in docs if x["sha256"] == sha]
        if same:
            stable = str((self.files_root / base / f.name).resolve())
            return d | {"verdict": "déjà indexé" if any(x["source"] == stable for x in same) else "doublon",
                        "raison": f"même contenu que « {same[0]['name']} »"}
        try:
            text = convert(f, self.s.cfg, self.s.guardian)
        except Exception as e:                               # format illisible : décrit, pas bloquant pour les autres
            return d | {"verdict": "refusé", "raison": f"conversion impossible : {type(e).__name__}: {str(e)[:120]}"}
        d["caracteres"] = len(text)
        d["apercu"] = " ".join(text[:800].split())[:600]       # aperçu texte (affiché échappé, jamais interprété)
        if len(text.strip()) < 40:
            return d | {"verdict": "refusé", "raison": "pas de texte exploitable"}
        sig = injection_signals(text)
        if sig:
            return d | {"verdict": "suspect", "raison": "motifs d'injection de consignes : " + " ; ".join(sig)}
        homonyms = [x for x in docs if x["name"] == f.name]
        if homonyms:
            return d | {"verdict": "homonyme", "raison": f"{len(homonyms)} document(s) « {f.name} » déjà dans la base (contenu différent) : "
                                                       "renommer le fichier, ou l'accepter comme document distinct"}
        return d | {"verdict": "prêt", "raison": ""}

    def scan(self, base: str, *, log: bool = True, create: bool = True) -> dict:
        """Analyse préalable. `log=False, create=False` : lecture pure (vue web), ni événement ni dossier créé."""
        box = self.inbox(base, create)
        docs = self.s.knowledge.documents(base)
        files = sorted(box.iterdir()) if box.is_dir() else []
        items = [self._verdict(base, f, docs) for f in files if f.is_file() or f.is_symlink()]
        seen = {}                                            # même contenu déposé deux fois dans la boîte (limite du 19/11)
        for i in items:
            if i["verdict"] in ("prêt", "homonyme", "suspect") and i.get("sha256"):
                if i["sha256"] in seen:
                    i.update(verdict="doublon", raison=f"même contenu que « {seen[i['sha256']]} », déposé dans la même boîte")
                else:
                    seen[i["sha256"]] = i["fichier"]
        by = {}
        for i in items:
            by[i["verdict"]] = by.get(i["verdict"], 0) + 1
        if log:
            self.s.store.event("kb_import_scan", {"kb": base, "fichiers": len(items), "verdicts": by}, actor="kbimport")
        return {"base": base, "boite": str(box), "fichiers": len(items), "verdicts": by, "elements": items}

    def apply(self, base: str, *, accept: tuple = (), license: str = "", url: str = "") -> dict:
        """Indexe les fichiers `prêt` ; `accept` peut ajouter « homonyme » et/ou « suspect » (décision humaine explicite)."""
        ok = {"prêt", *[a for a in accept if a in ("homonyme", "suspect")]}
        rep = self.scan(base)
        dest = self.files_root / base
        out = []
        for i in rep["elements"]:
            if i["verdict"] not in ok:
                out.append({"fichier": i["fichier"], "resultat": "laissé dans la boîte", "verdict": i["verdict"]})
                continue
            dest.mkdir(parents=True, exist_ok=True)
            target = dest / i["fichier"]
            if target.exists():                          # jamais d'écrasement : suffixe horodaté
                target = dest / f"{target.stem}-{time.strftime('%Y%m%d%H%M%S')}{target.suffix}"
            shutil.move(str(rep_path := Path(rep["boite"]) / i["fichier"]), target)
            try:
                r = self.s.knowledge.add(base, target, license=license, url=url,
                                         meta={"import": "kb-inbox", "verdict": i["verdict"], "depose": rep_path.name})
                out.append({"fichier": i["fichier"], "resultat": r.get("status"), "extraits": r.get("chunks"), "verdict": i["verdict"]})
            except Exception as e:                       # échec d'indexation : le fichier revient dans la boîte
                shutil.move(str(target), rep_path)
                out.append({"fichier": i["fichier"], "resultat": f"échec : {type(e).__name__}: {str(e)[:160]}", "verdict": i["verdict"]})
        self.s.store.event("kb_import", {"kb": base, "acceptes": sorted(ok), "resultats": [{k: x.get(k) for k in ("fichier", "resultat", "extraits")}
                                                                                         for x in out]}, actor="kbimport")
        return {"base": base, "acceptes": sorted(ok), "resultats": out}

    def pending(self) -> dict:
        """Nombre de fichiers en attente par base (pour le tableau de bord) — sans analyse."""
        if not self.inbox_root.is_dir():
            return {}
        return {p.name: sum(1 for f in p.iterdir() if f.is_file()) for p in sorted(self.inbox_root.iterdir()) if p.is_dir()}
