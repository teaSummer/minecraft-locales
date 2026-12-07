"""Download and extract locales from Minecraft spin-off Steam depots."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Reuse the Bedrock extractor's .lang -> .lang + .json implementation.
from scripts.bedrock.extract import save_lang_and_json

GAME_CONFIG: dict[str, dict[str, Any]] = {
    "dungeons": {
        "app_id": 1672970,
        "depot_id": 1672971,
        # The executable is downloaded alongside game PAKs so UEExtractor can
        # identify the exact engine version instead of assuming one.
        "engine": None,
        "pattern": r"regex:^(Dungeons/Content/Paks/.*\.pak|Dungeons/Binaries/Win64/Dungeons-Win64-Shipping\.exe)$",
        "aes_env": "DUNGEONS_AES_KEY",
        "kind": "unreal",
    },
    "dungeons-ii": {
        "app_id": 1912410,
        "depot_id": 1912411,
        "engine": "UE5_6",
        "pattern": r"regex:.*\.(locres|pak|utoc|ucas)$",
        "aes_env": "DUNGEONS_II_AES_KEY",
        "kind": "unreal",
    },
    "legends": {
        "app_id": 1928870,
        "depot_id": 1928871,
        "engine": None,
        "pattern": r"regex:.*\.lang$",
        "aes_env": None,
        "kind": "lang",
    },
}


def load_manifest_catalog(path: Path) -> dict[str, list[dict[str, str]]]:
    return json.loads(path.read_text(encoding="utf-8"))["games"]


def selected_manifests(
    game: str,
    catalog: dict[str, list[dict[str, str]]],
    limit: int,
    custom_ids: list[str] | None,
) -> list[dict[str, str | None]]:
    if custom_ids:
        manifests: list[dict[str, str | None]] = [
            {"id": manifest_id, "date": None} for manifest_id in custom_ids
        ]
    else:
        manifests = [
            {"id": item["id"], "date": item.get("date")}
            for item in catalog.get(game, [])
        ]
    # Explicit manifest IDs are an exact selection: never truncate them
    # with the default --limit value from the workflow.
    if custom_ids:
        return manifests

    manifests.sort(key=lambda item: item.get("date") or "", reverse=True)
    return manifests[:limit] if limit > 0 else manifests


def tool_prefix(path: Path) -> list[str]:
    return ["dotnet", str(path)] if path.suffix.lower() == ".dll" else [str(path)]


def run_download(
    game: str,
    manifests: list[dict[str, str | None]],
    cache_dir: Path,
    steam_tool: Path,
) -> None:
    config = GAME_CONFIG[game]
    username = os.getenv("STEAM_USERNAME")
    refresh_token = os.getenv("STEAM_TOKEN")
    if not username or not refresh_token:
        token_file = ROOT / "tools" / ".secrets" / "steam_token.json"
        if token_file.is_file():
            credentials = json.loads(token_file.read_text(encoding="utf-8"))
            username = username or credentials.get("STEAM_USERNAME")
            refresh_token = refresh_token or credentials.get("STEAM_TOKEN")
    if not username or not refresh_token:
        raise RuntimeError(
            "STEAM_USERNAME and STEAM_TOKEN must be configured in the environment "
            "or saved by tools/steam_login.py to tools/.secrets/steam_token.json."
        )

    targets = [f"{config['depot_id']}:{item['id']}" for item in manifests]
    command = tool_prefix(steam_tool) + [
        "get",
        str(config["app_id"]),
        *targets,
        "--output",
        str(cache_dir),
        "--username",
        username,
        "--",
        str(config["pattern"]),
    ]
    print(
        f"Downloading {game}: {len(targets)} manifest(s), matching {config['pattern']}"
    )
    # The refresh token is loaded by SteamFileDownloader from its local account store.
    # Do not print authentication data or the generated command.
    subprocess.run(command, cwd=ROOT, check=True)


def find_manifest_dir(cache_dir: Path, depot_id: int, manifest_id: str) -> Path:
    expected = cache_dir / str(depot_id) / manifest_id
    if expected.is_dir():
        return expected
    matches = [path for path in cache_dir.rglob(manifest_id) if path.is_dir()]
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Manifest folder not found: {expected}")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_legends_locales(source_dir: Path, output_dir: Path) -> list[dict[str, str]]:
    language_files = sorted(source_dir.rglob("*.lang"))
    if not language_files:
        raise RuntimeError(f"No .lang files found in {source_dir}")

    results = []
    for source in language_files:
        relative = source.relative_to(source_dir)
        destination = output_dir / relative
        content = source.read_text(encoding="utf-8-sig", errors="replace")
        save_lang_and_json(content, destination)
        results.append(
            {
                "path": relative.as_posix(),
                "json_path": destination.with_suffix(".json")
                .relative_to(output_dir)
                .as_posix(),
                "sha256": sha256_file(source),
            }
        )
    return results


def run_ue_extractor(
    source_dir: Path,
    extraction_dir: Path,
    ue_extractor: Path,
    engine: str | None,
    aes_key: str | None,
) -> None:
    extraction_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(ue_extractor),
        str(source_dir),
        str(extraction_dir) + os.sep,
        "--path=Localization",
        "--extract-locres",
        "--auto-exit",
    ]
    if engine:
        command.append(f"-v={engine}")
    if aes_key:
        command.append(f"--aes={aes_key}")
    print(f"Extracting Unreal localization resources with {engine}...")
    subprocess.run(command, cwd=ROOT, check=True)


def locres_to_json(path: Path) -> dict[str, Any]:
    try:
        from pylocres import LocresFile
    except ImportError as error:
        raise RuntimeError(
            "PyLocres is required. Install it with: uv pip install pylocres==0.2"
        ) from error

    locres = LocresFile()
    locres.read(str(path))
    namespaces = []
    entry_count = 0
    for namespace in locres:
        entries = [
            {
                "key": entry.key,
                "translation": entry.translation,
                "hash": entry.hash,
            }
            for entry in namespace
        ]
        entry_count += len(entries)
        namespaces.append({"name": namespace.name, "entries": entries})

    return {
        "format": "Unreal Engine Locres",
        "version": str(locres.version),
        "entry_count": entry_count,
        "namespaces": namespaces,
    }


def write_unreal_locales(
    game: str,
    source_dir: Path,
    output_dir: Path,
    cache_dir: Path,
    ue_extractor: Path | None,
) -> list[dict[str, str | int]]:
    config = GAME_CONFIG[game]
    loose_locres = sorted(source_dir.rglob("*.locres"))
    packages = [
        path
        for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in {".pak", ".utoc", ".ucas"}
    ]

    extracted_locres: list[Path] = []
    extraction_dir: Path | None = None
    if packages:
        if ue_extractor is None:
            if not loose_locres:
                raise RuntimeError(
                    f"{game} has Unreal containers but --ueextractor was not provided."
                )
            print(
                f"Warning: UEExtractor not set; processing only {len(loose_locres)} "
                "loose .locres file(s), not the packaged resources."
            )
        else:
            extraction_dir = cache_dir / f"{game}-{source_dir.name}-locres"
            # UEExtractor does not guarantee that its output directory is cleared.
            # Remove stale files so a retry cannot mix different manifest contents.
            shutil.rmtree(extraction_dir, ignore_errors=True)
            aes_key = os.getenv(str(config["aes_env"])) if config["aes_env"] else None
            run_ue_extractor(
                source_dir,
                extraction_dir,
                ue_extractor,
                config["engine"],
                aes_key,
            )
            extracted_locres = sorted(extraction_dir.rglob("*.locres"))

    file_sources = [(path, source_dir) for path in loose_locres]
    if extraction_dir is not None:
        file_sources.extend((path, extraction_dir) for path in extracted_locres)

    if not file_sources:
        raise RuntimeError(
            f"No .locres files were extracted for {game}. "
            "Check the Unreal archive layout, --path setting and AES key."
        )

    results = []
    for source, source_root in file_sources:
        relative = source.relative_to(source_root)
        raw_destination = output_dir / relative
        json_destination = raw_destination.with_suffix(raw_destination.suffix + ".json")
        raw_destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, raw_destination)

        structured = locres_to_json(source)
        json_destination.write_text(
            json.dumps(structured, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        results.append(
            {
                "path": relative.as_posix(),
                "json_path": json_destination.relative_to(output_dir).as_posix(),
                "entries": int(structured["entry_count"]),
                "sha256": sha256_file(source),
            }
        )
    return results


def process_manifest(
    game: str,
    manifest: dict[str, str | None],
    source_dir: Path,
    output_root: Path,
    cache_dir: Path,
    ue_extractor: Path | None,
) -> dict[str, Any]:
    config = GAME_CONFIG[game]
    manifest_id = str(manifest["id"])
    manifest_date = manifest.get("date")
    label = (
        f"{manifest_date}-{manifest_id}" if manifest_date else f"manifest-{manifest_id}"
    )
    version_dir = output_root / game / label
    locales_dir = version_dir / "locales"
    if version_dir.exists():
        shutil.rmtree(version_dir)
    locales_dir.mkdir(parents=True, exist_ok=True)

    if config["kind"] == "lang":
        files = write_legends_locales(source_dir, locales_dir)
    else:
        files = write_unreal_locales(
            game, source_dir, locales_dir, cache_dir, ue_extractor
        )

    metadata = {
        "game": game,
        "app_id": config["app_id"],
        "depot_id": config["depot_id"],
        "manifest_id": manifest_id,
        "manifest_date": manifest_date,
        "engine": config["engine"],
        "source": "Steam depot manifest",
        "extracted_at": datetime.now(UTC).isoformat(),
        "locale_file_count": len(files),
        "files": files,
    }
    (version_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"{game} {label}: extracted {len(files)} locale file(s)")
    return metadata


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract locale files from Minecraft Dungeons, Dungeons II and Legends."
    )
    parser.add_argument("--game", choices=["all", *GAME_CONFIG], required=True)
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Maximum manifests per game; 0 means all IDs in the catalog.",
    )
    parser.add_argument(
        "--manifest-id",
        action="append",
        help="Explicit manifest ID(s) instead of the catalog; may be repeated.",
    )
    parser.add_argument(
        "--steam-tool", type=Path, help="SteamFileDownloader .dll or executable."
    )
    parser.add_argument("--ueextractor", type=Path, help="Path to UEExtractor.exe.")
    parser.add_argument("--output-root", type=Path, default=ROOT / "derivative")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".derivative-cache")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--list", action="store_true", help="List selected manifest IDs."
    )
    parser.add_argument("--keep-cache", action="store_true")
    args = parser.parse_args()

    if args.limit < 0:
        parser.error("--limit must be zero or greater.")
    if args.manifest_id and args.game == "all":
        parser.error("--manifest-id can only be used with one --game.")
    if not args.dry_run and not args.list and args.steam_tool is None:
        parser.error("--steam-tool is required unless --dry-run or --list is used.")
    return args


def main() -> int:
    dotenv.load_dotenv(".env.local")
    dotenv.load_dotenv()
    args = parse_args()
    catalog_path = ROOT / "scripts" / "derivative" / "steam_manifests.json"
    catalog = load_manifest_catalog(catalog_path)
    games = list(GAME_CONFIG) if args.game == "all" else [args.game]
    output_root = args.output_root.resolve()
    cache_dir = args.cache_dir.resolve()
    ue_extractor = args.ueextractor.resolve() if args.ueextractor else None
    steam_tool = args.steam_tool.resolve() if args.steam_tool else None

    if ue_extractor and not ue_extractor.is_file():
        raise FileNotFoundError(f"UEExtractor not found: {ue_extractor}")
    if steam_tool and not steam_tool.is_file():
        raise FileNotFoundError(f"SteamFileDownloader not found: {steam_tool}")

    all_metadata = []
    for game in games:
        manifests = selected_manifests(game, catalog, args.limit, args.manifest_id)
        if not manifests:
            raise RuntimeError(f"No manifest IDs configured for {game}.")

        print(f"\n{game}: {len(manifests)} manifest(s)")
        for item in manifests:
            print(f"  {item.get('date') or 'custom'}  {item['id']}")
        if args.list or args.dry_run:
            continue

        assert steam_tool is not None
        cache_dir.mkdir(parents=True, exist_ok=True)
        run_download(game, manifests, cache_dir, steam_tool)

        for manifest in manifests:
            manifest_id = str(manifest["id"])
            source_dir = find_manifest_dir(
                cache_dir, int(GAME_CONFIG[game]["depot_id"]), manifest_id
            )
            all_metadata.append(
                process_manifest(
                    game, manifest, source_dir, output_root, cache_dir, ue_extractor
                )
            )

        if not args.keep_cache:
            shutil.rmtree(cache_dir, ignore_errors=True)

    if all_metadata:
        output_root.mkdir(parents=True, exist_ok=True)
        summary_path = output_root / "extraction-summary.json"
        summary_path.write_text(
            json.dumps(
                {
                    "extracted_at": datetime.now(UTC).isoformat(),
                    "manifest_count": len(all_metadata),
                    "manifests": [
                        {
                            "game": item["game"],
                            "manifest_id": item["manifest_id"],
                            "manifest_date": item["manifest_date"],
                            "locale_file_count": item["locale_file_count"],
                        }
                        for item in all_metadata
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
