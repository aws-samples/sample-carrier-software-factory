"""EE (#80, step 15 of ``docs/designs/factory-lifecycle.md``): "New product on the factory".

The button above the welcome screen opens a chat in this gateway whose first message
starts a new project: it names the installer's tools that ``install.sh factory`` put next
to the radar (decision 6: ``<home>/apps/issue-radar-ee/data/package/``) and the start mode
of the factory skill there (``skills/kirocrew-factory/start.md``). The agent's first reply
is that skill's opening message, with every question.

``POST /factory/start`` builds that first message; the page never builds it, as for the
design chat (``ee_design.start``). #299: "Set the factory up on an existing repository" beside
it opens the same kind of chat for a repository the person already has: ``POST
/factory/configure`` names the same tools and the configure mode of the skill
(``skills/kirocrew-factory/configure.md``), and the agent first asks for the repository's
address. A gateway without the tools, such as a person's own
gateway the factory was never installed into, is refused with ``factory_tools_missing``
and what to do: the start runs only in a factory gateway (decision 7).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

#: Where ``install.sh factory`` puts the bundle's tools, inside the app's data folder.
PACKAGE = "package"
#: The start mode of the factory skill, inside the tools.
START_SKILL = Path("skills") / "kirocrew-factory" / "start.md"
#: The configure mode of the factory skill, for a repository that already exists (#299).
CONFIGURE_SKILL = Path("skills") / "kirocrew-factory" / "configure.md"


def tools_dir() -> Path:
    """This gateway's copy of the installer's tools (it may not exist)."""
    from .store import APP_NAME, app_data_dir

    return app_data_dir(APP_NAME) / PACKAGE


def prompt(tools: Path) -> str:
    """The chat's first message: where the tools are and which mode to follow."""
    skill = tools / START_SKILL
    return (
        "Start a new project on the factory.\n\n"
        f"The installer's tools of this factory gateway are in `{tools}` (skills, templates and the package, "
        "with their `SHA256SUMS`).\n"
        f"Read `{skill}` and follow it from step 1. Your first reply is its opening message, with every "
        "question; then wait for my answers."
    )


def connected_addresses() -> list[str]:
    """#686: the addresses of the repositories already connected on this gateway (GitHub and
    GitLab, the code hosts the factory runs on), in the radar's own order. An unreadable config
    names none: the chat then asks for the address, as before."""
    from . import store

    try:
        repos = store.list_connected_repos()
    except Exception:  # noqa: BLE001 - the address is a help, never a reason the chat fails
        return []
    out = []
    for entry in repos:
        if not isinstance(entry, dict) or entry.get("provider") not in ("github", "gitlab"):
            continue
        host, owner, repo = (str(entry.get(k) or "") for k in ("host", "owner", "repo"))
        if host and owner and repo and not any(c in host + owner + repo for c in "`\n\r "):
            out.append(f"https://{host}/{owner}/{repo}")
    return out


#: #686: the agent's line "You need to do nothing until then" stayed while its questions followed.
NO_IDLE_PROMISE = ("While a question of yours is still to come, never tell me that I have nothing to do.")


def configure_prompt(tools: Path, addresses: list[str] | None = None) -> str:
    """The first message of the configure chat (#299): the tools, the configure mode, the
    repository's address asked first. #686: with a repository already connected on this
    gateway, the message names its address and the agent asks whether it is the one."""
    skill = tools / CONFIGURE_SKILL
    addresses = addresses or []
    if len(addresses) == 1:
        ask = (f"This gateway already has `{addresses[0]}` connected. First ask me whether to set the "
               "factory up on it or on another repository, and wait for my answer; then go on as it says.")
    elif addresses:
        named = ", ".join(f"`{a}`" for a in addresses)
        ask = (f"This gateway already has these repositories connected: {named}. First ask me which of them, "
               "or which other repository's address on the code host, and wait for my answer; then go on as "
               "it says.")
    else:
        ask = ("First ask me for the repository's address on the code host, and wait for my answer; then go "
               "on as it says.")
    return (
        "Set the factory up on an existing repository.\n\n"
        f"The installer's tools of this factory gateway are in `{tools}` (skills, templates and the package, "
        "with their `SHA256SUMS`).\n"
        f"Read `{skill}` and follow it. {ask} {NO_IDLE_PROMISE}"
    )


def _tools_with(skill: Path, what: str) -> Path:
    from .ee_setup_routes import SetupError

    tools = tools_dir()
    if not (tools / skill).is_file():
        raise SetupError(409, "factory_tools_missing",
                         f"this gateway has no factory tools ({tools / skill} is missing): {what} "
                         "in a factory gateway, which `install.sh factory` makes with the tools in it")
    return tools


def start(_body: dict[str, Any]) -> dict[str, Any]:
    """``POST /factory/start``: the first message of a new project's start chat."""
    tools = _tools_with(START_SKILL, "a new product starts")
    return {"tools": str(tools), "skill": str(tools / START_SKILL), "prompt": prompt(tools)}


def configure(_body: dict[str, Any]) -> dict[str, Any]:
    """``POST /factory/configure`` (#299): the first message of an existing repository's
    configure chat."""
    tools = _tools_with(CONFIGURE_SKILL, "the factory is set up on a repository")
    return {"tools": str(tools), "skill": str(tools / CONFIGURE_SKILL),
            "prompt": configure_prompt(tools, connected_addresses())}


def here() -> dict[str, Any]:
    """``GET /factory`` (#335): what the page needs before a factory chat opens.

    ``factory``: this gateway has the tools of both start modes, so the page offers the two
    buttons as its first choice. ``trust``: whether the page sets a new chat to Trust. Not on
    a gateway whose config already turns every approval card off (#304): there every chat is
    without cards, and a chat's Trust would end that grant for all the others."""
    from .core_compat import cards_off_for_good

    tools = tools_dir()
    off = cards_off_for_good()
    return {"factory": (tools / START_SKILL).is_file() and (tools / CONFIGURE_SKILL).is_file(),
            "cards_off": off, "trust": not off}


ROUTES = (("POST", "/factory/start", "factory_start", start, (), True),
          ("POST", "/factory/configure", "factory_configure", configure, (), True),
          ("GET", "/factory", "factory_here", here, (), False))
