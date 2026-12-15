import os
import random
from collections import deque

import catalog
import repository


def blocked_ids(rule):
    dojo = rule["dojo"]

    if "challenge" in rule:
        # A previously rejected challenge may have been removed since then.
        number = catalog.challenge_id(rule)

        if number is None:
            print(f"Excluded challenge unavailable: {rule}")

            return set()

        return {number}

    blocked = set()
    source = catalog.modules(dojo)
    module_ids = [rule["module"]] if "module" in rule else source

    for module in module_ids:
        if not source[module]:
            continue

        ids = catalog.challenge_ids(dojo, module)

        for slug in source[module]:
            if slug not in ids:
                raise ValueError(f"Unknown excluded challenge: {dojo}/{module}/{slug}")

            blocked.add(ids[slug])

    return blocked


def selection_pools(destination):
    allow_courses = (os.getenv("ALLOW_COURSE_DOJOS") or "false").lower()

    if allow_courses not in ("true", "false"):
        raise ValueError("ALLOW_COURSE_DOJOS must be true or false")

    config = repository.read_blacklist()
    blacklist = config["blacklist"]
    course_dojos = config.get("course_dojos", [])
    blocked = {rule["dojo"] for rule in blacklist if "module" not in rule}
    dojos = catalog.fetch("dojos", "dojos")
    random.shuffle(dojos)

    pools = {"community": [], "official": []}

    for dojo in dojos:
        source = dojo["id"]
        kind = dojo["type"]

        if (
            source == destination
            or source in blocked
            or kind not in ("public", "welcome", "topic", "course")
        ):
            continue

        if allow_courses == "false" and (
            source in course_dojos or catalog.is_course(dojo)
        ):
            continue

        if kind == "public" or (kind == "course" and not dojo["official"]):
            pools["community"].append(source)
        else:
            pools["official"].append(source)

    excluded = set().union(*(blocked_ids(rule) for rule in blacklist))

    return pools, excluded


def draw(dojos, excluded, count, picks=None, *, reserved_slugs=()):
    sources = deque(catalog.candidates(dojo) for dojo in dojos)
    picks = dict(picks or {})
    slugs = {pick["import"]["challenge"] for pick in picks.values()}
    slugs.update(reserved_slugs)

    # Give each dojo a turn before taking a second pick from any dojo.
    while sources and len(picks) < count:
        source = sources.popleft()

        for number, pick in source:
            slug = pick["import"]["challenge"]

            if number in excluded or number in picks or slug in slugs:
                continue

            picks[number] = pick
            slugs.add(slug)
            sources.append(source)
            break

    return picks


def draw_week(pools, excluded, counts):
    official = draw(pools["official"], excluded, counts["official"])
    community = draw(
        pools["community"], excluded | official.keys(), counts["community"]
    )

    if official and len(community) < counts["community"]:
        # A challenge shared by both pools may be needed to fill Community.
        community = draw(pools["community"], excluded, counts["community"], community)
        shared = official.keys() & community.keys()

        if shared:
            for number in shared:
                del official[number]

            official = draw(
                pools["official"],
                excluded | community.keys(),
                counts["official"],
                official,
            )

    return {"community": list(community.values()), "official": list(official.values())}


def reroll(lineup, rejected, pools, excluded):
    # Keep attempted IDs out of subsequent draws, but never put them in history.
    for picks in lineup.values():
        for pick in picks:
            number = catalog.challenge_id(pick["import"])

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

        return {pool: picks}

    counts = {pool: len(picks) for pool, picks in lineup.items()}
    fresh = draw_week(pools, excluded, counts)

    if not any(fresh.values()):
        raise RuntimeError("No alternative lineup available")

    return fresh
