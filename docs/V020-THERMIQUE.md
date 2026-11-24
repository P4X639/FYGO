# Températures CPU et GPU sous charge d'évaluation (24/11/2026)

Deux sources, toutes deux mesurées :

- **Surveillance** (`var/surveillance.db`, un échantillon toutes les 5 min, 23/11 18 h → 24/11 7 h) : par période de
  travail.
- **Échantillonnage fin** de 10 min (24/11 10 h 55 → 11 h 05, un point toutes les 2 s) pendant une série GPU réelle
  (validation du jeu n° 9). Script et données : `docs/mesures-v020/thermo.py`, `thermo-24-11.jsonl`.

## Par période (échantillons de 5 min)

| Période | Éch. | CPU médiane / max | GPU médiane / max | Puissance GPU médiane / max | Activité GPU |
|---|---|---|---|---|---|
| Repos (23/11 18 h – 22 h 30) | 49 | 34,4 / 35,8 °C | 33 / 34 °C | 12 / 13 W | 0 % |
| llama-bench (22 h 40 – 22 h 52) | 2 | 61 / 81 °C | 56 / 74 °C | 66 / 115 W | 47–92 % |
| Jeu n° 7 (22 h 52 – 23 h 40) | 9 | 79,2 / 82,8 °C | 82 / 85 °C | 114 / 129 W | 92 % |
| Jeu n° 8 (00 h – 01 h 20) | 14 | 76,8 / 83,0 °C | 77,5 / 86 °C | 107 / 123 W | 94 % |
| Nuit suivante | 60 | 33 / 54 °C | 32 / 38 °C | 12 / 22 W | 0 % |

Le retour au repos est rapide : 40 °C environ 10 min après la fin d'une série.

## Échantillonnage fin (2 s, 286 points en charge)

- **GPU :**
  - médiane 75 °C, maximum **89 °C** ;
  - au-dessus de 85 °C : **20 s au total sur 10 min**, jamais plus de 2 s d'affilée.
- **CPU (Tctl) :**
  - médiane 77 °C, maximum **91 °C** pendant 2 s ;
  - au-dessus de 85 °C : 14 s au total, au plus 8 s d'affilée.
- **Fréquence GPU** (maximum du pilote 2 900 MHz) :

  | Température GPU | Fréquence médiane | Puissance |
  |---|---|---|
  | 70 à 80 °C | 2 888 MHz | 107 W |
  | 80 à 85 °C | 2 686 MHz (−7 %) | 111 W |
  | au-delà de 85 °C | 2 703 MHz (−6 %) | 119 W |

  Moyenne par minute : 2 736 à 2 848 MHz. Aucune chute vers les paliers bas (600 ou 1 128 MHz) en charge.
- **CPU :** fréquence maximale par cœur 5,1 GHz, maintenue tout au long de la série.

## Conclusion

- **Pas de bridage thermique durable observé.** La fréquence GPU diminue de 6 à 7 % au-delà de 80 °C. C'est la gestion
  normale du boost (puissance et température), pas un effondrement.
- Aucun message thermique du noyau n'est visible dans le journal accessible à l'utilisateur. La lecture du journal noyau
  complet demanderait des droits que l'agent n'a pas.
- **Point de vigilance :** le pas de 5 min de la Surveillance lisse les pics (85–86 °C vus, contre 89–91 °C réels). Le
  seuil d'avertissement de 90 °C a été franchi 2 s par le CPU, sans incident.
- **Recommandation :** que le collecteur relève aussi le maximum sur l'intervalle et la fréquence GPU, pour distinguer un
  pic d'une chauffe durable (piste pour une prochaine version, non développée). Le test de charge d'une heure du jalon J6
  (docs/FEUILLE-DE-ROUTE-QUOTIDIEN.md) n'a pas été fait.
- **Non mesuré :** la vitesse des ventilateurs (aucun capteur exposé), et toute charge de plus d'environ 80 min.
