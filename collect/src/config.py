"""Load the shared pipeline configuration (collect/config/pipeline.yaml)."""
import os
from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "pipeline.yaml"


@lru_cache(maxsize=1)
def load_config() -> dict:
    """Read pipeline.yaml once and return it as a dict.

    The path can be overridden with the PIPELINE_CONFIG environment variable.
    """
    path = Path(os.environ.get("PIPELINE_CONFIG", DEFAULT_CONFIG_PATH))
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)