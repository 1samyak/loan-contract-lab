"""Versioned contract JSON in, reproducible schedule JSON out."""
import argparse
import json
import sys
from pathlib import Path
from .schedule import ContractError, schedule

MAX_BYTES = 65536

def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("duplicate JSON key")
        result[key] = value
    return result

def _bad_constant(value):
    raise ContractError("non-finite JSON number")

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", help="JSON file or - for stdin")
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.contract == "-":
            raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        else:
            with Path(args.contract).open("rb") as source:
                raw = source.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ContractError("input exceeds 64 KiB")
        doc = json.loads(raw, object_pairs_hook=_pairs, parse_constant=_bad_constant)
        out = schedule(doc)
    except (OSError, ValueError, RecursionError) as exc:
        print("loan-contract-lab: " + (str(exc) if isinstance(exc, ContractError) else "unreadable or invalid JSON"), file=sys.stderr)
        return 2
    print(json.dumps(out, sort_keys=True, indent=None if args.compact else 2))
    return 0
