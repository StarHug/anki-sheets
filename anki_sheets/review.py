"""Review a few cards from the sheet in Anki's own reviewer.

Anki can only review an arbitrary set of cards through a filtered deck, so this
makes a temporary one ("IchiSheet review"), opens the reviewer on it, and removes
it again when the review ends. Removing a filtered deck sends its cards back to
their home decks. The deck's id is remembered in the profile, so a deck left
behind by a crash is cleaned up the next time the profile opens.
"""

from __future__ import annotations

from aqt import gui_hooks, mw
from aqt.utils import tooltip

NAME = "IchiSheet review"
KEY = "ankiSheetsReview"
_active: dict = {}


def _remove(did) -> None:
    """Delete a deck only if it is a filtered deck this add-on made."""
    if not did or mw.col is None:
        return
    deck = mw.col.decks.get(did, default=False)
    if deck and deck.get("dyn") and str(deck.get("name", "")).startswith(NAME):
        mw.col.decks.remove([did])


def cleanup_leftover() -> None:
    did = mw.pm.profile.get(KEY) if mw.pm and mw.pm.profile is not None else None
    if did:
        _remove(did)
        mw.pm.profile[KEY] = None


def start(nids: list, reschedule: bool) -> str | None:
    """Open Anki's reviewer on these notes' cards. Returns a message if it could not."""
    nids = [int(n) for n in nids if str(n).lstrip("-").isdigit()]
    if not nids:
        return "There are no cards showing to review."
    if _active:
        return "A review from IchiSheet is already open in Anki."
    cleanup_leftover()
    col = mw.col
    back_to = col.decks.get_current_id()
    deck = col.sched.get_or_create_filtered_deck(0)
    deck.name = NAME
    deck.allow_empty = True
    config = deck.config
    config.reschedule = bool(reschedule)
    del config.search_terms[:]
    term = config.search_terms.add()
    term.search = "nid:" + ",".join(str(n) for n in nids)
    term.limit = 9999
    term.order = type(term).Order.RANDOM
    did = col.sched.add_or_update_filtered_deck(deck).id
    mw.pm.profile[KEY] = did
    count = col.decks.card_count([did], include_subdecks=False)
    if not count:
        _remove(did)
        mw.pm.profile[KEY] = None
        mw.reset()
        return "Anki could not pull these cards in. Suspended cards and cards already in a filtered deck cannot be reviewed this way."
    _active.update(did=did, back_to=back_to)
    col.decks.select(did)
    mw.moveToState("review")
    mw.activateWindow()
    mw.raise_()
    return None


def _finish() -> None:
    if not _active:
        return
    did, back_to = _active.get("did"), _active.get("back_to")
    _active.clear()
    if mw.col is None:
        return
    _remove(did)
    mw.pm.profile[KEY] = None
    if back_to and mw.col.decks.get(back_to, default=False):
        mw.col.decks.select(back_to)
    if mw.state != "deckBrowser":
        mw.moveToState("deckBrowser")
    else:
        mw.reset()
    from . import dialog
    if dialog._dialog is not None:
        dialog._dialog.show()
        dialog._dialog.activateWindow()
        dialog._dialog.raise_()
        tooltip("Back on the sheet. The temporary review deck has been removed.", period=3500, parent=dialog._dialog)


def _state_changed(new_state: str, old_state: str) -> None:
    # leaving the reviewer, for any reason, ends the temporary review
    if _active and old_state == "review" and new_state != "review":
        mw.progress.single_shot(50, _finish)


def _closing() -> None:
    if _active:
        did = _active.get("did")
        _active.clear()
        _remove(did)
        mw.pm.profile[KEY] = None


def setup() -> None:
    gui_hooks.state_did_change.append(_state_changed)
    gui_hooks.profile_did_open.append(cleanup_leftover)
    gui_hooks.profile_will_close.append(_closing)
