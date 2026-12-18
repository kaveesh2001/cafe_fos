"""A collection of closed days. It behaves like a list, and it can answer questions."""

from decimal import Decimal


def _gap(close):
    """How far the drawer was from the expected cash, up or down."""
    return abs(close.difference)


class ClosingHistory:
    STATUSES = ("balanced", "short", "over")

    def __init__(self, closings):
        self._closings = sorted(closings)                # uses DayClose.__lt__, oldest day first

    # ---------- behaves like a list ----------

    def __len__(self):
        return len(self._closings)

    def __iter__(self):
        return iter(self._closings)                      # makes "for close in history" work

    def __getitem__(self, index):
        return self._closings[index]

    def __repr__(self):
        return f"ClosingHistory({len(self)} days)"

    # ---------- questions about the days ----------

    @property
    def net_difference(self):
        """All shortages and overages added together."""
        return sum((close.difference for close in self), Decimal("0.00"))

    def count_by_status(self):
        counts = dict.fromkeys(self.STATUSES, 0)
        for close in self:
            counts[close.status] += 1
        return counts

    def worst_day(self):
        """The day with the biggest difference, up or down. None for an empty history."""
        if not self._closings:
            return None
        return max(self._closings, key=_gap)

    def summary(self):
        worst = self.worst_day()
        return {
            "days": len(self),
            **self.count_by_status(),
            "net_difference": self.net_difference,
            "worst_day": None if worst is None else {"day": worst.day, "difference": worst.difference},
        }