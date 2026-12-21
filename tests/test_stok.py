"""
Test arah stok: Barang Masuk (app sales) menambah stok, Barang Keluar (app purchases) mengurangi.
Menjalankan: python manage.py test tests.test_stok
"""
import json
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, Client
from django.urls import reverse

from products.models import Category, Product
from purchases.models import Purchase
from sales.models import Sale
from zetaapp.models import Stock


class StokArahTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="pemilik", password="x12345678")
        self.client = Client()
        self.client.login(username="pemilik", password="x12345678")
        cat = Category.objects.create(owner=self.user, name="Uncategorized", description="", status="ACTIVE")
        self.product = Product.objects.create(
            owner=self.user, name="PS Kaca", description="", status="ACTIVE",
            category=cat, price=1000, selling_price=1500,
        )

    # ---------- helper ----------
    def _post(self, url_name, qty, price=1000.0):
        payload = {
            "sub_total": qty * price,
            "amount_payed": qty * price,
            "amount_change": 0.0,
            "products": [{
                "id": self.product.id, "price": price,
                "quantity": qty, "total_product": qty * price,
            }],
        }
        resp = self.client.post(
            reverse(url_name),
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertTrue(resp.json()["success"], resp.content)

    def masuk(self, qty):
        self._post("sales:sales_add", qty)

    def keluar(self, qty):
        self._post("purchases:purchase_add", qty, price=1500.0)

    def stok(self):
        s = Stock.objects.filter(product=self.product).first()
        return float(s.quantity) if s else 0.0

    # ---------- tes ----------
    def test_barang_masuk_menambah_stok(self):
        self.masuk(10)
        self.assertEqual(self.stok(), 10.0)
        self.masuk(15)
        self.assertEqual(self.stok(), 25.0)

    def test_barang_keluar_mengurangi_stok(self):
        self.masuk(20)
        self.keluar(8)
        self.assertEqual(self.stok(), 12.0)

    def test_hapus_barang_masuk_mengurangi_stok_kembali(self):
        self.masuk(10)
        sale = Sale.objects.latest("id")
        resp = self.client.post(reverse("sales:delete_sale", kwargs={"sale_id": sale.id}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.stok(), 0.0)

    def test_hapus_barang_keluar_mengembalikan_stok(self):
        self.masuk(20)
        self.keluar(8)
        purchase = Purchase.objects.latest("id")
        resp = self.client.post(reverse("purchases:delete_purchase", kwargs={"purchase_id": purchase.id}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.stok(), 20.0)

    def test_tabel_stock_sama_dengan_halaman_stok_gudang(self):
        self.masuk(20)
        self.keluar(8)
        resp = self.client.get(reverse("stockin_list"))
        self.assertEqual(resp.status_code, 200)
        baris = [r for r in resp.context["stock_data"] if r["product"].id == self.product.id]
        self.assertEqual(len(baris), 1)
        self.assertEqual(baris[0]["stok"], self.stok())

    def test_form_stok_masuk_menampilkan_kode_produk(self):
        resp = self.client.get(reverse("stockin_create"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f"{self.product.code} - {self.product.name}")

    def test_rebuild_stock_simulasi_tidak_menulis_lalu_apply_memperbaiki(self):
        self.masuk(20)
        self.keluar(8)
        Stock.objects.filter(product=self.product).update(quantity=-28)  # angka lama yang salah

        out = StringIO()
        call_command("rebuild_stock", stdout=out)
        self.assertEqual(self.stok(), -28.0)  # simulasi: tidak berubah
        self.assertIn("SIMULASI", out.getvalue())

        call_command("rebuild_stock", "--apply", stdout=StringIO())
        self.assertEqual(self.stok(), 12.0)

        out = StringIO()
        call_command("rebuild_stock", stdout=out)
        self.assertIn("sudah sesuai", out.getvalue())
