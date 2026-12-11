"""移除SKU到SPU的外键约束

Revision ID: 765745e51565
Revises: 5204b85b2987
Create Date: 2026-12-03 03:52:41.136289

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '765745e51565'
down_revision: Union[str, Sequence[str], None] = '5204b85b2987'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(
        "fk_product_sku_spu",
        "products_sku",
        type_="foreignkey",
    )
    pass


def downgrade() -> None:
    """Downgrade schema."""
    op.create_foreign_key(
        "fk_product_sku_spu",
        "products_sku",
        "products_spu",
        ["domain", "product_spu"],
        ["domain", "product_spu"],
    )
    pass
