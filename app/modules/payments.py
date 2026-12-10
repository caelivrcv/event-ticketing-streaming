"""Deliberately local payment adapter. No external effects or real money movement."""

from app.errors import require


class SimulatedProcessor:
    name = "local-simulator"

    def confirm(self, payment, requested_outcome):
        require(
            requested_outcome in ("succeeded", "failed"),
            "invalid_outcome",
            "Invalid simulated payment outcome",
            422,
        )
        require(payment.status in ("pending", "failed"), "invalid_transition", "Payment is already finalized")
        payment.status = requested_outcome
        return requested_outcome


processor = SimulatedProcessor()
