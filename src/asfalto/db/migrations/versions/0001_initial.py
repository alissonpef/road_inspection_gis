"""Initial PostGIS schema (PRD Section 5.6).

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-14
"""

from __future__ import annotations

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")

    op.execute(
        """
        CREATE TABLE inspections (
            id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            name          text NOT NULL,
            source        text NOT NULL
                          CHECK (source IN ('smartphone','dashcam','mapillary','dataset')),
            status        text NOT NULL DEFAULT 'open'
                          CHECK (status IN ('open','processing','done','failed')),
            started_at    timestamptz,
            track         geometry(LineString, 4326),
            notes         text,
            created_at    timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_inspections_track ON inspections USING GIST (track);
        """
    )

    op.execute(
        """
        CREATE TABLE model_versions (
            id            serial PRIMARY KEY,
            name          text NOT NULL,
            task          text NOT NULL CHECK (task = 'detection'),
            version       text NOT NULL,
            family        text NOT NULL,
            license       text NOT NULL,
            mlflow_uri    text,
            onnx_sha256   char(64) NOT NULL,
            card          jsonb NOT NULL,
            created_at    timestamptz NOT NULL DEFAULT now(),
            UNIQUE (name, version)
        );
        """
    )

    op.execute(
        """
        CREATE TABLE frames (
            id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            inspection_id      uuid NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
            seq                integer NOT NULL,
            captured_at        timestamptz,
            geom               geometry(Point, 4326),
            geo_source         text CHECK (
                                   geo_source IN ('exif','gpx','mapillary','manual','synthetic')
                               ),
            gps_accuracy_m     real,
            heading_deg        real CHECK (heading_deg >= 0 AND heading_deg < 360),
            image_uri          text NOT NULL,
            image_sha256       char(64) NOT NULL,
            width              integer NOT NULL,
            height             integer NOT NULL,
            blur_var           real NOT NULL,
            brightness_mean    real NOT NULL,
            is_usable          boolean NOT NULL,
            privacy_mode       text NOT NULL CHECK (privacy_mode IN ('none','roi_crop','egoblur')),
            privacy_blurred    boolean NOT NULL DEFAULT false,
            attribution        text,
            external_id        text,
            created_at         timestamptz NOT NULL DEFAULT now(),
            UNIQUE (inspection_id, image_sha256),
            UNIQUE (inspection_id, seq)
        );
        CREATE INDEX ix_frames_geom ON frames USING GIST (geom);
        CREATE INDEX ix_frames_insp_time ON frames (inspection_id, captured_at);
        """
    )

    op.execute(
        """
        CREATE TABLE road_segments (
            id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            inspection_id  uuid REFERENCES inspections(id) ON DELETE CASCADE,
            source         text NOT NULL CHECK (source IN ('trajectory','osm','manual')),
            seq            integer,
            geom           geometry(LineString, 4326) NOT NULL,
            length_m       real NOT NULL CHECK (length_m > 0),
            isp            real CHECK (isp >= 0 AND isp <= 100),
            isp_class      text CHECK (isp_class IN ('bom','regular','ruim')),
            n_defects      integer NOT NULL DEFAULT 0,
            computed_at    timestamptz
        );
        CREATE INDEX ix_segments_geom ON road_segments USING GIST (geom);
        CREATE INDEX ix_segments_geog ON road_segments USING GIST ((geom::geography));
        """
    )

    op.execute(
        """
        CREATE TABLE defects (
            id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            cls              text NOT NULL,
            super_cls        text NOT NULL CHECK (super_cls IN ('crack','pothole','patch')),
            geom             geometry(Point, 4326) NOT NULL,
            status           text NOT NULL DEFAULT 'open'
                             CHECK (status IN ('open','confirmed','rejected','repaired_suspected')),
            max_severity     text NOT NULL CHECK (max_severity IN ('low','medium','high')),
            max_score        real NOT NULL,
            n_observations   integer NOT NULL DEFAULT 1,
            first_seen_at    timestamptz,
            last_seen_at     timestamptz,
            is_synthetic     boolean NOT NULL DEFAULT false,
            segment_id       uuid REFERENCES road_segments(id) ON DELETE SET NULL,
            updated_at       timestamptz NOT NULL DEFAULT now()
        );
        CREATE INDEX ix_defects_geom ON defects USING GIST (geom);
        CREATE INDEX ix_defects_geog ON defects USING GIST ((geom::geography));
        CREATE INDEX ix_defects_cls_status ON defects (super_cls, status);
        """
    )

    op.execute(
        """
        CREATE TABLE observations (
            id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            frame_id          uuid NOT NULL REFERENCES frames(id) ON DELETE CASCADE,
            defect_id         uuid REFERENCES defects(id) ON DELETE SET NULL,
            cls               text NOT NULL,
            super_cls         text NOT NULL,
            score             real NOT NULL CHECK (score >= 0 AND score <= 1),
            x1 real NOT NULL, y1 real NOT NULL, x2 real NOT NULL, y2 real NOT NULL,
            severity          text NOT NULL CHECK (severity IN ('low','medium','high')),
            geom              geometry(Point, 4326),
            model_version_id  integer NOT NULL REFERENCES model_versions(id),
            review_status     text NOT NULL DEFAULT 'pending'
                              CHECK (
                                  review_status IN (
                                      'pending','accepted','rejected','relabeled','auto_accepted'
                                  )
                              ),
            created_at        timestamptz NOT NULL DEFAULT now(),
            CHECK (x2 > x1 AND y2 > y1)
        );
        CREATE INDEX ix_obs_geom ON observations USING GIST (geom);
        CREATE INDEX ix_obs_review ON observations (review_status, score);
        CREATE INDEX ix_obs_frame ON observations (frame_id);
        """
    )

    op.execute(
        """
        CREATE TABLE reviews (
            id              bigserial PRIMARY KEY,
            observation_id  uuid NOT NULL REFERENCES observations(id) ON DELETE CASCADE,
            action          text NOT NULL CHECK (action IN ('accept','reject','relabel')),
            old_cls         text NOT NULL,
            new_cls         text,
            reviewer        text NOT NULL,
            comment         text,
            created_at      timestamptz NOT NULL DEFAULT now()
        );
        """
    )

    op.execute(
        """
        CREATE TABLE jobs (
            id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            kind        text NOT NULL,
            status      text NOT NULL DEFAULT 'queued',
            progress    real NOT NULL DEFAULT 0,
            payload     jsonb NOT NULL DEFAULT '{}'::jsonb,
            error       text,
            created_at  timestamptz NOT NULL DEFAULT now(),
            updated_at  timestamptz NOT NULL DEFAULT now()
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS jobs CASCADE;")
    op.execute("DROP TABLE IF EXISTS reviews CASCADE;")
    op.execute("DROP TABLE IF EXISTS observations CASCADE;")
    op.execute("DROP TABLE IF EXISTS defects CASCADE;")
    op.execute("DROP TABLE IF EXISTS road_segments CASCADE;")
    op.execute("DROP TABLE IF EXISTS frames CASCADE;")
    op.execute("DROP TABLE IF EXISTS model_versions CASCADE;")
    op.execute("DROP TABLE IF EXISTS inspections CASCADE;")
