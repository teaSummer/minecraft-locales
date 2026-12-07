#!/usr/bin/env python3
"""Log in to Steam locally and export a refresh token for GitHub Actions.

The interactive Steam login stays on this computer. The exported refresh token
is sensitive: keep the output file private and never commit or share it.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STEAM_FILE_DOWNLOADER_COMMIT = "8c084dd4bf8cda141d6becbb49f671bebcdf30ee"
CACHE_ROOT = ROOT / "tools" / ".cache" / "SteamFileDownloader"
SOURCE_ROOT = CACHE_ROOT / "source"
PUBLISH_ROOT = CACHE_ROOT / "publish"
ACCOUNT_STORE = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "SteamFileDownloader" / "account.json"
)
DEFAULT_OUTPUT = ROOT / "tools" / ".secrets" / "steam_token.json"


class DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_ulong),
        ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
    ]


def require_windows() -> None:
    if os.name != "nt":
        raise RuntimeError("Local Steam login export currently requires Windows DPAPI.")
    if not os.environ.get("LOCALAPPDATA"):
        raise RuntimeError(
            "LOCALAPPDATA is not set; run this tool from a Windows user session."
        )
    if shutil.which("dotnet") is None:
        raise RuntimeError(
            "The .NET 10 SDK is required. Install it before running this tool."
        )


def ensure_steam_file_downloader() -> Path:
    """Download and build the pinned SteamFileDownloader revision."""
    dll = PUBLISH_ROOT / "SteamFileDownloader.dll"
    stamp = CACHE_ROOT / "source-commit.txt"
    if dll.is_file() and stamp.is_file():
        if stamp.read_text(encoding="utf-8").strip() == STEAM_FILE_DOWNLOADER_COMMIT:
            return dll

    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    if SOURCE_ROOT.exists():
        shutil.rmtree(SOURCE_ROOT)
    if PUBLISH_ROOT.exists():
        shutil.rmtree(PUBLISH_ROOT)
    SOURCE_ROOT.mkdir(parents=True)

    archive = CACHE_ROOT / "source.zip"
    url = (
        "https://codeload.github.com/SteamTracking/SteamFileDownloader/zip/"
        f"{STEAM_FILE_DOWNLOADER_COMMIT}"
    )
    request = urllib.request.Request(
        url, headers={"User-Agent": "minecraft-locales-steam-login"}
    )
    print("Downloading the pinned SteamFileDownloader source...")
    with (
        urllib.request.urlopen(request, timeout=60) as response,
        archive.open("wb") as output,
    ):
        shutil.copyfileobj(response, output)

    with zipfile.ZipFile(archive) as zipped:
        base = SOURCE_ROOT.resolve()
        for member in zipped.infolist():
            destination = (SOURCE_ROOT / member.filename).resolve()
            if not destination.is_relative_to(base):
                raise RuntimeError(f"Unsafe path in source archive: {member.filename}")
        zipped.extractall(SOURCE_ROOT)
    archive.unlink(missing_ok=True)

    projects = list(SOURCE_ROOT.rglob("SteamFileDownloader.csproj"))
    if len(projects) != 1:
        raise RuntimeError(
            "Expected one SteamFileDownloader.csproj in the source archive; "
            f"found {len(projects)}."
        )

    project = projects[0]
    print("Building SteamFileDownloader locally...")
    subprocess.run(
        [
            "dotnet",
            "publish",
            str(project),
            "--configuration",
            "Release",
            "--output",
            str(PUBLISH_ROOT),
            "-p:PublishAot=false",
        ],
        cwd=project.parent,
        check=True,
    )
    if not dll.is_file():
        raise FileNotFoundError(f"Build did not produce {dll}")
    stamp.write_text(STEAM_FILE_DOWNLOADER_COMMIT + "\n", encoding="utf-8")
    return dll


def load_account_store() -> dict[str, Any]:
    """Read and validate SteamFileDownloader's local account store."""
    if not ACCOUNT_STORE.is_file():
        return {}

    try:
        store = json.loads(ACCOUNT_STORE.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(
            f"Cannot read Steam account store {ACCOUNT_STORE}: {error}"
        ) from error

    if not isinstance(store, dict):
        raise RuntimeError(
            f"Steam account store {ACCOUNT_STORE} must contain a JSON object."
        )

    accounts = find_key(store, "Accounts")
    if not isinstance(accounts, dict):
        if accounts is not None or find_key(store, "LastUsername") is not None:
            raise RuntimeError(
                f"Steam account store {ACCOUNT_STORE} has an invalid Accounts field."
            )
        accounts = {}
    if any(not isinstance(value, str) or not value for value in accounts.values()):
        raise RuntimeError(
            f"Steam account store {ACCOUNT_STORE} contains an invalid saved token."
        )

    username = find_key(store, "LastUsername")
    if username is not None and (
        not isinstance(username, str)
        or not username.strip()
        or username.casefold() not in {name.casefold() for name in accounts}
    ):
        raise RuntimeError(
            f"Steam account store {ACCOUNT_STORE} has an invalid LastUsername value."
        )

    return store


def run_local_login(dll: Path, reauth: bool = False, qr: bool = False) -> None:
    store = load_account_store()
    if reauth and store:
        username = find_key(store, "LastUsername")
        if not username:
            raise RuntimeError(
                "Cannot determine the default saved Steam account to reauthenticate."
            )
        print(
            f"Removing the saved Steam login for {username} before reauthentication..."
        )
        removed = subprocess.run(
            ["dotnet", str(dll), "login", "remove", str(username)],
            cwd=ROOT,
            check=False,
        )
        if removed.returncode != 0:
            raise RuntimeError(
                "Could not remove the saved Steam login "
                f"(exit code {removed.returncode}); reauthentication was cancelled."
            )

    saved_username = None if reauth else find_key(store, "LastUsername")
    if saved_username is not None and (
        not isinstance(saved_username, str) or not saved_username.strip()
    ):
        raise RuntimeError(
            "Steam account store contains an invalid LastUsername value."
        )

    print()
    if qr:
        print("SteamFileDownloader will now open its QR-code login.")
        print("Scan the QR code with Steam Mobile and approve the sign-in.")
        command = ["dotnet", str(dll), "login"]
    else:
        username = saved_username or input("Steam username: ").strip()
        if not username:
            raise RuntimeError("Steam username cannot be empty.")
        if saved_username:
            print(f"Using the saved Steam account: {username}")
            print(
                "SteamFileDownloader will reuse its refresh token and renew it "
                "when eligible."
            )
        else:
            print("SteamFileDownloader will prompt for your password.")
            print(
                "If Steam requests new-device verification, enter the Steam Guard code."
            )
        command = ["dotnet", str(dll), "login", "--username", username]

    print()
    if qr:
        # Keep the QR code visible while Steam Mobile authorization is pending.
        result = subprocess.run(command, cwd=ROOT, check=False)
        output = ""
    else:
        # Capture the CLI output so the already-authenticated case can be
        # distinguished from a genuine authentication failure.
        result = subprocess.run(
            command,
            cwd=ROOT,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (result.stdout or "") + (result.stderr or "")
        if result.stdout:
            print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, end="", file=sys.stderr)

    if result.returncode != 0:
        # SteamFileDownloader may throw while disposing its WebSocket even
        # though it reports that the account was already logged in. Accept
        # only that explicit case, and verify the saved account and token.
        already_logged_in = "already logged in" in output.casefold()
        if already_logged_in:
            try:
                saved_username, saved_token = read_local_login()
                expected_username = None if qr else username
                expiry = token_expiry(saved_token)
                token_is_current = expiry is None or expiry > datetime.now(UTC)
                if (
                    token_is_current
                    and (
                        expected_username is None
                        or saved_username.casefold() == expected_username.casefold()
                    )
                ):
                    print(
                        "Warning: SteamFileDownloader confirmed the account was "
                        "already logged in, but failed during WebSocket cleanup. "
                        "The existing valid login will be used.",
                        file=sys.stderr,
                    )
                    return
            except (OSError, RuntimeError, ValueError):
                pass
        raise RuntimeError(
            f"Steam login failed with exit code {result.returncode}; "
            "no GitHub secrets were updated."
        )


def _make_blob(data: bytes) -> tuple[DataBlob, Any]:
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    blob = DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    return blob, buffer


def dpapi_unprotect(ciphertext: bytes) -> bytes:
    """Decrypt a SteamFileDownloader token protected for the current Windows user."""
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    crypt = crypt32.CryptUnprotectData
    crypt.argtypes = [
        ctypes.POINTER(DataBlob),
        ctypes.c_void_p,
        ctypes.POINTER(DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(DataBlob),
    ]
    crypt.restype = ctypes.c_int

    local_free = kernel32.LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p

    encrypted_blob, encrypted_buffer = _make_blob(ciphertext)
    entropy_blob, entropy_buffer = _make_blob(b"SteamFileDownloader")
    decrypted_blob = DataBlob()

    # Keep the backing buffers alive until CryptUnprotectData has returned.
    _ = encrypted_buffer, entropy_buffer
    if not crypt(
        ctypes.byref(encrypted_blob),
        None,
        ctypes.byref(entropy_blob),
        None,
        None,
        0x1,  # CRYPTPROTECT_UI_FORBIDDEN
        ctypes.byref(decrypted_blob),
    ):
        raise ctypes.WinError(ctypes.get_last_error())

    try:
        return ctypes.string_at(decrypted_blob.pbData, decrypted_blob.cbData)
    finally:
        if decrypted_blob.pbData:
            local_free(ctypes.cast(decrypted_blob.pbData, ctypes.c_void_p))


def find_key(mapping: dict[str, Any], wanted: str) -> Any:
    for key, value in mapping.items():
        if str(key).casefold() == wanted.casefold():
            return value
    return None


def read_local_login() -> tuple[str, str]:
    if not ACCOUNT_STORE.is_file():
        raise FileNotFoundError(
            f"Steam account store was not found: {ACCOUNT_STORE}. "
            "Run local login first."
        )

    store = load_account_store()
    username = find_key(store, "LastUsername")
    accounts = find_key(store, "Accounts")
    if (
        not isinstance(username, str)
        or not username.strip()
        or not isinstance(accounts, dict)
    ):
        raise RuntimeError(
            "SteamFileDownloader account store has no default saved account."
        )

    stored_token = find_key(accounts, str(username))
    if not isinstance(stored_token, str) or not stored_token:
        raise RuntimeError(f"No saved refresh token was found for {username}.")

    if stored_token.startswith("dpapi:"):
        ciphertext = base64.b64decode(
            stored_token.removeprefix("dpapi:"), validate=True
        )
        token = dpapi_unprotect(ciphertext).decode("utf-8")
    else:
        token = stored_token

    if not token:
        raise RuntimeError("The saved Steam refresh token is empty.")
    return str(username), token


def token_expiry(token: str) -> datetime | None:
    """Return a JWT expiry, or None when the token has no valid readable exp claim."""
    parts = token.split(".")
    if len(parts) != 3 or not parts[1]:
        return None

    try:
        payload = parts[1]
        payload += "=" * (-len(payload) % 4)
        decoded = base64.b64decode(
            payload.encode("ascii"), altchars=b"-_", validate=True
        )
        data = json.loads(decoded)
        if not isinstance(data, dict):
            return None

        expires_at = data.get("exp")
        if isinstance(expires_at, bool) or not isinstance(expires_at, (int, float)):
            return None
        if not expires_at > 0:
            return None
        return datetime.fromtimestamp(expires_at, tz=UTC)
    except (
        ValueError,
        TypeError,
        UnicodeEncodeError,
        json.JSONDecodeError,
        OverflowError,
        OSError,
    ):
        return None


def write_export(path: Path, username: str, refresh_token: str) -> None:
    """Write credentials atomically to avoid leaving a partial file on interruption."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        json.dumps(
            {"STEAM_USERNAME": username, "STEAM_TOKEN": refresh_token},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )

    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as output:
            temp_path = Path(output.name)
            output.write(content)
            output.flush()
            os.fsync(output.fileno())

        try:
            temp_path.chmod(0o600)
        except OSError:
            pass
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def update_github_secrets(repository: str, username: str, refresh_token: str) -> None:
    """Update repository Actions secrets using the authenticated GitHub CLI."""
    if shutil.which("gh") is None:
        raise RuntimeError(
            "GitHub CLI (gh) is required for --update-github-secrets. "
            "Install it and run 'gh auth login' first."
        )

    for name, value in (
        ("STEAM_USERNAME", username),
        ("STEAM_TOKEN", refresh_token),
    ):
        print(f"Updating GitHub Actions secret {name}...")
        result = subprocess.run(
            ["gh", "secret", "set", name, "--repo", repository],
            input=value,
            text=True,
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip()
            raise RuntimeError(
                f"Could not update GitHub secret {name}: "
                f"{details or f'gh exited with code {result.returncode}'}"
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sign in to Steam locally and prepare GitHub Actions secrets."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Local secret export file (default: {DEFAULT_OUTPUT.relative_to(ROOT)}).",
    )
    parser.add_argument(
        "--reauth",
        action="store_true",
        help="Remove the default saved Steam login before signing in again.",
    )
    parser.add_argument(
        "--qr",
        action="store_true",
        help="Use QR-code login instead of entering a username and password.",
    )
    parser.add_argument(
        "--update-github-secrets",
        action="store_true",
        help=(
            "Update STEAM_USERNAME and STEAM_TOKEN in GitHub using the "
            "authenticated gh CLI."
        ),
    )
    parser.add_argument(
        "--github-repository",
        default="teaSummer/minecraft-locales",
        help="GitHub repository whose Actions secrets should be updated.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        require_windows()
        dll = ensure_steam_file_downloader()
        run_local_login(dll, reauth=args.reauth, qr=args.qr)
        username, refresh_token = read_local_login()

        expiry = token_expiry(refresh_token)
        write_export(args.output.resolve(), username, refresh_token)
        if args.update_github_secrets:
            update_github_secrets(
                args.github_repository, username, refresh_token
            )
        print()
        print(f"Local Steam login exported for account: {username}")
        print(f"Secret file: {args.output.resolve()}")
        print(
            f"Token expiry (UTC): {expiry.isoformat() if expiry else 'not available'}"
        )

        print()
        print("Copy these exact values into GitHub Repository Secrets:")
        print(f"STEAM_USERNAME={username}", flush=True)
        print(f"STEAM_TOKEN={refresh_token}", flush=True)
        print()
        if args.update_github_secrets:
            print(f"Updated GitHub Actions secrets in {args.github_repository}.")
        else:
            print(
                "To update GitHub automatically, rerun with "
                "--update-github-secrets after installing and authenticating gh."
            )
        print(
            "Keep the exported file private. It contains a reusable Steam login token."
        )
        return 0
    except (
        OSError,
        RuntimeError,
        subprocess.CalledProcessError,
        zipfile.BadZipFile,
        EOFError,
        ValueError,
    ) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
