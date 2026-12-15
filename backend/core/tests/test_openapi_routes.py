"""The Core API serves exactly the operations the OpenAPI spec lists (10.3 check_routes)."""

from pathlib import Path
from typing import Any

import yaml

from xlearn_core.main import app

OPENAPI_DIR = Path(__file__).resolve().parents[2] / "openapi"
METHODS = {"get", "post", "put", "patch", "delete"}


def spec_operations() -> set[tuple[str, str, str]]:
    root = yaml.safe_load((OPENAPI_DIR / "openapi.yaml").read_text(encoding="utf-8"))
    ops: set[tuple[str, str, str]] = set()
    for path, item in root["paths"].items():
        ref: str | None = item.get("$ref")
        if ref:
            file, pointer = ref.split("#", 1)
            node: Any = yaml.safe_load((OPENAPI_DIR / file).read_text(encoding="utf-8"))
            for part in pointer.strip("/").split("/"):
                node = node[part]
            item = node
        for method, op in item.items():
            if method in METHODS:
                ops.add((method.upper(), path, op["operationId"]))
    return ops


def app_operations() -> set[tuple[str, str, str]]:
    """From the schema FastAPI generates, i.e. the routes it really serves."""
    ops: set[tuple[str, str, str]] = set()
    for path, item in app.openapi()["paths"].items():
        if path.startswith("/health"):
            continue  # probes for the orchestrator, not part of the public API
        for method, op in item.items():
            if method in METHODS:
                ops.add((method.upper(), path, op.get("operationId", "")))
    return ops


def test_routes_match_spec() -> None:
    assert app_operations() == spec_operations()
