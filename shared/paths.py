"""Where private files live: outside the repo and outside OneDrive."""

import os
from pathlib import Path


def data_dir() -> Path:
    """Return the folder that holds .env, network.db and keys/."""
    custom = os.environ.get("ATN_DATA_DIR")
    return Path(custom) if custom else Path.home() / ".agent-trust-network"
