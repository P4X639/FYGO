# planif.py — ordonnancement de tâches

Écrire `planif.py` (bibliothèque standard) :

    planifier(taches: dict, ouvriers: int) -> dict
    chemin_critique(taches: dict) -> list[str]
    class PlanError(Exception)
    class CycleError(PlanError)        # attribut .cycle : list[str]

`taches` : nom -> `{"duree": int, "apres": [noms], "priorite": int}` ; `apres` et `priorite`
sont facultatifs (défauts : aucune dépendance, priorité 0).

## planifier
Simule `ouvriers` ouvriers numérotés à partir de 0, à partir de l'instant 0. À chaque instant
où un ouvrier se libère (et à l'instant 0) :
1. les tâches qui se terminent à cet instant sont considérées terminées ;
2. les tâches prêtes (toutes leurs dépendances terminées, pas encore commencées) sont triées par
   priorité décroissante puis par nom croissant ;
3. elles sont attribuées dans cet ordre aux ouvriers libres, en prenant toujours l'ouvrier libre de
   plus petit numéro, tant qu'il reste un ouvrier libre.
Une tâche n'est jamais interrompue.

Retourne `{"debut": {nom: instant}, "ouvrier": {nom: numéro}, "fin": instant de fin de la dernière tâche}`
(`fin` vaut 0 s'il n'y a aucune tâche).

## chemin_critique
La chaîne de tâches liées par dépendance (chaque tâche dépend directement de la précédente) dont
la somme des durées est maximale, sans tenir compte du nombre d'ouvriers. En cas d'égalité, la
liste la plus petite selon l'ordre des listes de Python. Liste vide s'il n'y a aucune tâche.

## Erreurs (pour les deux fonctions)
- `PlanError` : dépendance vers une tâche inconnue ; durée non entière ou inférieure à 1 ;
  `ouvriers` inférieur à 1.
- `CycleError` : les dépendances forment un cycle. `.cycle` liste les tâches d'un cycle : chaque
  tâche de la liste dépend directement de la suivante, et la dernière dépend de la première.
  Une tâche qui dépend d'elle-même donne un cycle d'un seul élément.
