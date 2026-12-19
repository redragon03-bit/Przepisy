"""Wyniki zadań AI trzymane w pamięci: każdy wynik ma właściciela, a starych nie zbieramy w nieskończoność."""

import itertools

from ..auth import CurrentUser

# Tyle ostatnich wyników każdej osoby zostaje w pamięci (starsze znikają - to tylko propozycje do zapisania)
MAX_RESULTS = 5


class JobResults[T]:
    """Słownik wyników z numerami, w którym odczyt wymaga tej samej osoby, która zleciła zadanie."""

    def __init__(self) -> None:
        self._items: dict[int, tuple[int | None, T]] = {}
        self._next_id = itertools.count(1)

    def new_id(self) -> int:
        return next(self._next_id)

    def add(self, item_id: int, user: CurrentUser, item: T) -> T:
        self._items[item_id] = (user.id, item)
        # Limit liczymy osobno dla każdej osoby, żeby jedna nie wypychała wyników drugiej
        mine = sorted(key for key, (owner, _) in self._items.items() if owner == user.id)
        for old in mine[:-MAX_RESULTS]:
            del self._items[old]
        return item

    def get(self, item_id: int, user: CurrentUser) -> T | None:
        """Wynik tej osoby albo None (cudzy wynik wygląda jak wygasły)."""
        found = self._items.get(item_id)
        return found[1] if found and found[0] == user.id else None

    def peek(self, item_id: int) -> T | None:
        """Wynik bez sprawdzania osoby - dla zadania w tle, które sam zleciłeś."""
        found = self._items.get(item_id)
        return found[1] if found else None
