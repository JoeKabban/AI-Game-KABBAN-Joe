#!/usr/bin/env python3
"""
Advanced Arena Bot for Awale M1 AI Variant.

Uses iterative-deepening alpha-beta search with:
- Transposition Table with Zobrist hashing
- Advanced move ordering (captures, starving threats, mobility reduction)
- Time management with clean cutoffs
- Principal Variation (PV) reordering
- Solid heuristic evaluation

No external dependencies - pure Python stdlib.
"""

import sys
import json
import os
import random
import time

# Debug mode: set DEBUG=1 to enable stderr logging
DEBUG = os.environ.get("DEBUG", "0") == "1"
TIME_LIMIT = 2.8  # Seconds per move (safety margin under 3s timeout)

# Global flag for time cutoff
search_aborted = False

# =============================================================================
# ZOBRIST HASHING
# =============================================================================
# Pre-generate random 64-bit numbers for Zobrist hashing
# Structure: ZOBRIST[hole][seed_type][count] for board
#            ZOBRIST_SCORE[player][score] for scores
#            ZOBRIST_PLAYER for player to move

random.seed(42)  # Fixed seed for reproducibility

# Board: 16 holes × 3 seed types × max ~50 seeds per slot
ZOBRIST_BOARD = [[[random.getrandbits(64) for _ in range(64)] 
                   for _ in range(3)] 
                  for _ in range(16)]

# Scores: 2 players × max 97 score values
ZOBRIST_SCORE = [[random.getrandbits(64) for _ in range(98)] for _ in range(2)]

# Player to move
ZOBRIST_PLAYER = random.getrandbits(64)

random.seed()  # Re-randomize for any other random usage


def compute_zobrist(state):
    """Compute full Zobrist hash for a game state."""
    h = 0
    for hole in range(16):
        for seed_type in range(3):
            count = state.board[hole][seed_type]
            if count > 0:
                h ^= ZOBRIST_BOARD[hole][seed_type][min(count, 63)]
    
    h ^= ZOBRIST_SCORE[0][min(state.scores[0], 97)]
    h ^= ZOBRIST_SCORE[1][min(state.scores[1], 97)]
    
    if state.player == 1:
        h ^= ZOBRIST_PLAYER
    
    return h


# =============================================================================
# TRANSPOSITION TABLE
# =============================================================================
# Entry flags
TT_EXACT = 0      # Exact score
TT_LOWERBOUND = 1 # Score is a lower bound (failed high)
TT_UPPERBOUND = 2 # Score is an upper bound (failed low)

# Transposition table: hash -> (depth, score, flag, best_move)
# Using a dict with size limit
TT_MAX_SIZE = 500000
transposition_table = {}


def tt_lookup(zobrist_hash, depth, alpha, beta):
    """
    Look up position in transposition table.
    Returns (hit, score, best_move) where:
      - hit: True if we can use the cached score
      - score: The cached score (if hit) or None
      - best_move: The best move from this position (for ordering)
    """
    entry = transposition_table.get(zobrist_hash)
    if entry is None:
        return False, None, None
    
    tt_depth, tt_score, tt_flag, tt_best_move = entry
    
    # Only use if searched to at least the same depth
    if tt_depth >= depth:
        if tt_flag == TT_EXACT:
            return True, tt_score, tt_best_move
        elif tt_flag == TT_LOWERBOUND and tt_score >= beta:
            return True, tt_score, tt_best_move
        elif tt_flag == TT_UPPERBOUND and tt_score <= alpha:
            return True, tt_score, tt_best_move
    
    # Can still use the best move for ordering
    return False, None, tt_best_move


def tt_store(zobrist_hash, depth, score, flag, best_move):
    """Store position in transposition table."""
    # Simple replacement scheme: always replace if deeper or same depth
    existing = transposition_table.get(zobrist_hash)
    if existing is None or existing[0] <= depth:
        # Limit table size
        if len(transposition_table) >= TT_MAX_SIZE:
            # Clear half the table (simple approach)
            keys = list(transposition_table.keys())[:TT_MAX_SIZE // 2]
            for k in keys:
                del transposition_table[k]
        
        transposition_table[zobrist_hash] = (depth, score, flag, best_move)


def log(msg):
    if DEBUG:
        print(f"[DEBUG] {msg}", file=sys.stderr)


class GameState:
    """Fast, minimal game state for search."""
    
    __slots__ = ('board', 'scores', 'player')
    
    def __init__(self, board, scores, player):
        self.board = [list(h) for h in board]
        self.scores = list(scores)
        self.player = player
    
    def copy(self):
        return GameState(self.board, self.scores, self.player)
    
    def total_seeds(self):
        return sum(sum(h) for h in self.board)
    
    def get_moves(self):
        """Get legal moves for current player as list of (hole_idx, code)."""
        moves = []
        start = 0 if self.player == 0 else 1
        for i in range(start, 16, 2):
            r, b, t = self.board[i]
            if r > 0:
                moves.append((i, 'R'))
            if b > 0:
                moves.append((i, 'B'))
            if t > 0:
                moves.append((i, 'TR'))
                moves.append((i, 'TB'))
        return moves
    
    def _next_hole(self, idx, origin, opp_only):
        """Find next sowing hole."""
        while True:
            idx = (idx + 1) & 15  # % 16
            if idx == origin:
                continue
            if opp_only and (idx % 2 == self.player % 2):
                continue
            return idx
    
    def apply(self, hole_idx, code):
        """Apply move in-place. Returns captured seeds count."""
        r, b, t = self.board[hole_idx]
        
        if code == 'R':
            self.board[hole_idx][0] = 0
            trans, color, ctype, opp_only = 0, r, 0, False
        elif code == 'B':
            self.board[hole_idx][1] = 0
            trans, color, ctype, opp_only = 0, b, 1, True
        elif code == 'TR':
            self.board[hole_idx][0] = 0
            self.board[hole_idx][2] = 0
            trans, color, ctype, opp_only = t, r, 0, False
        else:  # TB
            self.board[hole_idx][1] = 0
            self.board[hole_idx][2] = 0
            trans, color, ctype, opp_only = t, b, 1, True
        
        # Sow seeds
        pos = hole_idx
        last = hole_idx
        
        for _ in range(trans):
            pos = self._next_hole(pos, hole_idx, opp_only)
            self.board[pos][2] += 1
            last = pos
        
        for _ in range(color):
            pos = self._next_hole(pos, hole_idx, opp_only)
            self.board[pos][ctype] += 1
            last = pos
        
        # Capture chain
        captured = 0
        curr = last
        for _ in range(16):
            total = sum(self.board[curr])
            if 2 <= total <= 3:
                captured += total
                self.scores[self.player] += total
                self.board[curr] = [0, 0, 0]
                curr = (curr - 1) & 15
            else:
                break
        
        # Check starvation
        next_p = 1 - self.player
        next_start = 0 if next_p == 0 else 1
        has_move = any(sum(self.board[i]) > 0 for i in range(next_start, 16, 2))
        
        if not has_move:
            remaining = self.total_seeds()
            self.scores[self.player] += remaining
            self.board = [[0, 0, 0] for _ in range(16)]
        
        self.player = next_p
        return captured
    
    def is_terminal(self):
        if self.scores[0] >= 49 or self.scores[1] >= 49:
            return True
        if self.total_seeds() < 10:
            return True
        return len(self.get_moves()) == 0


def evaluate(state, my_player):
    """
    Strong heuristic evaluation from my_player's perspective.
    Features: score, mobility, starving pressure, capture potential,
    blue control, seed distribution, tempo.
    Optimized to be O(16) - fast enough for deep search.
    """
    opp = 1 - my_player
    my_score, opp_score = state.scores[my_player], state.scores[opp]
    
    # Terminal check - immediate win/loss
    if my_score >= 49:
        return 100000
    if opp_score >= 49:
        return -100000
    
    # === 1. SCORE DIFFERENCE (primary factor) ===
    score_diff = my_score - opp_score
    
    # === 2. BOARD ANALYSIS (single pass O(16)) ===
    my_seeds = 0
    opp_seeds = 0
    my_holes_with_seeds = 0
    opp_holes_with_seeds = 0
    my_empty_holes = 0
    
    # Capture potential: opponent holes with 1,2,3 seeds (capturable)
    opp_capturable_1 = 0  # 1 seed = needs 1 more to capture
    opp_capturable_23 = 0  # 2-3 seeds = direct capture danger
    my_vulnerable = 0  # My holes that are easy capture targets
    
    # Blue-specific: blue seeds in my holes = attacking ammo
    my_blue_ammo = 0
    
    # Distribution quality
    my_max_pile = 0
    
    for i in range(16):
        r, b, t = state.board[i]
        total = r + b + t
        
        if i % 2 == my_player:
            # My hole
            my_seeds += total
            my_blue_ammo += b  # Blue seeds are offensive weapons
            if total > 0:
                my_holes_with_seeds += 1
                my_max_pile = max(my_max_pile, total)
            else:
                my_empty_holes += 1
            if 1 <= total <= 3:
                my_vulnerable += 1
        else:
            # Opponent hole
            opp_seeds += total
            if total > 0:
                opp_holes_with_seeds += 1
            if total == 1:
                opp_capturable_1 += 1
            elif 2 <= total <= 3:
                opp_capturable_23 += 1  # Directly capturable!
    
    # === 3. MOBILITY (cached, avoid expensive recalc) ===
    # Only compute if it's my turn or I need opponent mobility
    my_moves_list = None
    opp_moves_count = 0
    
    if state.player == my_player:
        my_moves_list = state.get_moves()
        my_moves_count = len(my_moves_list)
        # Quick opponent mobility estimate from seed distribution
        opp_moves_count = opp_holes_with_seeds  # Approximation
    else:
        opp_moves_count = len(state.get_moves())
        my_moves_count = my_holes_with_seeds  # Approximation
    
    # === 4. STARVING PRESSURE ===
    starving_bonus = 0
    starving_penalty = 0
    
    # Check if opponent is nearly starved (very few moves)
    if opp_moves_count <= 2:
        starving_bonus = (3 - opp_moves_count) * 15  # Big bonus for starving pressure
    
    # Check if I'm at risk of being starved
    if my_moves_count <= 2:
        starving_penalty = (3 - my_moves_count) * 20  # Bigger penalty for being starved
    
    # === 5. CAPTURE POTENTIAL MAP ===
    # Opponent holes with 2-3 seeds are immediately dangerous
    capture_potential = opp_capturable_23 * 3 + opp_capturable_1 * 1
    
    # === 6. BLUE-SPECIFIC CONTROL ===
    # Blue seeds only go into opponent holes = direct attacking power
    blue_attack_value = my_blue_ammo * 0.8
    
    # === 7. SEED DISTRIBUTION STABILITY ===
    # Penalize having too many empty holes (risk of starving patterns)
    distribution_penalty = 0
    if my_empty_holes >= 6:
        distribution_penalty = (my_empty_holes - 5) * 2
    
    # Penalize over-concentration (too many seeds in one hole = wasted tempo)
    if my_max_pile > 12:
        distribution_penalty += (my_max_pile - 12) * 0.5
    
    # === 8. TEMPO (mobility dominance) ===
    mobility_diff = my_moves_count - opp_moves_count
    tempo_bonus = mobility_diff * 1.5
    
    # === WEIGHTED COMBINATION ===
    eval_score = (
        score_diff * 25.0 +              # Score is king (increased weight)
        (my_seeds - opp_seeds) * 0.5 +   # Seed count advantage
        capture_potential * 4.0 +         # Capture opportunities (doubled!)
        starving_bonus +                  # Starving pressure bonus
        -starving_penalty +               # Starving risk penalty
        blue_attack_value * 1.5 +         # Blue attacking ammo (increased)
        -distribution_penalty +           # Distribution stability
        tempo_bonus * 0.8 +               # Tempo/mobility (reduced)
        my_holes_with_seeds * 0.3         # Board presence (reduced)
    )
    
    return eval_score


# Maximum quiescence depth to prevent explosion
QS_MAX_DEPTH = 2  # Keep shallow for speed


def get_capture_moves(state):
    """
    Get only capture moves for quiescence search.
    Fast: just check if move results in capture, skip starving check.
    Returns list of (move, captured) sorted by capture amount.
    """
    moves = state.get_moves()
    captures = []
    
    for h, c in moves:
        test = state.copy()
        captured = test.apply(h, c)
        if captured > 0:
            captures.append(((h, c), captured))
    
    # Sort by capture amount descending
    captures.sort(key=lambda x: -x[1])
    return captures


def quiescence(state, alpha, beta, maximizing, my_player, deadline, qs_depth=0):
    """
    Quiescence search: extend search through capture moves only.
    Prevents horizon effect by searching captures until quiet.
    Kept fast with shallow depth limit.
    """
    global search_aborted
    
    if time.time() > deadline:
        search_aborted = True
        return evaluate(state, my_player)
    
    # Stand-pat: evaluate current position
    stand_pat = evaluate(state, my_player)
    
    if state.is_terminal():
        return stand_pat
    
    # Depth limit for quiescence - keep shallow
    if qs_depth >= QS_MAX_DEPTH:
        return stand_pat
    
    if maximizing:
        if stand_pat >= beta:
            return beta  # Beta cutoff
        alpha = max(alpha, stand_pat)
    else:
        if stand_pat <= alpha:
            return alpha  # Alpha cutoff
        beta = min(beta, stand_pat)
    
    # Get only capture moves (fast)
    captures = get_capture_moves(state)
    
    if not captures:
        return stand_pat  # Position is quiet
    
    # Delta pruning: skip if capture can't possibly improve alpha
    BIG_DELTA = 60  # Roughly 3 captures worth
    if maximizing:
        if stand_pat + BIG_DELTA < alpha:
            return stand_pat
    else:
        if stand_pat - BIG_DELTA > beta:
            return stand_pat
    
    if maximizing:
        value = stand_pat
        for (h, c), captured in captures:
            if search_aborted:
                break
            child = state.copy()
            child.apply(h, c)
            score = quiescence(child, alpha, beta, False, my_player, deadline, qs_depth + 1)
            value = max(value, score)
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        return value
    else:
        value = stand_pat
        for (h, c), captured in captures:
            if search_aborted:
                break
            child = state.copy()
            child.apply(h, c)
            score = quiescence(child, alpha, beta, True, my_player, deadline, qs_depth + 1)
            value = min(value, score)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value


def alphabeta_pvs(state, depth, alpha, beta, maximizing, my_player, deadline, zobrist_hash=None):
    """
    Principal Variation Search with quiescence, TT, and time cutoff.
    PVS: Search first move with full window, others with null window.
    """
    global search_aborted
    
    # Check time
    if time.time() > deadline:
        search_aborted = True
        return evaluate(state, my_player)
    
    # Compute hash if not provided
    if zobrist_hash is None:
        zobrist_hash = compute_zobrist(state)
    
    # Transposition table lookup
    tt_hit, tt_score, tt_best_move = tt_lookup(zobrist_hash, depth, alpha, beta)
    if tt_hit:
        return tt_score
    
    # At leaf: use quiescence search instead of static eval
    if depth == 0:
        return quiescence(state, alpha, beta, maximizing, my_player, deadline)
    
    if state.is_terminal():
        return evaluate(state, my_player)
    
    moves = state.get_moves()
    if not moves:
        return evaluate(state, my_player)
    
    # Use TT best move for ordering if available
    if tt_best_move and tt_best_move in moves:
        moves.remove(tt_best_move)
        moves.insert(0, tt_best_move)
    
    original_alpha = alpha
    best_move = None
    first_move = True
    
    if maximizing:
        value = float('-inf')
        for h, c in moves:
            if search_aborted:
                break
            child = state.copy()
            child.apply(h, c)
            child_hash = compute_zobrist(child)
            
            if first_move:
                # Search first move with full window
                child_score = alphabeta_pvs(child, depth - 1, alpha, beta, False, my_player, deadline, child_hash)
                first_move = False
            else:
                # PVS: null window search
                child_score = alphabeta_pvs(child, depth - 1, alpha, alpha + 1, False, my_player, deadline, child_hash)
                # Re-search with full window if failed high
                if alpha < child_score < beta and not search_aborted:
                    child_score = alphabeta_pvs(child, depth - 1, alpha, beta, False, my_player, deadline, child_hash)
            
            if child_score > value:
                value = child_score
                best_move = (h, c)
            
            alpha = max(alpha, value)
            if alpha >= beta:
                break  # Beta cutoff
        
        # Store in TT
        if not search_aborted:
            if value <= original_alpha:
                flag = TT_UPPERBOUND
            elif value >= beta:
                flag = TT_LOWERBOUND
            else:
                flag = TT_EXACT
            tt_store(zobrist_hash, depth, value, flag, best_move)
        
        return value
    else:
        value = float('inf')
        for h, c in moves:
            if search_aborted:
                break
            child = state.copy()
            child.apply(h, c)
            child_hash = compute_zobrist(child)
            
            if first_move:
                # Search first move with full window
                child_score = alphabeta_pvs(child, depth - 1, alpha, beta, True, my_player, deadline, child_hash)
                first_move = False
            else:
                # PVS: null window search
                child_score = alphabeta_pvs(child, depth - 1, beta - 1, beta, True, my_player, deadline, child_hash)
                # Re-search with full window if failed low
                if alpha < child_score < beta and not search_aborted:
                    child_score = alphabeta_pvs(child, depth - 1, alpha, beta, True, my_player, deadline, child_hash)
            
            if child_score < value:
                value = child_score
                best_move = (h, c)
            
            beta = min(beta, value)
            if alpha >= beta:
                break  # Alpha cutoff
        
        # Store in TT (for minimizing node)
        if not search_aborted:
            if value <= original_alpha:
                flag = TT_UPPERBOUND
            elif value >= beta:
                flag = TT_LOWERBOUND
            else:
                flag = TT_EXACT
            tt_store(zobrist_hash, depth, value, flag, best_move)
        
        return value


def order_moves(state, moves, pv_move=None):
    """
    Order moves for optimal alpha-beta pruning.
    Fast version: only simulate for capture estimation at root.
    Priority:
      1. PV move from previous iteration (if any)
      2. Moves causing immediate capture (highest capture first)
    """
    if pv_move and pv_move in moves:
        # Just put PV first, rest in original order
        result = [pv_move]
        for m in moves:
            if m != pv_move:
                result.append(m)
        return result
    
    # Score by captures only (fast)
    scored = []
    for h, c in moves:
        test = state.copy()
        captured = test.apply(h, c)
        scored.append((captured, h, c))
    
    # Sort descending by captures
    scored.sort(reverse=True, key=lambda x: x[0])
    return [(h, c) for (_, h, c) in scored]


def order_moves_full(state, moves, pv_move=None):
    """
    Full move ordering for root node only.
    Priority:
      1. PV move from previous iteration (if any)
      2. Moves causing immediate capture (highest capture first)
      3. Moves causing starving (opponent has 0 legal moves) 
      4. Moves reducing opponent mobility (fewer moves = better)
    """
    scored = []
    my_player = state.player
    
    for h, c in moves:
        # Simulate the move
        test = state.copy()
        captured = test.apply(h, c)
        
        # Priority 1: PV move gets highest score
        if pv_move and (h, c) == pv_move:
            score = 1000000
        else:
            score = 0
            
            # Priority 2: Immediate captures
            score += captured * 1000
            
            # Priority 3: Check for starving
            opp_moves = test.get_moves()
            if len(opp_moves) == 0:
                score += 50000
            else:
                # Priority 4: Mobility reduction
                mobility_reduction = max(0, 16 - len(opp_moves))
                score += mobility_reduction * 10
        
        scored.append((score, h, c))
    
    scored.sort(reverse=True, key=lambda x: x[0])
    return [(h, c) for (_, h, c) in scored]


def search(state, time_limit):
    """Iterative deepening with PVS and quiescence."""
    global search_aborted, transposition_table
    
    start = time.time()
    deadline = start + time_limit
    my_player = state.player
    
    # Clear transposition table for fresh search each move
    transposition_table.clear()
    
    moves = state.get_moves()
    if not moves:
        return None
    if len(moves) == 1:
        return moves[0]
    
    # Compute initial hash
    root_hash = compute_zobrist(state)
    
    # Initial move ordering with full analysis (only at root)
    ordered = order_moves_full(state, moves, pv_move=None)
    best_move = ordered[0]
    best_score = float('-inf')
    completed_depth = 0
    
    # Iterative deepening
    for depth in range(1, 50):
        if time.time() > deadline - 0.05:
            break
        
        search_aborted = False
        
        # Check TT for best move ordering from previous depth
        _, _, tt_best = tt_lookup(root_hash, 0, float('-inf'), float('inf'))
        pv_move = tt_best if tt_best else best_move
        
        # Reorder moves with PV from previous iteration (fast reorder)
        ordered = order_moves(state, moves, pv_move=pv_move)
        
        current_best = None
        current_best_score = float('-inf')
        alpha = float('-inf')
        
        # PVS at root level
        first_move = True
        for h, c in ordered:
            if time.time() > deadline - 0.02:
                search_aborted = True
                break
            
            child = state.copy()
            child.apply(h, c)
            child_hash = compute_zobrist(child)
            
            if first_move:
                # Full window for first move
                score = alphabeta_pvs(child, depth - 1, float('-inf'), float('inf'),
                                     False, my_player, deadline, child_hash)
                first_move = False
            else:
                # Null window search
                score = alphabeta_pvs(child, depth - 1, alpha, alpha + 1,
                                     False, my_player, deadline, child_hash)
                # Re-search if failed high
                if score > alpha and not search_aborted:
                    score = alphabeta_pvs(child, depth - 1, float('-inf'), float('inf'),
                                         False, my_player, deadline, child_hash)
            
            if search_aborted:
                break
            
            if score > current_best_score:
                current_best_score = score
                current_best = (h, c)
            
            if score > alpha:
                alpha = score
        
        # Only update best move if we completed this depth
        if not search_aborted and current_best:
            best_move = current_best
            best_score = current_best_score
            completed_depth = depth
            
            # Store root position in TT
            tt_store(root_hash, depth, best_score, TT_EXACT, best_move)
            
            tt_size = len(transposition_table)
            log(f"Depth {depth}: best={best_move[0]+1}{best_move[1]} score={best_score:.1f} TT={tt_size}")
            
            # Early termination if we found a winning move
            if best_score >= 90000:
                log(f"Found winning move at depth {depth}")
                break
    
    elapsed = time.time() - start
    log(f"Search completed: depth={completed_depth}, time={elapsed:.3f}s, TT={len(transposition_table)}")
    
    return best_move


def main():
    try:
        line = sys.stdin.readline()
        if not line.strip():
            sys.exit(1)
        data = json.loads(line)
    except Exception as e:
        log(f"Parse error: {e}")
        sys.exit(1)
    
    legal_moves = data.get("legal_moves", [])
    if not legal_moves:
        log("No legal moves")
        sys.exit(1)
    
    board = data["board"]
    scores = data["scores"]
    player = data["current_player"]
    
    log(f"Player {player}, {len(legal_moves)} moves, scores={scores}")
    
    # Quick path for single move
    if len(legal_moves) == 1:
        print(legal_moves[0])
        return
    
    # Build state and search
    state = GameState(board, scores, player)
    result = search(state, TIME_LIMIT)
    
    if result:
        move_str = f"{result[0] + 1}{result[1]}"
        log(f"Playing: {move_str}")
        print(move_str)
    else:
        # Fallback
        fallback = random.choice(legal_moves)
        log(f"Fallback: {fallback}")
        print(fallback)


if __name__ == "__main__":
    main()
