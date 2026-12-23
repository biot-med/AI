"""Load and check documents against the JSON Schemas in contracts/ (OB-04: no third-party package).

Supports the part of JSON Schema that the contracts use. An unknown keyword raises, so no rule in a
contract is ever skipped silently.
"""

import json
import re
from functools import lru_cache
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ANNOTATIONS = {"$schema", "$id", "$defs", "title", "description", "examples"}
TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
    "null": type(None),
}


class SchemaError(ValueError):
    """A document does not follow its contract. `problems` lists every place."""

    def __init__(self, name, problems):
        self.problems = problems
        super().__init__(f"{name}: " + "; ".join(problems))


def data_dir(name):
    """contracts/ or blueprints/: inside the installed package, or next to it in a checkout."""
    installed = PACKAGE / name
    return installed if installed.is_dir() else PACKAGE.parent / name


@lru_cache
def load_schema(name):
    return json.loads((data_dir("contracts") / f"{name}.json").read_text(encoding="utf-8"))


def check(name, document):
    """Raise SchemaError unless the document follows contracts/<name>.json."""
    problems = list(_problems(document, load_schema(name), name, ""))
    if problems:
        raise SchemaError(name, problems)
    return document


def _resolve(ref, schema_name):
    file_name, _, pointer = ref.partition("#")
    target_name = file_name.removesuffix(".json") or schema_name
    target = load_schema(target_name)
    for part in pointer.strip("/").split("/"):
        if part:
            target = target[part]
    return target, target_name


def _is(value, type_name):
    if isinstance(value, bool) and type_name in ("integer", "number"):
        return False
    return isinstance(value, TYPES[type_name])


def _problems(value, schema, name, path):
    where = path or "document"
    if "$ref" in schema:
        target, target_name = _resolve(schema["$ref"], name)
        yield from _problems(value, target, target_name, path)
    allowed = schema.get("type")
    if allowed is not None:
        names = [allowed] if isinstance(allowed, str) else allowed
        if not any(_is(value, n) for n in names):
            yield f"{where} must be {' or '.join(names)}"
            return
    for keyword, rule in schema.items():
        if keyword in ANNOTATIONS or keyword in ("$ref", "type"):
            continue
        if keyword not in _KEYWORDS:
            raise NotImplementedError(f"schema keyword {keyword} in {name}")
        yield from _KEYWORDS[keyword](value, rule, schema, name, path)


def _properties(value, rule, schema, name, path):
    if isinstance(value, dict):
        for key, sub in rule.items():
            if key in value:
                yield from _problems(value[key], sub, name, f"{path}.{key}".lstrip("."))


def _additional(value, rule, schema, name, path):
    if not isinstance(value, dict):
        return
    for key in value.keys() - schema.get("properties", {}).keys():
        if rule is False:
            yield f"{path or 'document'} has an unknown field {key}"
        elif isinstance(rule, dict):
            yield from _problems(value[key], rule, name, f"{path}.{key}".lstrip("."))


def _required(value, rule, schema, name, path):
    if isinstance(value, dict):
        yield from (f"{path or 'document'} needs {key}" for key in rule if key not in value)


def _items(value, rule, schema, name, path):
    if isinstance(value, list):
        for index, item in enumerate(value):
            yield from _problems(item, rule, name, f"{path}[{index}]")


def _test(accepts, message):
    def keyword(value, rule, schema, name, path):
        if not accepts(value, rule):
            yield f"{path or 'document'} {message.format(rule)}"

    return keyword


_KEYWORDS = {
    "properties": _properties,
    "additionalProperties": _additional,
    "required": _required,
    "items": _items,
    "enum": _test(lambda v, r: v in r, "must be one of {}"),
    "const": _test(lambda v, r: v == r, "must be {}"),
    "pattern": _test(lambda v, r: not isinstance(v, str) or re.search(r, v), "must match {}"),
    "minLength": _test(lambda v, r: not isinstance(v, str) or len(v) >= r, "is shorter than {}"),
    "maxLength": _test(lambda v, r: not isinstance(v, str) or len(v) <= r, "is longer than {}"),
    "minItems": _test(lambda v, r: not isinstance(v, list) or len(v) >= r, "needs {} or more"),
    "maxItems": _test(lambda v, r: not isinstance(v, list) or len(v) <= r, "allows {} at most"),
    "minimum": _test(lambda v, r: not isinstance(v, (int, float)) or v >= r, "must be {} or more"),
}
