from sqlalchemy.orm import Session

from app.db.models import AdminAuditEvent


_ALLOWED_ROLE_VALUES = {"candidate", "responsable_nau", "admin"}
_ALLOWED_DETAILS = {
    "user.created": {"role"},
    "user.role_changed": {"from_role", "to_role"},
}


def record_admin_audit_event(
    db: Session,
    *,
    actor_user_id: int,
    actor_email: str,
    action: str,
    description: str,
    target_user_id: int | None = None,
    target_email: str | None = None,
    details: dict[str, str] | None = None,
) -> AdminAuditEvent:
    """Queue an audit event in the caller's transaction; never commits."""
    if details is not None:
        expected_fields = _ALLOWED_DETAILS.get(action)
        if (
            expected_fields is None
            or details.keys() != expected_fields
            or any(value not in _ALLOWED_ROLE_VALUES for value in details.values())
        ):
            raise ValueError("Les détails fournis ne sont pas autorisés.")

    event = AdminAuditEvent(
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        target_user_id=target_user_id,
        target_email=target_email,
        description=description,
        details=details,
        status="success",
    )
    db.add(event)
    return event
