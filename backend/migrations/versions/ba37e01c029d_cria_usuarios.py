"""Cria os usuários da aplicação."""
from alembic import op
import sqlalchemy as sa


revision = "ba37e01c029d"
down_revision = "a04c8b71f293"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("username", name="uq_users_username"),
        sa.CheckConstraint("username ~ '^[a-z0-9_.-]{1,64}$'", name="ck_users_username"),
        sa.CheckConstraint("role IN ('admin', 'viewer')", name="ck_users_role"),
        sa.CheckConstraint("password_hash LIKE '$argon2id$%'", name="ck_users_hash"),
    )


def downgrade():
    op.drop_table("users")
