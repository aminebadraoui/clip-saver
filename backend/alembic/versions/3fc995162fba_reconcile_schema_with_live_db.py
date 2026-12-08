"""Reconcile chain with the live schema

Revision ID: 3fc995162fba
Revises: 4aa773e21e0c
Create Date: 2026-12-08

The Neon database is stamped at 3fc995162fba, but the revision file was never
committed. This file restores it. The tables and columns below were created in
the live DB outside of alembic (SQLModel.metadata.create_all / ad-hoc fix_db*.py
scripts), so no earlier revision creates them.

Every step is guarded by an inspector check:
  * On the live DB (already stamped 3fc995162fba) alembic never runs this file.
  * On a DB stamped at 4aa773e21e0c it only adds what is missing.
  * On an empty DB (full replay) it creates everything.

The director* / cinematicasset / shotassetlink tables have no SQLModel models
(legacy, see docs/ALEMBIC.md). They are created here only so that a replayed
schema matches the real one. They are never dropped.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '3fc995162fba'
down_revision: Union[str, Sequence[str], None] = '4aa773e21e0c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid_pk():
    return sa.Column('id', sa.Uuid(), nullable=False)


def _create(name, *cols_and_constraints):
    if not sa.inspect(op.get_bind()).has_table(name):
        op.create_table(name, *cols_and_constraints)


def _link(name, a, a_table, b, b_table):
    _create(
        name,
        sa.Column(a, sa.Uuid(), nullable=False),
        sa.Column(b, sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint([a], [f'{a_table}.id']),
        sa.ForeignKeyConstraint([b], [f'{b_table}.id']),
        sa.PrimaryKeyConstraint(a, b),
    )


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())

    # --- clip: columns added outside alembic ---
    clip_cols = {c['name'] for c in insp.get_columns('clip')}
    for name, type_ in [
        ('user_id', sa.Uuid()),
        ('subscriberCount', sa.Integer()),
        ('viewCount', sa.Integer()),
        ('viralRatio', sa.Float()),
        ('timeSinceUploadRatio', sa.Float()),
        ('engagementScore', sa.Float()),
        ('originalTitle', sa.String()),
        ('user_notes', sa.Text()),
        ('transcript', sa.Text()),
    ]:
        if name not in clip_cols:
            op.add_column('clip', sa.Column(name, type_, nullable=True))
    if 'user_id' not in clip_cols:
        op.create_foreign_key('clip_user_id_fkey', 'clip', 'user', ['user_id'], ['id'])

    # --- user-facing tables ---
    _create(
        'spark',
        _uuid_pk(),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('createdAt', sa.BigInteger(), nullable=False),
        sa.Column('updatedAt', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('space_id', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['space_id'], ['space.id']),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    _link('moodboardcliplink', 'moodboard_id', 'moodboard', 'clip_id', 'clip')
    _link('moodboardsparklink', 'moodboard_id', 'moodboard', 'spark_id', 'spark')
    _link('ideationmoodboardlink', 'ideation_id', 'videoideation', 'moodboard_id', 'moodboard')

    for table, text_col in [
        ('scripttemplate', 'structure'),
        ('thumbnailtemplate', 'description'),
        ('titletemplate', 'text'),
    ]:
        _create(
            table,
            _uuid_pk(),
            sa.Column(text_col, sa.Text(), nullable=False),
            sa.Column('category', sa.String(), nullable=True),
            sa.Column('created_at', sa.BigInteger(), nullable=False),
            sa.Column('user_id', sa.Uuid(), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['user.id']),
            sa.PrimaryKeyConstraint('id'),
        )
        _link(f'{table}cliplink', 'template_id', table, 'clip_id', 'clip')

    _create(
        'asyncjob',
        _uuid_pk(),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('input_payload', sa.Text(), nullable=False),
        sa.Column('output_payload', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('prediction_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    if 'ix_asyncjob_prediction_id' not in {i['name'] for i in sa.inspect(op.get_bind()).get_indexes('asyncjob')}:
        op.create_index('ix_asyncjob_prediction_id', 'asyncjob', ['prediction_id'])

    # --- legacy director* family (no models; see docs/ALEMBIC.md) ---
    _create(
        'directorproject',
        _uuid_pk(),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('intention', sa.Text(), nullable=False),
        sa.Column('pitch', sa.Text(), nullable=True),
        sa.Column('content_mode', sa.String(), nullable=False),
        sa.Column('target_audience', sa.String(), nullable=True),
        sa.Column('voiceover_settings', sa.Text(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('moodboard_urls', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=True),
        sa.Column('script', sa.Text(), nullable=True),
        sa.Column('audio_url', sa.String(), nullable=True),
        sa.Column('timing_json', sa.Text(), nullable=True),
        sa.Column('visual_style', sa.String(), nullable=True),
        sa.Column('generated_pitches', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    _create(
        'directorshot',
        _uuid_pk(),
        sa.Column('project_id', sa.Uuid(), nullable=False),
        sa.Column('order_index', sa.Integer(), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('shot_size', sa.String(), nullable=True),
        sa.Column('camera_angle', sa.String(), nullable=True),
        sa.Column('movement', sa.String(), nullable=True),
        sa.Column('prompt_fragment', sa.Text(), nullable=True),
        sa.Column('result_image_url', sa.String(), nullable=True),
        sa.Column('voiceover_segment', sa.Text(), nullable=True),
        sa.Column('start_time', sa.Float(), nullable=True),
        sa.Column('end_time', sa.Float(), nullable=True),
        sa.Column('shot_type', sa.String(), nullable=True),
        sa.Column('focal_length', sa.String(), nullable=True),
        sa.Column('lens_type', sa.String(), nullable=True),
        sa.Column('cast_names', sa.String(), nullable=True),
        sa.Column('location_name', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['directorproject.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    _create(
        'cinematicasset',
        _uuid_pk(),
        sa.Column('project_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('source_type', sa.String(), nullable=False),
        sa.Column('trigger_word', sa.String(), nullable=True),
        sa.Column('image_url', sa.String(), nullable=True),
        sa.Column('metadata_json', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('variants', sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(['project_id'], ['directorproject.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    _link('shotassetlink', 'shot_id', 'directorshot', 'asset_id', 'cinematicasset')


def downgrade() -> None:
    # Intentionally a no-op: these objects hold real data in the live DB and
    # were not created by alembic. Never drop them from a migration.
    pass
