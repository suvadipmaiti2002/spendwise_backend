"""add google oauth fields to users

Revision ID: 9c4f2a1d8b3e
Revises: 308a8221233e
Create Date: 2026-12-08 11:34:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9c4f2a1d8b3e'
down_revision: Union[str, Sequence[str], None] = '308a8221233e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('google_id', sa.String(), nullable=True))
    op.add_column(
        'users',
        sa.Column(
            'auth_provider',
            sa.String(length=20),
            server_default='local',
            nullable=False,
        ),
    )
    op.create_index(op.f('ix_users_google_id'), 'users', ['google_id'], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_users_google_id'), table_name='users')
    op.drop_column('users', 'auth_provider')
    op.drop_column('users', 'google_id')
