"""Select the lock details a host receives after applying an agent assessment."""

from .agent_locks import AgentLockRecord, AgentLockResult


def host_stop_payload(
    result: AgentLockResult, *, include_trigger_roles: bool = False,
    include_trigger_turn: bool = False,
) -> dict[str, object]:
    """Return a JSON-ready payload using the original lock for trigger details."""
    if type(include_trigger_roles) is not bool or type(include_trigger_turn) is not bool:
        raise TypeError("trigger options must be boolean")
    record = result.record
    if record is None:
        return {"lock_state": "none"}

    payload: dict[str, object] = {"lock_state": "new" if result.newly_recorded else "carried"}
    if isinstance(record, AgentLockRecord):
        if include_trigger_roles:
            payload["trigger_roles"] = sorted(role.value for role in record.flagged_roles)
        if include_trigger_turn:
            payload["trigger_turn"] = {"session_id": record.session_id, "turn": record.turn}
    return payload
