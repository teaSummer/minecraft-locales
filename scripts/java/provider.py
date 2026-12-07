"""Minecraft: Java Edition Language File Provider.

This script is used to provide the translations for Minecraft Wiki.
"""

import datetime
import os
import subprocess
from pathlib import Path

import dotenv
import orjson
import regex as re
from mwclient import Site


def main() -> None:
    dotenv.load_dotenv(".env.local")
    dotenv.load_dotenv()
    now = datetime.datetime.now(datetime.UTC)
    force_provide = (os.getenv("FORCE_PROVIDE") or "false").lower()
    if force_provide == "true":
        force_provide = True
    else:
        force_provide = False
    if now.month == 4 and now.day == 1 and not force_provide:
        return
    base_dir = Path(__file__).parent
    language_dir = base_dir.parent.parent / "java"
    changed_version = os.getenv("JAVA_EDITION") or (
        subprocess.run(
            [
                "pwsh",
                "-c",
                "[Environment]::GetEnvironmentVariable('JAVA_EDITION', 'User')",
            ],
            check=False,
            capture_output=True,
        )
        .stdout.decode()
        .strip()
    )
    if not changed_version:
        return
    edit_as_bot = (os.getenv("EDIT_AS_BOT") or "true").lower()
    if edit_as_bot == "true":
        edit_as_bot = True
    else:
        edit_as_bot = False

    data = {"en_us": {}, "zh_cn": {}, "zh_tw": {}, "zh_hk": {}}
    output = {}
    output["_meta.version"] = changed_version
    pagename = "Module:NameProvider/releaseJE"
    if "-" in changed_version or "w" in changed_version:
        pagename = "Module:NameProvider/snapshot"

    for filestem in data:
        file = language_dir.joinpath(filestem + ".json")
        data[filestem] = orjson.loads(file.read_bytes())
    keys = data["en_us"].keys()
    for k in keys:
        output[k] = []
        for value in data.values():
            output[k].append(value.get(k, data["en_us"][k]))
    table = ""
    for k, v in output.items():
        temp = f"{table}\n\t[ '{k}' ] = "
        if isinstance(v, list):
            v = '", "'.join(
                re.sub(r"\\(?!n)", r"\\\\", i)
                .replace('"', '\\"')
                .replace("\r", "\\r")
                .replace("\n", "\\n")
                for i in v
            )
            table = f'{temp}{{ "{v}" }},'
        else:
            table = f'{temp}"{v}",'
    table = f"return {{{table}\n}}"

    site = Site(
        "zh.minecraft.wiki", path="/", clients_useragent=os.getenv("WIKI_USERAGENT")
    )
    site.clientlogin(
        username=os.getenv("WIKI_BOT_USERNAME"), password=os.getenv("WIKI_BOT_PASSWORD")
    )
    site.site_init()
    page = site.pages[pagename]
    page.edit(table, bot=edit_as_bot, summary=f"机器人：更新{changed_version}数据")


if __name__ == "__main__":
    main()
