#!/usr/bin/env python3
"""Jeu de données synthétique et déterministe : demande en français -> commande `fygo`.

Usage : python3 adapt/make_dataset.py DOSSIER   (écrit train.jsonl et test.jsonl)
Le jeu de test n'utilise que des combinaisons de valeurs absentes de l'entraînement. Licence : CC0 (généré ici).
"""
import itertools, json, random, sys
from pathlib import Path

KB = ["ia-recherche", "inference-locale", "python-docs", "juridique", "clients", "notes-labo", "veille", "support"]
TOPICS = ["la quantification en 4 bits", "le décodage spéculatif", "les adaptateurs LoRA", "le cache clé-valeur", "la recherche hybride", "les fuseaux horaires",
          "le module asyncio", "la mémoire unifiée", "le reranking", "les tests unitaires", "la pagination mémoire", "les embeddings", "la licence Apache",
          "le protocole MCP", "les délais de paiement", "la garantie constructeur"]
FILES = ["rapport.pdf", "notes.md", "contrat-2026.docx", "mesures.csv", "specification.pdf", "guide.txt", "bilan.xlsx", "article.pdf"]
SKILLS = ["anonymisation", "analyse-csv", "analyse-code", "verification-sources", "generation-rapports", "normalisation-typographique", "recherche-scientifique"]
PIPES = ["confidentiel", "reponse-sourcee", "extraction-json"]
MODELS = ["gpt-oss-20b", "qwen3.6-35b-a3b", "gpt-oss-120b"]
SUITES = ["core", "hard", "agentic", "agentic_long"]
GOALS = ["résumer les nouveautés de la semaine", "comparer deux méthodes de quantification", "écrire un script de sauvegarde", "analyser les ventes du trimestre",
         "vérifier les sources du rapport", "préparer une note de synthèse", "auditer le module de facturation", "classer les tickets de support"]
INTENTS = [
    (["cherche {t} dans la base {k}", "trouve ce que dit la base {k} sur {t}", "que contient la base {k} à propos de {t} ?", "recherche dans {k} : {t}"],
     'fygo kb search {k} "{t}"', {"t": TOPICS, "k": KB}),
    (["ajoute le fichier {f} à la base {k}", "verse {f} dans la base {k}", "intègre le document {f} à {k}"], "fygo kb add {k} {f}", {"f": FILES, "k": KB}),
    (["pose à la base {k} la question : {t}", "réponds avec les sources de {k} sur {t}"], 'fygo kb ask {k} "{t}"', {"t": TOPICS, "k": KB}),
    (["lance une mission pour {g}", "démarre une mission : {g}", "je veux une mission qui consiste à {g}"], 'fygo mission "{g}"', {"g": GOALS}),
    (["active le skill {s}", "réactive la compétence {s}"], "fygo skills enable {s}", {"s": SKILLS}),
    (["désactive le skill {s}", "coupe la compétence {s}"], "fygo skills disable {s}", {"s": SKILLS}),
    (["teste le skill {s}", "rejoue les tests de la compétence {s}"], "fygo skills test {s}", {"s": SKILLS}),
    (["exécute le pipeline {p} sur le fichier {f}", "passe {f} dans le pipeline {p}"], "fygo pipeline run {p} --file {f}", {"p": PIPES, "f": FILES}),
    (["évalue le modèle {m} sur la suite {u}", "mesure {m} avec la suite {u}"], "fygo eval {m} --suite {u}", {"m": MODELS, "u": SUITES}),
    (["mesure le débit du modèle {m}", "lance un banc d'essai de {m}"], "fygo bench {m}", {"m": MODELS}),
    (["fais une sauvegarde", "sauvegarde la base maintenant"], "fygo backup", {}),
    (["liste les expériences en cours", "montre les expériences d'évolution"], "fygo evolve list", {}),
    (["vérifie l'état du système", "lance le diagnostic"], "fygo doctor", {}),
    (["liste les bases de connaissances", "quelles bases de connaissances existent ?"], "fygo kb list", {}),
]
SYSTEM = "Traduis la demande en une commande fygo. Réponds uniquement par la commande."

rng = random.Random(20261116)
rows = []
for phrasings, cmd, slots in INTENTS:
    keys = list(slots)
    for combo in itertools.product(*[slots[k] for k in keys]) if keys else [()]:
        vals = dict(zip(keys, combo))
        for ph in phrasings:
            rows.append({"system": SYSTEM, "user": ph.format(**vals), "assistant": cmd.format(**vals), "key": cmd.format(**vals)})
rng.shuffle(rows)
by_key = {}
for r in rows:
    by_key.setdefault(r["key"], []).append(r)
keys = sorted(by_key)
rng.shuffle(keys)
test_keys = set(keys[:len(keys) // 8])                      # commandes entières réservées au test : jamais vues à l'entraînement
test = [rng.choice(by_key[k]) for k in sorted(test_keys)][:100]
train = [r for k in keys if k not in test_keys for r in by_key[k]]
rng.shuffle(train)
train = train[:900]
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
for name, data in (("train", train), ("test", test)):
    (out / f"{name}.jsonl").write_text("".join(json.dumps({k: v for k, v in r.items() if k != "key"}, ensure_ascii=False) + "\n" for r in data))
print(json.dumps({"train": len(train), "test": len(test), "commandes_distinctes": len(keys), "intentions": len(INTENTS)}))
