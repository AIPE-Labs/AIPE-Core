"""Offline access to the released Core schemas shipped with the package."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from ._json import load

CURRENT_VERSION = "0.2.0"
SUPPORTED_VERSIONS = ("0.1.0", "0.2.0")
_PACKAGE = Path(__file__).resolve().parent


def schema_base(version: str = CURRENT_VERSION) -> str:
    """URL prefix of the schema ``$id`` values of one release."""
    return f"https://raw.githubusercontent.com/AIPE-Labs/AIPE-Core/v{version}/schemas/"


def schema_dir(version: str = CURRENT_VERSION) -> Path:
    """Directory holding the schema files of one supported release."""
    if version not in SUPPORTED_VERSIONS:
        raise ValueError(f"Unsupported Core schema version {version!r}; supported: {', '.join(SUPPORTED_VERSIONS)}")
    packaged = _PACKAGE / "schemas" / f"v{version}"
    if packaged.is_dir():
        return packaged
    # Source checkout: the current release lives in the repository's schemas/ directory.
    checkout = _PACKAGE.parents[1] / "schemas"
    if version == CURRENT_VERSION and checkout.is_dir():
        return checkout
    raise FileNotFoundError(f"Core {version} schemas are missing from this installation")


def _jsonschema():
    """Import the validator on first use: reading and building typed objects does not need it."""
    try:
        import jsonschema
        import referencing
        import referencing.exceptions
    except ImportError as error:
        raise ImportError(
            "Validating Core documents needs the 'jsonschema' package, which is not installed. "
            'Install it with: pip install "aipe-core[validation]" '
            '(or pip install "jsonschema[format-nongpl]>=4.23,<5"). '
            "Loading documents and using the typed objects works without it."
        ) from error
    return jsonschema, referencing


def load_schemas(directory: Path) -> dict[str, Any]:
    """All schemas of a directory by ``$id``."""
    return {schema["$id"]: schema for schema in map(load, sorted(Path(directory).glob("*.schema.json")))}


def validator_from(directory: Path, name: str):
    """Validator for ``<name>.schema.json`` of a directory. Remote schemas are never downloaded."""
    jsonschema, referencing = _jsonschema()
    Draft202012Validator, FormatChecker = jsonschema.Draft202012Validator, jsonschema.FormatChecker
    Registry, Resource = referencing.Registry, referencing.Resource

    def _offline_only(uri: str):
        raise referencing.exceptions.NoSuchResource(ref=uri)

    schemas = load_schemas(directory)
    for schema in schemas.values():
        Draft202012Validator.check_schema(schema)
    try:
        root = next(schema for uri, schema in schemas.items() if uri.endswith(f"/{name}.schema.json"))
    except StopIteration:
        raise FileNotFoundError(f"{directory} has no {name}.schema.json") from None
    registry = Registry(retrieve=_offline_only).with_resources(
        (uri, Resource.from_contents(schema)) for uri, schema in schemas.items()
    )
    checker = FormatChecker()
    if not {"date-time", "uri", "uri-reference"}.issubset(checker.checkers):
        raise ValueError("Install jsonschema[format-nongpl]: JSON Schema format validators are required")
    return Draft202012Validator(root, registry=registry, format_checker=checker)


@lru_cache(maxsize=None)
def validator(name: str, version: str = CURRENT_VERSION):
    """Validator for a packaged schema, for example ``validator("component-stress")``."""
    return validator_from(schema_dir(version), name)
