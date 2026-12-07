"""CIK Key Extractor for Minecraft: Bedrock Edition.

This script extracts CIK (Content Identity Key) keys required for decrypting
GDK (Game Development Kit) packages of Minecraft: Bedrock Edition.

Build CikExtractor from the tools/CikExtractor submodule before running this
script. The GitHub Actions build workflow publishes the Windows x64 binary.
"""

import logging
import subprocess
import sys
from base64 import b64encode
from pathlib import Path

logger = logging.getLogger(__name__)


def extract_cik_keys(tools_dir: Path, cik_output_dir: Path) -> bool:
    """Extract CIK keys using CikExtractor.

    Args:
        tools_dir: Directory containing the CikExtractor submodule.
        cik_output_dir: Directory where CIK keys will be saved.

    Returns:
        True if extraction successful, False otherwise.
    """
    cikextractor_exe = tools_dir / "CikExtractor" / "x64" / "CikExtractor.exe"

    if sys.platform != "win32":
        print("\nError: CIK extraction requires Windows")
        print("CikExtractor is a Windows-only tool")
        return False

    if not cikextractor_exe.exists():
        print("\nError: CikExtractor.exe not found")
        print(f"Expected location: {cikextractor_exe}")
        print("\nBuild it from the tools/CikExtractor submodule.")
        return False

    cik_output_dir.mkdir(parents=True, exist_ok=True)

    print("\nExtracting CIK keys using CikExtractor...")
    print(f"Output directory: {cik_output_dir.absolute()}")

    try:
        result = subprocess.run(
            [str(cikextractor_exe), "dump", "-c", str(cik_output_dir.absolute())],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(cikextractor_exe.parent),
        )

        print(f"\nCikExtractor return code: {result.returncode}")

        if result.stdout:
            print("\nCikExtractor output:")
            print(result.stdout)

        if result.stderr:
            print("\nCikExtractor errors:")
            print(result.stderr)

        if result.returncode != 0:
            print(f"\nCikExtractor failed with error code {result.returncode}")
            return False

        def extract_guid(lines: list[str], product_name: str) -> str | None:
            for i, line in enumerate(lines):
                if product_name in line.lower():
                    for next_line in lines[i + 1 : i + 10]:
                        if "└── ??" in next_line or "    └── ??" in next_line:
                            parts = next_line.strip().split()
                            if len(parts) >= 2:
                                guid_candidate = parts[-1]
                                if "-" in guid_candidate and len(guid_candidate) > 30:
                                    return guid_candidate
                    break
            return None

        def find_cik_by_guid(cik_files: list[Path], guid: str | None) -> Path | None:
            if not guid:
                return None
            return next(
                (file for file in cik_files if file.stem.lower() == guid.lower()),
                None,
            )

        def get_cik_data(cik_file: Path | None) -> str:
            if not cik_file:
                return ""
            cik_hex = cik_file.read_bytes().hex().upper()
            return f"{cik_hex}@{cik_file.stem}"

        lines = result.stdout.splitlines() if result.stdout else []
        minecraft_guid = extract_guid(lines, "microsoft.minecraftuwp_8wekyb3d8bbwe")
        minecraft_beta_guid = extract_guid(
            lines, "microsoft.minecraftwindowsbeta_8wekyb3d8bbwe"
        )

        cik_files = list(cik_output_dir.glob("*.cik"))
        if not cik_files:
            print("\nWarning: No CIK files were extracted")
            return False

        print(f"\nCIK extraction successful - {len(cik_files)} key(s) extracted:")
        for cik_file in cik_files:
            print(f"  - {cik_file.name} ({cik_file.stat().st_size} bytes)")

        minecraft_cik = find_cik_by_guid(cik_files, minecraft_guid)
        minecraft_beta_cik = find_cik_by_guid(cik_files, minecraft_beta_guid)
        if not minecraft_cik and not minecraft_beta_cik:
            print("\nWarning: Could not identify Minecraft CIK from extracted files")
            print("Please manually check the CIK files in the output directory")
            return False

        print("\n" + "=" * 60)
        print("[ GitHub Actions Secrets Configuration ]")
        cik_data = get_cik_data(minecraft_cik) + "&" + get_cik_data(minecraft_beta_cik)
        print("\nCIK_DATA:")
        print(b64encode(cik_data.encode()).decode())
        return True

    except FileNotFoundError:
        logger.exception("Could not find CikExtractor executable: %s", cikextractor_exe)
        return False
    except Exception:
        logger.exception("Failed to run CikExtractor.")
        return False


def main() -> None:
    """Main entry point for CIK key extraction."""
    script_dir = Path(__file__).parent
    base_dir = script_dir.parent

    tools_dir = base_dir / "tools"
    cik_dir = tools_dir / ".cache" / "Cik"

    print("=" * 60)
    print("CIK Key Extractor for Minecraft: Bedrock Edition")
    print("=" * 60)
    print(f"\nBase directory: {base_dir}")
    print(f"Tools directory: {tools_dir}")
    print(f"CIK output directory: {cik_dir}")

    tools_dir.mkdir(exist_ok=True)
    success = extract_cik_keys(tools_dir, cik_dir)

    print("\n" + "=" * 60)
    if success:
        print("CIK extraction completed successfully!")
        print(f"CIK keys saved to: {cik_dir}")
        print("\nThese keys can be used with XvdTool.Streaming to decrypt")
        print("GDK packages (.msixvc files) of Minecraft: Bedrock Edition.")
    else:
        print("CIK extraction failed.")
        print("Please check the messages above and verify:")
        print(" - You are on Windows with Administrator rights")
        print(" - The CikExtractor submodule is initialized and built")
        print(" - Minecraft is installed and licensed on this machine")
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
