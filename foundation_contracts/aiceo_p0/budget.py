"""Atomic budget admission; integer micro-USD; conservative uncertain requests."""
from __future__ import annotations
from dataclasses import dataclass
import uuid
from .storage import Store

class BudgetDenied(RuntimeError):
    pass

class InvalidPricing(BudgetDenied):
    pass

@dataclass(frozen=True)
class Price:
    # micro-USD per 1 million tokens; must be verified for the actual route.
    input_micro_per_million: int
    output_micro_per_million: int
    verified: bool = False

    def worst_case(self, input_tokens: int, max_output_tokens: int) -> int:
        if not self.verified or min(self.input_micro_per_million, self.output_micro_per_million, input_tokens, max_output_tokens) < 0:
            raise InvalidPricing('Pricing is missing, unverified or negative')
        n = input_tokens * self.input_micro_per_million + max_output_tokens * self.output_micro_per_million
        return (n + 999_999) // 1_000_000

class BudgetLedger:
    def __init__(self, store: Store):
        self.store = store

    def configure(self, project: str, cap_micro_usd: int):
        if cap_micro_usd < 0:
            raise ValueError('negative cap')
        with self.store.write() as c:
            existing = c.execute('SELECT cap_micro_usd FROM budgets WHERE project_id=?', (project,)).fetchone()
            if existing is not None:
                raise BudgetDenied('Budget cap changes need a separate approved procedure')
            c.execute('INSERT INTO budgets(project_id,cap_micro_usd) VALUES (?,?)', (project, cap_micro_usd))

    def reserve(self, project: str, amount_micro_usd: int) -> str:
        if amount_micro_usd < 0:
            raise ValueError('negative amount')
        rid = str(uuid.uuid4())
        with self.store.write() as c:
            cur = c.execute('''UPDATE budgets SET held_micro_usd=held_micro_usd+?
               WHERE project_id=? AND spent_micro_usd+held_micro_usd+?<=cap_micro_usd''',
                (amount_micro_usd, project, amount_micro_usd))
            if cur.rowcount != 1:
                raise BudgetDenied('No authorized capacity or project missing')
            c.execute("INSERT INTO reservations(id,project_id,amount_micro_usd,state) VALUES (?,?,?,'held')", (rid, project, amount_micro_usd))
        return rid

    def settle(self, reservation_id: str, actual_micro_usd: int):
        if actual_micro_usd < 0:
            raise ValueError('negative usage')
        with self.store.write() as c:
            row = c.execute('SELECT project_id,amount_micro_usd,state FROM reservations WHERE id=?', (reservation_id,)).fetchone()
            if not row or row[2] not in ('held','uncertain'):
                raise BudgetDenied('Reservation not available for settlement')
            project, held, _ = row
            if actual_micro_usd > held:
                # This is a reconciliation incident, not permission to silently overspend.
                raise BudgetDenied('Provider usage exceeds reservation; manual reconciliation required')
            c.execute('UPDATE budgets SET held_micro_usd=held_micro_usd-?, spent_micro_usd=spent_micro_usd+? WHERE project_id=?', (held,actual_micro_usd,project))
            c.execute("UPDATE reservations SET state='settled',final_micro_usd=? WHERE id=?",(actual_micro_usd,reservation_id))

    def uncertain(self, reservation_id: str):
        with self.store.write() as c:
            cur = c.execute("UPDATE reservations SET state='uncertain' WHERE id=? AND state='held'", (reservation_id,))
            if cur.rowcount != 1:
                raise BudgetDenied('Reservation unavailable')

    def release_before_dispatch(self, reservation_id: str):
        """Only safe when it is certain no external request was issued."""
        with self.store.write() as c:
            row = c.execute("SELECT project_id,amount_micro_usd,state FROM reservations WHERE id=?",(reservation_id,)).fetchone()
            if not row or row[2] != 'held':
                raise BudgetDenied('Cannot release unsettled/uncertain or completed reservation')
            c.execute('UPDATE budgets SET held_micro_usd=held_micro_usd-? WHERE project_id=?',(row[1],row[0]))
            c.execute("UPDATE reservations SET state='released' WHERE id=?",(reservation_id,))

    def snapshot(self, project: str):
        with self.store.connection() as c:
            row = c.execute('SELECT cap_micro_usd,spent_micro_usd,held_micro_usd FROM budgets WHERE project_id=?',(project,)).fetchone()
            if row is None: raise KeyError(project)
            return {'cap_micro_usd':row[0],'spent_micro_usd':row[1],'held_micro_usd':row[2],'available_micro_usd':row[0]-row[1]-row[2]}
