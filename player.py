#!/usr/bin/env python3
"""
External Player for Awale M1 AI Variant
Compatible with Java Arbitre (Arbitre.java)

This player uses iterative-deepening alpha-beta search with:
- Transposition Table with Zobrist hashing
- Principal Variation Search (PVS)
- Quiescence search to avoid horizon effect
- Advanced move ordering
- Time management with clean cutoffs

Protocol:
- Receives JSON state on stdin (single line)
- Outputs exactly ONE move (e.g., "15TB") on stdout, then flushes
- Must respond within 3 seconds

IMPORTANT: Use "python -u player.py" to disable output buffering,
           or ensure sys.stdout.flush() is called after print.
"""

import sys
import json
import random
import time

# ==============================================================================
# CONFIGURATION
# ==============================================================================
TIME_LIMIT = 2.8  # Safety margin under 3-second timeout

# Global flag for time cutoff
search_aborted = False

# ==============================================================================
# ZOBRIST HASHING
# ==============================================================================
random.seed(42)  # Fixed seed for reproducibility

ZOBRIST_BOARD = [[[random.getrandbits(64) for _ in range(64)] 
                   for _ in range(3)] 
                  for _ in range(16)]
ZOBRIST_SCORE = [[random.getrandbits(64) for _ in range(98)] for _ in range(2)]
ZOBRIST_PLAYER = random.getrandbits(64)

random.seed()  # Re-randomize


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


# ==============================================================================
# TRANSPOSITION TABLE
# ==============================================================================
TT_EXACT = 0
TT_LOWERBOUND = 1
TT_UPPERBOUND = 2

TT_MAX_SIZE = 500000
transposition_table = {}


def tt_lookup(zobrist_hash, depth, alpha, beta):
    entry = transposition_table.get(zobrist_hash)
    if entry is None:
        return False, None, None
    
    tt_depth, tt_score, tt_flag, tt_best_move = entry
    
    if tt_depth >= depth:
        if tt_flag == TT_EXACT:
            return True, tt_score, tt_best_move
        elif tt_flag == TT_LOWERBOUND and tt_score >= beta:
            return True, tt_score, tt_best_move
        elif tt_flag == TT_UPPERBOUND and tt_score <= alpha:
            return True, tt_score, tt_best_move
    
    return False, None, tt_best_move


def tt_store(zobrist_hash, depth, score, flag, best_move):
    existing = transposition_table.get(zobrist_hash)
    if existing is None or existing[0] <= depth:
        if len(transposition_table) >= TT_MAX_SIZE:
            keys = list(transposition_table.keys())[:TT_MAX_SIZE // 2]
            for k in keys:
                del transposition_table[k]
        
        transposition_table[zobrist_hash] = (depth, score, flag, best_move)


# ==============================================================================
# GAME STATE
# ==============================================================================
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
            idx = (idx + 1) & 15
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


# ==============================================================================
# EVALUATION FUNCTION
# ==============================================================================
def evaluate(state, my_player):
    """
    Advanced heuristic evaluation from my_player's perspective.
    
    Components:
    1. Score difference - Most important factor
    2. Seed control - Seeds on own side vs opponent
    3. Mobility - Number of available moves
    4. Capture potential - Opponent holes vulnerable to capture
    5. Starving pressure - Nearly starving the opponent
    6. Blue control - Blue seeds as attacking weapons
    7. Distribution stability - Avoid over-concentration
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
    
    opp_capturable_1 = 0
    opp_capturable_23 = 0
    my_vulnerable = 0
    my_blue_ammo = 0
    my_max_pile = 0
    
    for i in range(16):
        r, b, t = state.board[i]
        total = r + b + t
        
        if i % 2 == my_player:
            my_seeds += total
            my_blue_ammo += b
            if total > 0:
                my_holes_with_seeds += 1
                my_max_pile = max(my_max_pile, total)
            else:
                my_empty_holes += 1
            if 1 <= total <= 3:
                my_vulnerable += 1
        else:
            opp_seeds += total
            if total > 0:
                opp_holes_with_seeds += 1
            if total == 1:
                opp_capturable_1 += 1
            elif 2 <= total <= 3:
                opp_capturable_23 += 1
    
    # === 3. MOBILITY ===
    if state.player == my_player:
        my_moves_count = len(state.get_moves())
        opp_moves_count = opp_holes_with_seeds
    else:
        opp_moves_count = len(state.get_moves())
        my_moves_count = my_holes_with_seeds
    
    # === 4. STARVING PRESSURE ===
    starving_bonus = 0
    starving_penalty = 0
    
    if opp_moves_count <= 2:
        starving_bonus = (3 - opp_moves_count) * 15
    
    if my_moves_count <= 2:
        starving_penalty = (3 - my_moves_count) * 20
    
    # === 5. CAPTURE POTENTIAL ===
    capture_potential = opp_capturable_23 * 3 + opp_capturable_1 * 1
    
    # === 6. BLUE CONTROL ===
    blue_attack_value = my_blue_ammo * 0.8
    
    # === 7. DISTRIBUTION STABILITY ===
    distribution_penalty = 0
    if my_empty_holes >= 6:
        distribution_penalty = (my_empty_holes - 5) * 2
    if my_max_pile > 12:
        distribution_penalty += (my_max_pile - 12) * 0.5
    
    # === 8. TEMPO ===
    mobility_diff = my_moves_count - opp_moves_count
    tempo_bonus = mobility_diff * 1.5
    
    # === WEIGHTED COMBINATION ===
    eval_score = (
        score_diff * 25.0 +
        (my_seeds - opp_seeds) * 0.5 +
        capture_potential * 4.0 +
        starving_bonus +
        -starving_penalty +
        blue_attack_value * 1.5 +
        -distribution_penalty +
        tempo_bonus * 0.8 +
        my_holes_with_seeds * 0.3
    )
    
    return eval_score


# ==============================================================================
# QUIESCENCE SEARCH
# ==============================================================================
QS_MAX_DEPTH = 2


def get_capture_moves(state):
    moves = state.get_moves()
    captures = []
    
    for h, c in moves:
        test = state.copy()
        captured = test.apply(h, c)
        if captured > 0:
            captures.append(((h, c), captured))
    
    captures.sort(key=lambda x: -x[1])
    return captures


def quiescence(state, alpha, beta, maximizing, my_player, deadline, qs_depth=0):
    global search_aborted
    
    if time.time() > deadline:
        search_aborted = True
        return evaluate(state, my_player)
    
    stand_pat = evaluate(state, my_player)
    
    if state.is_terminal():
        return stand_pat
    
    if qs_depth >= QS_MAX_DEPTH:
        return stand_pat
    
    if maximizing:
        if stand_pat >= beta:
            return beta
        alpha = max(alpha, stand_pat)
    else:
        if stand_pat <= alpha:
            return alpha
        beta = min(beta, stand_pat)
    
    captures = get_capture_moves(state)
    
    if not captures:
        return stand_pat
    
    BIG_DELTA = 60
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


# ==============================================================================
# ALPHA-BETA WITH PVS
# ==============================================================================
def alphabeta_pvs(state, depth, alpha, beta, maximizing, my_player, deadline, zobrist_hash=None):
    global search_aborted
    
    if time.time() > deadline:
        search_aborted = True
        return evaluate(state, my_player)
    
    if zobrist_hash is None:
        zobrist_hash = compute_zobrist(state)
    
    tt_hit, tt_score, tt_best_move = tt_lookup(zobrist_hash, depth, alpha, beta)
    if tt_hit:
        return tt_score
    
    if depth == 0:
        return quiescence(state, alpha, beta, maximizing, my_player, deadline)
    
    if state.is_terminal():
        return evaluate(state, my_player)
    
    moves = state.get_moves()
    if not moves:
        return evaluate(state, my_player)
    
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
                child_score = alphabeta_pvs(child, depth - 1, alpha, beta, False, my_player, deadline, child_hash)
                first_move = False
            else:
                child_score = alphabeta_pvs(child, depth - 1, alpha, alpha + 1, False, my_player, deadline, child_hash)
                if alpha < child_score < beta and not search_aborted:
                    child_score = alphabeta_pvs(child, depth - 1, alpha, beta, False, my_player, deadline, child_hash)
            
            if child_score > value:
                value = child_score
                best_move = (h, c)
            
            alpha = max(alpha, value)
            if alpha >= beta:
                break
        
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
                child_score = alphabeta_pvs(child, depth - 1, alpha, beta, True, my_player, deadline, child_hash)
                first_move = False
            else:
                child_score = alphabeta_pvs(child, depth - 1, beta - 1, beta, True, my_player, deadline, child_hash)
                if alpha < child_score < beta and not search_aborted:
                    child_score = alphabeta_pvs(child, depth - 1, alpha, beta, True, my_player, deadline, child_hash)
            
            if child_score < value:
                value = child_score
                best_move = (h, c)
            
            beta = min(beta, value)
            if alpha >= beta:
                break
        
        if not search_aborted:
            if value <= original_alpha:
                flag = TT_UPPERBOUND
            elif value >= beta:
                flag = TT_LOWERBOUND
            else:
                flag = TT_EXACT
            tt_store(zobrist_hash, depth, value, flag, best_move)
        
        return value


# ==============================================================================
# MOVE ORDERING
# ==============================================================================
def order_moves(state, moves, pv_move=None):
    if pv_move and pv_move in moves:
        result = [pv_move]
        for m in moves:
            if m != pv_move:
                result.append(m)
        return result
    
    scored = []
    for h, c in moves:
        test = state.copy()
        captured = test.apply(h, c)
        scored.append((captured, h, c))
    
    scored.sort(reverse=True, key=lambda x: x[0])
    return [(h, c) for (_, h, c) in scored]


def order_moves_full(state, moves, pv_move=None):
    scored = []
    my_player = state.player
    
    for h, c in moves:
        test = state.copy()
        captured = test.apply(h, c)
        
        if pv_move and (h, c) == pv_move:
            score = 1000000
        else:
            score = captured * 1000
            
            opp_moves = test.get_moves()
            if len(opp_moves) == 0:
                score += 50000
            else:
                mobility_reduction = max(0, 16 - len(opp_moves))
                score += mobility_reduction * 10
        
        scored.append((score, h, c))
    
    scored.sort(reverse=True, key=lambda x: x[0])
    return [(h, c) for (_, h, c) in scored]


# ==============================================================================
# MAIN SEARCH
# ==============================================================================
def search(state, time_limit):
    global search_aborted, transposition_table
    
    start = time.time()
    deadline = start + time_limit
    my_player = state.player
    
    transposition_table.clear()
    
    moves = state.get_moves()
    if not moves:
        return None
    if len(moves) == 1:
        return moves[0]
    
    root_hash = compute_zobrist(state)
    ordered = order_moves_full(state, moves, pv_move=None)
    best_move = ordered[0]
    best_score = float('-inf')
    completed_depth = 0
    
    for depth in range(1, 50):
        if time.time() > deadline - 0.05:
            break
        
        search_aborted = False
        
        _, _, tt_best = tt_lookup(root_hash, 0, float('-inf'), float('inf'))
        pv_move = tt_best if tt_best else best_move
        
        ordered = order_moves(state, moves, pv_move=pv_move)
        
        current_best = None
        current_best_score = float('-inf')
        alpha = float('-inf')
        
        first_move = True
        for h, c in ordered:
            if time.time() > deadline - 0.02:
                search_aborted = True
                break
            
            child = state.copy()
            child.apply(h, c)
            child_hash = compute_zobrist(child)
            
            if first_move:
                score = alphabeta_pvs(child, depth - 1, float('-inf'), float('inf'),
                                     False, my_player, deadline, child_hash)
                first_move = False
            else:
                score = alphabeta_pvs(child, depth - 1, alpha, alpha + 1,
                                     False, my_player, deadline, child_hash)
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
        
        if not search_aborted and current_best:
            best_move = current_best
            best_score = current_best_score
            completed_depth = depth
            
            tt_store(root_hash, depth, best_score, TT_EXACT, best_move)
            
            if best_score >= 90000:
                break
    
    return best_move


# ==============================================================================
# PROTOCOL HELPERS FOR JAVA ARBITRE
# ==============================================================================
def create_initial_board():
    """Create initial Awale M1 AI board: each hole has [2 red, 2 blue, 2 transparent]."""
    return [[2, 2, 2] for _ in range(16)]


def parse_move(move_str):
    """Parse move string like '15TB' into (hole_idx, code)."""
    move_str = move_str.strip().upper()
    
    # Extract hole number and color code
    if move_str.startswith(('TR', 'TB')):
        return None  # Invalid format
    
    # Find where the number ends
    i = 0
    while i < len(move_str) and move_str[i].isdigit():
        i += 1
    
    if i == 0:
        return None
    
    hole_num = int(move_str[:i])  # 1-16
    code = move_str[i:]  # R, B, TR, TB
    
    if hole_num < 1 or hole_num > 16:
        return None
    if code not in ('R', 'B', 'TR', 'TB'):
        return None
    
    return (hole_num - 1, code)  # Convert to 0-indexed


def format_move(hole_idx, code):
    """Format move tuple into string like '15TB'."""
    return f"{hole_idx + 1}{code}"


# ==============================================================================
# MAIN ENTRY POINT (Compatible with Java Arbitre)
# ==============================================================================
def main():
    """
    Main loop compatible with Arbitre.java protocol:
    - Receives "START" or opponent's move
    - Outputs move in format "NC" (e.g., "15TB")
    - Sends "RESULT last_move score1 score2" when game ends
    """
    # Initialize game state
    board = create_initial_board()
    state = GameState(board, [0, 0], 0)  # Player 0 starts
    my_player = None
    move_count = 0
    
    while True:
        # Read input from arbitre
        try:
            line = sys.stdin.readline()
            if not line:
                break
            line = line.strip()
        except Exception:
            break
        
        # Determine if we're player 0 or 1
        if line == "START":
            my_player = 0  # We play first (player 0)
            # Don't apply any move, just continue to make our move
        else:
            if my_player is None:
                my_player = 1  # We received opponent's move, so we're player 1

            # Parse and apply opponent's move
            parsed = parse_move(line)
            if parsed:
                hole_idx, code = parsed
                state.apply(hole_idx, code)
                move_count += 1

        # Check for game end conditions
        if state.is_terminal() or move_count >= 400:
            # Game over - find result
            if state.scores[0] >= 49 or state.scores[1] >= 49 or state.total_seeds() < 10:
                # Make a dummy move for RESULT message
                moves = state.get_moves()
                if moves:
                    last_move = format_move(moves[0][0], moves[0][1])
                else:
                    last_move = "1R"
                print(f"RESULT {last_move} {state.scores[0]} {state.scores[1]}")
            else:
                print(f"RESULT LIMIT {state.scores[0]} {state.scores[1]}")
            sys.stdout.flush()
            break
        
        # Get our legal moves
        moves = state.get_moves()
        
        if not moves:
            # No moves available - game should end
            print(f"RESULT 1R {state.scores[0]} {state.scores[1]}")
            sys.stdout.flush()
            break
        
        # Search for best move
        if len(moves) == 1:
            best_move = moves[0]
        else:
            best_move = search(state, TIME_LIMIT)
            if not best_move:
                best_move = random.choice(moves)
        
        # Apply our move to internal state
        hole_idx, code = best_move
        state.apply(hole_idx, code)
        move_count += 1
        
        # Output move
        move_str = format_move(hole_idx, code)
        
        # Check if game ended after our move
        if state.is_terminal():
            print(f"RESULT {move_str} {state.scores[0]} {state.scores[1]}")
        else:
            print(move_str)
        
        sys.stdout.flush()


if __name__ == "__main__":
    main()
