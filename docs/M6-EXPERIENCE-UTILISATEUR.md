# M6 — Audit de l'expérience utilisateur et de l'ergonomie de FYGO OS (27/11/2026)

**Nature :** audit **en lecture seule**. Aucun développement, aucune modification de production ou de configuration,
aucune activation, aucun banc, aucun sous-agent. Le contenu des conversations du propriétaire n'a pas été lu.

**Nature des constats :**
- **O** : observé dans une interface réelle (captures Firefox de la V0.24 sur la candidate `v023-rc1`, ou réponses
  réelles des essais de bout en bout V0.23 et V0.25) ;
- **P** : relevé en lecture seule sur la production le 27/11 (routes, liste des modèles, ports) ;
- **C** : lu dans le code ;
- **H** : hypothèse non vérifiée.

**Limite :** aucune session Open WebUI n'a été ouverte dans un navigateur pendant cet audit. Les observations visuelles
datent des captures de la V0.24.

## 1. Cartographie des interfaces

| Interface | Accès | Public visé aujourd'hui | Constat principal |
|---|---|---|---|
| **Open WebUI (« FYGO Chat »)** | 127.0.0.1:8092 | tous | porte d'entrée naturelle ; **19 « modèles » techniques dans le sélecteur** (P) ; suggestions d'accueil orientées développeur (C) |
| **Portail** | 127.0.0.1:8090 `/` | tous, en fait technique | tableau d'état des services (O) : compteurs « 36 opérationnels / 18 expérimentaux », commandes `python3 -m fygo …`, badges par fonction |
| Tableau de bord | `/dashboard` | administrateur | 35 tableaux dans la page (C) ; 0,7 s par rafraîchissement (M2-R2) |
| Surveillance | `/surveillance` | administrateur | état « inconnu » géré (V0.18) ; pas de thème sombre (C) |
| Documents et bases | `/import` + phrase dans le chat (« ajoute ce document à la base NOM », O) | professionnel | import en deux temps (ADR-076) ; droits des bases non visibles (identité désactivée) |
| Modèles | `/labo` | administrateur | — |
| Veille et Observatoire | `/observatoire`, `/dashboard/veille` | administrateur | aucune décision possible depuis l'interface (M4-R1) |
| Missions | `/missions` et proposition dans le chat puis « oui » | professionnel, avancé | lien vers la page donné à chaque lancement (C) ; identifiants internes visibles |
| Skills, MCP, pipelines | portail, section Outils (O) ; `fygo` en ligne de commande | avancé | pas de parcours sans terminal pour MCP ni pipelines (C) |
| Fichiers téléchargeables | lien dans la réponse du chat | tous | réponse transparente (O) ; lien d'une heure, sur 127.0.0.1 |
| Images | proposition de mission « image » depuis le chat (C) | — | FYGO Creative au niveau 2 (expérimental) ; refus avec un nom de service technique (P, évènement `chat_media_refused`) |
| Notifications | ntfy **pour l'agent seulement** (M1) | — | **aucune notification à l'utilisateur** (C) |
| Identités et droits | `/portail` (lien de connexion), `[chat.users]`, Guardian | futur | désactivés ; **portail sans authentification** (`[ui] auth` absent, `GET /api/missions` = 200 sans session, P) |

## 2. Matrice de maturité ergonomique

Échelle : **A** utilisable sans aide par un non-technicien · **B** utilisable avec le guide · **C** technique · **—** non
disponible.

| Interface | Accès | Lisibilité | Termes | Actions | Visibilité | Résultats | Erreurs | Mobile (largeur) | Preuve |
|---|---|---|---|---|---|---|---|---|---|
| Open WebUI, conversation | A | A | B | A | B | A | **C** (refus des livrables) | B | O, C |
| Open WebUI, choix du modèle | B | B | **C** | B | C | — | — | B | P |
| Portail, accueil | B | B | **C** | B | B | B | — | B | O |
| Tableau de bord, Surveillance, Modèles | C | B | C | B | B | B | B | C (tableaux, H) | O, C |
| Documents et bases | B | B | B | B | B | B | H | H | C |
| Missions | B | B | B | B | B | B | B | H | C |
| Fichiers téléchargeables | A | A | A | A | A | **A** | **C** | **—** (lien sur 127.0.0.1) | O |
| Veille et Observatoire | C | B | C | C | C | C | — | H | M4 |
| Skills, MCP, pipelines | C | C | C | C | C | C | — | — | C |
| Images | — | — | — | — | — | — | C | — | C, P |

## 3. Difficultés hiérarchisées (M6-Rn)

| Réf. | Constat (preuve) | Impact utilisateur | Criticité | Effort | Placement |
|---|---|---|---|---|---|
| **M6-R1** | **Sélecteur de 19 modèles** : `fygo-rag`, `fygo-rag:python-docs`…, `fygo-rag/gpt-oss-120b`, `fygo-assistant/qwen3.6-35b-a3b`, `fygo-fast`, `gpt-oss-20b`… (P, `GET /v1/models` de l'adaptateur). Le mode approfondi **existe déjà de fait** (`fygo-assistant/qwen3.6-35b-a3b`), sans libellé | le débutant ne sait pas quoi choisir ; il peut quitter FYGO Assistant pour un modèle brut, sans documents ni contrôles | **élevée** | 0,5 j (noms et descriptions affichés par l'adaptateur ; masquer les entrées techniques ; garder « FYGO » et « FYGO approfondi » ; bases par `@mention`) | **V0.28** (complète A4) |
| **M6-R2** | Accueil d'Open WebUI : suggestions de développeur (`@python-docs` sur les compréhensions de liste, `llama-server`, LoRA, Strix Halo : `scripts/openwebui.sh:32`) ; logo « OI » ; bandeau de 8 liens techniques (O) | première impression « outil de développeur » | **élevée** | 1 h (suggestions métier : question, document, Excel, mission ; bandeau réduit, déjà prévu) | **V0.28** |
| **M6-R3** | Accueil du portail = supervision : compteurs de services, badges « expérimental », commandes en ligne, « version candidate None » (O) | intimidant ; laisse croire que FYGO est instable | **élevée** | prévu (accueil à 4 actions) | **V0.28** |
| **M6-R4** | **Refus des livrables en jargon** : « JSON du modèle invalide », « élément interdit (BinOp) » (nom de classe Python), « échec de fabrication (TimeoutExpired : …) », « valeurs absentes du fichier relu » (`chat/livrables_chat.py:174-310, 473-480`, C) | l'utilisateur ne sait ni pourquoi ni quoi faire | **élevée** | 0,5 j (table motif technique → message simple + action proposée ; motif technique gardé dans l'évènement) | **V0.28** (étape 3) |
| **M6-R5** | **Le smartphone ne peut pas joindre FYGO** : tous les services écoutent 127.0.0.1 (P : 8080, 8090, 8091, 8092, 8888) ; les liens de fichiers pointent vers `http://127.0.0.1:8091/…`, qui désigne le téléphone lui-même. Les captures « mobile » sont des fenêtres étroites sur la machine | l'objectif « smartphone » est irréalisable sans exposition réseau, qui relève d'une **décision de sécurité** du propriétaire | **élevée** (écart d'attente) | V1.0 : le dire (« sur la machine seulement ») et redéfinir A1 de V0.28 comme « largeur mobile » ; V1.1 : étude d'un accès réseau local chiffré et authentifié (identité et sessions activées d'abord), sur décision | V0.28 (libellé), V1.1 (étude) |
| **M6-R6** | **Portail sans authentification** : `[ui] auth` absent (= `off`), lecture des missions possible sans session (P). Atténuation : boucle locale seulement. Deux sessions d'un autre compte du système sont ouvertes sur la machine (P, `who`) | en multi-utilisateur, quiconque sur la machine voit et pilote le portail | **élevée pour la V1.0** (J5) | 0 de développement : `auth = "session"` figure déjà dans la procédure (`docs/V023-IDENTITE.md:101`) ; **à inscrire comme critère explicite de J5** | J5 (beta) |
| **M6-R7** | Lien de fichier valable 1 h, fichier conservé 24 h, aucune liste « Mes fichiers » (C, docs V0.25) | « lien mort » alors que le fichier existe | moyenne | 0,5 j (commande « mes fichiers » qui régénère les liens) | V1.1 |
| **M6-R8** | Aucune notification à l'utilisateur : fin de mission, incident (C) ; les missions durent plusieurs minutes | l'utilisateur doit redemander « où en est la mission ? » | moyenne | 0,5 à 1 j (message dans la conversation ou notification native d'Open WebUI, H) | V1.1 |
| **M6-R9** | Messages de mission avec identifiants internes : « proposition P-…, exécution : … », « voir le journal du service » (`chat/assistant.py:557-563`, C). Point positif : le lien vers la page de la mission est donné | bruit, jargon | moyenne | 1 h | **V0.28** (avec M6-R4) |
| **M6-R10** | Cohérence visuelle : thème sombre sur 4 pages sur 9 (portail, tableau de bord, découverte, à propos) ; **aucun style de focus** dans `ui.css` ; pages riches en tableaux (35 dans le tableau de bord) (C). Rendu au clavier et sur petit écran **non mesuré** | lisibilité inégale ; navigation au clavier incertaine | moyenne | 1 j (jetons CSS communs, focus visible) | V1.1 (focus visible : V0.28 si le temps le permet) |
| **M6-R11** | Terminologie mêlée : RAG, MCP, skills, pipelines, Guardian ; « Assistant » / « FYGO Chat » / `fygo-assistant` ; noms de bases techniques (`defi-inference`, `ia-recherche`) (O, P) | compréhension | moyenne | 0,5 j (glossaire du guide ; libellés affichés des bases) | V0.28 (glossaire), V1.1 (libellés) |
| **M6-R12** | Pas de présentation progressive : chacun voit les 8 entrées et les 15 sections du portail (O) ; les rôles existent (`[chat.users]`, Guardian) mais ne filtrent pas l'affichage | surcharge pour le débutant | moyenne | 1 j | V1.1 (après l'identité) |
| **M6-R13** | Fonctions non validées présentées comme accessibles : images (niveau 2), refus d'image avec un nom de service (« fygo-bench-validation-images.service », P) | promesse non tenue | moyenne | 1 h (masquer pour le profil débutant ; message simple) | V0.28 |
| **M6-R14** | Données personnelles : « supprime mes documents » existe (C) ; aucune page « mes données » (conversations dans Open WebUI, fichiers, documents temporaires, bases) | maîtrise de ses données peu visible | faible | 0,5 j (section du guide d'abord) | V0.28 (guide), V1.1 (page) |

**Points forts observés :**
- les réponses avec fichier sont transparentes (O, V0.25) : modèle rédacteur nommé, sources, contrôles effectués,
  expiration, suppression ;
- les réponses sur document joint citent la page et précisent que le document est temporaire et non indexé (O, V0.23) ;
- l'abstention est claire : « je préfère ne pas répondre sans… » (C) ;
- le lancement d'une mission exige un « oui » explicite (C).

## 4. Parcours utilisateurs

Statut : **Op.** opérationnel en production, **Exp.** expérimental ou non validé, **Dés.** désactivé, **—** inexistant.

| # | Parcours | Entrée | Étapes | Difficultés | Statut |
|---|---|---|---|---|---|
| 1 | Découvrir FYGO | Open WebUI ou portail | 1 à 2 | deux portes ; accueils techniques (M6-R2, M6-R3) ; pas de guide | Op. (ergonomie C) |
| 2 | Question simple | Open WebUI | 1 | bon ; renvois cliquables | Op. |
| 3 | Rapide ou approfondi | sélecteur de modèle | 2 | approfondi non nommé (M6-R1) ; latence plus de 2 fois supérieure non annoncée | **Exp.** (non mesuré par mode, D2) |
| 4 | Document joint | trombone d'Open WebUI | 2 | bon ; images PNG et JPG refusées par Open WebUI | Op. (8 formats + OCR des PDF) |
| 5 | Base documentaire | `@base` ou choix automatique | 1 à 2 | noms techniques des bases (M6-R11) | Op. |
| 6 | Créer et alimenter une base | `/import` ou phrase dans le chat | 3 à 5 | droits et visibilité non affichés | Op. (portail) ; partage par compte : Dés. |
| 7 | Recherche web | `/web …` | 1 | commande à connaître ; une seule utilisation réelle | Op. (peu utilisé) |
| 8 | Document Word | phrase dans le chat | 1 + clic | refus en jargon (M6-R4) ; lien d'une heure | Op. (V0.25 ; clic dans le navigateur **non vérifié**) |
| 9 | Excel avec calculs **et graphiques** | phrase dans le chat | 1 + clic | calculs : Op. ; **graphiques : non développés** (D4, beta) | calculs Op. ; graphiques **—** |
| 10 | PowerPoint | phrase dans le chat | 1 + clic | idem 8 ; graphiques : — | Op. |
| 11 | Image | proposition puis « oui » | 2 | refus technique quand le GPU est pris (M6-R13) | **Exp.** |
| 12 | Mission complexe | chat, puis « oui » | 2 | identifiants internes (M6-R9) ; aucune mission réelle depuis le 19/11 | Op., non validée par l'usage |
| 13 | Suivre une mission | lien ou « où en est… » | 1 à 2 | pas de notification (M6-R8) | Op. |
| 14 | Comprendre un refus | message | — | livrables : jargon (M6-R4) ; abstention : claire | partiel |
| 15 | Signaler une anomalie | — | — | **inexistant** (`/signaler` prévu en V0.28) | **—** |
| 16 | Retrouver conversations et fichiers | historique d'Open WebUI | 1 | fichiers : aucune liste (M6-R7) | conversations Op. ; fichiers — |
| 17 | Gérer ses données | « supprime mes documents », suppression dans Open WebUI | 1 à 2 | pas de vue d'ensemble (M6-R14) | partiel |
| 18 | Limites et capacités | — | — | aucun guide utilisateur (prévu en V0.28) ; badges du portail techniques | **—** |

**Fonctions non testées pendant cet audit, ni par l'usage réel :**
- saisie vocale (micro d'Open WebUI, visible sur la capture) ;
- clic sur un lien de fichier dans un navigateur, et ouverture dans un tableur ;
- génération d'image en production depuis le 19/11 ;
- mission réelle depuis le chat depuis le 19/11 ;
- rendu en thème sombre et navigation au clavier ;
- usage sur un vrai smartphone, impossible aujourd'hui (M6-R5) ;
- identité et cloisonnement (désactivés).

## 5. Simplicité et cohérence

- **Garder Open WebUI** : conversation, historique, pièces jointes, bandeaux, suggestions, réglages natifs. Le
  remplacer ne se justifie pas. Les leviers sont **les noms et descriptions des modèles exposés par l'adaptateur**, les
  **suggestions** et le **bandeau**, tous déjà en place.
- **Les quatre actions de V0.28 sont pertinentes**, avec une précision : *Poser une question* et *Ajouter un document*
  mènent au chat ; *Lancer une mission* mène au chat avec une suggestion pré-remplie (la mission naît d'une
  conversation) ; *Voir l'état* mène à une page simple, pas au tableau de bord technique.
- **Statuts affichés** : trois seulement pour l'utilisateur. *Disponible* ; *En essai* (masqué au profil débutant) ;
  *Indisponible*, avec une raison en une phrase. Les cinq états du registre restent dans Administration.
- **Attente et progression** : annoncer le mode approfondi (« plus lent, plus précis, environ N s ») ; message
  intermédiaire au-delà de 15 s (H : faisable par le flux de l'adaptateur).
- **Citations** : à conserver. Format éprouvé : renvoi cliquable avec page ou section.
- **Local ou distant** : tout est local (budget distant nul, fournisseur simulé seulement). Une **ligne fixe du guide** et
  de la page « À propos » suffit ; la recherche web est la seule sortie, déclenchée par `/web` et annoncée dans la réponse.

## 6. Transparence et confiance

| Question de l'utilisateur | Aujourd'hui | Recommandation |
|---|---|---|
| Quel modèle a répondu ? | livrables : oui (O) ; chat : non affiché (H) | pied de réponse discret : « FYGO · rapide » ou « approfondi » (V1.1) |
| Documents ou web consultés ? | renvois [base] et [W1] (C) | conserver |
| Données transmises à l'extérieur ? | aucune hors `/web` (C, M3) | phrase fixe dans le guide (V0.28) |
| Information vérifiée ? | livrables : contrôles listés ; nombres « non vérifiés » signalés (O) | étendre le marquage au chat (V1.1) |
| Pourquoi un refus ? | livrables : jargon (M6-R4) | V0.28 |
| Pourquoi c'est long ? | rien | V0.28 (mode annoncé), V1.1 (progression) |
| État d'une mission | page et commande (C) | notification (M6-R8) |
| Reprendre une opération interrompue | reprise sur demande explicite (C) | expliquer dans le guide |

## 7. Usage professionnel et multi-utilisateur (V1.0, D1)

| Besoin | État | Écart |
|---|---|---|
| Espaces séparés, confidentialité des conversations | Open WebUI : par compte (natif) | aucun |
| Bases privées et partagées | `[knowledge.access]`, Guardian (C) | inactif tant que l'identité est désactivée |
| Droits sur les outils | rôles Guardian (17) | idem |
| Séparer administration et usage | **portail sans session** (M6-R6) | `auth = "session"` à J5 |
| Fichiers générés | rangés par compte (`var/chat-livrables/<compte>/`) | « local » pour tous tant que l'identité est désactivée |
| Traçabilité | évènements (missions, livrables, `ui_login`) | à présenter à l'administrateur (V1.1) |
| Prise en main | aucun guide | guide et recette (V0.28) |

## 8. Accessibilité et mobile

**Constaté :**
- toutes les pages déclarent `viewport` et `lang="fr"` ;
- le thème sombre n'existe que sur 4 pages sur 9 ;
- aucun style de focus personnalisé ;
- les attributs ARIA sont nombreux sur le portail et « À propos », absents sur Missions, Modèles et Import (C).

**Aucune conformité RGAA ou WCAG n'est déclarée :** rien n'a été mesuré (contrastes, cibles tactiles, clavier).
**Mobile :** voir M6-R5. Sur un écran étroit de la machine, les captures de la V0.24 montrent un chat lisible et un
portail utilisable (O) ; les grands tableaux restent à vérifier (H).

**Recommandations :**
- V0.28 : focus visible et captures en thème sombre, si le temps le permet ;
- V1.1 : feuille commune (couleurs, contrastes, tailles des cibles d'au moins 44 px), tableaux défilants ou en cartes ;
- après V1.1 : contrôle outillé des contrastes.

## 9. Organisation par profil

| Profil | Voit | Ne voit pas par défaut |
|---|---|---|
| Débutant | chat (FYGO, FYGO approfondi), joindre un document, créer un fichier, guide, `/signaler` | modèles bruts, bases techniques, statuts « en essai », administration |
| Professionnel | + bases (les siennes et les partagées), missions, « mes fichiers », recherche web | outils MCP, pipelines, bancs |
| Avancé | + skills, pipelines, MCP (portail, section Outils), modèles par nom | administration système |
| Administrateur | + Surveillance, Modèles, Observatoire, tableau de bord, comptes et droits, signalements | — |

Réalisation : V0.28 regroupe sous « Administration » ; V1.1 filtre par rôle, une fois l'identité active.

## 10. Campagne utilisateur

**Recette U1–U12 (V0.28) : compléments proposés.**
- **U13 :** comprendre un refus (demander un Excel avec un chiffre absent, puis lire l'explication).
- **U14 :** retrouver un fichier créé la veille (M6-R7 : attendu « lien expiré », c'est connu).
- **U15 :** supprimer ses documents.
- **U16 :** lire le guide et dire, en une phrase, ce que FYGO ne fait pas.

**Scénarios professionnels quotidiens**, de 3 à 5 par jour :
1. résumer un PDF reçu ;
2. répondre à une question à partir d'une base ;
3. produire un tableau Excel de suivi avec totaux ;
4. rédiger un compte rendu Word à partir de notes collées ;
5. préparer 5 diapositives sur un sujet de la base ;
6. chercher une information récente (`/web`) ;
7. lancer une mission de synthèse multi-documents ;
8. une fois par semaine : retrouver un ancien échange.

**Mesures :**
- **automatiques** (compteurs, jamais le contenu) : demandes, refus, erreurs, durées, fichiers ;
- **saisies** : `/signaler` (texte libre, horodaté, avec le parcours) et une note de 1 à 5 en fin de journée
  (`/signaler note 4 …`) ;
- bilans à J+7 et J+14.

| | Campagne exploratoire | Campagne officielle J6 |
|---|---|---|
| Quand | dès V0.28 en production | à partir du gel de RC1 |
| Durée | libre | 14 jours |
| Changements pendant la campagne | autorisés | correctifs d'incident seulement |
| Comptée pour la V1.0 | non | oui (critères C8 et C9) |
| But | trouver les frictions | valider |

## 11. Compléments proposés pour V0.28 (environ 0,5 jour de plus)

1. M6-R1 : noms et descriptions des modèles ; masquer les entrées techniques ; « FYGO » et « FYGO approfondi » nommés.
2. M6-R2 : suggestions d'accueil métier.
3. M6-R4 et M6-R9 : table des messages de refus et de mission.
4. M6-R5 : critère A1 reformulé en « largeur mobile sur la machine » ; phrase du guide « accès depuis cette machine
   seulement ».
5. M6-R13 : images masquées ou annoncées « en essai ».
6. M6-R11 et M6-R14 : glossaire et section « Vos données » du guide.
7. Recette : U13 à U16.

## 12. Répartition

| Version | Contenu |
|---|---|
| **V1.0** | via **V0.28** : M6-R1 à R5 (libellé), R9, R11 (glossaire), R13, R14 (guide). Via **J5** : M6-R6 (`auth = "session"`, critère explicite). Rien d'autre |
| **V1.1** | M6-R5 (étude d'un accès réseau local, sur décision), R7 (« mes fichiers »), R8 (notifications), R10 (feuille commune, focus, tableaux), R11 (libellés des bases), R12 (affichage par rôle), R14 (page « mes données ») ; pied de réponse « rapide / approfondi » ; marquage « non vérifié » étendu au chat |
| **Ultérieur** | contrôle outillé de l'accessibilité ; interface MCP et pipelines sans terminal |

Une mission corrective **M6-C** ne serait utile qu'en V1.1. Les points V1.0 entrent dans V0.28 et J5. Elle n'est pas
lancée.
