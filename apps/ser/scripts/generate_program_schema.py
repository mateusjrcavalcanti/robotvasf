"""Publish the SER Program v1 structural contract from its Pydantic model."""

import json
import sys
from pathlib import Path


SER_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SER_DIR / "src"))

from runtime.program import PROGRAM_VERSION, Program  # noqa: E402


def main() -> None:
    output = SER_DIR / "contracts" / f"program-v{PROGRAM_VERSION}.schema.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(Program.model_json_schema(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(output)


if __name__ == "__main__":
    main()
