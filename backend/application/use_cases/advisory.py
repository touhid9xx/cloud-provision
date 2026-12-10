"""Advisory suggestions: an LLM opinion over one enriched event, on demand.

Deliberately NOT part of the pipeline: enrichment/triage complete without
it, and an unavailable adapter answers 503 rather than failing anything
upstream. The prompt is built only from stored event/enrichment facts.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from backend.application.ports import LlmAdapterPort, UnitOfWorkFactory
from backend.domain.exceptions import ResourceNotFoundError

_SYSTEM_PROMPT = (
    "You are a security triage advisor. Be concise and specific. "
    "Never invent facts beyond the context given."
)


@dataclass(frozen=True)
class AdvisoryResult:
    """One advisory suggestion for an event."""

    event_id: UUID
    model: str
    suggestion: str


class GetAdvisorySuggestion:
    """Ask the configured LLM adapter about one enriched event."""

    def __init__(self, *, uow_factory: UnitOfWorkFactory, llm: LlmAdapterPort) -> None:
        self.uow_factory = uow_factory
        self.llm = llm

    async def execute(self, *, event_id: UUID) -> AdvisoryResult:
        async with self.uow_factory() as uow:
            event = await uow.events.by_id(event_id)
            if event is None:
                raise ResourceNotFoundError(f"Event {event_id} does not exist.")
            enrichment = await uow.enrichments.by_event(event_id)
            if enrichment is None:
                raise ResourceNotFoundError(
                    f"Event {event_id} has not been enriched yet.",
                    details={"event_id": str(event_id)},
                )
        prompt = (
            f"Event: {event.title} ({event.event_type}, severity {event.severity}, "
            f"source {event.source})\n"
            f"Enrichment summary: {enrichment.summary}\n"
            f"Signals: {', '.join(enrichment.signals) or 'none'}\n"
            f"Indicators: {', '.join(enrichment.indicators) or 'none'}\n"
            f"Risk score: {enrichment.risk_score}/100\n"
            "Suggest the next triage step in at most three sentences."
        )
        suggestion = await self.llm.complete(prompt, system=_SYSTEM_PROMPT)
        return AdvisoryResult(event_id=event_id, model=self.llm.model_name, suggestion=suggestion)
