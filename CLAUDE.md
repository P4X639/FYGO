# CLAUDE.md

Les règles du projet sont dans [AGENTS.md](AGENTS.md) ; l'état courant et la marche à
suivre pour reprendre sont dans [HANDOVER.md](HANDOVER.md). Lis les deux avant d'agir.

Particularités de Claude Code sur cette machine :

- Tests : `python3 -m unittest discover -s tests -t .`
- Essai réel avec modèle : `FYGO_ALLOW_UNSANDBOXED_EXEC=1 scripts/with-llm.sh python3 -m fygo eval gpt-oss-20b`
  (la variable n'est légitime que parce que la commande tourne déjà dans le bac à sable).
- Téléchargements : déclarer les hôtes nécessaires (`github.com`, `huggingface.co`, …).
- `git worktree` ne fonctionne pas dans le bac à sable ; Evolution utilise des clones locaux.
- Langue du projet : français pour la documentation et les messages, anglais technique
  admis dans le code.
