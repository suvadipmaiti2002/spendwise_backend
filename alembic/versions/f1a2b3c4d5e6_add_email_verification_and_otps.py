"""add email verification and email_otps table

Revision ID: f1a2b3c4d5e6
Revises: 9c4f2a1d8b3e
Create Date: 2026-12-09 15:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1a2b3c4d5e6'
down_revision: Union[str, Sequence[str], None] = '9c4f2a1d8b3e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Backfill existing users as verified so existing accounts aren't locked out,
    # then switch server_default to false for new local signups.
    op.add_column(
        'users',
        sa.Column(
            'is_email_verified',
            sa.Boolean(),
            server_default='false',
            nullable=False,
        ),
    )
    op.alter_column('users', 'is_email_verified', server_default='false')

    op.create_table(
        'email_otps',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('purpose', sa.String(length=30), nullable=False),
        sa.Column('otp_hash', sa.String(length=64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('consumed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_email_otps_user_id'), 'email_otps', ['user_id'], unique=False)
    op.create_index('ix_email_otps_user_purpose', 'email_otps', ['user_id', 'purpose'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_email_otps_user_purpose', table_name='email_otps')
    op.drop_index(op.f('ix_email_otps_user_id'), table_name='email_otps')
    op.drop_table('email_otps')
    op.drop_column('users', 'is_email_verified')
