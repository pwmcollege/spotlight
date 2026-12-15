import os
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import catalog
import repository
from lineup import draw_week, selection_pools


def rotate():
    dojo = os.environ["DOJO_ID"]
    counts = {
        "community": int(os.environ["COMMUNITY_COUNT"]),
        "official": int(os.environ["OFFICIAL_COUNT"]),
    }

    if min(counts.values()) < 0 or not any(counts.values()):
        raise ValueError("Counts must be nonnegative and at least one must be positive")

    now = datetime.now(ZoneInfo("America/Los_Angeles"))
    today = (now - timedelta(hours=13, minutes=37)).date()
    sunday = today - timedelta(days=today.isoweekday() % 7)
    edition = f"Week of {sunday}"
    previous = catalog.live_modules(dojo)

    if (
        os.environ["GITHUB_EVENT_NAME"] == "schedule"
        and previous.keys() == counts.keys()
        and all(
            (module.get("description") or "").strip() == edition
            for module in previous.values()
        )
    ):
        print(f"{edition} already selected.")

        return

    published = set()

    for pool, module in previous.items():
        ids = catalog.challenge_ids(dojo, pool)
        published.update(ids[pick["id"]] for pick in module["challenges"])

    pools, blocked = selection_pools(dojo)
    history = repository.read_history() | published
    lineup = draw_week(pools, blocked | history, counts)

    if not any(lineup.values()):
        if not history:
            raise ValueError("Both pools are empty and history is blank")

        # Prefer a new lineup across the cycle boundary when another pick exists.
        if published and published != history:
            lineup = draw_week(pools, blocked | published, counts)

        if not any(lineup.values()):
            lineup = draw_week(pools, blocked, counts)

        if not any(lineup.values()):
            raise ValueError("Both pools are empty even without history")

        history.clear()
        print("Both pools exhausted. Starting a new cycle.")

    repository.write_lineup(lineup, edition=edition, history=history)
    repository.push(datetime.now(UTC).date().isoformat())


if __name__ == "__main__":
    repository.create_blacklist_if_missing()
    rotate()
