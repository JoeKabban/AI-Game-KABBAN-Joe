# AI Awale (M1 AI Variant)

Ce dépôt contient une implémentation du jeu Awalé (variante M1 IA) + un bot IA.

Le jeu se joue sur **16 trous** (numérotés 1 à 16). Chaque trou contient 3 types de graines :
- `R` = Red
- `B` = Blue
- `T` = Transparent (jouée comme `TR` ou `TB`)

## Organisation du code

- [game.py](game.py) : cœur des règles du jeu (plateau, coups légaux, semis, captures, fin de partie).
	- La classe principale est `AwaleGame`.
	- Les coups sont appliqués via `play_move(hole_idx, color_code)`.
- [main.py](main.py) : mode "console" pour jouer manuellement (saisie au clavier) et afficher l’état du plateau.
- [player.py](player.py) : **le bot IA** (processus externe) destiné à être lancé par l’arbitre Java.
	- Implémente une recherche alpha-bêta (iterative deepening) + table de transposition (Zobrist), etc.
	- Doit répondre en < 3 secondes (sécurité: `TIME_LIMIT = 2.8`).
- [Arbitre.java](Arbitre.java) : arbitre Java qui lance 2 joueurs persistants et gère l’échange de coups.
- [run.bat](run.bat) : wrapper Windows pour lancer le bot avec `python -u` (désactive le buffering, important).

## Format des coups

Un coup est une chaîne `NC` où :
- `N` est le numéro du trou (1 à 16)
- `C` est l’un des codes: `R`, `B`, `TR`, `TB`

Exemples : `3R`, `15TB`, `7TR`.

## Exécution

### 1) Jouer en local (mode console)

Lance une partie interactive (saisie: `3 R`, `15 TB`, etc.) :

- `python main.py`

### 2) Lancer l’arbitre Java avec le bot (player.py)

L’arbitre lance 2 processus Python (un par joueur) et échange les coups via stdin/stdout.

- Compiler : `javac Arbitre.java`
- Exécuter : `java Arbitre`

### 3) Lancer uniquement le bot (Windows)

Le script [run.bat](run.bat) exécute : `python -u player.py`

- `run.bat`

## Notes

- Le dépôt contient aussi le rapport: [RAPPORT.tex](RAPPORT.tex)
- Le dossier [arena_bot/](arena_bot/README.md) contient un bot/runner séparé, avec un protocole JSON (utile pour une "arena").
- [tools/](tools/) contient des scripts utilitaires.
