---
name: normalisation-typographique
description: Normalise la typographie d'un texte généré - Unicode NFC, suppression des caractères invisibles et des artefacts, espaces, ponctuation française. À utiliser en post-traitement d'un livrable rédigé.
license: Apache-2.0
metadata:
  version: "1.0.0"
  fygo-stages: "post"
  fygo-keywords: "typographie, normaliser, unicode, caractères invisibles, mise en forme"
  fygo-inject: "false"
---

# Normalisation typographique

Script de post-traitement. Il ne modifie ni les blocs de code (``` … ```), ni les blocs de provenance
ou de signature (`<!-- provenance … -->`, `-----BEGIN … -----END …-----`, lignes `Signature:` ou `Provenance:`),
afin de préserver la traçabilité des contenus. Chaque retrait est compté dans le rapport.

Paramètres : `lang` (`fr` par défaut : espaces insécables avant `: ; ! ?` et dans les guillemets « »).
