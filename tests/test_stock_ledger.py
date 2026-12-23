from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase

from products.models import Category, Product
from zetaapp.models import Stock, StockMovement
from zetaapp.services.stock import record_stock_movement, reverse_stock_movement


class StockLedgerServiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="test-pass-123")
        self.other = User.objects.create_user(username="other", password="test-pass-123")
        category = Category.objects.create(
            owner=self.owner, name="Category", description="", status="ACTIVE"
        )
        self.product = Product.objects.create(
            owner=self.owner, name="Ledger product", description="",
            status="ACTIVE", category=category, price=100, selling_price=150,
        )

    def test_incoming_movement_updates_stock_once(self):
        kwargs = dict(
            product=self.product, owner=self.owner, direction=StockMovement.IN,
            quantity=Decimal("10"), source_type="TEST", source_id=101,
            idempotency_key="test:101:initial", reference="INV-101",
        )
        first, created = record_stock_movement(**kwargs)
        second, created_again = record_stock_movement(**kwargs)

        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(Stock.objects.get(product=self.product).quantity, Decimal("10"))
        self.assertEqual(StockMovement.objects.filter(source_type="TEST").count(), 1)

    def test_outgoing_movement_subtracts_stock(self):
        record_stock_movement(
            product=self.product, owner=self.owner, direction=StockMovement.IN,
            quantity=Decimal("20"), source_type="TEST", source_id=201,
            idempotency_key="test:201:in",
        )
        record_stock_movement(
            product=self.product, owner=self.owner, direction=StockMovement.OUT,
            quantity=Decimal("7"), source_type="TEST", source_id=202,
            idempotency_key="test:202:out",
        )
        self.assertEqual(Stock.objects.get(product=self.product).quantity, Decimal("13"))

    def test_reversal_appends_opposite_movement_and_restores_balance(self):
        movement, _ = record_stock_movement(
            product=self.product, owner=self.owner, direction=StockMovement.OUT,
            quantity=Decimal("4"), source_type="TEST", source_id=301,
            idempotency_key="test:301:out",
        )
        reverse_stock_movement(
            movement=movement, idempotency_key=f"reversal:stockmovement:{movement.pk}"
        )
        reverse_stock_movement(
            movement=movement, idempotency_key=f"reversal:stockmovement:{movement.pk}"
        )

        self.assertEqual(Stock.objects.get(product=self.product).quantity, Decimal("0"))
        self.assertEqual(StockMovement.objects.count(), 2)
        self.assertEqual(
            StockMovement.objects.get(source_type="REVERSAL").direction,
            StockMovement.IN,
        )

    def test_cross_owner_product_is_rejected(self):
        with self.assertRaises(ValidationError):
            record_stock_movement(
                product=self.product, owner=self.other, direction=StockMovement.IN,
                quantity=Decimal("5"), source_type="TEST", source_id=401,
                idempotency_key="test:401:foreign",
            )
        self.assertFalse(Stock.objects.filter(product=self.product).exists())
