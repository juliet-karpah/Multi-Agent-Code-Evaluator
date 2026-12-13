import os
import sys
from pathlib import Path

# Run the sandbox as a plain subprocess in tests (no Docker). Never do this with
# untrusted model output outside tests.
os.environ.setdefault("SANDBOX_MODE", "local")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
