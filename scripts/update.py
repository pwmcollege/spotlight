import os
import subprocess
import time
from pathlib import Path
from textwrap import indent

import requests
import yaml
from catalog import challenge_ids, draw, draw_week
from rotate import published_modules, read_blacklist, selection_pools, write_challenges

RETRIES = 3


def blacklist(ref):
    rules, _ = read_blacklist()

    if ref in rules:
        return

    # Insert just the new rule so existing comments and course_dojos survive.
    path = Path("blacklist.yml")
    text = path.read_text()
    node = next(
        value for key, value in yaml.compose(text).value if key.value == "blacklist"
    )
    entry = yaml.safe_dump([ref], sort_keys=False).rstrip() + "  # unimportable\n"

    if node.flow_style:
        existing = yaml.safe_dump(rules, sort_keys=False) if rules else ""
        prefix = text[: node.start_mark.index].rstrip() + "\n"
        entry = indent(existing + entry, "  ").rstrip()
        suffix = text[node.end_mark.index :]
    else:
        offset = node.start_mark.index - node.start_mark.column
        prefix, suffix = text[:offset], text[offset:]
        entry = indent(entry, " " * node.start_mark.column)

    path.write_text(prefix + entry + suffix)


def rejected_import(error, lineup):
    for pool, picks in lineup.items():
        for index, pick in enumerate(picks):
            ref = pick["import"]
            dojo, module, slug = ref["dojo"], ref["module"], ref["challenge"]

            # Dojo reports a nested model repr for disallowed imports.
            source = f"reference_id={dojo!r}> id={module!r}> id={slug!r} challenge_id="

            if source in error or f"`{dojo}/{module}/{slug}`" in error:
                return pool, index


def reroll(lineup, rejected, pools, excluded):
    # Keep attempted IDs out of subsequent draws, but never put them in history.
    for picks in lineup.values():
        for pick in picks:
            ref = pick["import"]
            number = challenge_ids(ref["dojo"], ref["module"]).get(ref["challenge"])

            if number is not None:
                excluded.add(number)

    if rejected:
        pool, index = rejected
        picks = lineup[pool]
        slugs = {p["import"]["challenge"] for i, p in enumerate(picks) if i != index}
        replacement = draw(pools[pool], excluded, 1, reserved_slugs=slugs)

        if not replacement:
            raise RuntimeError(f"No replacement available in {pool}")

        picks[index] = replacement.popitem()[1]
        write_challenges(pool, picks)

        return

    counts = {pool: len(picks) for pool, picks in lineup.items()}
    fresh = draw_week(pools, excluded, counts)

    if not any(fresh.values()):
        raise RuntimeError("No alternative lineup available")

    for pool, picks in fresh.items():
        write_challenges(pool, picks)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def push(message):
    git("add", "community", "official", "history.yml", "blacklist.yml")
    git("commit", "-m", message)
    git("push", "origin", "HEAD")


def already_published(dojo):
    live = {module["id"]: module for module in published_modules(dojo)}

    for local in published_modules(None):
        module = live.get(local["id"])

        if not module:
            return False

        if (module.get("description") or "").strip() != local["description"].strip():
            return False

        actual = [(c["id"], c["name"]) for c in module["challenges"]]
        expected = [(c["import"]["challenge"], c["name"]) for c in local["challenges"]]

        if actual != expected:
            return False

    return True


def update(dojo, code):
    response = requests.post(
        f"https://pwn.college/dojo/{dojo}/update/{code}", timeout=60
    )

    if response.status_code >= 500:
        raise requests.HTTPError(f"HTTP {response.status_code}")

    data = response.json()

    if response.ok and data.get("success"):
        return

    error = data.get("error", f"HTTP {response.status_code}")
    denied = error.startswith("Import disallowed")
    missing = error.startswith("Import challenge ") and error.endswith(
        " does not exist"
    )

    if response.status_code == 400 and (denied or missing):
        return error

    raise RuntimeError(error)


def publish(dojo, code, rotation):
    pools = None

    for attempt in range(RETRIES + 1):
        try:
            error = update(dojo, code)
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            reason = (
                str(exc) if isinstance(exc, requests.HTTPError) else type(exc).__name__
            )

            if attempt == RETRIES:
                # The server may have committed before we lost the response.
                if rotation and already_published(dojo):
                    return

                raise RuntimeError(reason) from None

            print(f"{reason}. Retrying the same lineup.", flush=True)
            time.sleep(2**attempt)
            continue

        if not error:
            return

        if not rotation:
            raise RuntimeError(error)

        lineup = {
            module["id"]: module["challenges"] for module in published_modules(None)
        }
        rejected = rejected_import(error, lineup)

        if rejected and error.startswith("Import disallowed"):
            pool, index = rejected
            blacklist(lineup[pool][index]["import"])

        if attempt == RETRIES:
            raise RuntimeError(error)

        print(error, flush=True)

        if pools is None:
            pools, excluded = selection_pools(dojo)
            excluded.update(yaml.safe_load(Path("history.yml").read_text()) or [])

        reroll(lineup, rejected, pools, excluded)
        push("Replace rejected imports")


if __name__ == "__main__":
    rotation = os.environ["GITHUB_EVENT_NAME"] == "push"

    if rotation and git("rev-parse", "HEAD") != os.environ["GITHUB_SHA"]:
        raise RuntimeError("Rotation is no longer the latest commit")

    try:
        publish(os.environ["DOJO_ID"], os.environ["UPDATE_CODE"], rotation)
    except Exception:
        if rotation:
            git(
                "restore",
                "--source",
                os.environ["GITHUB_SHA"] + "^",
                "community",
                "official",
                "history.yml",
            )
            push("Restore previous Spotlight lineup")

        raise
