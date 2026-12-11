from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class PreferencesUpdated:
    user_id: int


@dataclass(frozen=True)
class RecommendationsCalculated:
    user_id: int
    candidate_count: int
    top_game_id: int | None


def write_event_to_journal(event, unit_of_work):
    payload = asdict(event)
    user_id = payload.pop("user_id")
    unit_of_work.event_log.append(type(event).__name__, user_id, payload)


EVENT_HANDLERS = {
    PreferencesUpdated: (write_event_to_journal,),
    RecommendationsCalculated: (write_event_to_journal,),
}


def publish(event, unit_of_work):
    # Обработчики участвуют в той же транзакции, что и прикладной сценарий.
    for handler in EVENT_HANDLERS[type(event)]:
        handler(event, unit_of_work)
