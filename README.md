# Minecraft Locales

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) [![Update locales](https://github.com/teaSummer/minecraft-locales/actions/workflows/update.yml/badge.svg)](https://github.com/teaSummer/minecraft-locales/actions/workflows/update.yml)

A collection of Minecraft language files, including translations for all supported languages:

- *Minecraft: Java Edition*
- *Minecraft: Bedrock Edition* (with *Minecraft Education* and *Minecraft: Pocket Edition* language files)

To get language files of older versions, see [history branch](https://github.com/teaSummer/minecraft-locales/blob/history/README.md).

## File Structure

Here's a breakdown of the repository's file structure:

- `.github/workflows/`: Contains the GitHub Actions workflow for automating the translation process.
- `bedrock/extracted/`: Contains *Minecraft: Bedrock Edition* raw language files as extracted directly from the game.
- `bedrock/merged/`: Holds consolidated *Minecraft: Bedrock Edition* language files, organized by game version.
- `java/`: Contains *Minecraft: Java Edition* raw language files as extracted directly from the game.
- `scripts/`: Houses utility scripts for managing and updating the translations.
- `tools/`: Contains tools for processing packages and managing Bedrock-related data.

## Local Running

To run the script locally, you need to have the following installed:

- [Python 3.11+](https://www.python.org/downloads)
- [.NET 9.0](https://dotnet.microsoft.com/en-us/download/dotnet/9.0)
- [uv](https://github.com/astral-sh/uv)

### Usage

1. **Clone the repository:**

    ``` bash
    git clone https://github.com/teaSummer/minecraft-locales.git
    cd minecraft-locales
    ```

2. **Create a virtual environment and install dependencies:**

    ``` bash
    uv venv && uv sync
    git submodule update --init
    cd tools/XvdTool.Streaming
    dotnet publish XvdTool.Streaming/XvdTool.Streaming.csproj -c Release -o ./x64 -r win-x64 --no-self-contained -nowarn:ca1416,ca2022,cs0168
    cd ../..
    ```

## GitHub Secrets
The following GitHub Actions secrets are required to update *Minecraft: Bedrock Edition* locales.

- `CIK_DATA`: ([obtain](#obtain-cik_data)) Base64-encoded CIK key data used to decrypt GDK packages.
- `TOKENS`: ([obtain](#obtain-tokens)) Base64-encoded Xbox OAuth token JSON used by the GDK metadata fetcher.

The local files of secret data are git-ignored. Never commit or share these files or Base64 values.

### Obtain `CIK_DATA`

On a Windows machine, make sure both *Minecraft for Windows* and *Minecraft Preview for Windows* are installed and licensed for the current user. Open PowerShell or a terminal **as Administrator**.

Run the following command from the repository root:

``` bash
uv run tools/extract_cik.py
```

The script extracts the CIK files into `tools/Cik/` and prints a Base64-encoded value under `CIK_DATA:`. Copy the complete one-line value (without the `CIK_DATA:` label) and add it as the `CIK_DATA` repository secret in GitHub Actions settings.

### Obtain `TOKENS`

Run the following command from the repository root:

``` bash
uv run tools/get_token.py
```

On the first run, the script prints a Microsoft sign-in URL. Open it in a browser, sign in, then paste the full redirected URL (or just its `code=` value) into the terminal. The script saves the OAuth JSON to `tools/tokens.json` and prints the Base64 value.

Add that one-line value as the `TOKENS` repository secret in GitHub Actions settings. Later, you may want to refresh the local token file, then use `--reauth` to sign in again.

## Ends

* Inspiration: [SkyEye_FAST](https://github.com/SkyEye-FAST)
* *Bedrock Edition* data (no `TOKENS` configured): [mcappx.com](https://mcappx.com)
