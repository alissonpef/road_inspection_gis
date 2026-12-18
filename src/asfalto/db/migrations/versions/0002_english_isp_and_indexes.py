"""Standardize isp_class to English and add missing foreign-key indexes.

Revision ID: 0002_english_isp_and_indexes
Revises: 0001_initial
Create Date: 2026-12-18
"""

from __future__ import annotations

from alembic import op

revision = "0002_english_isp_and_indexes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Translate road_segments.isp_class check constraint and add FK indexes."""
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT IF EXISTS road_segments_isp_class_check;")
    op.execute(
        """
        UPDATE road_segments
        SET isp_class = CASE isp_class
            WHEN 'bom' THEN 'good'
            WHEN 'regular' THEN 'fair'
            WHEN 'ruim' THEN 'poor'
            ELSE isp_class
        END
        WHERE isp_class IN ('bom', 'regular', 'ruim');
        """
    )
    op.execute(
        """
        ALTER TABLE road_segments
        ADD CONSTRAINT road_segments_isp_class_check
        CHECK (isp_class IN ('good', 'fair', 'poor'));
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_obs_defect ON observations (defect_id);")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_segments_inspection ON road_segments (inspection_id);"
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_defects_segment ON defects (segment_id);")
    op.execute("CREATE INDEX IF NOT EXISTS ix_reviews_observation ON reviews (observation_id);")


def downgrade() -> None:
    """Revert FK indexes and English isp_class values."""
    op.execute("DROP INDEX IF EXISTS ix_reviews_observation;")
    op.execute("DROP INDEX IF EXISTS ix_defects_segment;")
    op.execute("DROP INDEX IF EXISTS ix_segments_inspection;")
    op.execute("DROP INDEX IF EXISTS ix_obs_defect;")
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT IF EXISTS road_segments_isp_class_check;")
    op.execute(
        """
        UPDATE road_segments
        SET isp_class = CASE isp_class
            WHEN 'good' THEN 'bom'
            WHEN 'fair' THEN 'regular'
            WHEN 'poor' THEN 'ruim'
            ELSE isp_class
        END
        WHERE isp_class IN ('good', 'fair', 'poor');
        """
    )
    op.execute(
        """
        ALTER TABLE road_segments
        ADD CONSTRAINT road_segments_isp_class_check
        CHECK (isp_class IN ('bom', 'regular', 'ruim'));
        """
    )
