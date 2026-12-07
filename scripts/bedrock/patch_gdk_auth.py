"""Patch the checked-out Bedrock metadata fetcher to use this repository's token names.

The upstream script is checked out at workflow runtime. This patch deliberately
requires the old upstream markers and rewrites them to the new, exclusive names;
it does not read legacy environment variables or token files.
"""

from __future__ import annotations

from pathlib import Path

TARGET = Path("meta-database/scripts/gdk.py")

REPLACEMENTS = (
    (
        'TOKENS_FILE = Path("tokens.json")',
        'MINECRAFT_TOKEN_FILE = Path("tools/.secrets/minecraft_token.json")',
    ),
    ("TOKENS_FILE", "MINECRAFT_TOKEN_FILE"),
    ('os.getenv("TOKENS")', 'os.getenv("MINECRAFT_TOKEN")'),
    ("TOKENS_OUT_FILE", "MINECRAFT_TOKEN_OUT_FILE"),
    ("TOKENS env variable", "MINECRAFT_TOKEN environment variable"),
)


def main() -> None:
    if not TARGET.is_file():
        raise FileNotFoundError(f"Bedrock metadata fetcher not found: {TARGET}")

    source = TARGET.read_text(encoding="utf-8")
    if 'os.getenv("MINECRAFT_TOKEN")' in source:
        raise RuntimeError(
            f"{TARGET} already uses MINECRAFT_TOKEN; refusing an implicit compatibility path."
        )

    for old, new in REPLACEMENTS:
        if old not in source:
            raise RuntimeError(
                f"Expected upstream token marker not found in {TARGET}: {old!r}"
            )
        source = source.replace(old, new)

    TARGET.write_text(source, encoding="utf-8", newline="\n")
    print(
        f"Patched {TARGET} to use MINECRAFT_TOKEN and tools/.secrets/minecraft_token.json."
    )


if __name__ == "__main__":
    main()
