import os
import subprocess
from pathlib import Path

import yaml

BLACKLIST = Path("blacklist.yml")
HISTORY = Path("history.yml")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def push(message):
    git("add", "community", "official", HISTORY, BLACKLIST)

    if git("diff", "--cached", "--name-only"):
        git("commit", "-m", message)
        git("push", "origin", "HEAD")


def read_history():
    return set(yaml.safe_load(HISTORY.read_text()) or [])


def create_blacklist_if_missing():
    if not BLACKLIST.exists():
        BLACKLIST.write_text("blacklist: []\n")
        push("Initialize blacklist")


def read_blacklist():
    config = yaml.safe_load(BLACKLIST.read_text())
    rules = config["blacklist"]

    if not isinstance(rules, list):
        raise TypeError("blacklist must be a list")

    scopes = ({"dojo"}, {"dojo", "module"}, {"dojo", "module", "challenge"})

    for rule in rules:
        if not isinstance(rule, dict) or set(rule) not in scopes:
            raise ValueError(f"Invalid blacklist entry: {rule}")

    courses = config.get("course_dojos", [])

    if not isinstance(courses, list) or not all(
        isinstance(dojo, str) for dojo in courses
    ):
        raise TypeError("course_dojos must be a list of dojo IDs")

    return config


def blacklist(ref):
    config = read_blacklist()

    if ref not in config["blacklist"]:
        config["blacklist"].append(ref)
        BLACKLIST.write_text(yaml.safe_dump(config, sort_keys=False))


def checked_out_modules():
    modules = {}

    for pool in ("community", "official"):
        module = yaml.safe_load(Path(pool, "module.yml").read_text())
        module["description"] = Path(pool, "DESCRIPTION.md").read_text()
        modules[pool] = module

    return modules


def write_lineup(lineup, *, edition=None, history=None):
    obfuscate = os.getenv("OBFUSCATE_NAME", "").lower() == "true"

    for pool, picks in lineup.items():
        directory = Path(pool)

        if edition:
            (directory / "DESCRIPTION.md").write_text(f"{edition}\n")

        if obfuscate:
            picks = [dict(pick, name="?") for pick in picks]

        (directory / "module.yml").write_text(
            yaml.safe_dump({"challenges": picks}, sort_keys=False, allow_unicode=True)
        )

    if history is not None:
        HISTORY.write_text(yaml.safe_dump(sorted(history)))
