# V0.28 — essai du budget temporel du mode approfondi (protocole écrit AVANT la mesure, 27/11/2026)

**Question.** Avec `FYGO_CHAT_DEADLINE=1`, le budget rc5 (18 s, 26 s, revérification 20 s), calibré pour gpt-oss-20b, est
épuisé dès le premier tour de qwen3.6 (20 s). Un facteur ×2,5 réservé au modèle approfondi permet-il de faire réellement
les recherches et la revérification, sans latence excessive ni perte de qualité ?

**Hypothèse (à réfuter).** Avec ×2,5, le nombre de recherches par question augmente, les coupures `chat_deadline` au
premier tour disparaissent, la justesse et les citations ne baissent pas ; la latence augmente.

**Dispositif.** Instance d'essai (copie de la base), adaptateur d'essai aux réglages rc5 de la production, modèle imposé
`fygo-assistant/qwen3.6-35b-a3b`. Deux bras, mêmes 24 scénarios quotidiens (`evals/v022_quotidien/approfondi_http.py`),
une passe chacun, sous le verrou GPU : **A** facteur 1 (comportement actuel), **B** facteur 2,5. Le mode rapide n'est pas
rejoué (inchangé par construction, test `DelaiApprofondi` ; référence : `res/essai-v028.json`).

**Métriques, séparées.**
- Latence : médiane, maximum par tour.
- Qualité : verdict automatique, puis relecture des écarts.
- Citations : extraits distincts cités.
- Recherches : appels `kb_*`.
- Coupures : évènements `chat_deadline` par bras, avec leur étape.

**Décision (fixée d'avance).** Proposer ×2,5 seulement si quatre conditions sont réunies :
- justesse B ≥ justesse A après relecture ;
- recherches ou revérifications plus nombreuses en B ;
- latence maximale B ≤ 120 s ;
- médiane B ≤ 60 s.

Sinon : facteur laissé à 1, résultat consigné. Une seule passe par bras : 24 questions ne permettent pas de conclure à un
écart de qualité de 1 ou 2 réponses (non significatif, protocole expérimental). **Aucune itération sur le facteur.**

## Résultats (27/11, 17:4x–18:17, une passe par bras, modèle imposé qwen3.6-35b-a3b)

| Bras | Justes (auto) | Latence médiane / max par tour | Citations (extraits distincts) | Recherches `kb_*` |
|---|---|---|---|---|
| A ×1 (actuel) | **23/24** | 20,9 / 106,3 s | **115** | **17** |
| B ×2,5 | 21/24 | 22,2 / 104,5 s | 92 | 13 |
| (référence) mode rapide, même essai | 21/24 auto, 23/24 relu | 5,4 / 38,4 s | — | — |

- **Coupures `chat_deadline` :** 3 en tout, toutes dans le bras A : à l'étape 1, à l'étape 2 et une revérification
  sautée. Le cas observé en U2 est donc **rare** sur ce jeu (3 sur 24 questions). Aucune coupure dans le bras B.
- **Écarts entre A et B :** X2 (A : 4 recherches et 23 citations, 106 s ; B : 1 recherche et 6 citations), X3 (A juste,
  B faux), N2 (A abstention juste ; B à relire). Ces écarts relèvent du tirage du modèle, une passe chacun : différence
  de 2 questions, **non significative**.

**Décision (règle fixée d'avance) :** condition « recherches plus nombreuses en B » non remplie, et justesse B < A. Le
facteur reste à **1** : `FYGO_CHAT_APPROFONDI_FACTEUR` est conservé à 1 par défaut, sans activation. Les coupures restent
journalisées, avec le facteur. L'hypothèse « le budget empêche le mode approfondi de chercher » est **réfutée sur ce jeu**.
Le mode approfondi ×1 fait aussi bien que le mode rapide, ou mieux (23/24 automatique contre 21/24), au prix d'une
latence environ 4 fois plus élevée. À confirmer sur le jeu 14 (bêta), avec mesures à froid et à chaud.
