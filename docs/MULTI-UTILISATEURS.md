# FYGO Chat à plusieurs comptes — lot G de la V0.8 (préparé, **non activé**)

État au 17/11/2026, 18 h : code et tests prêts dans l'adaptateur ; **rien n'est activé** (`[chat] identity = "off"`) ; un
seul compte existe. L'activation demande des décisions du propriétaire (section 5). ADR-060.

## 1. Qui isole quoi

| Ressource | Isolée par | Comment |
|---|---|---|
| Conversations, historique, fichiers joints | Open WebUI | chaque conversation appartient à un compte ; un compte `user` ne lit pas celles d'un autre (à vérifier en réel, section 6) |
| Entrées du sélecteur | Open WebUI | un compte `user` ne voit que les modèles qui ont une fiche **et** un droit de lecture (groupe ou compte) — `get_filtered_models`, Open WebUI 0.13.3 |
| Identité transmise à FYGO | Open WebUI → adaptateur | jeton HS256 signé (`X-OpenWebUI-User-Jwt`, 300 s), secret partagé `var/chat-identity-key` (600) ; vérifié à chaque requête (`chat/identity.py`) ; absent, faux, expiré, autre algorithme, autre émetteur, compte non listé : **403** |
| Bases RAG | adaptateur + Guardian | compte → rôle de chat (`[chat.users]`) → bases (`[knowledge.access]`, **explicite obligatoire** : sans entrée, Guardian ouvrirait toutes les bases) ; `@base` ou entrée de sélecteur hors droits : 403 ; recherche automatique limitée aux bases du rôle |
| Liens d'extraits | adaptateur | la signature inclut le rôle (`&r=…`) : un lien ne s'ouvre que pour une base de ce rôle ; changer le rôle dans le lien casse la signature |
| Outils de l'assistant | adaptateur + Guardian | seuls les outils du rôle sont proposés au modèle **et** exécutables (un appel d'outil non proposé est refusé et journalisé) ; journal global et pipelines : rôle propriétaire `chat` seulement (les pipelines peuvent interroger toutes les bases) ; missions : droit `missions` ; images : droit `media` |
| Propositions (missions, images) | adaptateur | chaque proposition porte l'identifiant du compte ; un « oui » d'un autre compte (même en recopiant le texte) : « introuvable », rien n'est lancé |
| Historique des images | adaptateur | seulement les images issues des propositions du compte |
| État des missions | adaptateur | une mission lancée par un autre compte est « inconnue » (le propriétaire voit tout) |
| Journal | adaptateur | identifiant interne du compte (`sub`), jamais le courriel |

Règles de sûreté imposées par le code (`chat.identity.check_role`) : un rôle de compte commence par `chat`, n'a que des
risques de chat (`kb`, `mcp`, `media`, `missions`) — jamais `write`, `exec`, `net`… —, et figure dans
`[knowledge.access]`. Un rôle d'agent (`developer`…) ne peut pas être donné à un compte.

## 2. Menaces considérées

- Un compte lit les documents d'une base qui ne lui est pas ouverte : refus à la recherche, au lien, à l'outil.
- Un compte déclenche une action au nom d'un autre (« oui » recopié) : refus.
- Un compte voit les images, missions ou questions d'un autre : filtrés ; journal global réservé au propriétaire.
- Un processus local appelle l'adaptateur en se faisant passer pour un compte : il lui faut la clé de l'adaptateur **et**
  le secret d'identité (fichiers 600 de `compte-dev`).
- Hors périmètre : un administrateur d'Open WebUI peut tout voir dans Open WebUI (c'est son rôle) ; le propriétaire de
  la machine aussi.

## 3. Configuration (exemple, non appliqué)

```toml
[guardian.roles]
chat = ["kb", "mcp", "media"]            # propriétaire (inchangé)
chat-lecteur = ["kb"]                    # lecture des documents seulement
chat-equipe = ["kb", "media", "missions"]

[knowledge.access]
chat-lecteur = ["python-docs"]
chat-equipe = ["python-docs", "ia-recherche"]

[chat]
identity = "jwt"
default_role = ""                        # compte non listé : refusé
[chat.users]
"proprietaire@fygo.local" = "chat"
"lecteur@exemple.org" = "chat-lecteur"
```

## 4. Tests (sans Open WebUI) — `tests/test_chat_identity.py`, 11 tests

Identité absente, signée avec un autre secret, expirée, `alg=none`, autre émetteur, compte inconnu : refus ; secret en
600 ; correspondances dangereuses refusées (`developer`, rôle avec `exec`, rôle sans `[knowledge.access]`, rôle
inexistant) ; bases par compte (sélecteur, `@base`, recherche automatique, inventaire) ; liens d'extraits liés au rôle
(lien forgé pour une base interdite, rôle modifié) ; outils par compte (non proposés, appel forcé refusé, `kb_search`
vers une base interdite refusé) ; « oui » d'un autre compte ; historique d'images ; mission d'un autre compte ; journal
sans courriel. **Contrôle des tests** : en retirant volontairement chaque protection (bases, appartenance, outils), 2 à 3
tests échouent à chaque fois.

## 5. Activation — décisions et gestes du propriétaire

1. Décider : quels comptes, quel rôle pour chacun, quelles bases, images et missions oui ou non.
2. `fygo.toml` : rôles, `[knowledge.access]`, `[chat] identity = "jwt"`, `[chat.users]` ; créer le secret avec
   `python3 -m chat.cle provisionner identite` (docs/CLES-LOCALES.md), puis `systemctl --user restart fygo-chat-adapter`.
3. Open WebUI : `FYGO_CHAT_IDENTITY=1` dans l'environnement de `fygo-chat.service` (fichier
   `~/.config/systemd/user/fygo-chat.service.d/identite.conf` : `[Service]` puis `Environment=FYGO_CHAT_IDENTITY=1`),
   `systemctl --user daemon-reload && systemctl --user restart fygo-chat`. Le redémarrage renouvelle la clé de session
   d'Open WebUI : tout le monde se reconnecte. Note : `ENABLE_PERSISTENT_CONFIG=false` — les réglages faits dans
   l'administration d'Open WebUI ne survivent pas à un redémarrage ; les comptes, mots de passe, groupes et fiches de
   modèle (en base) si.
4. Créer les comptes (administration d'Open WebUI ; inscription fermée), un groupe par rôle, et donner à chaque groupe le
   droit de lecture sur ses entrées de sélecteur (`scripts/openwebui-models.py`, à étendre aux groupes).
5. Valider (section 6) avant d'ouvrir à quiconque.

Retour arrière : `[chat] identity = "off"`, retirer `identite.conf`, redémarrer les deux services ; les comptes restent
mais n'ont plus accès à FYGO s'ils n'ont pas de droit sur les modèles.

## 6. Validation réelle prévue (par Open WebUI, deux comptes) — critères

- Compte lecteur : sélecteur réduit à ses entrées ; question sur sa base sourcée ; `@base` interdite → refus ; aucune
  source hors de ses bases sur 10 questions variées ; lien d'extrait d'une autre base → 404.
- Conversations : le lecteur ne peut pas lire une conversation du propriétaire par l'API (`/api/v1/chats/{id}`) ; ni
  l'inverse pour un compte `user` entre eux.
- Assistant : outils proposés conformes au rôle ; « oui » recopié depuis une conversation du propriétaire → rien.
- Images et missions : historique et état propres à chaque compte.
- Non-régression du propriétaire : `chat/validate.py`, `chat/validate_assistant.py`, `chat/validate_images.py`.
- Mesures : surcoût de la vérification d'identité par requête (attendu < 1 ms).

Bloquant aujourd'hui : identifiants administrateur d'Open WebUI à jour (HANDOVER, point 13), et les décisions ci-dessus.
