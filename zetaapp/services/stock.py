"""Atomic stock updates with an append-only audit trail."""
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from products.models import Product
from zetaapp.models import Stock, StockMovement


def record_stock_movement(
    *,
    product,
    owner,
    direction,
    quantity,
    source_type,
    source_id,
    idempotency_key,
    reference="",
    note="",
):
    """Apply one stock movement exactly once and persist its audit record."""
    try:
        qty = Decimal(str(quantity))
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("Jumlah stok tidak valid.")

    if qty <= 0:
        raise ValidationError("Jumlah stok harus lebih dari nol.")
    if direction not in (StockMovement.IN, StockMovement.OUT):
        raise ValidationError("Arah pergerakan stok tidak valid.")
    if not idempotency_key or len(idempotency_key) > 160:
        raise ValidationError("Kunci idempotensi tidak valid.")

    with transaction.atomic():
        owned_product = Product.objects.select_for_update().filter(
            pk=product.pk, owner=owner
        ).first()
        if owned_product is None:
            raise ValidationError("Produk tidak ditemukan atau bukan milik akun ini.")

        existing = StockMovement.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            if (
                existing.product_id != owned_product.pk
                or existing.owner_id != owner.pk
                or existing.direction != direction
                or existing.quantity != qty
                or existing.source_type != source_type
                or existing.source_id != source_id
            ):
                raise ValidationError("Kunci pergerakan stok sudah digunakan untuk data berbeda.")
            return existing, False

        stock, _ = Stock.objects.get_or_create(
            product=owned_product, defaults={"quantity": Decimal("0.00")}
        )
        stock = Stock.objects.select_for_update().get(pk=stock.pk)
        if direction == StockMovement.IN:
            stock.quantity += qty
        else:
            stock.quantity -= qty
        stock.save(update_fields=["quantity", "updated_at"])

        movement = StockMovement.objects.create(
            product=owned_product,
            owner=owner,
            direction=direction,
            quantity=qty,
            source_type=source_type,
            source_id=source_id,
            idempotency_key=idempotency_key,
            reference=reference or "",
            note=note or "",
        )
        return movement, True


def reverse_stock_movement(*, movement, idempotency_key, note="Pembatalan transaksi"):
    """Append a compensating movement; never delete or rewrite the original entry."""
    reverse_direction = (
        StockMovement.OUT if movement.direction == StockMovement.IN else StockMovement.IN
    )
    return record_stock_movement(
        product=movement.product,
        owner=movement.owner,
        direction=reverse_direction,
        quantity=movement.quantity,
        source_type="REVERSAL",
        source_id=movement.pk,
        idempotency_key=idempotency_key,
        reference=movement.reference,
        note=note,
    )

def replace_stock_movement(
    *,
    movement,
    new_product,
    owner,
    new_quantity,
    revision_key,
    reference="",
    note="Perubahan jumlah transaksi",
):
    """Apply an edited transaction as reversal + replacement, preserving history."""
    with transaction.atomic():
        locked = StockMovement.objects.select_for_update().get(pk=movement.pk)
        if locked.owner_id != owner.pk:
            raise ValidationError("Pergerakan stok bukan milik akun ini.")

        reverse_stock_movement(
            movement=locked,
            idempotency_key=f"reversal:stockmovement:{locked.pk}",
            note="Pembalikan otomatis karena transaksi diedit",
        )
        return record_stock_movement(
            product=new_product,
            owner=owner,
            direction=locked.direction,
            quantity=new_quantity,
            source_type=locked.source_type,
            source_id=locked.source_id,
            idempotency_key=revision_key,
            reference=reference or locked.reference,
            note=note,
        )
