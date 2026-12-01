# Démarche de sécurisation

## Principes
- **Local d'abord :** les services écoutent sur `127.0.0.1` et le budget externe est nul.
- **Droits limités :** Guardian contrôle les outils et les chemins de chaque rôle et journalise leurs actions. Le code des agents
  est isolé par bubblewrap.
- **Contrôle humain :** une mission lancée depuis le chat exige un « oui ». Les mises en production exigent l'accord du propriétaire.
- **Contenus externes :** ce sont des données, jamais des instructions.

## Travaux réalisés

| Étape | Résultat | Source |
|---|---|---|
| Campagnes de sécurité V0.9, V0.12 et V0.22 | attaques simulées ; défauts corrigés et tests ajoutés selon les rapports | [V0.9](../SECURITE-ADVERSARIALE.md), [V0.12](../V012-SECURITY-CAMPAGNE.md), [V0.22](../V022-SECURITE.md) |
| Audits M1 à M8 | audits complémentaires et registre unique des corrections | [synthèse](../SYNTHESE-AUDITS-M1-M8.md) |
| Clés locales | clé partagée remplacée ; démarrage refusé sans clé utilisable ; anciennes clés bloquées | [clés locales](../CLES-LOCALES.md), ADR-084 |
| Publication | copie assainie, contrôlée par Gitleaks et des contrôles ciblés | [PUBLICATION.md](../../PUBLICATION.md) |

## Limites
- **Des anomalies de sécurité sont encore ouvertes.** Elles sont suivies dans un registre privé. Leurs détails ne sont pas publiés.
- Le portail n'a pas d'authentification, et l'identité par compte est désactivée. **FYGO ne doit être ni exposé sur un réseau,
  ni partagé entre plusieurs utilisateurs dans cet état.**
- Le journal n'est pas inviolable. Les tests de sécurité ne prouvent pas l'absence de faille.

Pour en savoir plus : [docs/SECURITY.md](../SECURITY.md).
