from alembic import context
from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from backend.database import Base, check_target, migration_engine
from backend import models

def apply(conn, target):
    check_target(conn, target)
    context.configure(connection=conn, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


def run():
    conn = context.config.attributes.get("connection")
    if conn is not None:
        apply(conn, "test")
        return
    target = context.get_x_argument(as_dictionary=True).get("target")
    if target not in ("dev", "test"):
        raise CommandError("Informe -x target=dev ou -x target=test")
    with migration_engine(target).begin() as conn:
        apply(conn, target)


try:
    run()
except (OSError, ValueError, RuntimeError, SQLAlchemyError):
    raise CommandError("Confira destino, configuração, acesso e revisão.") from None
