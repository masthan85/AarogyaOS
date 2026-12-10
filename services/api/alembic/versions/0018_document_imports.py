"""outside reports read into proposals for review

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

POLICY = (
    "organisation_id = nullif(current_setting('app.org_id', true), '')::uuid "
    "OR current_setting('app.bypass', true) = 'on'"
)


def upgrade() -> None:
    op.create_table(
        "document_imports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("mime_type", sa.String(length=40), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=15), nullable=False),
        sa.Column("segments", postgresql.JSONB(), nullable=False),
        sa.Column("items", postgresql.JSONB(), nullable=False),
        sa.Column("failure", sa.String(length=200), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organisation_id"], ["organisations.id"]),
        sa.ForeignKeyConstraint(["patient_id"], ["patients.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_document_imports_organisation_id", "document_imports", ["organisation_id"])
    op.create_index("ix_document_imports_patient_id", "document_imports", ["patient_id"])
    op.execute("ALTER TABLE document_imports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE document_imports FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY tenant_isolation ON document_imports USING ({POLICY}) WITH CHECK ({POLICY})"
    )

    # A result from an outside report has no order here. It may exist without one only when it came
    # from a reviewed import, and it then names that import.
    op.add_column(
        "investigation_results", sa.Column("document_import_id", sa.Uuid(), nullable=True)
    )
    op.create_foreign_key(
        "fk_investigation_results_document_import_id_document_imports",
        "investigation_results",
        "document_imports",
        ["document_import_id"],
        ["id"],
    )
    op.alter_column("investigation_results", "service_request_id", nullable=True)
    op.create_check_constraint(
        "order_or_import",  # named ck_investigation_results_order_or_import by the convention
        "investigation_results",
        "service_request_id IS NOT NULL OR (source = 'IMPORTED_DOCUMENT' "
        "AND document_import_id IS NOT NULL)",
    )


def downgrade() -> None:
    # Reversible only while no imported result exists: those have no order to fall back on.
    op.drop_constraint(
        op.f("ck_investigation_results_order_or_import"), "investigation_results", type_="check"
    )
    op.alter_column("investigation_results", "service_request_id", nullable=False)
    op.drop_constraint(
        "fk_investigation_results_document_import_id_document_imports",
        "investigation_results",
        type_="foreignkey",
    )
    op.drop_column("investigation_results", "document_import_id")
    op.drop_table("document_imports")
