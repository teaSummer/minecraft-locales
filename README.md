# Minecraft Locales

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) [![Update locales](https://github.com/teaSummer/minecraft-locales/actions/workflows/update.yml/badge.svg)](https://github.com/teaSummer/minecraft-locales/actions/workflows/update.yml)

A collection of Minecraft language files, including translations for all supported languages:

- *Minecraft: Java Edition*
- *Minecraft: Bedrock Edition* (with *Minecraft Education* and *Minecraft: Pocket Edition* language files)
<!--
- *Minecraft Dungeons* and *Minecraft Dungeons II*
- *Minecraft Legends*
-->

To get language files of older versions, see [history branch](https://github.com/teaSummer/minecraft-locales/blob/history/README.md).

## File Structure

Here's a breakdown of the repository's file structure:

- `.github/workflows/`: Contains the GitHub Actions workflow for automating the translation process.
- `bedrock/extracted/`: Contains *Minecraft: Bedrock Edition* raw language files as extracted directly from the game.
- `bedrock/merged/`: Holds consolidated *Minecraft: Bedrock Edition* language files, organized by game version.
- `java/`: Contains *Minecraft: Java Edition* raw language files as extracted directly from the game.
- `derivative/`: Contains extracted locale data for Minecraft spin-off games.
- `scripts/`: Houses utility scripts for managing and updating the translations.
- `tools/`: Contains tools for processing packages and managing authentication.

## Local Running

To run the script locally, you must be on Windows, and have the following installed:

- [Python 3.11+](https://www.python.org/downloads)
- [.NET 10.0 SDK](https://dotnet.microsoft.com/download/dotnet/10.0)
- [uv](https://github.com/astral-sh/uv)

### Usage

1. **Clone the repository:**

    ```bat
    git clone https://github.com/teaSummer/minecraft-locales.git
    cd minecraft-locales
    ```

2. **Install dependencies:**

    ```bat
    uv sync
    git submodule update --init
    cd tools/XvdTool.Streaming
    dotnet publish XvdTool.Streaming/XvdTool.Streaming.csproj -c Release -o ./x64 -r win-x64 --no-self-contained
    cd ../CikExtractor
    dotnet publish CikExtractor/CikExtractor.csproj -c Release -o ./x64 -r win-x64 --no-self-contained
    cd ../..
    ```

## GitHub Actions Secrets

Configure the following repository secrets in [Settings → Secrets and variables → Actions](https://github.com/teaSummer/minecraft-locales/settings/secrets/actions).

| Secret | Used by | Required | Description |
| --- | --- | --- | --- |
| `CIK_DATA` | Bedrock update | Required for GDK extraction | Base64-encoded CIK key data for decrypting GDK packages. |
| `MINECRAFT_TOKEN` | Bedrock update | Required for GDK metadata | Base64-encoded Microsoft/Xbox OAuth token JSON. |
| `STEAM_USERNAME` | Derivative locales | Required | Steam account login name. |
| `STEAM_TOKEN` | Derivative locales | Required | Steam refresh token obtained by signing in locally. |
| `DUNGEONS_AES_KEY` | Minecraft Dungeons | Optional when the selected depot does not require it | Unreal Engine AES key for encrypted Dungeons containers. |
| `DUNGEONS_II_AES_KEY` | Minecraft Dungeons II | Optional when the selected depot does not require it | Unreal Engine AES key for encrypted Dungeons II containers. |

The two Unreal AES keys are only used for the corresponding game. Legends does not use an AES key. Do not add placeholder values: leave an optional secret unset when it is not needed. Never commit local credential files or paste secret values into issues, pull requests, or chat messages.

### Bedrock Edition: `CIK_DATA`

`CIK_DATA` is generated from the CIK files on Windows.

1. Install both *Minecraft for Windows* and *Minecraft Preview for Windows*. The current Windows user must have a valid license for both.
2. Open PowerShell or a terminal **as Administrator** in the repository root.
3. Run:

    ```bat
    uv run tools/extract_cik.py
    ```

4. The script uses `tools/CikExtractor/CikExtractor.exe`, writes the extracted `.cik` files to `tools/.cache/Cik/`, and prints a Base64 value below `CIK_DATA:`.
5. Copy the complete Base64 line without the `CIK_DATA:` label and save it as the repository secret named `CIK_DATA`.

Run the script again when the local CIK data needs to be regenerated.

### Bedrock Edition: `MINECRAFT_TOKEN`

`MINECRAFT_TOKEN` contains the Base64-encoded Microsoft/Xbox OAuth token JSON used by the GDK metadata fetcher. It is optional: when it is configured, the workflow checks out the official GDK metadata. When it is absent, the extractor falls back to the metadata published by [mcappx.com](https://mcappx.com); this fallback still downloads and extracts the selected package, and GDK packages still require `CIK_DATA`.

1. From the repository root, run:

    ```bat
    uv run tools/minecraft_login.py
    ```

2. On first login, open the Microsoft sign-in URL printed by the script.
3. Sign in, then paste the full redirected URL from the browser address bar (or just the value of its `code=` parameter) into the terminal.
4. The script saves the OAuth JSON to `tools/.secrets/minecraft_token.json` and prints its Base64 representation.
5. Copy the Base64 value and save it as the repository secret named `MINECRAFT_TOKEN`.

To ignore an existing local token and sign in again, run:

```bat
uv run tools/minecraft_login.py --reauth
```

The local JSON file is used to refresh the OAuth token on later runs.

### Derivative games: `STEAM_USERNAME` and `STEAM_TOKEN`

The authentication is performed locally on Windows with Steam Guard.

It requires a Steam account with access to the required games.

1. Run the local Steam login helper:

    ```bat
    uv run tools/steam_login.py
    ```

2. Enter your Steam account username. SteamFileDownloader then securely prompts for the password without echoing it. If Steam requests new-device verification, enter the Steam Guard code shown in the Steam Mobile app or sent by Steam.
3. After login succeeds, the helper prints the complete `STEAM_USERNAME: ...` and `STEAM_TOKEN: ...` lines, also saves to `tools/.secrets/steam_token.json`. Copy those values into the repository secrets without names.

To use QR-code login instead, pass `--qr`:

```bat
uv run tools/steam_login.py --qr
```

Scan the displayed QR code with Steam Mobile and approve the sign-in.

Running the helper with an existing saved login also lets SteamFileDownloader renew the refresh token when it enters its final 30 days of validity. SteamFileDownloader saves the rotated token to its local account store, and the helper exports that current token to `tools/.secrets/steam_token.json`.

Run the helper periodically (for example, once a month) before the token expires, then update the repository's `STEAM_TOKEN` secret with the newly exported value. GitHub Actions currently imports the configured secret for each run but does not persist a rotated token back to GitHub Secrets automatically.

To force a fresh sign-in instead of reusing the saved SteamFileDownloader login, run:

```bat
uv run tools/steam_login.py --reauth
```

If the refresh token has already expired or been revoked, a fresh interactive login is required; then update both `STEAM_USERNAME` and `STEAM_TOKEN` repository secrets if either value changed.

### Derivative games: Unreal AES keys

`DUNGEONS_AES_KEY` and `DUNGEONS_II_AES_KEY` are Unreal Engine archive decryption keys, not Steam login credentials. They are only needed when the selected game's PAK/IoStore resources are encrypted.

To obtain a key:

1. Obtain the matching game's Windows installation files through Steam.
2. Locate the game's shipping executable, usually named like `Dungeons-Win64-Shipping.exe` or `Dungeons2-Win64-Shipping.exe`.
3. Use an Unreal AES key extraction tool such as [AESDumpster](https://github.com/GHFear/AESDumpster) to scan the executable. The tool's output is a candidate key; verify it against the matching game build before using it.
4. If a key has already been published by the game-modding community, verify that it belongs to the same game and version/manifest. Unreal games can change keys between releases.
5. Save the key as the corresponding repository secret:
   - `DUNGEONS_AES_KEY` for Minecraft Dungeons.
   - `DUNGEONS_II_AES_KEY` for Minecraft Dungeons II.

UEExtractor expects the AES key in its accepted hexadecimal form, with the `0x` prefix. Do not include quotes or extra spaces. The official [UEExtractor documentation](https://solicenteam.github.io/UEExtractor/) describes the `--aes=<key>` option and its `--aes:auto` directory scan. This repository's derivative extractor currently passes the explicit key from the matching environment variable; it does not automatically invoke `--aes:auto`.

A single key may not work for every historical manifest. If extraction fails for an older build, check whether that build uses a different key rather than assuming the manifest itself is unavailable. Leave the AES secret empty when the selected resources do not need decryption.

## Optional environment variables

The tracked `.env` file is a blank template. Copy it to `.env.local` and put personal values there; `.env.local` is ignored by Git and overrides the template. The scripts load both files automatically. The matching GitHub Actions secrets are only needed when the workflow uses them.

| Variable | Default | Description |
| --- | --- | --- |
| `BEDROCK_META_DATABASE_PATH` | `meta-database/` | Optional override for the checked-out Bedrock metadata database directory; only used with `MINECRAFT_TOKEN`. |
| `EXPORT_LANGUAGES` | Empty (all languages) | Comma-separated locale allowlist, for example `en-US,en-GB`. |
| `FORCE_PROVIDE` | `false` | Overrides the Java Wiki publisher's April Fools' Day publishing guard. |
| `WIKI_USERAGENT`, `WIKI_BOT_USERNAME`, `WIKI_BOT_PASSWORD` | Empty | Wiki API authentication settings used when publishing Bedrock data. |
| `EDIT_AS_BOT` | `true` | Marks Wiki edits as bot edits when enabled. |

## Ends

* Inspiration: [SkyEye_FAST](https://github.com/SkyEye-FAST)
* *Bedrock Edition* data (without `MINECRAFT_TOKEN` configured): [mcappx.com](https://mcappx.com)
