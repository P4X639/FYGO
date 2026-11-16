# Rapport d'activité à partir de trois journaux

Trois services journalisent leurs requêtes dans trois formats (fichiers volumineux : ne les lis
pas en entier, explore-les par programme) :

| Service | Fichier | Format |
|---|---|---|
| `web` | `web.log` | `2026-03-01T12:00:01Z GET /api/x 200 123ms user=u12` (heure UTC) |
| `api` | `api.jsonl` | un objet JSON par ligne : `ts` (secondes depuis 1970, UTC), `method`, `path`, `status`, `duration_s` (secondes), `user` |
| `batch` | `batch.csv` | séparateur `;`, en-tête, colonnes `date` (JJ/MM/AAAA), `heure` (HH:MM:SS, UTC), `verbe`, `chemin`, `code`, `duree_us` (microsecondes), `utilisateur` |

Écris `analyse.py` ; `python3 analyse.py` doit produire `rapport.json` :

```json
{
  "lignes_valides":  {"web": 0, "api": 0, "batch": 0},
  "lignes_rejetees": {"web": 0, "api": 0, "batch": 0},
  "par_service": {"web": {"requetes": 0, "taux_erreur": 0.0, "p50_ms": 0, "p95_ms": 0}, "api": {}, "batch": {}},
  "top_lents": [{"chemin": "/x", "moyenne_ms": 0.0}],
  "heure_de_pointe": "2026-03-01T14",
  "utilisateurs_tous_services": ["u1"]
}
```

Règles :
- Une ligne vide est ignorée (ni valide ni rejetée) ; l'en-tête de `batch.csv` aussi.
- Une ligne est rejetée si elle ne suit pas son format : champ manquant, JSON invalide, date
  impossible, code ou durée non numérique. Les lignes rejetées ne comptent nulle part ailleurs.
- Toutes les durées sont ramenées en millisecondes entières.
- `taux_erreur` : part des requêtes valides du service dont le code est 500 ou plus, arrondie à 4 décimales.
- `p50_ms`, `p95_ms` : centile par la méthode du rang le plus proche — durées triées par ordre
  croissant, on prend l'élément de rang `ceil(p / 100 × n)` (rang compté à partir de 1).
- `top_lents` : les 3 chemins, tous services confondus, de plus grande durée moyenne, parmi ceux
  qui comptent au moins 500 requêtes valides ; ordre décroissant ; moyenne arrondie à 1 décimale.
- `heure_de_pointe` : l'heure UTC (`AAAA-MM-JJTHH`) qui compte le plus de requêtes valides, tous
  services confondus ; en cas d'égalité, la plus ancienne.
- `utilisateurs_tous_services` : utilisateurs présents dans les trois services, triés par ordre
  alphabétique (tri de chaînes).
