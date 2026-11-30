"""Store per-station push hours and track explicitly saved timezones."""
from alembic import op
import sqlalchemy as sa

revision = '3e54faaf2d19'
down_revision = 'f985e4a1bd00'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('push_windows_json', sa.Text(), nullable=True))
    op.add_column('users', sa.Column('timezone_configured', sa.Boolean(),
        server_default=sa.false(), nullable=False))
    users = sa.table('users', sa.column('timezone_configured', sa.Boolean()))
    op.execute(users.update().values(timezone_configured=True))


def downgrade():
    op.drop_column('users', 'timezone_configured')
    op.drop_column('users', 'push_windows_json')
