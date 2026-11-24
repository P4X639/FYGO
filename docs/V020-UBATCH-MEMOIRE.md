# Mémoire et vitesse de `ubatch = 2048` (mesuré le 24/11/2026, avant toute activation)

Instance d'essai llama-server :8085 (b12418 Vulkan, binaire de production), réglages du préréglage de production
(ctx 32 768 ou 8 192, parallel 1, ngl 999, 8 threads), sous le verrou GPU, **jamais le routeur de production**.
Pour chaque modèle : ub 512 (production) puis ub 2048, une invite de ~5 500 jetons (modèles de conversation).
Mémoire = écart des compteurs système amdgpu (`mem_info_vram_used`, `mem_info_gtt_used`) avant le lancement et après
l'invite ; RAM = VmHWM du processus. Script et données brutes : `docs/mesures-v020/ubmem.py`, `ubmem.json`.

| Modèle | VRAM ub 512 | VRAM ub 2048 | Écart VRAM | Écart GTT | RAM processus | Lecture de l'invite 512 → 2048 |
|---|---|---|---|---|---|---|
| gpt-oss-20b | 11,60 Gio | 12,03 Gio | **+0,43 Gio** | +0,16 Gio | 0,19 Gio (inchangée) | 2 647 → 2 353 ms (**−11 %**) |
| qwen3.6-35b-a3b | 20,90 Gio | 21,24 Gio | **+0,34 Gio** | +0,16 Gio | 0,31 → 0,32 Gio | 4 061 → 3 043 ms (**−25 %**) |
| gpt-oss-120b | 59,74 Gio | 60,23 Gio | **+0,49 Gio** | +0,18 Gio | 0,20 Gio (inchangée) | 6 166 → 4 277 ms (**−31 %**) |
| embed (0,6B) | 1,49 Gio | 1,58 Gio | +0,09 Gio | +0,05 Gio | 0,13 Gio | — |
| rerank (0,6B) | 1,49 Gio | 1,58 Gio | +0,09 Gio | +0,05 Gio | 0,14 Gio | — |

**Lecture.**

- Coût mémoire : **+0,3 à +0,5 Gio de VRAM par grand modèle**, +0,1 Gio pour embed et rerank. Au pire, avec les trois
  modèles de conversation et les deux petits chargés : environ +1,4 Gio de VRAM et +0,7 Gio de GTT. La RAM des processus
  ne change pas, puisque les poids sont en mémoire GPU.
- Gain : la lecture des longues invites est plus rapide sur les trois modèles (−11 à −31 %). Le gain de gpt-oss-20b
  confirme celui de la V0.19 (−9,8 %).
- **Limites :**
  - une seule mesure par configuration ;
  - les compteurs système incluent d'éventuels mouvements du routeur de production pendant la mesure. Les écarts sont
    néanmoins cohérents sur les 5 modèles.
  - Le journal de llama-server, non verbeux, ne donne pas la taille des tampons de calcul.
- Avis : coût faible au regard des 96 Gio et du gain. **L'activation reste soumise à votre accord**, avec redémarrage de
  fygo-llm (commande : docs/V019-PERFORMANCES.md, « Candidat prêt »). Après activation, surveiller
  `ressources.gpu_vram_utilisee_gio` et les refus d'admission pendant 7 jours.
