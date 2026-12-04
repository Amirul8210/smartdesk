ALLOWED = {
    "open": {"in_progress", "resolved"},
    "in_progress": {"open", "resolved"},
    "resolved": {"in_progress", "closed"},
    "closed": set(),
}


def can_move(current: str, new: str) -> bool:
    return new in ALLOWED.get(current, set())
