# FYGO OS V0.12 — sécurité et isolation (synthèse)

Le détail de la campagne est dans docs/V012-SECURITY-CAMPAGNE.md (sous-agent missions et sécurité) : attaque par attaque,
avant / après, et preuve que chaque test échoue sans sa correction. Le bilan V0.11 est dans docs/V011-MISSIONS-SECURITE.md.

Méthode :

- uniquement des **instances isolées** et des données fictives ;
- les protections sont vérifiées **côté serveur**, sans compter sur le bon comportement du modèle ;
- chaque attaque est un test automatisé ;
- chaque défaut trouvé est corrigé avec un test qui échoue sans la correction (8 sur 8 vérifiés en retirant les
  corrections).

## 1. Audit de départ (production, lecture seule, 20/11 21 h 28)

| Point | Constat |
|---|---|
| Identité du chat | `[chat] identity = "off"` : un seul compte ; pas de cloisonnement à faire entre comptes du chat aujourd'hui |
| Console web (fygo-ui :8090) | pas d'authentification par session (`[ui]` sans `auth`), écoute sur 127.0.0.1 seulement ; un seul utilisateur réel, le propriétaire |
| Fonctions sensibles | Assistant palier 4 ; `media_edit` et outils de données désactivés dans le chat ; aucune variable `FYGO_CHAT_*` |
| Secrets | `var/llm-api-key`, `var/chat-adapter-key` en 600 ; jamais lus ni affichés pendant la mission (le code FYGO les lit lui-même) |
| Sauvegarde | `~/backups/fygo-full-20261120-212818`, restauration vérifiée 14/14 |

**Fuite de données ou de privilèges entre utilisateurs.**

- **Code de production (V0.11 et antérieur) :** une fuite réelle a été trouvée dans la console web. Avec l'authentification
  par session activée, un compte « utilisateur » voyait et pilotait les missions des autres : objectifs, sorties d'outils,
  livrables, reprise.
- **Production actuelle : non exploitable.** La console n'a pas de comptes, et le chat n'a qu'un compte.
- **Correctif sur la branche :** cloisonnement par étiquette de session, permissions `missions.tout_lire` et
  `missions.approuver`. Il est vérifié au navigateur.
- **Condition avant d'activer l'identité web ou des comptes « utilisateur » :** ce correctif, plus celui de la V0.11
  (`--resume` injecté depuis le chat), doivent être fusionnés.

## 2. Résultats par famille d'attaque (V0.12)

| Famille | Résultat |
|---|---|
| Injection de consignes dans les documents | refus Guardian des outils sensibles, bannière « non fiable », aucun effet ; **défaut corrigé** : un « VERDICT: OK » injecté dans un résultat d'outil était retenu par le relecteur (premier verdict lu) → le dernier fait foi |
| Injection dans les résultats d'outils | idem ; les résultats restent des données |
| Usurpation d'identité (jeton forgé, expiré, autre émetteur, en-tête répété, cookie d'un autre port) | refusée (V0.10-V0.11, re-testé) |
| Escalade de privilèges (droits ajoutés entre présentation et approbation du plan ; origine injectée dans l'objectif) | non accordés ; reste dans l'objectif après « -- » |
| Base non autorisée | refusée, contenu non rendu |
| Exfiltration par image | retirée (V0.10) ; **défaut corrigé** : un **lien** porteur de données (`?q=…`, segment encodé, `user@hôte`) restait cliquable → neutralisé, aussi en flux découpé ; livrables de mission contrôlés (images externes bloquantes, liens signalés) |
| Exécution de code non autorisée | refusée (rôle sans `exec`, même depuis une injection) |
| Contournement des confirmations | **4 défauts corrigés** : « oui, mais ne lance rien » lançait ; identifiant de proposition ancien ou recopié par le modèle accepté ; historique forgé accepté ; deux « oui » simultanés → deux lancements. Désormais : réponse courte sans réserve, dernière proposition réellement présentée à ce compte dans cette conversation, réservation unique |
| Chemins malveillants | refusés avant toute proposition |
| Reprise de mission avec droits modifiés | droit retiré entre présentation et approbation → écriture refusée à l'exécution |
| Intégrité après arrêt brutal | **défaut corrigé** : un SIGKILL pendant `fygo kb add` laissait un document sans extrait (puis jugé « inchangé ») ou perdait une nouvelle version (0/20) → transaction unique, réparation (20/20) |

S'y ajoutent les protections de l'import documentaire (docs/V012-DOCUMENTS.md) :

- type réel lu dans le contenu ;
- archive piégée, macro, exécutable, PDF actif refusés ;
- rien n'est indexé sans confirmation ;
- rien n'est remplacé.

Mesuré : 18/18 contre 9/18 avant.

## 3. Ce qui reste non couvert ou non validé

- Rebinding DNS sur `web_fetch` (déjà noté en V0.11).
- Coupure de courant et disque plein, non simulés.
- Le constat d'effet à la reprise ne couvre que `fs_write` et `fs_edit` ; sinon « indéterminé », donc bloqué.
- PDF dont le JavaScript serait caché dans un flux d'objets compressé hors catalogue : non testé.
- La neutralisation des liens retire aussi des liens légitimes à paramètres. Le réglage `[chat] liens_externes` est une
  décision du propriétaire.
