#!/usr/bin/env python3
"""Base RAG système « fygo-docs » : la documentation vérifiée de FYGO OS, pour que le chat explique FYGO lui-même.

- Liste **explicite** de fichiers (INCLUDE) : procédures, référence des commandes, architecture, décisions, chat,
  sécurité, configuration, skills, pipelines. Exclus : journaux (ACTIVITY_LOG…), notes de travail, `var/`, fichiers
  temporaires, secrets.
- Chaque fichier passe un **contrôle de secrets** avant indexation (jetons, clés, mots de passe en clair, longues valeurs
  hexadécimales hors empreintes, courriels réels) ; un fichier suspect est **écarté** et signalé, jamais indexé.
- Mise à jour incrémentale : un fichier inchangé n'est pas réindexé ; un fichier retiré de la liste est retiré de la base.

Usage : python3 -I scripts/kb-fygo-docs.py [--check]   (--check : contrôle seulement, n'indexe rien)
→ var/fygo-docs-build.json   (sans option : mise à jour EN PLACE, comportement historique)

V0.20 — réindexation parallèle, incrémentale et réversible (fygo/kbswap.py, docs/V020-FYGO-DOCS.md) :
  --parallele [--complet]  construit la future version dans var/kb-staging/fygo-docs-next.db, SANS toucher la base en
                           service ; documents inchangés (même chemin, même SHA-256) copiés avec leurs vecteurs, non
                           réembarqués ; --complet : tout réembarquer
  --basculer               archive la version en service (var/kb-archives/fygo-docs-AAAAMMJJ-HHMMSS.db) puis installe la
                           version préparée en une transaction
  --retour ARCHIVE         réinstalle une archive (la version remplacée est archivée à son tour)
Le dossier des données est celui de la configuration (FYGO_CONFIG), pas forcément var/ du dépôt.
"""

import sys as _sys_aide
if __name__ == "__main__" and any(_a in ("-h", "--help", "--version") for _a in _sys_aide.argv[1:]):   # V0.22 : aide sans aucun effet (audit docs/V022-SECURITE.md)
    print(__doc__ or "Pas d'aide : lire l'en-tête du fichier.")
    _sys_aide.exit(0)
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

BASE = "fygo-docs"
DESCRIPTION = "Documentation de FYGO OS : procédures d'administration, commandes, architecture, chat, sécurité, configuration"
LICENSE = "documentation interne FYGO OS (locale, non publiée)"
INCLUDE = ["README.md", "docs/ADMINISTRATION.md", "docs/REFERENCE-CLI.md", "docs/ARCHITECTURE.md", "docs/CHAT.md",
           "docs/ROLLBACK.md", "docs/MULTI-UTILISATEURS.md", "docs/SECURITY.md", "docs/CREATIVE.md", "docs/DECISIONS.md",
           "docs/CHANGELOG.md", "docs/V0.8.md", "docs/RAPPORT-VALIDATION-V0.7.md", "docs/LICENSES.md", "docs/INSTALLATIONS.md",
           "docs/ROADMAP.md", "docs/VISION.md", "docs/GUIDE.md", "docs/FAQ.md", "docs/INTELLIGENCE.md",
           "docs/PROTOCOLE-COMPARAISON.md", "docs/ROCM-ANALYSE.md", "fygo.toml", "skills/*/SKILL.md", "pipelines/*.toml"]
SECRET = [
    ("jeton JWT", re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("clé d'API", re.compile(r"\b(sk|pk|ghp|gho|hf|xox[bp])[-_][A-Za-z0-9]{16,}")),
    ("clé privée", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("mot de passe en clair", re.compile(r"(?i)(mot de passe|password|passwd|secret|token|api[_-]?key)\s*[:=]\s*[\"']?(?!…|\.\.\.|<|\$|\{|\"\"|''|$)[^\s\"'`]{8,}")),
    ("valeur hexadécimale longue", re.compile(r"(?<![0-9a-f])[0-9a-f]{40,}(?![0-9a-f])")),
    ("courriel", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
]
HASH_CONTEXT = re.compile(r"(?i)sha-?256|empreinte|sha256|commit|hash")
SAFE_MAIL = re.compile(r"@(examples?\.(org|com|invalid)|exemple\.(org|com|fr)|fygo\.local|anthropic\.com)$", re.I)


def files() -> list[Path]:
    out = []
    for pat in INCLUDE:
        out += sorted(ROOT.glob(pat))
    return [p for p in out if p.is_file()]


def secrets_in(path: Path) -> list[str]:
    found = []
    lines = path.read_text(errors="replace").splitlines()
    for n, line in enumerate(lines, 1):
        for label, rx in SECRET:
            for m in rx.finditer(line):
                if label == "valeur hexadécimale longue" and HASH_CONTEXT.search(" ".join(lines[max(0, n - 2):n])):
                    continue                                   # empreinte SHA-256, numéro de commit : publics par nature
                if label == "courriel" and SAFE_MAIL.search(m.group(0)):
                    continue                                   # adresses d'exemple
                if label == "mot de passe en clair" and re.search(r"(?i)(secret|token|key)\s*=\s*\"?\w+\.(path|get)|_key\b", line):
                    continue
                found.append(f"ligne {n} : {label}")
    return found


def local_secrets() -> list[str]:
    """Valeurs des secrets locaux réels (clés, mot de passe) : aucune ne doit apparaître dans un fichier indexé.
    Comparées en mémoire, jamais affichées ni écrites."""
    vals = []
    for f in ("var/chat-adapter-key", "var/llm-api-key", "var/chat-identity-key"):
        if (ROOT / f).exists():
            vals.append((ROOT / f).read_text().strip())
    cred = ROOT / "var" / "openwebui" / "admin-credentials"
    if cred.exists():
        vals += [m.group(1) for m in re.finditer(r"mot de passe : (\S+)", cred.read_text())]
    return [v for v in vals if len(v) >= 8]


def main(argv: list[str]) -> int:
    rows, skipped = [], []
    real = local_secrets()
    for p in files():
        rel = str(p.relative_to(ROOT))
        bad = secrets_in(p) + (["valeur d'un secret local"] if any(v in p.read_text(errors="replace") for v in real) else [])
        (skipped if bad else rows).append({"fichier": rel, **({"motifs": bad[:5]} if bad else {})})
    report = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "base": BASE, "retenus": len(rows), "ecartes": skipped,
              "secrets_locaux_compares": len(real)}
    connues = {"--check", "--parallele", "--basculer", "--retour", "--complet", "--en-place"}
    inconnues = [a for a in argv if a.startswith("-") and a not in connues]
    if inconnues or not argv:
        # V0.21 : le 25/11, « --help » a déclenché une réindexation en place en production. Désormais, sans option
        # explicite, rien n'est écrit ; la réindexation en place exige --en-place.
        print(__doc__ or "", "\nOptions : --check | --parallele [--complet] | --basculer | --retour ARCHIVE | --en-place",
              f"\nOption(s) inconnue(s) : {' '.join(inconnues)}" if inconnues else "", file=sys.stderr)
        return 2
    if any(a in argv for a in ("--parallele", "--basculer", "--retour")):
        return v020(argv, rows, report)
    if "--en-place" in argv:
        from fygo.system import System
        s = System()
        kb = s.knowledge
        kb.create(BASE, DESCRIPTION)
        keep = {str((ROOT / r["fichier"]).resolve()) for r in rows}
        removed = [d["name"] for d in kb.documents(BASE) if d["source"] not in keep]
        for d in kb.documents(BASE):
            if d["source"] not in keep:
                kb.remove(BASE, d["source"])
        for r in rows:
            res = kb.add(BASE, ROOT / r["fichier"], license=LICENSE, url=r["fichier"])
            r["statut"] = res.get("status") or "indexé"
        report.update(retires=removed, documents=len(kb.documents(BASE)), extraits=sum(d["chunks"] for d in kb.documents(BASE)),
                      fichiers=rows)
        s.store.event("kb_fygo_docs", {k: report[k] for k in ("retenus", "documents", "extraits")} | {"ecartes": [x["fichier"] for x in skipped]}, actor="propriétaire")
    (ROOT / "var" / "fygo-docs-build.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "fichiers"}, ensure_ascii=False, indent=1))
    return 0


def v020(argv: list[str], rows: list[dict], report: dict) -> int:
    from fygo import kbswap
    from fygo.config import Config
    cfg = Config()
    data = cfg.data_dir
    prep, archives = data / "kb-staging" / f"{BASE}-next.db", data / "kb-archives"
    if "--parallele" in argv:
        from fygo.knowledge import Knowledge
        from fygo.store import Store
        from fygo.system import System
        s = System()
        models = s.brain.available("embedding")
        fichiers = {r["fichier"]: ROOT / r["fichier"] for r in rows}
        t0 = time.time()
        complet = "--complet" in argv                                   # rien n'est copié : tout est réembarqué
        report["amorce"] = kbswap.amorcer(cfg.db_path, prep, BASE, {} if complet else fichiers, models[0].name if models else None)
        kb = Knowledge(cfg, Store(prep), s.brain, s.guardian)
        kb.create(BASE, DESCRIPTION)
        for r in rows:
            res = kb.add(BASE, ROOT / r["fichier"], license=LICENSE, url=r["fichier"])
            r["statut"], r["sha256"] = res.get("status") or "indexé", kbswap.sha256(ROOT / r["fichier"])
        kb.store.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        avant = {d["url"] for d in s.knowledge.documents(BASE)}
        report.update(preparation=str(prep), duree_s=round(time.time() - t0, 1), fichiers=rows,
                      reembarques=[r["fichier"] for r in rows if r["statut"] != "inchangé"],
                      retires=sorted(avant - set(fichiers)), nouveaux=sorted(set(fichiers) - avant),
                      en_service=kbswap.etat(cfg.db_path, BASE), prepare=kbswap.etat(prep, BASE))
    elif "--basculer" in argv:
        report["bascule"] = kbswap.basculer(cfg.db_path, prep, BASE, archives)
    else:
        arch = Path(argv[argv.index("--retour") + 1])
        report["retour"] = kbswap.basculer(cfg.db_path, arch, BASE, archives)
    out = data / "fygo-docs-build.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "fichiers"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
