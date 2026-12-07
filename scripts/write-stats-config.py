"""Write config.json from SUPABASE_URL and SUPABASE_ANON_KEY in the environment or .env."""
import json
import os
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env_path = root / ".env"
if env_path.exists():
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

body = {
    "url": os.environ.get("SUPABASE_URL", ""),
    "key": os.environ.get("SUPABASE_ANON_KEY", ""),
}
(root / "config.json").write_text(json.dumps(body) + "\n")
print("wrote config.json")
