"""Generate TypeScript declarations for Program v1 from the published JSON Schema."""

import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SCHEMA = ROOT / "apps/ser/contracts/program-v1.schema.json"
OUTPUT = ROOT / "apps/spw/src/lib/generated/program-v1.ts"


def schema_types(source: dict) -> str:
    counts = Counter()

    def count(node):
        if isinstance(node, dict):
            if "anyOf" in node and len(node["anyOf"]) > 5:
                counts[json.dumps(node["anyOf"], sort_keys=True)] += 1
            for value in node.values():
                count(value)
        elif isinstance(node, list):
            for value in node:
                count(value)

    count(source)
    repeated = [key for key, amount in counts.items() if amount >= 3]
    aliases = {key: "OperationV1" if "MarkHeading" in key else "ValueV1"
               for key in repeated}

    def convert(node, own_alias=None):
        if "$ref" in node:
            return node["$ref"].split("/")[-1]
        if "const" in node:
            return json.dumps(node["const"], ensure_ascii=False)
        if "enum" in node:
            return " | ".join(json.dumps(item, ensure_ascii=False) for item in node["enum"])
        if "anyOf" in node:
            key = json.dumps(node["anyOf"], sort_keys=True)
            if key in aliases and key != own_alias:
                return aliases[key]
            return " | ".join(dict.fromkeys(convert(item) for item in node["anyOf"]))
        kind = node.get("type")
        if kind == "array":
            return f"Array<{convert(node['items'])}>"
        if kind == "object":
            return object_type(node)
        return {"string": "string", "integer": "number", "number": "number",
                "boolean": "boolean", "null": "null"}.get(kind, "unknown")

    def object_type(node):
        required = set(node.get("required", []))
        fields = [f"  {name}{'' if name in required else '?'}: {convert(field)};"
                  for name, field in node.get("properties", {}).items()]
        return "{\n" + "\n".join(fields) + "\n}"

    lines = ["// Gerado por apps/ser/scripts/generate_program_types.py. Não edite manualmente.", ""]
    for key in sorted(aliases):
        lines.append(f"export type {aliases[key]} = {convert({'anyOf': json.loads(key)}, own_alias=key)};")
    if aliases:
        lines.append("")
    for name, definition in source["$defs"].items():
        lines.append(f"export type {name} = {convert(definition)};")
    lines.extend(("", f"export type ProgramV1 = {convert(source)};", ""))
    return "\n".join(lines)


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(schema_types(json.loads(SCHEMA.read_text(encoding="utf-8"))), encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
