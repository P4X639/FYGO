# NEXT_STEPS — mis à jour le 2026-11-16 (directive V1.3 : convergence vers la V0.1)

## Propriétaire
1. Ouvrir http://127.0.0.1:8090/dashboard (architecture, composants, performances) et
   http://127.0.0.1:8090 (missions) : ni l'une ni l'autre n'a été regardée par un humain.
2. Trancher les expériences `discovery-score` et `tools-by-role` (HANDOVER.md) — non promues.
3. Redémarrer la machine un jour et vérifier que tout repart seul (`python3 -m fygo release-check`).
4. Facultatif : réservation de VRAM au BIOS (ADR-019) — non touché.

## Prochain agent
1. `python3 -m fygo release-check` (hors bac à sable) : les dix critères de docs/V0.1.md
   doivent rester verts après tout changement.
2. Ne pas rouvrir de boucle d'optimisation : les sujets reportés sont dans docs/ROADMAP.md,
   section « Après la V0.1 ». En prendre un seul à la fois, une mesure, une décision.
3. Premier sujet conseillé : une passe de nuit de la suite longue à 4 essais par tâche
   (`SUITE=agentic_long scripts/eval-all.sh nuit 4 qwen3.6-35b-a3b gpt-oss-20b`, environ 7 h),
   seule façon de juger les corrections ADR-041 et ADR-042.
4. Petits restes : DOCX réel, PDF numérisé, licences des modèles de Docling ; `--resume` sur
   une vraie interruption ; historique des ressources pour le dashboard.

## Questions ouvertes pour le propriétaire
- Des points d'accès distants (modèles payants) sont-ils souhaités ? Aucun n'est configuré.
- L'image ROCm (6 Go, licence non indiquée) est conservée sans redistribution, comme demandé.
