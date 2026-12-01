# Cette publication

Ce document explique en quoi cette copie publique diffère du dépôt FYGO d'origine. **L'original reste complet et inchangé**, en local,
chez le propriétaire. Un outil a créé cette copie en traitant chaque commit.

## Ce qui est conservé

- **727 commits de FYGO**, avec leurs dates, leur nom d'auteur, leurs titres et les liens entre eux.
- **27 branches, 55 tags et 65 fusions**. Les noms des branches et tags sont inchangés.
- **Ajouts :** une fusion avec l'historique déjà présent sur GitHub, puis un commit pour le README et les documents de publication. GitHub
  contenait déjà deux commits et une branche, qui sont conservés. Le dépôt GitHub vient d'une démonstration du 30/09/2026 sans lien avec FYGO :
  **son premier commit ne prouve pas l'origine de FYGO**, dont l'historique commence le 15/11/2026.

## Ce qui change

- **SHA :** tous les SHA des commits de FYGO changent, dès le premier commit, à cause de l'anonymisation. La table de correspondance reste privée.
  **Les SHA cités dans les anciens documents et messages sont ceux de l'original** : ils n'existent pas ici. La
  [chronologie](docs/auditeur/CHRONOLOGIE.md) donne ceux de cette copie. Les dates et les titres permettent de retrouver les autres.
- **Comptes locaux :** remplacés par `compte-tiers` et `compte-dev` ; les messages et les adresses techniques d'auteur sont aussi modifiés.
- **Adresses électroniques** pouvant être personnelles : remplacées par `adresse@example.net` dans les fichiers. Les adresses d'exemple et les
  comptes techniques `@fygo.local` sont conservés. Les commits déjà présents sur GitHub ne sont pas modifiés.
- **Textes signalés :** par précaution, les textes que l'analyse locale jugeait peut-être privés ou douteux sont remplacés (512 remplacements dans
  116 chemins). **Cela ne signifie pas qu'ils étaient confidentiels.** Un libellé générique du code de l'interface est conservé.
- **Contenus externes :** 25 passages sans droits de redistribution établis sont remplacés, dans 15 chemins. Les recoupements
  repérés de moins de 15 mots n'ont pas été traités. Les extraits libres conservés sont dans [LICENCES-TIERS.md](LICENCES-TIERS.md).
- **Sécurité :** les signatures d'anciens liens sont mises à zéro (11420 remplacements dans 84 chemins). Les détails ciblés sur une
  limite encore ouverte sont retirés. Les limites générales sont décrites dans la [démarche de sécurisation](docs/auditeur/SECURISATION.md).
- **Fichiers modifiés :** 264 chemins, dont des tests et des scripts d'évaluation. Certains résultats et scripts ne sont donc pas
  identiques aux originaux et peuvent ne pas être reproductibles. Les empreintes citées dans les documents sont celles de l'original.

## Ce qui est exclu

Chaque fichier exclu est remplacé par `NOM.EXCLU.txt`, qui donne sa taille et le motif. **Une exclusion ne veut pas dire que le contenu est
confidentiel** : le plus souvent, il n'a pas été relu. Certains liens et pages qui en dépendent ne fonctionnent pas ici.

| Motif | Chemins dans tout l'historique |
|---|---|
| fichier binaire (image, document ou archive) : relecture non faite | 127 |
| droits de redistribution non établis | 2 |
| texte signalé, impossible à retirer seul | 1 |
| signalements de recette : relecture non faite | 1 |
| passage externe sans droits établis, impossible à retirer seul | 1 |

- **Recette :** le texte des 60 signalements n'est pas publié, mais le [référentiel](docs/RECETTE-REFERENTIEL.md) et une
  [synthèse anonymisée](docs/auditeur/RECETTE.md) le sont.
- **Tests :** deux classeurs fictifs sont conservés pour les tests. `stocks.xlsx` est identique au fichier produit par `evals/data_v011/generer.py`,
  et `objectifs.xlsx` contient la mention « objectifs fictifs ».

## Limites

Cette copie a été vérifiée par Gitleaks et par des contrôles ciblés sur tout l'historique. **Ces contrôles automatiques ne remplacent pas une
relecture humaine** et ne prouvent pas l'absence de toute donnée personnelle ou de tout contenu protégé.
