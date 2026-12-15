import random
from functools import cache

import requests
from bs4 import BeautifulSoup
from bs4.filter import SoupStrainer


def fetch(path, key):
    response = requests.get(f"https://pwn.college/pwncollege_api/v1/{path}", timeout=30)
    response.raise_for_status()

    data = response.json()

    if not data["success"]:
        raise RuntimeError(data["error"])

    return data[key]


def is_course(dojo):
    if dojo["type"] == "course":
        return True

    response = requests.get(
        f"https://pwn.college/pwncollege_api/v1/dojos/{dojo['id']}/course", timeout=30
    )

    if (
        response.status_code == 404
        and response.json().get("error") == "This dojo is not a course"
    ):
        return False

    response.raise_for_status()

    if not response.json()["success"]:
        raise ValueError(f"Could not check course status for {dojo['id']}")

    return True


@cache
def modules(dojo):
    return {
        module["id"]: {
            challenge["id"]: challenge["name"] for challenge in module["challenges"]
        }
        for module in fetch(f"dojos/{dojo}/modules", "modules")
    }


@cache
def challenge_ids(dojo, module):
    # The module page exposes the numeric ID shared by every import of a challenge.
    page = requests.get(f"https://pwn.college/{dojo}/{module}/", timeout=30)

    if page.status_code in (401, 403, 404):
        return {}

    page.raise_for_status()
    html = BeautifulSoup(page.content, "html.parser", parse_only=SoupStrainer("input"))

    return {
        field.find_previous_sibling("input")["value"]: int(field["value"])
        for field in html.select('input[id="challenge"] + input[id="challenge-id"]')
        if field.get("value")
    }


def live_modules(dojo):
    return {
        module["id"]: module
        for module in fetch(f"dojos/{dojo}/modules", "modules")
        if module["id"] in ("community", "official")
    }


def challenge_id(ref):
    return challenge_ids(ref["dojo"], ref["module"]).get(ref["challenge"])


def candidates(dojo):
    choices = [
        (module, slug, name)
        for module, challenges in modules(dojo).items()
        for slug, name in challenges.items()
    ]
    random.shuffle(choices)

    for module, slug, name in choices:
        ref = {"dojo": dojo, "module": module, "challenge": slug}
        number = challenge_id(ref)

        if number is not None:
            yield number, {"import": ref, "name": name}
