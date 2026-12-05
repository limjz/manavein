"""SessionStart hook (from project-starter): prints docs/NOW.md so Claude resumes from the current state."""

import os
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')  # Windows console defaults to cp1252 and crashes on non-ASCII

root = Path(os.environ.get('CLAUDE_PROJECT_DIR', Path(__file__).resolve().parent.parent))
now = root / 'docs' / 'NOW.md'
if now.exists():
    print('=== docs/NOW.md (current project state; resume from here) ===')
    print(now.read_text(encoding='utf-8'))
