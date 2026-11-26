# llama.cpp v1.0.0 – Points clés

1. **Major API overhaul** – L'API publique dépréciée est supprimée, l'API NextN/speculative est promue dans `llama.h`, et plusieurs fonctions (ex. `llama_set_warmup`) sont retirées.
   Source : https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0

2. **Nouvelles familles de modèles** – Kimi‑K3.1‑Pro, Ripple‑65B‑Preview, xing4_0, drama‑3 TTS, MageVL‑Cowork et Kimi‑K3.1 vision sont désormais incluses dans la distribution.
   Source : https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0

3. **Support du cache KV FP8** – Introduction des caches KV `-ctk/-ctv f8_e4m3` avec des échelles statiques par tenseur optionnelles, améliorant l'efficacité mémoire pour les grands modèles.
   Source : https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0

4. **Améliorations multi‑modales** – Le header `clip.h` est supprimé, les tampons de calcul sous-contexte sont partagés, et de nouvelles capacités audio/vision (Gemma 4 streaming audio, MageVL‑Cowork, Kimi‑K3.1 vision) sont intégrées.
   Source : https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0

5. **Durcissement du serveur et nouveaux endpoints** – Des protections SSRF, CORS et DNS rebinding sont ajoutées, ainsi qu'un endpoint OpenAI‑compatible `/v1/audio/speech` et une option `temperature` pour `/tts`.
   Source : https://github.com/ggml-org/llama.cpp/releases/tag/v1.0.0
