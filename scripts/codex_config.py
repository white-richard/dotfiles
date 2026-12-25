#!/usr/bin/env python3
"""Merge the shared settings in codex/config.toml into the local Codex config.

Only the keys in the shared file are changed. Edits text because Python 3.9 has no TOML parser.
"""

import os
from pathlib import Path
import re


REPO = Path(__file__).resolve().parents[1]

TOKEN = re.compile(
    r'"""[\s\S]*?"""|' r"'''[\s\S]*?'''|"
    r'"(?:\\.|[^"\\\n])*"|' r"'[^'\n]*'|"
    r"#[^\n]*|[^\"'#\[\]{}\n]+|[\s\S]"
)


def statements(text):
    """Split TOML into (table, key, value, source). Key is None for headers, comments and blanks.

    The sources joined together are the original text.
    """
    result = []
    table, source, code, depth = "", "", "", 0
    for token in TOKEN.findall(text) + [""]:
        source += token
        if not token.startswith("#"):
            code += token
        if token in ("[", "{"):
            depth += 1
        elif token in ("]", "}"):
            depth -= 1
        if token and (token != "\n" or depth):
            continue
        code = code.strip()
        key = value = None
        if code.startswith("["):
            table = re.sub(r"\s", "", code)[1:-1]
        elif code:
            key, value = (part.strip() for part in code.split("=", 1))
            key = key.strip("\"'")
        if source:
            result.append((table, key, value, source))
        source, code, depth = "", "", 0
    return result


def update_config(text, shared):
    wanted = {}
    for table, key, value, _ in statements(shared):
        if key is not None:
            wanted.setdefault(table, {})[key] = value

    if text and not text.endswith("\n"):
        text += "\n"
    local = statements(text)
    for table, key, _, _ in local:
        # "tui.x = 1" or "tui = {...}" would clash with a [tui] table
        if table == "" and key and re.split(r"\s*\.\s*", key)[0] in wanted:
            raise ValueError(f"Expected [{key.split('.')[0].strip()}] to be a table; config left untouched")

    present = {(table, key) for table, key, _, _ in local}
    missing = {
        table: "".join(f"{k} = {v}\n" for k, v in keys.items() if (table, k) not in present)
        for table, keys in wanted.items()
    }
    output = missing.pop("", "")
    for table, key, value, source in local:
        new = wanted.get(table, {}).get(key, value)
        output += source if new == value else f"{key} = {new}\n"
        if key is None and re.match(r"\s*\[(?!\[)", source):
            output += missing.pop(table, "")
    for table, lines in missing.items():
        output += ("\n" if output else "") + f"[{table}]\n{lines}"
    return output


def main():
    shared = (REPO / "codex/config.toml").read_text()
    config = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "config.toml"
    original = config.read_text() if config.exists() else ""
    updated = update_config(original, shared)
    if updated != original:
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(updated)
        print(f"Updated: {config}")


if __name__ == "__main__":
    main()
