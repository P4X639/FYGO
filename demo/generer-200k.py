"""Jeu de données généré, déterministe (graine 42) : 200 000 lignes, 5 colonnes — mesure de charge à la limite par défaut.
SHA-256 attendu : b6c880718d16c477b819bcf04354a865e54d5d4dfc912e72a7133cd047d75f9e"""
import random
import sys

r = random.Random(42)
with open(sys.argv[1] if len(sys.argv) > 1 else "entrees/genere-200k.csv", "w") as f:
    f.write("id,groupe,valeur,date,actif\n")
    for i in range(200000):
        f.write(f'{i},{"ABCDE"[r.randrange(5)]},{r.gauss(100, 15):.3f},2025-{r.randint(1, 12):02d}-{r.randint(1, 28):02d},'
                f'{r.choice(["oui", "non"])}\n')
