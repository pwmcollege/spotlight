import os
import time

import catalog
import repository
import requests
from lineup import reroll, selection_pools


def rejected_import(error, lineup):
    for pool, picks in lineup.items():
        for index, pick in enumerate(picks):
            ref = pick["import"]
            dojo, module, slug = ref["dojo"], ref["module"], ref["challenge"]

            # Dojo reports a nested model repr for disallowed imports.
            source = f"reference_id={dojo!r}> id={module!r}> id={slug!r} challenge_id="

            if source in error or f"`{dojo}/{module}/{slug}`" in error:
                return pool, index


def already_published(dojo):
    live = catalog.live_modules(dojo)

    for pool, committed in repository.checked_out_modules().items():
        module = live.get(pool)

        if not module:
            return False

        if (module.get("description") or "").strip() != committed[
            "description"
        ].strip():
            return False

        actual = [(c["id"], c["name"]) for c in module["challenges"]]
        expected = [
            (c["import"]["challenge"], c["name"]) for c in committed["challenges"]
        ]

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
    retries = int(os.getenv("RETRY_COUNT") or 3)

    if retries < 0:
        raise ValueError("RETRY_COUNT must be nonnegative")

    pools = None

    for attempt in range(retries + 1):
        try:
            error = update(dojo, code)
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as exc:
            reason = (
                str(exc) if isinstance(exc, requests.HTTPError) else type(exc).__name__
            )

            if attempt == retries:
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
            pool: module["challenges"]
            for pool, module in repository.checked_out_modules().items()
        }
        rejected = rejected_import(error, lineup)

        if rejected and error.startswith("Import disallowed"):
            pool, index = rejected
            repository.blacklist(lineup[pool][index]["import"])

        if attempt == retries:
            raise RuntimeError(error)

        print(error, flush=True)

        if pools is None:
            pools, excluded = selection_pools(dojo)
            excluded.update(repository.read_history())

        repository.write_lineup(reroll(lineup, rejected, pools, excluded))
        repository.push("Replace rejected imports")


if __name__ == "__main__":
    rotation = os.environ["GITHUB_EVENT_NAME"] == "push"

    if rotation and repository.git("rev-parse", "HEAD") != os.environ["GITHUB_SHA"]:
        raise RuntimeError("Rotation is no longer the latest commit")

    repository.create_blacklist_if_missing()

    try:
        publish(os.environ["DOJO_ID"], os.environ["UPDATE_CODE"], rotation)
    except Exception:
        if rotation:
            repository.git(
                "restore",
                "--source",
                os.environ["GITHUB_SHA"] + "^",
                "community",
                "official",
                "history.yml",
            )
            repository.push("Restore previous Spotlight lineup")

        raise
