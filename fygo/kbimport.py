"""Import documentaire guidé : dépôt → analyse (sans rien indexer) → indexation confirmée → contrôle qualité.

V0.8 (19/11) : boîte de dépôt par base, `var/kb-inbox/<base>/`, analyse préalable, indexation approuvée.
V0.12 (20/11, EXPÉRIMENTAL) : traitement de bout en bout (`fygo.docintake`) :

1. `deposit` — nom, extension, taille contrôlés ; exécutable refusé dès le dépôt ; jamais d'écrasement ; **registre de
   provenance** `kb_import_files` (qui, quand, empreinte SHA-256 complète, origine web ou ligne de commande).
2. `scan(base)` — LECTURE SEULE : type **réel** (contenu, pas extension), contrôles de sécurité (archive piégée, macro,
   exécutable, chemins, PDF actif ou chiffré), extraction d'essai, description (langue, lisibilité, tableaux, passages),
   PDF sans couche texte (scanné → OCR proposé, jamais installé), doublon exact, quasi-doublon, nouvelle version (même
   nom, contenu différent), base de destination proposée et argumentée. Verdicts :
   `prêt` · `doublon` · `déjà indexé` · `quasi-doublon` · `nouvelle version` · `suspect` · `sans texte` · `refusé`.
3. `apply(base, ...)` — sur décision humaine : `prêt`, plus `nouvelle version`, `quasi-doublon`, `suspect` seulement
   s'ils sont acceptés explicitement. Fichier **déplacé** (jamais copié ni supprimé) dans `var/kb-files/<base>/` puis
   indexé par `Knowledge.add`. Une nouvelle version est indexée **à côté** de l'ancienne (`nom.v2.ext`) : rien n'est
   remplacé ni supprimé. Puis contrôle qualité (`docintake.quality`), consigné dans le registre et dans la fiche du document.
4. `redirect` — oriente un fichier vers la boîte d'une autre base (proposition de base acceptée par l'humain).

Droits et cloisonnement : la base doit exister ; chaque base a sa propre boîte ; chemins sortant de la boîte et liens
symboliques refusés. Journal : `kb_import_*` (noms, verdicts, empreintes courtes, nombres — jamais le contenu).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
from pathlib import Path

from . import docintake as di
from .ingest import TEXT, convert
from .mcp_client import injection_signals

ACCEPTED = TEXT | {".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".odt"}
MAX_BYTES = 30 * 2**20
ACCEPTABLE = ("nouvelle version", "quasi-doublon", "suspect")     # verdicts indexables sur décision explicite
ALIASES = {"homonyme": "nouvelle version"}                         # nom d'avant la V0.12
CANDIDATES = ("prêt",) + ACCEPTABLE

REGISTRY = """
CREATE TABLE IF NOT EXISTS kb_import_files(
  id INTEGER PRIMARY KEY, base TEXT NOT NULL, fichier TEXT NOT NULL, sha256 TEXT NOT NULL, octets INTEGER NOT NULL,
  origine TEXT NOT NULL, depose_par TEXT NOT NULL, depose_le REAL NOT NULL, statut TEXT NOT NULL,
  verdict TEXT NOT NULL DEFAULT '', type_reel TEXT NOT NULL DEFAULT '', doc_id INTEGER, nom_indexe TEXT NOT NULL DEFAULT '',
  version INTEGER, version_de TEXT NOT NULL DEFAULT '', controle TEXT NOT NULL DEFAULT '', erreur TEXT NOT NULL DEFAULT '',
  maj REAL NOT NULL);
CREATE INDEX IF NOT EXISTS kb_import_files_base ON kb_import_files(base, fichier);
"""


def accepted_set(accept) -> set[str]:
    return {ALIASES.get(a, a) for a in (accept or ()) if ALIASES.get(a, a) in ACCEPTABLE}


class KbImport:
    def __init__(self, system):
        self.s = system
        var = system.cfg.path("data", "var")
        self.inbox_root, self.files_root = var / "kb-inbox", var / "kb-files"
        with system.store.lock:
            system.store.db.executescript(REGISTRY)

    def inbox(self, base: str, create: bool = True) -> Path:
        self.s.knowledge.info(base)                         # base inconnue → erreur, avant toute création de dossier
        if "/" in base or base.startswith("."):
            raise ValueError(f"nom de base invalide : {base}")
        p = self.inbox_root / base
        if create:
            p.mkdir(parents=True, exist_ok=True)
        return p

    # --- registre de provenance --------------------------------------------------------------
    def _record(self, base, fichier, sha, octets, origine, by, statut="déposé", ts=None) -> int:
        now = time.time()
        return self.s.store.execute(
            "INSERT INTO kb_import_files(base, fichier, sha256, octets, origine, depose_par, depose_le, statut, maj) VALUES(?,?,?,?,?,?,?,?,?)",
            (base, fichier, sha, octets, origine, by, ts or now, statut, now)).lastrowid

    def _row(self, base: str, fichier: str, sha: str) -> dict | None:
        r = self.s.store.rows("SELECT * FROM kb_import_files WHERE base=? AND fichier=? AND sha256=? AND statut IN ('déposé', 'analysé', 'échec') "
                              "ORDER BY id DESC LIMIT 1", (base, fichier, sha))
        return r[0] if r else None

    def _update(self, rid: int, **kw) -> None:
        kw["maj"] = time.time()
        self.s.store.execute(f"UPDATE kb_import_files SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), rid))

    def provenance(self, base: str, f: Path, sha: str) -> dict:
        r = self._row(base, f.name, sha)
        if r:
            return {"depose_par": r["depose_par"], "depose_le": r["depose_le"], "origine": r["origine"], "registre": r["id"]}
        return {"depose_par": "inconnu", "depose_le": f.stat().st_mtime, "origine": "copie directe dans la boîte (hors interface)",
                "registre": None}

    def registry(self, base: str | None = None, limit: int = 200) -> list[dict]:
        q = "SELECT * FROM kb_import_files" + (" WHERE base=?" if base else "") + " ORDER BY id DESC LIMIT ?"
        out = self.s.store.rows(q, ((base,) if base else ()) + (limit,))
        for r in out:
            r["controle"] = json.loads(r["controle"]) if r["controle"] else None
        return out

    # --- analyse ----------------------------------------------------------------------------
    @staticmethod
    def _family(name: str, docs: list[dict]) -> list[tuple[int, dict]]:
        p = Path(name)
        pat = re.compile(rf"^{re.escape(p.stem)}(?:\.v(\d+))?{re.escape(p.suffix)}$")
        return sorted(((int(m.group(1) or 1), x) for x in docs if (m := pat.match(x["name"]))), key=lambda t: t[0])

    def _verdict(self, base: str, f: Path, docs: list[dict], propose: bool = True) -> dict:
        d = {"fichier": f.name, "octets": None, "type": f.suffix.lower() or "(sans extension)", "controles": []}
        if f.is_symlink():
            return d | {"verdict": "refusé", "raison": "lien symbolique"}
        d["octets"] = f.stat().st_size
        if d["type"] not in ACCEPTED:
            return d | {"verdict": "refusé", "raison": f"type non pris en charge ({d['type']})"}
        if d["octets"] == 0:
            return d | {"verdict": "refusé", "raison": "fichier vide"}
        if d["octets"] > MAX_BYTES:
            return d | {"verdict": "refusé", "raison": f"trop gros (> {MAX_BYTES // 2**20} Mio)"}
        data = f.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        d["sha256"], d["empreinte"] = sha[:16], sha
        d["provenance"] = self.provenance(base, f, sha)
        real = di.identify(f, data[:1 << 20])
        d["type_reel"] = real["type"] + (f" ({real['encodage']})" if real.get("encodage") not in (None, "utf-8") else "")
        bad = di.coherent(d["type"], real)
        if bad:
            return d | {"verdict": "refusé", "raison": "type réel : " + bad}
        d["controles"] = di.security(f, real, data)
        same = [x for x in docs if x["sha256"] == sha]
        if same:
            stable = str((self.files_root / base / f.name).resolve())
            return d | {"verdict": "déjà indexé" if any(x["source"] == stable for x in same) else "doublon",
                        "raison": f"même contenu (empreinte identique) que « {same[0]['name']} »", "doublon_de": same[0]["name"]}
        elsewhere = self.s.store.rows("SELECT kb, name FROM kb_docs WHERE sha256=? AND kb!=? LIMIT 3", (sha, base))
        if elsewhere:
            d["controles"].append(di.check("info", "même contenu déjà indexé dans : " + ", ".join(f"{r['kb']} (« {r['name']} »)" for r in elsewhere)))
        if real["type"] == "pdf" and not self._blocking(d):
            info = di.pdf_info(f, self.s.cfg, self.s.guardian)
            d["pdf"] = {k: info.get(k) for k in ("pages", "couche_texte", "pages_sans_texte", "chiffre", "erreur") if info.get(k) is not None}
            d["pdf"]["images"] = sum(info.get("images") or [])
            for a in info.get("actif") or []:
                d["controles"].append(di.check("bloquant", f"PDF actif : {a} — refusé"))
            if info.get("chiffre"):
                d["controles"].append(di.check("bloquant", "PDF chiffré"))
            if info.get("couche_texte") == "absente" and not self._blocking(d):
                d["ocr"] = di.ocr_option(self.s.cfg)
                return d | {"verdict": "sans texte",
                            "raison": f"PDF sans couche texte ({info.get('pages')} page(s) d'images) : document scanné, "
                                      "rien à indexer sans OCR — option à autoriser, non installée"}
            if info.get("couche_texte") == "vide" and not self._blocking(d):
                return d | {"verdict": "refusé", "raison": "PDF sans texte ni image"}
            if info.get("couche_texte") == "partielle":
                d["ocr"] = di.ocr_option(self.s.cfg)
                d["controles"].append(di.check("avertissement", f"pages sans texte (scannées ?) : {info['pages_sans_texte'][:10]} "
                                                                  "— leur contenu ne sera pas indexé (OCR à autoriser)"))
        if self._blocking(d):
            return d | {"verdict": "refusé", "raison": "sécurité : " + " ; ".join(c["message"] for c in d["controles"] if c["niveau"] == "bloquant")}
        try:
            text = convert(f, self.s.cfg, self.s.guardian)
        except Exception as e:                               # format illisible : décrit, pas bloquant pour les autres
            return d | {"verdict": "refusé", "raison": f"conversion impossible : {type(e).__name__}: {str(e)[:120]}"}
        d["caracteres"] = len(text)
        d["extraction"] = di.describe(text, int(self.s.cfg.get("knowledge.chunk_chars", 1200)))
        d["apercu"] = " ".join(text[:800].split())[:600]       # aperçu texte (affiché échappé, jamais interprété)
        if len(text.strip()) < 40:
            return d | {"verdict": "refusé", "raison": "pas de texte exploitable"}
        read = d["extraction"]["lisibilite"]
        if read["etat"] == "illisible":
            return d | {"verdict": "refusé", "raison": "texte illisible : " + "; ".join(read["raisons"])}
        d["_sh"] = di.shingles(text)
        reasons, verdict = [], "prêt"
        fam = self._family(f.name, docs)
        if fam:
            n = max(v for v, _ in fam) + 1
            p = Path(f.name)
            d["version"] = {"numero": n, "nom": f"{p.stem}.v{n}{p.suffix}", "de": fam[-1][1]["name"], "de_id": fam[-1][1]["id"],
                            "anciennes": [x["name"] for _, x in fam]}
            reasons.append(f"« {f.name} » existe déjà avec un autre contenu : indexé à côté sous « {d['version']['nom']} » "
                           f"(version {n}) ; l'ancienne version est conservée")
            verdict = "nouvelle version"
        near = di.similar(self.s.knowledge, base, text, exclude_sha=sha)
        if near:
            d["quasi"] = near[:3]
            reasons.insert(0, f"ressemble à « {near[0]['nom']} » (Jaccard {near[0]['jaccard']:.0%}, inclusion {near[0]['inclusion']:.0%})")
            verdict = "quasi-doublon" if verdict == "prêt" else verdict
        sig = injection_signals(text)
        if sig or read["etat"] == "douteux":
            reasons.insert(0, ("motifs d'injection de consignes : " + " ; ".join(sig)) if sig else
                           "texte douteux : " + "; ".join(read["raisons"]))
            verdict = "suspect"
        if propose:
            try:
                d["proposition"] = di.propose(self.s.knowledge, text, f.name, base)
            except Exception as e:                           # noqa: BLE001 — proposition facultative
                d["proposition"] = {"erreur": f"{type(e).__name__}: {str(e)[:120]}"}
        return d | {"verdict": verdict, "raison": " ; ".join(reasons)}

    @staticmethod
    def _blocking(d: dict) -> bool:
        return any(c["niveau"] == "bloquant" for c in d["controles"])

    def scan(self, base: str, *, log: bool = True, create: bool = True, propose: bool = True) -> dict:
        """Analyse préalable. `log=False, create=False` : lecture pure (vue web), ni événement ni dossier créé."""
        box = self.inbox(base, create)
        docs = self.s.knowledge.documents(base)
        files = sorted(box.iterdir()) if box.is_dir() else []
        items = [self._verdict(base, f, docs, propose) for f in files if f.is_file() or f.is_symlink()]
        seen, kept = {}, []                                   # même contenu (ou presque) déposé deux fois dans la boîte :
        for i in sorted(items, key=lambda x: (len(x["fichier"]), x["fichier"])):   # le nom le plus court fait foi
            if i["verdict"] in CANDIDATES and i.get("sha256"):
                if i["sha256"] in seen:
                    i.update(verdict="doublon", raison=f"même contenu que « {seen[i['sha256']]} », déposé dans la même boîte",
                             doublon_de=seen[i["sha256"]])
                    continue
                seen[i["sha256"]] = i["fichier"]
                near = next(((k, s) for k in kept if di.is_near(s := di.resemblance(i["_sh"], k["_sh"]))), None)
                if near and i["verdict"] == "prêt":
                    k, s = near
                    i.update(verdict="quasi-doublon", raison=f"ressemble à « {k['fichier']} », déposé dans la même boîte "
                                                             f"(Jaccard {s['jaccard']:.0%}, inclusion {s['inclusion']:.0%})")
                kept.append(i)
        for i in items:
            i.pop("_sh", None)
        by = {}
        for i in items:
            by[i["verdict"]] = by.get(i["verdict"], 0) + 1
        if log:
            self.s.store.event("kb_import_scan", {"kb": base, "fichiers": len(items), "verdicts": by}, actor="kbimport")
            for i in items:
                if (i.get("provenance") or {}).get("registre"):
                    self._update(i["provenance"]["registre"], statut="analysé", verdict=i["verdict"], type_reel=i.get("type_reel", ""),
                                 erreur=i["raison"][:300] if i["verdict"] in ("refusé", "sans texte") else "")
        return {"base": base, "boite": str(box), "fichiers": len(items), "verdicts": by, "elements": items}

    # --- indexation --------------------------------------------------------------------------
    def apply(self, base: str, *, accept: tuple = (), license: str = "", url: str = "", only: set | None = None,
              by: str = "ligne de commande") -> dict:
        """Indexe les fichiers `prêt` ; `accept` peut ajouter « nouvelle version », « quasi-doublon », « suspect » (décision
        humaine explicite ; « homonyme » = « nouvelle version »). `only` : noms de fichiers choisis (interface web) ; les
        autres restent dans la boîte. Après chaque ajout : contrôle qualité. Progression : un événement `kb_import_file`
        par fichier traité (nom, résultat — jamais le contenu)."""
        ok = {"prêt"} | accepted_set(accept)
        rep = self.scan(base, propose=False)
        dest = self.files_root / base
        out = []
        todo = [i for i in rep["elements"] if i["verdict"] in ok and (only is None or i["fichier"] in only)]
        for i in rep["elements"]:
            if only is not None and i["fichier"] not in only:
                out.append({"fichier": i["fichier"], "resultat": "non choisi, laissé dans la boîte", "verdict": i["verdict"]})
                continue
            if i["verdict"] not in ok:
                out.append({"fichier": i["fichier"], "resultat": "laissé dans la boîte", "verdict": i["verdict"]})
                continue
            dest.mkdir(parents=True, exist_ok=True)
            name = i["version"]["nom"] if i.get("version") else i["fichier"]
            target = dest / name
            if target.exists():                          # jamais d'écrasement : suffixe horodaté
                target = dest / f"{target.stem}-{time.strftime('%Y%m%d%H%M%S')}{target.suffix}"
            rep_path = Path(rep["boite"]) / i["fichier"]
            prov = i.get("provenance") or {}
            rid = prov.get("registre") or self._record(base, i["fichier"], i["empreinte"], i["octets"], prov.get("origine", "boîte"),
                                                         prov.get("depose_par", "inconnu"), "analysé", prov.get("depose_le"))
            shutil.move(str(rep_path), target)
            meta = {"import": "kb-inbox", "verdict": i["verdict"], "depose": rep_path.name, "depose_par": prov.get("depose_par"),
                    "depose_le": prov.get("depose_le"), "origine": prov.get("origine"), "indexe_par": by, "sha256": i["empreinte"],
                    "type_reel": i.get("type_reel"), "registre": rid}
            if i.get("version"):
                meta.update(version=i["version"]["numero"], version_de=i["version"]["de"], version_de_id=i["version"]["de_id"])
            try:
                r = self.s.knowledge.add(base, target, license=license, url=url, meta=meta, keep_shared_chunks=bool(i.get("version")))
            except Exception as e:                       # échec d'indexation : le fichier revient dans la boîte
                shutil.move(str(target), rep_path)
                err = f"échec : {type(e).__name__}: {str(e)[:160]}"
                self._update(rid, statut="échec", verdict=i["verdict"], erreur=err[:300])
                out.append({"fichier": i["fichier"], "resultat": err, "verdict": i["verdict"]})
                continue
            res = {"fichier": i["fichier"], "resultat": r.get("status"), "extraits": r.get("chunks"), "verdict": i["verdict"],
                   "nom_indexe": target.name}
            doc = self.s.store.rows("SELECT id FROM kb_docs WHERE kb=? AND source=?", (base, str(target.resolve())))
            if doc and r.get("status") in ("ajouté", "remplacé"):
                qc = di.quality(self.s.knowledge, base, doc[0]["id"])
                res["controle"] = qc
                self.s.store.execute("UPDATE kb_docs SET meta=json_set(meta, '$.controle', json(?)) WHERE id=?",
                                     (json.dumps({k: qc[k] for k in ("verdict", "passages", "alertes")}, ensure_ascii=False), doc[0]["id"]))
                self._update(rid, statut="indexé", verdict=i["verdict"], doc_id=doc[0]["id"], nom_indexe=target.name,
                             version=(i.get("version") or {}).get("numero"), version_de=(i.get("version") or {}).get("de", ""),
                             controle=json.dumps(qc, ensure_ascii=False), type_reel=i.get("type_reel", ""))
            else:
                self._update(rid, statut=f"non indexé ({r.get('status')})", verdict=i["verdict"], nom_indexe=target.name)
            out.append(res)
            self.s.store.event("kb_import_file", {"kb": base, "fichier": i["fichier"], "resultat": r.get("status"),
                                                  "controle": (res.get("controle") or {}).get("verdict"),
                                                  "rang": len([x for x in out if x.get("extraits") is not None]), "total": len(todo), "by": by},
                               actor="kbimport")
        self.s.store.event("kb_import", {"kb": base, "by": by, "acceptes": sorted(ok), "resultats": [
            {k: x.get(k) for k in ("fichier", "resultat", "extraits", "nom_indexe")} | {"controle": (x.get("controle") or {}).get("verdict")}
            for x in out]}, actor="kbimport")
        return {"base": base, "acceptes": sorted(ok), "resultats": out}

    # --- dépôt et orientation ----------------------------------------------------------------
    NAME_OK = re.compile(r"^[^/\\\x00-\x1f]{1,120}$")

    def _safe_name(self, name: str) -> str:
        name = (name or "").strip()
        if "/" in name or "\\" in name or not self.NAME_OK.match(name) or name.startswith(".") or name in ("..",):
            raise ValueError("nom de fichier refusé")
        return name

    def deposit(self, base: str, name: str, data: bytes, by: str, origine: str = "interface web") -> dict:
        """Dépôt d'un fichier dans la boîte : nom nettoyé, type et taille contrôlés, exécutable refusé, jamais d'écrasement,
        provenance enregistrée ; rien n'est indexé : l'analyse préalable et la confirmation suivent."""
        name = self._safe_name(name)
        suffix = Path(name).suffix.lower()
        if suffix not in ACCEPTED:
            raise ValueError(f"type non pris en charge ({suffix or 'sans extension'}) : {', '.join(sorted(ACCEPTED))}")
        if not data:
            raise ValueError("fichier vide")
        if len(data) > MAX_BYTES:
            raise ValueError(f"trop gros (> {MAX_BYTES // 2**20} Mio)")
        box = self.inbox(base)
        real = di.identify(Path(name), data[:1 << 20])
        if real["famille"] == "exécutable":
            self.s.store.event("kb_import_refus", {"kb": base, "fichier": name, "raison": "exécutable", "by": by}, actor="kbimport")
            raise ValueError(f"exécutable refusé ({real['detail']})")
        target = box / name
        if target.exists() or target.is_symlink():
            target = box / f"{target.stem}-{time.strftime('%Y%m%d%H%M%S')}{target.suffix}"
        # V0.22 : deux dépôts du même nom dans la même seconde (vu le 26/11 depuis le chat : FileExistsError → HTTP 500)
        for i in range(2, 100):
            try:
                fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                break
            except FileExistsError:
                target = box / f"{Path(name).stem}-{time.strftime('%Y%m%d%H%M%S')}-{i}{Path(name).suffix}"
        else:
            raise ValueError("trop de dépôts simultanés du même fichier")
        with open(fd, "wb") as f:
            f.write(data)
        sha = hashlib.sha256(data).hexdigest()
        rid = self._record(base, target.name, sha, len(data), origine, by)
        self.s.store.event("kb_import_deposit", {"kb": base, "fichier": target.name, "octets": len(data),
                                                 "sha256": sha[:16], "by": by, "registre": rid}, actor="kbimport")
        return {"base": base, "fichier": target.name, "octets": len(data), "renomme": target.name != name, "sha256": sha[:16],
                "registre": rid}

    def redirect(self, base: str, fichier: str, vers: str, by: str) -> dict:
        """Déplace un fichier de la boîte de `base` vers celle de `vers` (proposition de base acceptée par l'humain).
        Jamais d'écrasement ; la provenance suit le fichier."""
        fichier = self._safe_name(fichier)
        if base == vers:
            raise ValueError("même base")
        src, dst_box = self.inbox(base, create=False) / fichier, self.inbox(vers)
        if src.is_symlink() or not src.is_file():
            raise ValueError("fichier absent de la boîte")
        sha = hashlib.sha256(src.read_bytes()).hexdigest()
        prov = self.provenance(base, src, sha)
        target = dst_box / fichier
        if target.exists() or target.is_symlink():
            target = dst_box / f"{target.stem}-{time.strftime('%Y%m%d%H%M%S')}{target.suffix}"
        shutil.move(str(src), target)
        if prov.get("registre"):
            self._update(prov["registre"], statut=f"orienté vers {vers}")
        rid = self._record(vers, target.name, sha, target.stat().st_size, f"orienté depuis {base} ({prov['origine']})",
                           prov["depose_par"], "déposé", prov["depose_le"])
        self.s.store.event("kb_import_redirect", {"de": base, "vers": vers, "fichier": fichier, "sha256": sha[:16], "by": by}, actor="kbimport")
        return {"de": base, "vers": vers, "fichier": target.name, "registre": rid}

    def pending(self) -> dict:
        """Nombre de fichiers en attente par base (pour le tableau de bord) — sans analyse."""
        if not self.inbox_root.is_dir():
            return {}
        return {p.name: sum(1 for f in p.iterdir() if f.is_file()) for p in sorted(self.inbox_root.iterdir()) if p.is_dir()}
