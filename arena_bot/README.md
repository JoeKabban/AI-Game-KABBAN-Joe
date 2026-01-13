# Awale Arena Bot

A lightweight, arena-ready bot for the Awale M1 AI Variant game.

## Features

- **Fast**: Pure Python standard library, no external dependencies
- **Low memory**: Minimal RAM footprint
- **Strict output**: Only outputs the chosen move to stdout
- **Debug mode**: Optional stderr logging via `DEBUG=1`

## Protocol

### Input (stdin)
One JSON line with the following fields:

```json
{
  "legal_moves": ["3R", "5B", "15TB"],
  "current_player": 0,
  "scores": [0, 0],
  "board": [...],
  "moves_played": 5
}
```

### Output (stdout)
A single move string, e.g.:
```
15TB
```

### Move Format
- `<hole><color>` where:
  - `hole`: 1-16 (1-indexed hole number)
  - `color`: `R` (Red), `B` (Blue), `TR` (Transparent as Red), `TB` (Transparent as Blue)

## Running Locally

### Basic Test
```bash
echo '{"legal_moves": ["3R", "5B", "15TB"], "current_player": 0, "scores": [0, 0], "board": [4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4], "moves_played": 0}' | python3 main.py
```

### With Debug Output
```bash
DEBUG=1 echo '{"legal_moves": ["3R", "5B"], "current_player": 0, "scores": [0, 0], "board": [4,4,4,4,4,4,4,4,4,4,4,4,4,4,4,4], "moves_played": 0}' | python3 main.py
```

### Using run.sh
```bash
chmod +x run.sh
echo '{"legal_moves": ["3R", "5B"]}' | ./run.sh
```

## Packaging for Arena Submission

### Create a zip archive
```bash
cd arena_bot
zip -r ../my_awale_bot.zip main.py run.sh README.md
```

### Directory structure
```
arena_bot/
├── main.py      # Bot entrypoint
├── run.sh       # Shell wrapper
└── README.md    # This file
```

### Entrypoint
- **Python**: `python3 main.py`
- **Shell**: `./run.sh`

## Strategy

The bot uses a simple heuristic strategy (Option B):

1. **Seed count preference**: Prefers playing from holes with more seeds (can reach further)
2. **Capture potential**: Scores higher for moves that land near holes with 1-2 seeds
3. **Tie-breaking**: Small random factor to avoid predictability

Complexity: O(n) where n = number of legal moves (typically ≤ 64)

### Switching to Random Strategy
To use pure random selection (Option A), edit `main.py` and change:
```python
chosen_move = choose_move_heuristic(legal_moves, board, current_player, scores)
```
to:
```python
chosen_move = choose_move_random(legal_moves)
```

## Performance Tips

1. **No heavy imports**: Only uses `sys`, `json`, `os`, `random` (all standard library)
2. **No warm-up needed**: Fast startup time
3. **Deterministic mode**: Uncomment `random.seed(42)` in `main()` for reproducible behavior
4. **Memory efficient**: No caching, no game tree, O(1) space

## Time Constraints

- Target: < 1 second per move
- Actual: < 10ms typical (dominated by Python startup)

## Error Handling

- Invalid JSON: Logs to stderr, exits with code 1
- Empty input: Outputs nothing (no crash)
- No legal moves: Outputs nothing
- Malformed moves: Falls back to random scoring

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DEBUG`  | `0`     | Set to `1` to enable stderr logging |

## License

Part of the M1 AI Awale Game Programming project.


## We should payy attention when we run a shell .sh file, if this shell dies, the python file should keep running