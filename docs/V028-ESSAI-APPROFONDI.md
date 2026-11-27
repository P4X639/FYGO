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
