from datetime import date
from decimal import Decimal
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from pegawai.models import Pegawai, Absensi, Gaji, GajiBorongan
from zetaapp.models import Profito, Profito2


class SecurityAndOwnershipTestCase(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username="user_a", password="password123")
        self.user_b = User.objects.create_user(username="user_b", password="password123")

        self.pegawai_a = Pegawai.objects.create(
            owner=self.user_a,
            nama="Pegawai A",
            posisi="Harian",
            tanggal_masuk=date.today(),
            status="Aktif",
            gaji_harian=Decimal("100000.00"),
        )
        self.absensi_a = Absensi.objects.create(
            owner=self.user_a,
            pegawai=self.pegawai_a,
            tanggal=date.today(),
            status="Hadir",
        )
        self.gaji_a = Gaji.objects.create(
            owner=self.user_a,
            pegawai=self.pegawai_a,
            minggu_mulai=date.today(),
            minggu_selesai=date.today(),
        )
        self.profito_a = Profito2.objects.create(
            owner=self.user_a,
            nama_barang="Plastik A",
            berat_input=Decimal("100.00"),
            harga_beli_per_kg=Decimal("3000"),
            harga_jual_per_kg=Decimal("6000"),
        )

    def test_unauthenticated_views_redirect_to_login(self):
        urls = [
            reverse("sales:upload_receipt"),
            reverse("sales:preview_receipt"),
            reverse("pegawai:absensi"),
            reverse("pegawai:rekap_absensi"),
            reverse("pegawai:rekap_gaji"),
            reverse("pegawai:generate_slip_gaji", args=[self.gaji_a.id]),
            reverse("updatepr", args=[self.profito_a.id]),
            reverse("deletepr", args=[self.profito_a.id]),
            reverse("viewprof", args=[self.profito_a.id]),
            reverse("profit_mark_tabung", args=[self.profito_a.id]),
        ]
        for url in urls:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302, f"Expected redirect for {url}, got {resp.status_code}")
            self.assertIn("/accounts/login/", resp.url, f"Expected login redirect for {url}, got {resp.url}")

    def test_profit_ownership_isolation_and_delete(self):
        # User B cannot view, update, mark_tabung, or delete User A's Profito2
        self.client.force_login(self.user_b)
        self.assertEqual(self.client.get(reverse("viewprof", args=[self.profito_a.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("updatepr", args=[self.profito_a.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("profit_mark_tabung", args=[self.profito_a.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("deletepr", args=[self.profito_a.id])).status_code, 404)
        self.assertTrue(Profito2.objects.filter(id=self.profito_a.id).exists())

        # User A can view and delete their own Profito2
        self.client.force_login(self.user_a)
        self.assertEqual(self.client.get(reverse("viewprof", args=[self.profito_a.id])).status_code, 200)
        resp = self.client.get(reverse("deletepr", args=[self.profito_a.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(Profito2.objects.filter(id=self.profito_a.id).exists())

    def test_pegawai_absensi_gaji_ownership_isolation(self):
        self.client.force_login(self.user_b)
        self.assertEqual(self.client.get(reverse("pegawai:edit_pegawai", args=[self.pegawai_a.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("pegawai:detail_pegawai", args=[self.pegawai_a.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("pegawai:hapus_pegawai", args=[self.pegawai_a.id])).status_code, 404)
        self.assertEqual(self.client.get(reverse("pegawai:generate_slip_gaji", args=[self.gaji_a.id])).status_code, 404)

        # User B creating Pegawai sets owner=user_b and does not see user_a's Pegawai
        resp = self.client.post(reverse("pegawai:daftar_pegawai"), {
            "nama": "Pegawai B",
            "posisi": "Harian",
            "tanggal_masuk": date.today().isoformat(),
            "status": "Aktif",
            "gaji_harian": "80000.00",
        })
        self.assertEqual(resp.status_code, 302)
        pegawai_b = Pegawai.objects.get(nama="Pegawai B")
        self.assertEqual(pegawai_b.owner, self.user_b)

        list_resp = self.client.get(reverse("pegawai:daftar_pegawai"))
        self.assertContains(list_resp, "Pegawai B")
        self.assertNotContains(list_resp, "Pegawai A")

    def test_profito_has_owner_field(self):
        profito = Profito.objects.create(
            owner=self.user_a,
            nama_suplayer="Supplier X",
            description="Test",
            date=date.today(),
            jumlah_brg=Decimal("10.00"),
            harga_jual=Decimal("5000.00"),
            harga_beli=Decimal("3000.00"),
        )
        self.assertEqual(profito.owner, self.user_a)
