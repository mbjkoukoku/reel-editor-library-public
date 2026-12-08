#!/usr/bin/env python3
"""Prepare Japanese TTS input without modifying the caption/source file."""

import argparse
import json
import re
from pathlib import Path


def prepare_tts_text(text):
    dictionary = Path(__file__).resolve().parents[1] / "references/pronunciation.json"
    rules = json.loads(dictionary.read_text(encoding="utf-8"))["readings"]
    readings = {rule["text"]: rule["reading"] for rule in rules}
    pattern = re.compile("|".join(re.escape(word) for word in sorted(readings, key=len, reverse=True)))
    return pattern.sub(lambda match: readings[match.group(0)], text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Existing display/script text; read only")
    parser.add_argument("--output", type=Path, required=True, help="New TTS-only text file")
    args = parser.parse_args()
    source = args.input.resolve()
    output = args.output.resolve()
    if source == output:
        parser.error("TTS output must be a different file from the display/script input.")
    text = source.read_text(encoding="utf-8")
    prepared = prepare_tts_text(text)
    try:
        with output.open("x", encoding="utf-8", newline="") as stream:
            stream.write(prepared)
    except FileExistsError:
        parser.error("Output already exists; choose a new TTS output filename.")
    print(json.dumps({"input": str(source), "output": str(output), "changed": prepared != text, "audioGenerated": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
