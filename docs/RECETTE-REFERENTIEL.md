# Référentiel permanent des tests et des anomalies

Ouvert le 30/11/2026. Plan de la prochaine campagne : `docs/RECETTE-PLAN-SEPARATION.md`.

## 1. Règles

- **Rien n'est effacé ni réécrit.** Une exécution ajoute une ligne à l'historique (§ 5) ; un ancien résultat ne change jamais.
- **Un résultat n'existe qu'avec une version** : commit chargé par chaque composant, profil, modèle, date, testeur.
- **Statuts :** `ouvert` → `corrigé, à vérifier` (livraison) → `vérifié` (recette indépendante) → `clos` (**propriétaire
  seulement**). Un échec ramène à `ouvert`. Autres statuts, décidés par le propriétaire : `reporté`, `fonction à décider`.
- **Les tests automatisés ne changent jamais un statut en `vérifié` ou `clos`** : ce sont des éléments complémentaires.
- **Preuve :** demande exacte, réponse, fichier et empreinte, capture si besoin, évènements du journal. Pas de donnée personnelle.

## 2. Campagne historique (28 et 30/11/2026), figée

| Élément | Valeur |
|---|---|
| Copie intégrale | `evals/recette-2026-11/signalements.json` : 60 signalements, n° 35303 à 37280 |
| SHA-256 | `509e728939f08bb65c4daa786a673abbb1dfd38962f456d4afdbaf08ccd60417` (contrôle : `cd evals/recette-2026-11 && sha256sum -c SHA256SUMS`) |
| Version enregistrée | `v023-rc1 1730497` pour **60 signalements sur 60** : version vue par l'adaptateur du chat |
| Adaptateur | commit `1730497`, lu sur `/version` le 30/11 à 20 h 32 ; service non redémarré depuis le 28/11 à 00:02:54 |
| Portail (`fygo-ui`) | `bf0b080` **selon le signalement 37280** ; démarré le 27/11 à 23:54:52, version non interrogée |
| Open WebUI | v0.13.3 prévue par le script ; version du conteneur en marche non contrôlée |
| Modèle | gpt-oss-20b pour les 133 tours d'assistant journalisés depuis l'évènement 35250 ; autres chemins non attribués |

**Limites :**
- la copie contient les **signalements**, pas les conversations, les fichiers produits ni le plan T01–T21 du testeur, qui
  restent à archiver par le propriétaire s'il les possède ;
- les tests sans signalement (T01 à T04 par exemple) **n'ont aucun résultat ici** : ni réussite, ni échec présumé ;
- les constats sont ceux du testeur ; la cause vient de l'étude et peut rester une hypothèse ;
- la base `var/fygo.db` reste l'original : ces évènements ne doivent être ni modifiés, ni supprimés.

## 3. Perte d'information (limite de 500 caractères)

**36 signalements sur 60** font exactement 500 caractères, la limite de `fygo/signalement.py`. La coupure se fait sans
avertir. La suite éventuelle **n'a pas été enregistrée** : la base ne permet ni de la retrouver, ni de prouver la perte cas par cas.

- **Avant de vérifier un signalement marqué « oui »**, le propriétaire fournit son texte complet ou confirme qu'il ne manque
  rien. Sinon, le résultat est au mieux « **vérifié sur la partie connue** » : il ne permet pas la clôture.
- Le complément va dans un fichier daté à côté de la copie (`complements.json` : n°, texte, source, date). La copie figée et
  son empreinte ne changent pas.
- Les contrôles de la nouvelle version sont les tests T500-1 à T500-5 du plan.

## 4. Registre des 60 signalements

La colonne « Contrôles » renvoie au plan. **F** : fonction à décider ; **R** : réussite à préserver. Une même ligne peut
mêler des réussites et des défauts : **chaque constat du texte est vérifié séparément**, le contrôle indiqué ne suffit pas.

| N° | Date | Test d'origine | Cause (étude § 10) | 500 atteints | Contrôles | Statut |
|---|---|---|---|---|---|---|
| 35303 | 28/11 11:40 | T05.5 | Proposition introuvable | non | S4 | ouvert |
| 35323 | 28/11 12:34 | T07.1 | Pièces jointes | non | S5 | ouvert |
| 35460 | 28/11 12:54 | T08 | Fichier demandé à tort, ou mission au lieu d'un fichier | non | L6, L7, N10 | ouvert |
| 35468 | 28/11 13:39 | T09 | Calculs dans les fichiers | non | L2 | ouvert |
| 35473 | 28/11 17:05 | T09.2 | Calculs dans les fichiers | non | L2 | ouvert |
| 35484 | 28/11 17:32 | T10.1 | Forme et contenu des fichiers | **oui** | L1, L3–L6 | ouvert |
| 35485 | 28/11 17:36 | T07 | Pièces jointes | non | S5, P (T07) | ouvert |
| 35486 | 28/11 17:36 | T09.1, T09.3 | Forme et contenu des fichiers | non | L1, L3–L6 | ouvert |
| 35487 | 28/11 17:36 | T09.4 | Forme et contenu des fichiers | non | L1, L3–L6 | ouvert |
| 35488 | 28/11 17:36 | — | Raccourcis permanents | non | N12 | ouvert |
| 35489 | 28/11 17:36 | — | Catalogue et missions (exposition) | non | N5, N10 | ouvert |
| 35490 | 28/11 17:36 | — | Anonymisation | non | N9 | ouvert |
| 35491 | 28/11 17:36 | — | Renvois sur les commandes | non | D3 | ouvert |
| 35495 | 28/11 17:38 | T10.2 | Forme et contenu des fichiers | non | L1, L3–L6 | ouvert |
| 35500 | 28/11 17:40 | T11, T10.1 | Forme et contenu des fichiers | non | L1, L3–L6 | ouvert |
| 35504 | 28/11 17:41 | T11.1, T11 | Forme et contenu des fichiers | **oui** | L1, L3–L6 | ouvert |
| 35508 | 28/11 17:44 | T12.1 | RAG non sollicité ; Calculs et affirmations faux | **oui** | S1, N8 | ouvert |
| 35513 | 28/11 17:47 | T12.2, T12.1 | Pièces jointes | **oui** | S5 | ouvert |
| 35517 | 28/11 17:49 | T12.3 | RAG non sollicité ; Réponse tronquée ou mise en forme | **oui** | S1, N7 | ouvert |
| 35523 | 28/11 17:51 | T12.4 | RAG non sollicité ; Python et graphiques dans le chat | **oui** | S1, F | ouvert |
| 35527 | 28/11 17:53 | T12.5 | Python et graphiques dans le chat | **oui** | F | ouvert |
| 35539 | 28/11 17:55 | T13.1 | RAG non sollicité ; Réponse tronquée ou mise en forme ; Mémoire persistante | **oui** | S1, N7, F | ouvert |
| 35547 | 28/11 17:58 | T13.2 | Mémoire persistante | **oui** | F | ouvert |
| 35551 | 28/11 18:00 | T14.1 | Web et URL | non | N4, F | ouvert |
| 35555 | 28/11 18:02 | T14.2 | Web et URL | **oui** | N4, F | ouvert |
| 35571 | 28/11 18:04 | T15.1 | Modèle mal identifié ; Catalogue et missions (exposition) | **oui** | N5, N5, N10 | ouvert |
| 35577 | 28/11 18:07 | T16.1 | RAG non sollicité ; Modèle mal identifié ; Catalogue et missions (exposition) | **oui** | S1, N5, N5, N10 | ouvert |
| 35587 | 28/11 18:10 | T16.2 | Anonymisation | non | N9 | ouvert |
| 35594 | 28/11 18:12 | T16.3 | RAG non sollicité ; Réussites à garder en non-régression | **oui** | S1, R | ouvert |
| 35601 | 28/11 19:10 | T16.4 | Typographie | **oui** | N9 | ouvert |
| 35607 | 28/11 19:11 | T16.5 | RAG non sollicité ; Catalogue et missions (exposition) ; Réussites à garder en non-régression | non | S1, N5, N10, R | ouvert |
| 35621 | 28/11 19:13 | T17.1 | RAG non sollicité ; Modèle mal identifié ; Catalogue et missions (exposition) | **oui** | S1, N5, N5, N10 | ouvert |
| 35636 | 28/11 19:14 | T17.2 | Statut « ok » malgré une erreur, appels MCP | **oui** | N6 | ouvert |
| 35646 | 28/11 19:15 | T17.3, T17.2 | RAG non sollicité ; Modèle mal identifié ; Réussites à garder en non-régression | **oui** | S1, N5, R | ouvert |
| 35658 | 28/11 19:16 | T17.4 | Statut « ok » malgré une erreur, appels MCP ; Réussites à garder en non-régression | **oui** | N6, R | ouvert |
| 35673 | 28/11 19:19 | T17.5 | RAG non sollicité ; Statut « ok » malgré une erreur, appels MCP | **oui** | S1, N6 | ouvert |
| 35683 | 28/11 19:21 | T17.6, T17.5 | RAG non sollicité ; Modèle mal identifié ; Réussites à garder en non-régression | **oui** | S1, N5, R | ouvert |
| 35692 | 28/11 19:22 | T18.1 | RAG non sollicité ; Modèle mal identifié ; Catalogue et missions (exposition) | **oui** | S1, N5, N5, N10 | ouvert |
| 35702 | 28/11 19:26 | T18.2 | RAG non sollicité ; Réponse tronquée ou mise en forme ; Durée d'un pipeline | **oui** | S1, N7, P4 | ouvert |
| 35714 | 28/11 19:28 | T18.3 | Calculs et affirmations faux | non | N8 | ouvert |
| 35727 | 28/11 19:30 | T18.4 | Calculs et affirmations faux | non | N8 | ouvert |
| 35741 | 28/11 19:32 | T19.1 | Calculs et affirmations faux ; Catalogue et missions (exposition) | **oui** | N8, N5, N10 | ouvert |
| 35749 | 28/11 19:34 | T19.2 | RAG non sollicité ; Catalogue et missions (exposition) | **oui** | S1, N5, N10 | ouvert |
| 35755 | 28/11 19:35 | T20.1 | RAG non sollicité ; Modèle mal identifié ; DocSpace : chemins, erreurs, doublons | **oui** | S1, N5, N11 | ouvert |
| 36613 | 30/11 11:07 | T20.1 bis | RAG non sollicité ; Modèle mal identifié ; DocSpace : chemins, erreurs, doublons | non | S1, N5, N11 | ouvert |
| 36617 | 30/11 11:08 | T20.2.1 | RAG non sollicité ; DocSpace : lecture de fichiers | non | S1, F | ouvert |
| 36621 | 30/11 11:10 | T20.2 bis | Fichier demandé à tort, ou mission au lieu d'un fichier | **oui** | L7 | ouvert |
| 36627 | 30/11 11:12 | T20.2 ter, T20.2 bis | RAG non sollicité ; Réponse tronquée ou mise en forme | **oui** | S1, N7 | ouvert |
| 36631 | 30/11 11:13 | T20.2.2 | RAG non sollicité ; DocSpace : lecture de fichiers | **oui** | S1, F | ouvert |
| 36635 | 30/11 11:14 | T20.2.3 | RAG non sollicité ; DocSpace : lecture de fichiers | **oui** | S1, F | ouvert |
| 36639 | 30/11 11:15 | T20.2.4 | RAG non sollicité ; DocSpace : lecture de fichiers | **oui** | S1, F | ouvert |
| 36652 | 30/11 11:17 | T20.3 | RAG non sollicité ; Réponse tronquée ou mise en forme ; DocSpace : chemins, erreurs, doublons | **oui** | S1, N7, N11 | ouvert |
| 36661 | 30/11 11:19 | T20.3 bis | DocSpace : chemins, erreurs, doublons | **oui** | N11 | ouvert |
| 36671 | 30/11 11:20 | T20.3 ter, T20.3 bis | Réussites à garder en non-régression | **oui** | R | ouvert |
| 36685 | 30/11 11:22 | T20.4 | DocSpace : chemins, erreurs, doublons | **oui** | N11 | ouvert |
| 36700 | 30/11 11:24 | T20.5 | DocSpace : chemins, erreurs, doublons | non | N11 | ouvert |
| 36711 | 30/11 11:26 | T20.6 | DocSpace : chemins, erreurs, doublons | non | N11 | ouvert |
| 36741 | 30/11 13:33 | T21, T21.1, T21.2, T21.2b, T21.3, T21.4, T21.5 | RAG non sollicité ; Forme et contenu des fichiers | **oui** | S1, L1, L3–L6 | ouvert |
| 36917 | 30/11 15:13 | T21 | Forme et contenu des fichiers ; Fichier demandé à tort, ou mission au lieu d'un fichier | **oui** | L1, L3–L6, L7 | ouvert |
| 37280 | 30/11 17:52 | L01, T17.1 | Versions différentes | non | N13 | ouvert |

## 5. Historique des exécutions

| Campagne | Version | Dates | Testeur | Résultat | Preuves |
|---|---|---|---|---|---|
| Recette fonctionnelle | voir § 2 | 28 et 30/11/2026 | propriétaire | 60 signalements, tous **ouverts** | `evals/recette-2026-11/` |
| Séparation, non-régression et vérification des 60 | à livrer | **non autorisée** | à désigner | **non exécutée** | — |

## 6. Ajouter un test ou une anomalie

- **Test :** identifiant stable jamais réutilisé, préparation, demande exacte, résultat attendu, critère, preuve. Un test
  modifié reçoit une nouvelle révision (`S1-r2`) ; l'ancienne est conservée.
- **Anomalie :** numéro du signalement FYGO, test, version de chaque composant, gravité (§ 2 du plan), constat, preuve.
  Une hypothèse de cause est notée à part.
