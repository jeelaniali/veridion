import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("VERIDION_DB", str(Path(tempfile.mkdtemp(prefix="veridion-test-")) / "test.db"))
os.environ.setdefault("VERIDION_LLM", "off")
os.environ.setdefault("VERIDION_ADMIN_USER", "admin")
os.environ.setdefault("VERIDION_ADMIN_PASSWORD", "test-admin-pass")
