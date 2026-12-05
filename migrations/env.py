from alembic import context
from alphapulse.settings import Settings
from alphapulse.storage.db import Base,engine
with engine(Settings()).connect() as connection:
    context.configure(connection=connection,target_metadata=Base.metadata)
    with context.begin_transaction(): context.run_migrations()
