"""Install FlagStrata product-state tables."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.state import ensure_product_schema


def main() -> int:
    asyncio.run(ensure_product_schema())
    print("product schema installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
