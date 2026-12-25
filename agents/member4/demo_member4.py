"""Member 4 demonstration now exercises the assembled full pipeline."""
import sys
from scripts.team_evaluate import main

if __name__ == "__main__":
    if "--demo" not in sys.argv:
        sys.argv.append("--demo")
    raise SystemExit(main())
