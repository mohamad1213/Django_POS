# Generated for the stock movement audit ledger.
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ("zetaapp", "0018_pegawai_owner_profito_owner_profito2_owner"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("products", "0006_product_selling_price"),
    ]

    operations = [
        migrations.CreateModel(
            name="StockMovement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("direction", models.CharField(choices=[("IN", "Barang Masuk"), ("OUT", "Barang Keluar")], max_length=3)),
                ("quantity", models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(0.01)])),
                ("reference", models.CharField(blank=True, max_length=200)),
                ("source_type", models.CharField(max_length=40)),
                ("source_id", models.PositiveBigIntegerField()),
                ("idempotency_key", models.CharField(max_length=160, unique=True)),
                ("note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="stock_movements", to=settings.AUTH_USER_MODEL)),
                ("product", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="stock_movements", to="products.product")),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
        migrations.AddIndex(
            model_name="stockmovement",
            index=models.Index(fields=["owner", "created_at"], name="zetaapp_st_owner_i_1f3a2b_idx"),
        ),
        migrations.AddIndex(
            model_name="stockmovement",
            index=models.Index(fields=["product", "created_at"], name="zetaapp_st_product_7b2c91_idx"),
        ),
        migrations.AddIndex(
            model_name="stockmovement",
            index=models.Index(fields=["source_type", "source_id"], name="zetaapp_st_source__e4a1d9_idx"),
        ),
    ]
