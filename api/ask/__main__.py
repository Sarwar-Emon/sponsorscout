"""Try the AI chat from the terminal (needs GEMINI_API_KEY in .env and the database running):

    python -m api.ask "Which companies in Texas sponsor data analysts?"
"""

import sys

from api import db
from api.ask.service import ask

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Which 5 companies filed the most H-1Bs?"
    try:
        out = ask(question)
        print("\nQ:", out["question"])
        print("\nSQL:\n", out["sql"])
        print("\nANSWER:\n", out["answer"])
        print(f"\nROWS ({out['row_count']}):", out["columns"])
        for row in out["rows"][:10]:
            print("  ", row)
        print("\nTIME (ms):", out.get("timings"))
    finally:
        db.close()   # close database connections cleanly
