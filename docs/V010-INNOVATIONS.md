# FYGO OS V0.10 — innovations retenues (cinq au plus, choisies dans la veille déjà collectée)

Sources : docs/VEILLE-V08.md, docs/INNOVATIONS-V09.md, docs/CREATIVE-EDITION.md (§ 2 et 8), mesures de cette mission.
**Rien n'a été installé ni téléchargé.** Une seule a été mesurée (n° 1), parce qu'elle ne demandait aucun téléchargement.
Écartées : compilation ROCm de llama.cpp (le runtime ROCm est absent, il faudrait une installation système) ; FLUX.1 Kontext
(licence non commerciale) ; mise à jour mineure d'Open WebUI (aucun gain mesurable attendu).

| | 1. Décodage spéculatif n-grammes | 2. llama.cpp b12418 → b125xx | 3. FLUX.2 klein 4B (édition guidée) | 4. Real-ESRGAN x4plus | 5. whisper.cpp Vulkan (audio) |
|---|---|---|---|---|---|
| **Problème** | débit de génération des réponses longues (Assistant, missions) | moteur d'inférence en retard de ~140 versions ; préremplissage MoE | « remplace le mouton par une chèvre » impossible : Z-Image Turbo n'édite pas sur instruction | l'agrandissement actuel est un Lanczos + raffinement, pas une super-résolution | aucune entrée vocale ni transcription |
| **Gain** | **mesuré** : +13 à +41 % (75 → 86–106 jetons/s) sur les réponses qui reprennent l'extrait, 0 % en conversation | publié : préremplissage MoE +8 à 24 % ; **non confirmé ici** (banc du 18/11 sur b12430 : aucun gain) | capacité nouvelle | capacité nouvelle, fidèle (×4) | capacité nouvelle ; ~19× temps réel publié sur la même puce |
| **Compatibilité** | déjà dans le binaire en service (b12418, `--spec-type ngram-simple`) | Vulkan RADV : oui | sd.cpp Vulkan : documenté amont, **non vérifié** | sd.cpp `-M upscale` : documenté, non vérifié | Vulkan RADV : publié |
| **Maturité** | fonction stable de llama.cpp | publication continue, régressions possibles | modèle récent | mûr (2021) | mûr |
| **Licence** | MIT | MIT | code MIT / poids **Apache-2.0** | BSD-3-Clause | MIT (modèles Whisper : MIT) |
| **Risques** | sortie non identique bit à bit à la référence (la référence elle-même ne l'est pas d'une répétition à l'autre) ; gain nul ou négatif sur les réponses libres | régression de performance ou de format d'appel d'outils | qualité d'édition inconnue ; mémoire 8 à 13 Gio en concurrence avec les LLM | aucun notable | téléchargement de modèles ; doublon possible avec la transcription intégrée d'Open WebUI |
| **Mémoire** | +0,05 Gio (mesuré) | inchangée | 8 à 13 Gio GPU pendant l'édition | < 2 Gio | ~0,5 à 3 Gio selon le modèle |
| **Complexité** | faible : une option par modèle dans `[llm_server]`, redémarrage de fygo-llm | faible : procédure candidate existante (ADR-064) | moyenne : nouveau mode dans `fygo/creative_edit.py` | faible : nouvelle opération `upscale --ia` | moyenne : service isolé ou skill |
| **Méthode de banc** | `scripts/banc-ngram-v010.py` sur instance isolée ; puis jeu 4 de l'Assistant avec et sans (qualité, latence, débit) | `fygo intel candidate --binary …` puis `fygo intel bench --profile complet`, comparé au banc de référence | 10 éditions de référence (objet ajouté, remplacé, retiré) : PSNR hors zone, jugement visuel, temps, mémoire | 5 images : PSNR / SSIM contre Lanczos, temps | taux d'erreur de mots sur un petit corpus synthétique lu, temps réel, mémoire |
| **Retour arrière** | retirer l'option, redémarrer fygo-llm | binaire précédent conservé (lien symbolique) | supprimer le modèle ; le mode est désactivé par défaut | supprimer le modèle | désinstaller le service |
| **Décision demandée** | activer en essai (redémarrage de fygo-llm) | autoriser le téléchargement (~50 Mo) | autoriser ~2,9 Go | autoriser 64 Mo | autoriser, après comparaison avec Open WebUI |

## Recommandation

1. **n-grammes d'abord** : seul gain mesuré ici, sans téléchargement, réversible en une ligne. Avant activation, une mesure
   sur la charge réelle (jeu 4 de l'Assistant, avec et sans) pour vérifier que la latence de bout en bout baisse et que la
   qualité ne bouge pas.
2. **Real-ESRGAN** : 64 Mo, licence BSD, risque nul ; il remplace un agrandissement qui n'en est pas vraiment un.
3. **FLUX.2 klein** : il apporte la seule capacité d'édition qui manque vraiment. À tester quand le GPU est libre, sous le
   contrôle d'admission mémoire existant.
4. et 5. : quand les précédentes sont faites.
