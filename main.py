from game import AwaleGame

def main():
    game = AwaleGame()
    
    print("Welcome to Awale (M1 AI Variant)!")
    print("Commands: '1 R' (Hole 1, Red), '15 TB' (Hole 15, Transparent as Blue)")
    print("Player 1 (P1): Odd holes (1, 3, 5...)")
    print("Player 2 (P2): Even holes (2, 4, 6...)")
    
    while True:
        game.display_board()
        
        is_over, message = game.is_game_over()
        if is_over:
            print(f"GAME OVER: {message}")
            break
            
        player_name = "Player 1" if game.current_player == 0 else "Player 2"
        user_input = input(f"[{player_name}] Enter your move (e.g., 3 R): ").strip().upper()
        
        if user_input == "EXIT":
            break
            
        try:
            parts = user_input.split()
            
            # Parse input: support "15 TB", "15 TR", "15 T B", "15 T R"
            if len(parts) == 2:
                hole_num = int(parts[0])
                color = parts[1]
            elif len(parts) == 3 and parts[1] == 'T':
                # Merge "T" + "B"/"R" into "TB"/"TR"
                hole_num = int(parts[0])
                color = 'T' + parts[2]
            else:
                print("Invalid format. Use 'NUMBER COLOR' (e.g., 1 R, 15 TB, or 15 T B)")
                continue
            
            # Validate color code
            if color not in ('R', 'B', 'TR', 'TB'):
                print(f"Invalid color '{color}'. Must be one of: R, B, TR, TB")
                continue
            
            # Convert 1-16 (User) to 0-15 (Internal)
            hole_idx = hole_num - 1
            
            success, msg = game.play_move(hole_idx, color)
            if success:
                print(f"Move played: {msg}")
            else:
                print(f"Error: {msg}")
                
        except ValueError:
            print("Error: Hole number must be an integer.")
        except Exception as e:
            print(f"Unexpected error: {e}")

if __name__ == "__main__":
    main()