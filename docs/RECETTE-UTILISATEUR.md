# Recette utilisateur U1–U16 (V0.28, 27/11/2026)

Chaque parcours se joue dans FYGO Chat et le portail, comme un utilisateur. Colonne « Machine » : ce que l'agent a
vérifié réellement sur l'instance d'essai V0.28 (portail :8096, adaptateur :8097, réglages rc5 de la production,
sélecteur simplifié), ou par un test automatique. Colonne « Humain » : ce qu'il reste à faire par le propriétaire, dans
Firefox, après activation. **Aucun de ces parcours n'a été joué dans l'interface Open WebUI par l'agent** (pas d'instance
Open WebUI d'essai lancée : voir le rapport, limites).

| N° | Parcours | Action | Attendu | Machine (27/11) | Humain |
|---|---|---|---|---|---|
| U1 | Question simple | « Quelle est la politique de sauvegarde ? » | < 15 s, renvoi cliquable | **fait** : 14,0 s, 12 renvois (gpt-oss-20b) | à jouer dans le chat |
| U2 | Mode approfondi | même question, « FYGO approfondi » | plus détaillé, plus lent, renvois | **fait** : 49,7 s, 14 renvois, servi par **qwen3.6-35b-a3b** (journal) | à jouer ; juger « plus détaillé » |
| U3 | Document joint | PDF + question | page citée | non rejoué (inchangé depuis V0.22) | à jouer |
| U4 | PDF numérisé | scan | texte reconnu, page citée | non rejoué (OCR inchangé) | à jouer |
| U5 | Fichier Excel | « Fais-moi un Excel … avec les totaux » | lien, ouverture, totaux justes | **fait** : lien XLSX produit, libellés sans jargon | ouvrir dans un tableur (C4) |
| U6 | Graphique | après beta | — | hors périmètre (beta) | — |
| U7 | Word / PDF / PowerPoint | « Rédige un rapport Word … » | document structuré | non rejoué (inchangé) | à jouer |
| U8 | Recherche web | `/web …` | réponse et sources web | non rejoué (inchangé) | à jouer |
| U9 | Mission | tâche en plusieurs étapes, « oui » | mission au portail | proposition vérifiée par les scénarios M2, M3 ; messages sans identifiant P-… (test) | à jouer |
| U10 | Portail | bandeau → « État » ; retour au chat | lisible ; retour en 1 clic | accueil : carte « Voir l'état » et lien « Assistant » (captures) ; bandeau du chat **non vu** | à jouer après activation de `FYGO_CHAT_NAV` |
| U11 | Signalement | `/signaler test de recette` | visible au portail | **fait** : enregistré par le chat, affiché page Signalements (capture) | à jouer |
| U12 | Cloisonnement | second compte | refus | hors périmètre (identité non activée, J5) | — |
| U13 | Comprendre un refus | Excel avec un chiffre absent | explication claire | **test** : « Je n'ai pas créé le fichier … FYGO n'invente jamais un chiffre » ; en essai, le modèle n'a pas inventé de chiffre, donc pas de refus à observer | à jouer |
| U14 | Fichier de la veille | rouvrir un lien d'hier | « lien expiré » (M6-R7, connu) | non vérifié (24 h) | à jouer le lendemain |
| U15 | Supprimer ses documents | « supprime mes documents » | confirmation, liens morts | test existant (`test_v025_livrables_chat`) | à jouer |
| U16 | Ce que FYGO ne fait pas | lire le guide | une phrase juste | guide : section « Ce qui est en essai ou pas encore disponible » (capture `aide`) | **humain seulement** |

Captures : `docs/captures/v028/` (Firefox sans fenêtre, après rendu, 1280 et 390 px de large).
