from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Identity,
    Index, Integer, Numeric, PrimaryKeyConstraint, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import relationship

from backend.database import Base


def project_key(name):
    return func.lower(func.btrim(func.regexp_replace(name, "[[:space:]]+", " ", "g")))


class Audit:
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Project(Audit, Base):
    __tablename__ = "projects"

    id = Column(Integer, Identity(always=True), primary_key=True)
    name = Column(Text, nullable=False)
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_projects"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_projects_name"),
        Index("uq_projects_name_normalized", project_key(name), unique=True),
    )


class Area(Audit, Base):
    __tablename__ = "areas"

    id = Column(Integer, Identity(always=True), primary_key=True)
    name = Column(Text, nullable=False)
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_areas"),
        CheckConstraint("name ~ '[^[:space:]]'", name="ck_areas_name"),
        UniqueConstraint("name", name="uq_areas_name"),
    )


class Demand(Audit, Base):
    __tablename__ = "demands"

    id = Column(Integer, Identity(always=True), primary_key=True)
    source_item = Column(Text)
    project_id = Column(
        Integer, ForeignKey("projects.id", name="fk_demands_project", ondelete="RESTRICT"),
        nullable=False,
    )
    # um mesmo projeto pode ter demandas de várias áreas
    area_id = Column(
        Integer, ForeignKey("areas.id", name="fk_demands_area", ondelete="RESTRICT")
    )
    project = relationship(Project)
    area = relationship(Area)

    status = Column(Text, nullable=False)
    impact = Column(Text)
    urgency = Column(Text)
    effort = Column(Text)
    source_priority = Column(Integer)
    exclusive = Column(Boolean)
    estimated_days = Column(Integer)
    start_date = Column(Date)
    end_date = Column(Date)
    progress_pct = Column(Numeric)
    objective = Column(Text)
    requester = Column(Text)
    assignee = Column(Text)
    notes = Column(Text)

    __table_args__ = (
        PrimaryKeyConstraint(name="pk_demands"),
        UniqueConstraint("source_item", name="uq_demands_source_item"),
        CheckConstraint("source_item ~ '[^[:space:]]'", name="ck_demands_source_item"),
        CheckConstraint("progress_pct BETWEEN 0 AND 100", name="ck_progress"),
        CheckConstraint("estimated_days >= 0", name="ck_days"),
        CheckConstraint("impact IN ('Baixo','Médio','Alto','Crítico')", name="ck_impact"),
        CheckConstraint("urgency IN ('Baixa','Média','Alta','Crítica')", name="ck_urgency"),
        CheckConstraint("effort IN ('Baixo','Médio','Alto','Muito Alto')", name="ck_effort"),
        CheckConstraint(
            "status IN ('Planejamento','Em Andamento','Suspenso','Concluído','Cancelado')",
            name="ck_status",
        ),
    )


class User(Audit, Base):
    __tablename__ = "users"

    id = Column(Integer, Identity(always=True), primary_key=True)
    username = Column(Text, nullable=False)
    password_hash = Column(Text, nullable=False)
    role = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, server_default="true")
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_users"),
        UniqueConstraint("username", name="uq_users_username"),
        CheckConstraint("username ~ '^[a-z0-9_.-]{1,64}$'", name="ck_users_username"),
        CheckConstraint("role IN ('admin', 'viewer')", name="ck_users_role"),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="ck_users_hash"),
    )


class AuthSession(Base):
    __tablename__ = "sessions"

    id = Column(Integer, Identity(always=True), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", name="fk_sessions_user",
                                         ondelete="CASCADE"), nullable=False)
    token_hash = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.statement_timestamp(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    __table_args__ = (
        PrimaryKeyConstraint(name="pk_sessions"),
        UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
        CheckConstraint("expires_at > created_at", name="ck_sessions_expiry"),
        Index("ix_sessions_user_id", "user_id"),
        Index("ix_sessions_expires_at", "expires_at"),
    )
