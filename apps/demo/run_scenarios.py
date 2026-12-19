"""Walk through the blueprint's scenarios against the Acme demo corpus.

    python apps/demo/run_scenarios.py

Equivalent to ``cirrus demo``. For the browser demo run ``cirrus serve`` and
open http://127.0.0.1:8000.
"""

from cirrus.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["demo"]))
