"""Navigation tab registry and per-request visibility resolution.

The nav renders on every page, so the settings it depends on are read once
and cached at module level; every settings write path that can change a
nav-relevant value calls `invalidate_cache()`.

Visibility is presentation only for manual hiding and the `requires` check —
a hidden tab's route keeps serving. A **disabled feature** is not presentation:
it gates the tab's routes too (`app.features.require_feature`), so dropping
its tab here is just the nav agreeing with what the route already refuses.
Role gating is the other exception: it mirrors the security rules the
routers already enforce and always wins over the visibility config.
"""

import json
import logging
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from app import browse_filters

from app.features import FEATURES, feature_enabled
from app.i18n import N_
from app.row_ids import SQLITE_INT_MAX
from app.services import browse_query, series_names

logger = logging.getLogger(__name__)

# NAV_TABS key -> the feature key that owns it, derived from the registry so
# there is exactly one place that maps a tab to its feature.
_TAB_FEATURE = {tab: key for key, f in FEATURES.items() for tab in f.nav_tabs}

# `menu: "account"` puts a tab in the account dropdown instead of the tab row.
# It is a rendering destination, not a second kind of tab: role gating, the
# `requires` check and manual hiding all still run in `visible_tabs`. Declared
# here so the templates ask the registry rather than testing for a key by name
# — base.html used to skip `settings` with a hardcoded comparison in two
# places, which is one place too many the moment a second tab moves.
#
# `group: "<key>"` is the opposite destination: the tab stays *in the row*,
# inside the named disclosure from NAV_GROUPS. `menu` means "not in the row";
# `group` means "in the row, inside this disclosure". A tab never has both.
# Members of a group must be contiguous here, since `nav_row` places the
# disclosure at its first member's position. Labels stay in `N_()` and are
# translated by the template, never at module level.
#
# `flag: "<user key>"` is one more condition, after the role: the tab shows
# only when the resolved user dict carries that key truthy. It is read from
# the per-request user (`auth.resolve_memberships`), never from the cached
# settings, so a change takes effect on the next request. Gift ideas uses it:
# only a viewer the owner allowed (`can_see_wishlist`) sees the tab.
NAV_GROUPS = {"explore": N_("Explore"), "tools": N_("Tools")}

NAV_TABS = [
    {"key": "browse", "label": N_("Browse"), "path": "/browse"},
    {"key": "scan", "label": N_("Scan"), "path": "/scan", "roles": ("admin", "editor")},
    {"key": "series", "label": N_("Series"), "path": "/series", "group": "explore"},
    {"key": "music", "label": N_("Music"), "path": "/music", "group": "explore"},
    {"key": "periodicals", "label": N_("Periodicals"), "path": "/periodicals",
     "group": "explore"},
    {"key": "stats", "label": N_("Stats"), "path": "/stats", "group": "explore"},
    {"key": "journal", "label": N_("Journal"), "path": "/journal",
     "roles": ("admin", "editor", "viewer"), "group": "explore"},
    {"key": "intake", "label": N_("Intake"), "path": "/intake", "roles": ("admin", "editor"),
     "requires": "vision", "group": "tools"},
    {"key": "shelf-fill", "label": N_("Arrange a physical shelf"), "path": "/shelf-fill",
     "roles": ("admin", "editor"), "group": "tools"},
    {"key": "store", "label": N_("Check a book in a bookstore"), "path": "/store"},
    {"key": "gifts", "label": N_("Gift ideas"), "path": "/gifts", "roles": ("viewer",),
     "flag": "can_see_wishlist"},
    {"key": "discover", "label": N_("Discover"), "path": "/discover", "requires": "hardcover"},
    {"key": "trash", "label": N_("Trash"), "path": "/trash", "roles": ("admin", "editor"),
     "menu": "account", "heading": N_("Library")},
    {"key": "labels", "label": N_("Labels"), "path": "/labels", "roles": ("admin", "editor"),
     "menu": "account", "heading": N_("Library")},
    {"key": "audits", "label": N_("Audits"), "path": "/audits", "roles": ("admin", "editor"),
     "menu": "account", "heading": N_("Library")},
    {"key": "borrow_requests", "label": N_("Borrow requests"), "path": "/borrow-requests",
     "roles": ("admin", "editor"), "menu": "account", "heading": N_("Library")},
    {"key": "duplicates", "label": N_("Catalogue quality"), "path": "/duplicates", "roles": ("admin",)},
    # Settings serves both the library's owner ("admin") and the server admin
    # (Households 2a); Logs is an instance duty, server admins only.
    {"key": "settings", "label": N_("Settings"), "path": "/settings", "roles": ("admin",),
     "server_admin": True, "menu": "account", "heading": N_("Administration")},
    {"key": "logs", "label": N_("Logs"), "path": "/logs", "roles": (), "server_admin": True,
     "menu": "account", "heading": N_("Administration")},
]

# The page that controls visibility must stay reachable, and so must the
# collection itself — neither can be hidden, however the form is submitted.
ALWAYS_VISIBLE = ("browse", "settings")

HIDEABLE_TABS = [t for t in NAV_TABS if t["key"] not in ALWAYS_VISIBLE]
HIDEABLE_KEYS = frozenset(t["key"] for t in HIDEABLE_TABS)

# Every settings key the nav depends on, read together so one cold read
# covers a whole page render.
NAV_SETTING_KEYS = (
    "vision_provider",
    "anthropic_api_key",
    "openai_api_key",
    "hardcover_token",
    "nav_hidden_tabs",
)

_cached_settings: dict[str, str] | None = None


def invalidate_cache() -> None:
    """Drop the cached settings so the next render re-reads them."""
    global _cached_settings
    _cached_settings = None


def _nav_settings() -> dict[str, str]:
    """Nav-relevant settings, with env overrides applied and secrets decrypted.

    Read through `get_setting` rather than the raw table so an env-provided
    token counts as configured and `hardcover_token` is decrypted.
    """
    global _cached_settings
    if _cached_settings is None:
        from app.database import get_db, get_setting
        try:
            with get_db() as db:
                _cached_settings = {k: get_setting(db, k) for k in NAV_SETTING_KEYS}
        except Exception:
            # A nav that can't read settings must not take the page down;
            # fall back to "nothing configured, nothing hidden" for this
            # render and try again on the next one.
            logger.warning("Could not read nav settings; falling back to defaults", exc_info=True)
            return {k: "" for k in NAV_SETTING_KEYS}
    return _cached_settings


def _is_configured(requirement: str, settings: dict[str, str]) -> bool:
    """Whether an integration is set up enough for its tab to do anything.

    Mirrors what each feature itself enforces before running: the vision
    backends' hard requirements (`app/services/vision.py`) and the presence
    of a Hardcover token.
    """
    if requirement == "vision":
        provider = (settings.get("vision_provider") or "").strip()
        if provider == "anthropic":
            return bool((settings.get("anthropic_api_key") or "").strip())
        if provider == "openai":
            return bool((settings.get("openai_api_key") or "").strip())
        if provider == "ollama":
            return True  # URL and model both have defaults
        return False
    if requirement == "hardcover":
        return bool((settings.get("hardcover_token") or "").strip())
    return True  # an unknown requirement never hides a tab


# What each requirement needs, for the settings UI's explanatory hint.
REQUIREMENT_LABELS = {
    "vision": N_("a vision provider"),
    "hardcover": N_("a Hardcover token"),
}


def hideable_tab_states(settings: dict[str, str] | None = None) -> list[dict]:
    """Each hideable tab with both inputs to its visibility.

    -> {"key", "label", "hidden", "available", "requirement_label",
        "feature_off", "feature_label"}

    `available` is the auto-hide input (integration configured or not);
    `hidden` is the manual-hide input (the settings checkbox). The two are
    independent — a tab can be checked visible but still unavailable, or
    manually hidden despite being fully configured. `feature_off` is a third,
    independent input: whether the tab's owning feature (if any) is turned
    off in Features — a disabled feature's tab reads as turned off there
    rather than as visible, regardless of `hidden`/`available`. Callers
    combine these as needed; this just reports them so the UI can explain
    the difference.
    """
    if settings is None:
        settings = _nav_settings()
    hidden = hidden_keys(settings)
    states = []
    for tab in HIDEABLE_TABS:
        requires = tab.get("requires")
        available = _is_configured(requires, settings) if requires else True
        feature = _TAB_FEATURE.get(tab["key"])
        feature_off = bool(feature) and not feature_enabled(feature)
        states.append({
            "key": tab["key"],
            "label": tab["label"],
            "hidden": tab["key"] in hidden,
            "available": available,
            "requirement_label": REQUIREMENT_LABELS.get(requires, ""),
            "feature_off": feature_off,
            "feature_label": FEATURES[feature].label if feature else "",
        })
    return states


def hidden_keys(settings: dict[str, str] | None = None) -> set[str]:
    """The manually hidden tab keys, tolerating absent or malformed values."""
    raw = (settings if settings is not None else _nav_settings()).get("nav_hidden_tabs")
    if not raw:
        return set()
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        logger.warning("nav_hidden_tabs is not valid JSON; ignoring it")
        return set()
    if not isinstance(parsed, list):
        return set()
    return {k for k in parsed if isinstance(k, str) and k in HIDEABLE_KEYS}


def visible_tabs(user: dict | None) -> list[dict]:
    """The tabs this user should see: role AND flag AND integration AND not hidden."""
    settings = _nav_settings()
    hidden = hidden_keys(settings)
    role = (user or {}).get("role")
    server_admin = bool((user or {}).get("is_server_admin"))
    tabs = []
    from app.config import collection_mode
    for tab in NAV_TABS:
        if collection_mode() and tab["key"] in ("journal", "shelf-fill", "labels", "audits"):
            continue
        roles = tab.get("roles")
        # `server_admin`: the tab also shows to a server admin; with empty
        # `roles` it shows to server admins only.
        allowed = (role in roles) if roles else not tab.get("server_admin")
        if (roles or tab.get("server_admin")) and not (allowed or (tab.get("server_admin") and server_admin)):
            continue
        flag = tab.get("flag")
        if flag and not (user or {}).get(flag):
            continue
        requires = tab.get("requires")
        if requires and not _is_configured(requires, settings):
            continue
        feature = _TAB_FEATURE.get(tab["key"])
        if feature and not feature_enabled(feature):
            continue
        if tab["key"] in hidden:
            continue
        tabs.append({
            "key": tab["key"],
            "label": tab["label"],
            "path": tab["path"],
            "menu": tab.get("menu", ""),
            "heading": tab.get("heading", ""),
            "group": tab.get("group", ""),
        })
    return tabs


def nav_row(tabs: list[dict]) -> list[dict]:
    """Fold the visible tabs into the entries the tab row renders.

    Pure: no settings, no DB, no request. Takes the list `visible_tabs`
    returns and skips `menu` tabs. Entries keep registry order; a group sits
    where its first visible member sits.

    -> [{"kind": "tab", "tab": tab}
        | {"kind": "group", "key", "label", "members": [tab, ...], "paths": [path, ...]}]

    A group with one visible member is emitted as that member's plain tab,
    since a disclosure with a single item is just a longer way to click it.
    A group with none emits nothing.
    """
    members: dict[str, list[dict]] = {}
    for tab in tabs:
        if tab.get("menu"):
            continue
        group = tab.get("group")
        if group in NAV_GROUPS:
            members.setdefault(group, []).append(tab)
    row: list[dict] = []
    placed: set[str] = set()
    for tab in tabs:
        if tab.get("menu"):
            continue
        group = tab.get("group")
        if group not in NAV_GROUPS:
            row.append({"kind": "tab", "tab": tab})
        elif group not in placed:
            placed.add(group)
            found = members[group]
            if len(found) == 1:
                row.append({"kind": "tab", "tab": found[0]})
            else:
                row.append({
                    "kind": "group",
                    "key": group,
                    "label": NAV_GROUPS[group],
                    "members": found,
                    "paths": [t["path"] for t in found],
                })
    return row


# Where the item-detail "back" link goes when arriving from somewhere other
# than Browse. This is a whitelist, not an echo: `back_target` is the only
# way a `?from=` value may influence emitted HTML, and any key not listed
# here — including anything crafted to look like a URL or path — silently
# degrades to the default with no `from=` param emitted at all.
BACK_TARGETS = {
    "recent": ("/", N_("Recently added")),
    "catalogue": ("/catalogue", N_("Back to collection")),
    "browse": ("/browse", N_("Advanced catalogue")),
    "books": ("/catalogue?book_group=books", N_("Novels")),
    "bd": ("/catalogue?book_group=bd", N_("Franco-Belgian comics")),
    "comics": ("/catalogue?book_group=comics", N_("Comic books")),
    "manga": ("/catalogue?book_group=manga", N_("Mangas")),
    "buy": ("/to-buy", N_("To buy")),
    "series": ("/series", N_("Back to series")),
    "stats": ("/stats", N_("Back to stats")),
    "wrapup": ("/stats/wrapup", N_("Stats")),
    "journal": ("/journal", N_("Journal")),
    "scan": ("/scan", N_("Scan")),
    "intake": ("/intake", N_("Intake")),
    "shelf-fill": ("/shelf-fill", N_("Arrange a physical shelf")),
    "duplicates": ("/duplicates", N_("Catalogue quality")),
    "borrow_requests": ("/borrow-requests", N_("Borrow requests")),
    "gifts": ("/gifts", N_("Gift ideas")),
    "trash": ("/trash", N_("Trash")),
    "audits": ("/audits", N_("Audits")),
    "location": ("/settings", N_("Locations")),
    "periodicals": ("/periodicals", N_("Periodicals")),
    "music": ("/music", N_("Music")),
}
DEFAULT_BACK_TARGET = ("/browse", N_("Back to collection"))


def back_target(key: str | None) -> dict:
    """Resolve a `?from=` value to a safe back-navigation target.

    Returns `{"key": ..., "path": ..., "label": ...}`. A valid key is
    normalized and echoed back so templates can propagate it further; any
    other value (absent, unknown, or hostile — `//evil.com`,
    `javascript:alert(1)`, `../../etc`, etc.) resolves to the `/browse`
    default with `key` set to `""`, so callers never render it into a URL.
    """
    if isinstance(key, str) and key in BACK_TARGETS:
        path, label = BACK_TARGETS[key]
        return {"key": key, "path": path, "label": label}
    path, label = DEFAULT_BACK_TARGET
    return {"key": "", "path": path, "label": label}


def library_back(params, *, default=""):
    """Build an internal link and the state to carry through catalogue pages."""
    back = back_target(params.get("from") or default)
    key = back["key"]
    state = {}
    if key in (*browse_filters.BOOK_GROUPS, "catalogue", "recent"):
        for field, choices in (
            ("series_scope", browse_filters.SERIES_SCOPES),
            ("layout", ("covers", "titles", "list")),
            ("order", ("title", "authors", "publish_year")),
            ("direction", ("asc", "desc")),
        ):
            if params.get(field) in choices:
                state[field] = params[field]
    if key in (*browse_filters.BOOK_GROUPS, "catalogue", "journal", "duplicates", "buy"):
        page = str(params.get("page", ""))
        if page.isascii() and page.isdecimal() and len(page) <= 9 and int(page) > 1:
            state["page"] = page
    if key == "buy" and params.get("book_group") in (*browse_filters.BOOK_GROUPS, "all"):
        state["book_group"] = params["book_group"]
    if key in ("recent", "series") and params.get("book_group") in browse_filters.BOOK_GROUPS:
        state["book_group"] = params["book_group"]
    if key == "series" and params.get("completion") in ("complete", "incomplete"):
        state["completion"] = params["completion"]
    if key == "wrapup":
        period = params.get("period", "")
        if period.isascii() and len(period) in (4, 7) and period.replace("-", "", 1).isdecimal():
            state["period"] = period
    if key == "journal" and params.get("kind") in ("note", "quote"):
        state["kind"] = params["kind"]
    if key == "duplicates" and params.get("field") in ("title", "authors", "isbn"):
        state["field"] = params["field"]
    query = params.get("q", "").strip()[:1000]
    if query and key in (*browse_filters.BOOK_GROUPS, "catalogue", "buy", "series"):
        state["q"] = query
    path_param = {
        "location": ("location_id", "/locations/{}/arrange"),
        "audits": ("audit_id", "/audits/{}"),
        "periodicals": ("publication_id", "/periodicals/{}"),
        "music": ("release_item_id", "/music/item/{}"),
    }.get(key)
    if path_param:
        field, path = path_param
        value = str(params.get(field, ""))
        if value.isascii() and value.isdecimal() and len(value) <= 19 and 0 < int(value) <= SQLITE_INT_MAX:
            back["path"] = path.format(value)
            back["query"] = urlencode({"from": key, field: value})
            return back
    if key == "browse":
        state.update(browse_query.navigation_state(
            browse_query.read_values(params), all_libraries=params.get("all_libraries") == "1"
        ))
    if state:
        separator = "&" if "?" in back["path"] else "?"
        back["path"] += separator + urlencode(state)
    back["query"] = urlencode({"from": key, **state}) if key else ""
    return back


def browse_item_query(values, params):
    state = browse_query.navigation_state(values, all_libraries=params.get("all_libraries") == "1")
    return urlencode({"from": "browse", **state})


def item_back(params, *, db=None):
    back = library_back(params)
    back["origin_query"] = back["query"]
    series = params.get("via_series", "").strip()[:1000]
    if back["key"] and series and series not in (".", "..") and feature_enabled("series"):
        if db is not None and not db.execute(
            "SELECT 1 FROM items_live WHERE " + series_names.MATCH_SQL.format(col="series_name") + " LIMIT 1",
            (series_names.key(series),),
        ).fetchone():
            return back
        query = back["query"]
        back["path"] = f"/series/{quote(series, safe='')}?{query}"
        back["label"] = series
        back["series_detail"] = True
        back["query"] = f"{query}&{urlencode({'via_series': series})}"
    return back


def item_page_params(request, item_id):
    """Use HTMX's page context only when the action came from this item's page."""
    try:
        current = urlsplit(request.headers.get("HX-Current-URL", ""))
    except ValueError:
        return None
    if not current.path.endswith(f"/item/{item_id}"):
        return None
    return dict(parse_qsl(current.query[:12000]))


def item_url(item_id, params, **notice):
    """Build a local item URL from validated navigation parameters."""
    query = item_back(params)["query"]
    suffix = "&".join(part for part in (query, urlencode(notice)) if part)
    return f"/item/{item_id}" + (f"?{suffix}" if suffix else "")


def htmx_item_url(request, item_id):
    return item_url(item_id, item_page_params(request, item_id) or {})
