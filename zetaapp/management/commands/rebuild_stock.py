"""
Hitung ulang tabel Stock agar sama dengan halaman "Stok Gudang".

Rumus (sama dengan zetaapp.views.stockin_list):
    stok = total Barang Masuk (SaleDetail) - total Barang Keluar (PurchaseDetail)

Pemakaian:
    python manage.py rebuild_stock                    # simulasi, tidak menulis apa pun
    python manage.py rebuild_stock --apply            # tulis ke database
    python manage.py rebuild_stock --include-stockin  # tambahkan juga data Stok Masuk manual (StockIn)

Catatan: halaman Stok Gudang saat ini TIDAK memasukkan StockIn. Pakai
--include-stockin hanya jika StockIn memang dipakai sebagai tambahan stok nyata.
"""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Sum

from products.models import Product
from purchases.models import PurchaseDetail
from sales.models import SaleDetail
from zetaapp.models import Stock, StockIn


class Command(BaseCommand):
    help = "Hitung ulang tabel Stock dari Barang Masuk dan Barang Keluar (default: simulasi)."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Tulis perubahan ke database.")
        parser.add_argument(
            "--include-stockin", action="store_true",
            help="Tambahkan juga total StockIn (Stok Masuk manual).",
        )

    def handle(self, *args, **opts):
        apply = opts["apply"]
        rows = []
        for product in Product.objects.all().order_by("name"):
            masuk = SaleDetail.objects.filter(product=product).aggregate(t=Sum("quantity"))["t"] or 0
            keluar = PurchaseDetail.objects.filter(product=product).aggregate(t=Sum("quantity"))["t"] or 0
            expected = float(masuk) - float(keluar)
            if opts["include_stockin"]:
                expected += float(
                    StockIn.objects.filter(product=product).aggregate(t=Sum("quantity"))["t"] or 0
                )
            stock = Stock.objects.filter(product=product).first()
            current = float(stock.quantity) if stock else None
            if current is None and expected == 0:
                continue
            if current is not None and abs(current - expected) < 0.005:
                continue
            rows.append((product, current, expected))

        if not rows:
            self.stdout.write(self.style.SUCCESS("Semua stok sudah sesuai. Tidak ada yang perlu diubah."))
            return

        self.stdout.write(f"{'Produk':40} {'Stok sekarang':>14} {'Seharusnya':>12}")
        for product, current, expected in rows:
            cur = "-" if current is None else f"{current:,.2f}"
            self.stdout.write(f"{str(product.name)[:40]:40} {cur:>14} {expected:>12,.2f}")

        if not apply:
            self.stdout.write(self.style.WARNING(
                f"\nSIMULASI: {len(rows)} produk berbeda. Tidak ada yang ditulis. Tambahkan --apply untuk menerapkan."
            ))
            return

        with transaction.atomic():
            for product, _current, expected in rows:
                Stock.objects.update_or_create(product=product, defaults={"quantity": expected})
        self.stdout.write(self.style.SUCCESS(f"\n{len(rows)} produk diperbarui."))
