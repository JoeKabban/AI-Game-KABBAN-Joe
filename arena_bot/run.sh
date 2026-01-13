#!/bin/bash
# Arena runner script for Awale bot
# Usage: echo '{"legal_moves": ["3R", "5B"], ...}' | ./run.sh

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Run the Python bot
# - Uses python3 explicitly
# - Unbuffered output (-u) for immediate response
exec python3 -u "${SCRIPT_DIR}/main.py"