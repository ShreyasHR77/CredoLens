import uuid
from datetime import datetime, timezone

from app.extensions import db


class LoginEvent(db.Model):
    __tablename__ = "login_events"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(
        db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    method = db.Column(db.String(24), nullable=False)
    occurred_at = db.Column(
        db.DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc), index=True,
    )

    user = db.relationship("User")
