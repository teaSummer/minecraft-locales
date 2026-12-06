"""Obtain and refresh the Microsoft OAuth tokens used by the Bedrock GDK fetcher.

Run from the repository root:
    python tools/get_token.py

The resulting Base64 value can be saved as the repository's GitHub Actions
secret named TOKENS. The raw OAuth JSON is kept in a local, git-ignored file.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import logging
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

logger = logging.getLogger()

try:
    from httpx import HTTPStatusError
    from xbox.webapi.authentication.manager import AuthenticationManager
    from xbox.webapi.authentication.models import OAuth2TokenResponse
    from xbox.webapi.common.signed_session import SignedSession
except ImportError:
    logger.exception(
        "Missing dependency. Install it with "
        "`uv pip install xbox-webapi` or `python -m pip install xbox-webapi`.",
    )
    raise


# These are the same OAuth application settings used by the GDK metadata fetcher.
CLIENT_ID = "00000000402b5328"
REDIRECT_URI = "https://login.live.com/oauth20_desktop.srf"
DEFAULT_TOKEN_FILE = Path(__file__).with_name("tokens.json")


def get_authorization_code(value: str) -> str:
    """Accept either the pasted redirect URL or the raw authorization code."""
    value = value.strip()
    if not value:
        raise ValueError("No authorization code was provided.")

    query = urlsplit(value).query
    if not query and value.startswith(("code=", "?code=")):
        query = value.lstrip("?")

    if query:
        code = parse_qs(query).get("code", [None])[0]
        if code:
            return code.strip()

        if "code=" in query or "error=" in query:
            error = parse_qs(query).get("error", [None])[0]
            if error:
                raise ValueError(f"Microsoft authorization failed: {error}")
            raise ValueError(
                "The supplied URL does not contain a usable code parameter."
            )

    # The user may paste only the value of the code= parameter.
    return value


async def obtain_tokens(token_file: Path, force_login: bool) -> str:
    """Create or refresh OAuth tokens and return their Base64 representation."""
    async with SignedSession() as session:
        auth_manager = AuthenticationManager(
            client_session=session,
            client_id=CLIENT_ID,
            client_secret="",
            redirect_uri=REDIRECT_URI,
        )

        if token_file.is_file() and not force_login:
            print(f"Found existing token file: {token_file}")
            try:
                token_json = token_file.read_text(encoding="utf-8")
                auth_manager.oauth = OAuth2TokenResponse.model_validate_json(token_json)
                print("Refreshing the existing Microsoft OAuth token...")
                auth_manager.oauth = await auth_manager.refresh_oauth_token()
            except HTTPStatusError as exc:
                logger.exception(
                    "The saved refresh token was rejected by Microsoft "
                    f"(HTTP {exc.response.status_code}). Run again with --reauth "
                    "to sign in again."
                )
                raise
            except BaseException:
                logger.exception(
                    f"Could not load or refresh {token_file}. "
                    "Run again with --reauth to sign in again."
                )
                raise
        else:
            print("A Microsoft sign-in is required.")
            print("\nOpen this URL in your browser and sign in:")
            print(auth_manager.generate_authorization_url())
            print(
                "\nAfter authorization, copy the full URL from the browser address bar "
                "and paste it below. You can also paste only the value after code=."
            )
            raw_value = input("\nAuthorization URL or code> ")
            authorization_code = get_authorization_code(raw_value)
            try:
                auth_manager.oauth = await auth_manager.request_oauth_token(
                    authorization_code
                )
            except HTTPStatusError as exc:
                logger.exception(
                    "Microsoft rejected the authorization code "
                    f"(HTTP {exc.response.status_code}). The code may have expired; "
                    "run the script again and complete sign-in promptly."
                )
                raise

        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_json = auth_manager.oauth.model_dump_json(indent=2)
        token_file.write_text(token_json + "\n", encoding="utf-8")

        # Restrict access on platforms that support POSIX file permissions.
        try:
            token_file.chmod(0o600)
        except OSError:
            pass

        print(f"\nUpdated OAuth token saved locally: {token_file}")
        return base64.b64encode(token_json.encode("utf-8")).decode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Obtain or refresh the Microsoft OAuth token used for Minecraft GDK."
    )
    parser.add_argument(
        "--token-file",
        type=Path,
        default=DEFAULT_TOKEN_FILE,
        help=f"Local OAuth JSON file (default: {DEFAULT_TOKEN_FILE})",
    )
    parser.add_argument(
        "--reauth",
        action="store_true",
        help="Ignore the saved token and perform Microsoft sign-in again.",
    )
    args = parser.parse_args()
    token_file = args.token_file.expanduser()

    try:
        encoded_tokens = asyncio.run(obtain_tokens(token_file, args.reauth))
    except BaseException:
        logger.exception("Failed to obtain OAuth token.")
        raise

    print("\n" + "=" * 72)
    print("TOKENS (Base64) — copy the following single line to GitHub Actions:")
    print("=" * 72)
    print(encoded_tokens)
    print("=" * 72)
    print(
        "Save it as the repository secret named TOKENS. "
        "Do not share this value or commit the local token file."
    )


if __name__ == "__main__":
    main()
