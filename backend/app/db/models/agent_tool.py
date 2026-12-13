"""Réglages et journal des outils de l'agent (SA-67).

- ``AgentToolConfig`` : un réglage par outil, choisi par l'administration
  (actif ou non, rôles autorisés, nombre d'appels permis par heure et par conversation).
  Un outil sans ligne garde ses valeurs par défaut.
- ``AgentToolCall`` : une ligne par demande d'outil faite par l'agent
  (qui, quel outil, décision du garde, durée), pour la traçabilité demandée par SA-61.
"""
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AgentToolConfig(Base):
    __tablename__ = "agent_tool_configs"
    __table_args__ = (
        CheckConstraint(
            "max_calls_per_hour BETWEEN 1 AND 500",
            name="ck_agent_tool_configs_max_calls",
        ),
    )

    tool_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )
    roles: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    max_calls_per_hour: Mapped[int] = mapped_column(
        Integer, nullable=False, default=30, server_default="30"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    updated_by_email: Mapped[str | None] = mapped_column(String(255))


class AgentToolCall(Base):
    __tablename__ = "agent_tool_calls"
    __table_args__ = (
        Index("ix_agent_tool_calls_created_at", "created_at"),
        Index("ix_agent_tool_calls_tool_name", "tool_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(String(64))
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    duration_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    arguments: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
