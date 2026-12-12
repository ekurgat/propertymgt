"""property place details: county, sub-county, estate, notes and a map pin

All optional. `latitude`/`longitude` are the point picked on the map (WGS84, 6 decimals,
about 10 cm); they are set together or not at all. County and sub-county are plain text:
the new-property form fills them from the map pin and staff can correct them.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
ALTER TABLE properties
    ADD COLUMN county text CHECK (char_length(county) <= 80),
    ADD COLUMN sub_county text CHECK (char_length(sub_county) <= 80),
    ADD COLUMN estate text CHECK (char_length(estate) <= 120),
    ADD COLUMN notes text CHECK (char_length(notes) <= 2000),
    ADD COLUMN latitude numeric(9, 6) CHECK (latitude BETWEEN -90 AND 90),
    ADD COLUMN longitude numeric(9, 6) CHECK (longitude BETWEEN -180 AND 180),
    ADD CONSTRAINT ck_properties_pin_complete
        CHECK ((latitude IS NULL) = (longitude IS NULL));
""")


def downgrade() -> None:
    op.execute("""
ALTER TABLE properties
    DROP CONSTRAINT ck_properties_pin_complete,
    DROP COLUMN longitude, DROP COLUMN latitude, DROP COLUMN notes, DROP COLUMN estate,
    DROP COLUMN sub_county, DROP COLUMN county;
""")
