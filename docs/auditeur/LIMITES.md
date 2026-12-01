# Dette technique, échecs et travaux non terminés

État au 01/12/2026. **La V1.0 n'est pas terminée.**

## Résultats négatifs ou incomplets

| Sujet | Constat | Source |
|---|---|---|
| Fiabilité de l'Assistant (J1) | Bêta 1 : 31 à 34 réponses justes sur 40 ; **objectif non atteint** | [Bêta 1](../BETA1-RAPPORT.md) |
| Temps de réponse (p95) | seuils non respectés en Bêta 1 | [Bêta 1](../BETA1-RAPPORT.md) |
| Mode approfondi | aucun gain de justesse mesuré en Bêta 1 ; expérimental | [Bêta 1](../BETA1-RAPPORT.md) |
| Outils de données (J2) | 91,4 % pour un seuil de 95 % ; **non activés** | [rapport](../V023-OUTILS.md) |
| Missions (J4) | aucune mission réelle complète depuis le 19/11 | [état](../../ETAT.md) |
| Plusieurs utilisateurs (J5) | développé en partie, non activé | [feuille de route](../V1.0-FEUILLE-DE-ROUTE.md) |
| Campagne d'usage de 14 jours (J6) | non commencée | [feuille de route](../V1.0-FEUILLE-DE-ROUTE.md) |
| Recette | 60 signalements ouverts ; campagne suivante non exécutée | [recette](RECETTE.md) |
| Séparation Chat / Documents | suspendue, non livrée | [étude](../ETUDE-SEPARATION-CHAT-DOCUMENTS.md) |

## Dette technique
Les audits M1 à M8 relèvent trois causes communes ([synthèse et registre](../SYNTHESE-AUDITS-M1-M8.md)) :
1. des écarts entre ce qui est en service et ce qui est versionné, testé ou documenté ;
2. des versions ajoutées sans consolider l'existant ;
3. une exploitation et une restauration jamais éprouvées de bout en bout.

Certains points ont été traités depuis, dont M1-C. Les rapports datés décrivent la situation au moment où ils ont été écrits.

## Autres limites
- **Matériel :** FYGO a été conçu et mesuré sur une seule machine. L'installation n'est pas encore reproductible partout.
- **Mesures :** certaines exigent des modèles ou des bases qui ne sont pas publiés.
- **Sauvegardes :** l'audit M7 a constaté qu'il n'y avait aucune copie hors de la machine ; ce point reste dans le lot L7.
- **Documentation :** certaines pages sont anciennes ; leur statut est dans l'[index](../INDEX.md).
