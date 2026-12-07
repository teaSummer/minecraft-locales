"""Minecraft: Bedrock Edition Language File Merger.

This script merges multiple language JSON files from different resource packs
into consolidated files.
"""

import logging
from collections.abc import Sequence
from pathlib import Path

import orjson

logger = logging.getLogger(__name__)


MERGE_ORDER: Sequence[str] = (
    "vanilla",
    "vanilla_*",
    "previewapp",
    "beta",
    "experimental_*",
    "oreui",
    "editor",
    "persona",
    "chemistry",
    "education",
    "education_*",
)


def merge_lang_files(file_list: list[Path]) -> dict:
    """Merge multiple language JSON files into a single dictionary.

    Args:
        file_list (list[Path]): List of file paths to merge

    Returns:
        dict: Dictionary with merged language data, sorted by keys.
        First occurrence of each key wins in case of duplicates.
    """
    merged = {}

    for file_path in file_list:
        if not file_path.exists():
            continue
        try:
            data = orjson.loads(file_path.read_bytes())
            merged.update({k: v for k, v in data.items() if k not in merged})
        except (FileNotFoundError, PermissionError):
            logger.exception(f"Failed to read {file_path}.")

    return dict(sorted(merged.items()))


def get_ordered_subdirs(base_dir: Path) -> list[str]:
    """Get subdirectories in the specified merge order.

    Args:
        base_dir (Path): Base directory to scan for subdirectories

    Returns:
        list[str]: List of directory names ordered according to MERGE_ORDER configuration.
        Wildcard patterns (e.g., experimental_*) are supported.
    """
    if not base_dir.exists():
        return []

    all_dirs = tuple(sorted(d.name for d in base_dir.iterdir() if d.is_dir()))

    ordered: list[str] = []

    for pattern in MERGE_ORDER:
        if "*" in pattern:
            prefix = pattern.replace("*", "")
            matched = tuple(sorted(d for d in all_dirs if d.startswith(prefix)))
            ordered.extend(matched)
        else:
            if pattern in all_dirs:
                ordered.append(pattern)

    remaining = tuple(d for d in all_dirs if d not in ordered)
    ordered.extend(remaining)
    print(f"{all_dirs = }\n{ordered = }")

    return ordered


def main() -> None:
    """Merge the extracted Bedrock locale files into a fresh output directory."""
    script_dir = Path(__file__).parent
    base_dir = script_dir.parent.parent
    output_dir = base_dir / "bedrock" / "merged"
    src_dir = base_dir / "bedrock" / "extracted"

    if not src_dir.is_dir():
        raise FileNotFoundError(f"Source directory does not exist: {src_dir}")

    ordered_subdirs = get_ordered_subdirs(src_dir)
    if not ordered_subdirs:
        raise RuntimeError(f"No valid resource-pack directories found in {src_dir}")

    lang_files = sorted(
        {
            file_path.name
            for subdir in ordered_subdirs
            for file_path in (src_dir / subdir).glob("*.json")
        }
    )
    if not lang_files:
        raise RuntimeError(f"No language JSON files found in {src_dir}")

    staging_dir = output_dir.with_name(f".{output_dir.name}.tmp")
    backup_dir = output_dir.with_name(f".{output_dir.name}.bak")
    import shutil

    shutil.rmtree(staging_dir, ignore_errors=True)
    staging_dir.mkdir(parents=True, exist_ok=True)
    try:
        for lang_file in lang_files:
            file_list = [
                src_dir / subdir / lang_file
                for subdir in ordered_subdirs
                if (src_dir / subdir / lang_file).is_file()
            ]
            if not file_list:
                continue

            merged_data = merge_lang_files(file_list)
            output_file = staging_dir / lang_file
            output_file.write_bytes(
                orjson.dumps(
                    merged_data, option=orjson.OPT_INDENT_2 | orjson.OPT_SORT_KEYS
                )
            )
            print(f"Merged {len(file_list)} files to {output_file}:")
            for file_path in file_list:
                print(f"  {file_path}")
            print(f"Total keys: {len(merged_data)}")

        if not any(staging_dir.glob("*.json")):
            raise RuntimeError("Merging completed without producing any locale files.")

        shutil.rmtree(backup_dir, ignore_errors=True)
        if output_dir.exists():
            output_dir.replace(backup_dir)
        try:
            staging_dir.replace(output_dir)
        except BaseException:
            if backup_dir.exists() and not output_dir.exists():
                backup_dir.replace(output_dir)
            raise
        shutil.rmtree(backup_dir, ignore_errors=True)
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)

    print(f"\nAll Bedrock Edition language files merged! Output: {output_dir}")
    print("=" * 60)


if __name__ == "__main__":
    main()
