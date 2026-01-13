class AwaleGame:
    def __init__(self):
        # Board: 16 holes (indices 0-15), each containing [Red, Blue, Transparent] seeds.
        # UI holes 1-16 map to internal indices 0-15.
        # Player 0 owns even indices (0, 2, 4...) which correspond to UI odd holes (1, 3, 5...).
        # Player 1 owns odd indices (1, 3, 5...) which correspond to UI even holes (2, 4, 6...).
        
        self.board = [[2, 2, 2] for _ in range(16)] # [R, B, T]
        self.scores = [0, 0] # Player 0, Player 1
        self.current_player = 0 # 0 starts
        self.moves_played = 0 # Track number of moves
        self.history = [] # To store moves if needed
        self.winner = None
        
        # Configurable end rules
        self.SEED_STOP_THRESHOLD = 10  # Game ends if seeds on board < this
        self.MAX_MOVES = 400  # Game ends after this many moves (set to None to disable)

    def display_board(self):
        print("\n" + "="*40)
        max_moves_display = str(self.MAX_MOVES) if self.MAX_MOVES is not None else "∞"
        print(f"Turn: {self.moves_played + 1}/{max_moves_display}")
        print(f"Score Player 1 (Odd): {self.scores[0]}")
        print(f"Score Player 2 (Even): {self.scores[1]}")
        print("-" * 40)
        
        # Print holes linearly 1-16 for clarity
        for i in range(16):
            owner = "P1" if i % 2 == 0 else "P2"
            r, b, t = self.board[i]
            print(f"Hole {i+1:2} ({owner}): {r}R {b}B {t}T")
        print("="*40 + "\n")

    def total_seeds_on_board(self):
        """Returns the total number of seeds remaining on the board."""
        return sum(sum(hole) for hole in self.board)

    def hole_owner(self, hole_idx: int) -> int:
        """Returns the owner (0 or 1) of a hole by its index."""
        return hole_idx % 2

    def owns_hole(self, player: int, hole_idx: int) -> bool:
        """Returns True if the player owns the hole at hole_idx."""
        return self.hole_owner(hole_idx) == player

    def get_valid_moves_for_player(self, player: int):
        """Returns a list of valid moves for a specific player (0 or 1).
        
        Returns moves as (hole_idx, code) with codes 'R', 'B', 'TR', 'TB'.
        - 'R' only if red count > 0 in that hole
        - 'B' only if blue count > 0
        - 'TR'/'TB' only if transparent count > 0
        """
        moves = []
        # Player 0 owns even indices, Player 1 owns odd indices
        start_idx = 0 if player == 0 else 1
        
        for i in range(start_idx, 16, 2):
            r, b, t = self.board[i]
            if r > 0: moves.append((i, 'R'))
            if b > 0: moves.append((i, 'B'))
            if t > 0:
                moves.append((i, 'TR'))  # Transparent as Red
                moves.append((i, 'TB'))  # Transparent as Blue
        return moves

    def get_valid_moves(self):
        """Returns a list of valid moves for the current player."""
        return self.get_valid_moves_for_player(self.current_player)

    def _next_sow_hole(self, current_idx: int, origin_idx: int, opponent_only: bool) -> int:
        """Finds the next valid hole for sowing, moving clockwise.
        
        Skips the origin hole. If opponent_only is True, skips own holes.
        """
        while True:
            current_idx = (current_idx + 1) % 16
            if current_idx == origin_idx:
                continue  # Skip origin hole
            if opponent_only and self.owns_hole(self.current_player, current_idx):
                continue  # Skip own holes in opponent-only mode
            return current_idx

    def _sow_seeds(self, start_idx: int, origin_idx: int, count: int, 
                   seed_type: int, opponent_only: bool) -> int:
        """Sows 'count' seeds of 'seed_type' starting from start_idx.
        
        seed_type: 0=Red, 1=Blue, 2=Transparent
        Returns the last hole index where a seed was dropped.
        """
        current_idx = start_idx
        last_idx = start_idx
        for _ in range(count):
            current_idx = self._next_sow_hole(current_idx, origin_idx, opponent_only)
            self.board[current_idx][seed_type] += 1
            last_idx = current_idx
        return last_idx

    def play_move(self, hole_idx, color_code):
        """
        hole_idx: 0-15
        color_code: 'R', 'B', 'TR', 'TB'
        """
        # Validation
        if hole_idx < 0 or hole_idx > 15:
            return False, "Invalid hole number."
        
        # Check ownership
        if not self.owns_hole(self.current_player, hole_idx):
            return False, "That hole does not belong to you."

        r, b, t = self.board[hole_idx]
        
        # Determine what seeds we pick up and sowing mode
        if color_code == 'R':
            if r == 0: return False, "No Red seeds in this hole."
            self.board[hole_idx][0] = 0
            transparent_count, color_count, color_type = 0, r, 0  # 0 = Red index
            opponent_only = False
            
        elif color_code == 'B':
            if b == 0: return False, "No Blue seeds in this hole."
            self.board[hole_idx][1] = 0
            transparent_count, color_count, color_type = 0, b, 1  # 1 = Blue index
            opponent_only = True
            
        elif color_code == 'TR':
            if t == 0: return False, "No Transparent seeds in this hole."
            self.board[hole_idx][2] = 0
            self.board[hole_idx][0] = 0
            transparent_count, color_count, color_type = t, r, 0
            opponent_only = False
            
        elif color_code == 'TB':
            if t == 0: return False, "No Transparent seeds in this hole."
            self.board[hole_idx][2] = 0
            self.board[hole_idx][1] = 0
            transparent_count, color_count, color_type = t, b, 1
            opponent_only = True
            
        else:
            return False, "Invalid color code."

        total_seeds = transparent_count + color_count
        if total_seeds == 0:
            return False, "No seeds to sow."

        # --- SOWING PROCESS ---
        current_idx = hole_idx
        last_sown_idx = hole_idx
        
    # Sow transparent seeds first, using the same opponent_only mode as the chosen color (TR vs TB).
        if transparent_count > 0:
            last_sown_idx = self._sow_seeds(current_idx, hole_idx, transparent_count, 2, opponent_only)
            current_idx = last_sown_idx
        
        # Sow color seeds (R or B) with appropriate mode
        if color_count > 0:
            last_sown_idx = self._sow_seeds(current_idx, hole_idx, color_count, color_type, opponent_only)

        # --- CAPTURE PROCESS ---
        # Check capture starting from last_sown_idx and moving backwards
        captured = self._check_capture(last_sown_idx)
        
        # Record move to history using UI hole number (1-16)
        ui_hole = hole_idx + 1
        self.history.append(f"{ui_hole}{color_code}")
        
        # --- STARVING CHECK ---
        # Check if the NEXT player has at least one legal move
        next_player = 1 - self.current_player
        next_player_moves = self.get_valid_moves_for_player(next_player)
        
        if len(next_player_moves) == 0:
            # Next player is starving: current player captures all remaining seeds
            remaining_seeds = self.total_seeds_on_board()
            self.scores[self.current_player] += remaining_seeds
            # Empty the board
            self.board = [[0, 0, 0] for _ in range(16)]
            # Determine winner using helper
            self.winner = self._compute_winner_message("starving: captured all remaining seeds")
            self.moves_played += 1
            return True, f"Move successful. {self.winner}"
        
        # Switch player
        self.current_player = 1 - self.current_player
        self.moves_played += 1
        return True, "Move successful."

    def _check_capture(self, start_idx) -> int:
        """Captures consecutive holes backwards from start_idx where total seeds is 2 or 3.
        
        Returns the total number of seeds captured.
        """
        curr = start_idx
        captured_total = 0
        
        # Loop backwards, checking at most 16 holes
        for _ in range(16):
            r, b, t = self.board[curr]
            total = r + b + t
            
            if 2 <= total <= 3:
                # Capture!
                self.scores[self.current_player] += total
                self.board[curr] = [0, 0, 0]  # Empty the hole
                captured_total += total
                
                # Move to previous hole
                curr = (curr - 1) % 16
            else:
                # Chain broken
                break
        
        return captured_total

    def _compute_winner_message(self, reason: str) -> str:
        """Compares scores and returns the winner/draw message with the given reason."""
        if self.scores[0] > self.scores[1]:
            return f"Player 1 Wins ({reason})!"
        elif self.scores[1] > self.scores[0]:
            return f"Player 2 Wins ({reason})!"
        else:
            return f"Draw ({reason})!"
                
    def is_game_over(self):
        # 0. Check if winner already determined (stable, not recomputed)
        if self.winner is not None:
            return True, self.winner
        
        # 1. 49 or more seeds
        if self.scores[0] >= 49:
            self.winner = "Player 1 Wins (49+ seeds)!"
            return True, self.winner
        if self.scores[1] >= 49:
            self.winner = "Player 2 Wins (49+ seeds)!"
            return True, self.winner
        
        # 2. Less than SEED_STOP_THRESHOLD seeds remaining on board
        total_on_board = self.total_seeds_on_board()
        if total_on_board < self.SEED_STOP_THRESHOLD:
            self.winner = self._compute_winner_message(f"Board < {self.SEED_STOP_THRESHOLD}")
            return True, self.winner
            
        # 3. MAX_MOVES limit (if enabled)
        if self.MAX_MOVES is not None and self.moves_played >= self.MAX_MOVES:
            self.winner = self._compute_winner_message(f"{self.MAX_MOVES} moves limit")
            return True, self.winner

        return False, None
