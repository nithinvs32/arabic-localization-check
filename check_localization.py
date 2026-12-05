import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path


BRACE_FIELDS = re.compile(r"\{\{|\}\}|\{(?:[A-Za-z_][A-Za-z_0-9]*|[0-9]+)\}")
DIRECTION_CONTROLS = "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
UNEXPECTED_INVISIBLES = "\u200b\ufeff"


@dataclass(frozen=True)
class Finding:
    severity: str
    path: str
    code: str
    message: str


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {ascii(key)}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"invalid JSON constant {value}")


def read_catalog(path):
    try:
        value = json.loads(
            path.read_text(encoding="utf-8-sig"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
        if not isinstance(value, dict):
            raise ValueError("expected a JSON object at the root")
        return value
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError(f"{path}: {error}") from error


def pointer(parent, key):
    return f"{parent}/{str(key).replace('~', '~0').replace('/', '~1')}"


def brace_fields(text):
    return Counter(
        match.group() for match in BRACE_FIELDS.finditer(text)
        if match.group() not in ("{{", "}}")
    )


def compare(source, target, path, findings):
    def add(severity, code, message):
        findings.append(Finding(severity, path, code, message))

    # JSON has one number type. Keep booleans distinct from integers.
    if type(source) in (int, float) and type(target) in (int, float):
        return

    if type(source) is not type(target):
        add("error", "type-changed", f"Expected {type(source).__name__}, found {type(target).__name__}.")
        return

    if isinstance(source, (dict, list)):
        if isinstance(source, list):
            source = dict(enumerate(source))
            target = dict(enumerate(target))
        for key in sorted(source.keys() | target.keys()):
            child = pointer(path, key)
            if key not in target:
                findings.append(Finding("error", child, "missing-entry", "Missing from translation."))
            elif key not in source:
                findings.append(Finding("warning", child, "extra-entry", "Absent from source."))
            else:
                compare(source[key], target[key], child, findings)
        return

    if not isinstance(source, str):
        return

    if source.strip() and not target.strip():
        add("error", "blank-translation", "Source text has a blank translation.")

    original_fields = brace_fields(source)
    translated_fields = brace_fields(target)
    for code, fields in (
        ("missing-placeholder", original_fields - translated_fields),
        ("extra-placeholder", translated_fields - original_fields),
    ):
        for field, count in sorted(fields.items()):
            add("error", code, f"{field} ({count} occurrence{'s' if count != 1 else ''}).")

    introduced = Counter(target) - Counter(source)
    for control in DIRECTION_CONTROLS + UNEXPECTED_INVISIBLES:
        if introduced[control]:
            add(
                "warning",
                "direction-control" if control in DIRECTION_CONTROLS else "invisible-character",
                f"U+{ord(control):04X} {unicodedata.name(control)} added "
                f"({introduced[control]}). Check whether it is intentional.",
            )


def main():
    parser = argparse.ArgumentParser(description="Check an Arabic JSON translation against its source.")
    parser.add_argument("source", type=Path, help="Source JSON catalog")
    parser.add_argument("translation", type=Path, help="Translated JSON catalog")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors")
    args = parser.parse_args()

    findings = []
    try:
        compare(read_catalog(args.source), read_catalog(args.translation), "", findings)
    except (ValueError, RecursionError) as error:
        print(f"Input error: {error}", file=sys.stderr)
        return 2

    errors = sum(finding.severity == "error" for finding in findings)
    warnings = len(findings) - errors
    if args.format == "json":
        print(json.dumps({
            "errors": errors,
            "warnings": warnings,
            "findings": [asdict(finding) for finding in findings],
        }, indent=2))
    else:
        for finding in findings:
            print(f"{finding.severity.upper()} {ascii(finding.path)} [{finding.code}] {finding.message}")
        print(f"{errors} error(s), {warnings} warning(s).")
    return int(bool(errors or (args.strict and warnings)))


if __name__ == "__main__":
    sys.exit(main())
