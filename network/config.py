"""Server settings. See CONTRACT.md, sections 2 and 6."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from shared.paths import data_dir


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    operator_key: str = field(repr=False)  # Never printed by accident.
    port: int = 8100
    offer_seconds: int = 10
    task_seconds: int = 60
    no_agent_seconds: int = 30
    online_seconds: int = 5
    message_window_seconds: int = 60

    @property
    def database(self) -> Path:
        return Path(self.data_dir) / "network.db"


def load_settings() -> Settings:
    """Read settings from the environment and <data folder>/.env."""
    folder = data_dir()
    load_dotenv(folder / ".env")
    operator_key = os.environ.get("ATN_OPERATOR_KEY", "").strip()
    if not operator_key:
        raise SystemExit(f"Set ATN_OPERATOR_KEY in {folder / '.env'} first.")
    return Settings(folder, operator_key, port=int(os.environ.get("ATN_PORT", "8100")))
