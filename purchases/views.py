from django.contrib.auth.models import User
from django.db import transaction
import json
from io import BytesIO
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Sum, Count, F
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import get_template
from django.views import View
from xhtml2pdf import pisa
import sweetify

from products.models import Product, Category
from zetaapp.models import StockMovement
from zetaapp.services.stock import record_stock_movement, reverse_stock_movement
from .models import Purchase, PurchaseDetail


@login_required(login_url="/accounts/login/")
def purchase_list_view(request):
    purchases = Purchase.objects.filter(owner=request.user).order_by('-id')

    totals = purchases.aggregate(
        total_transactions=Count('id'),
        total_items=Sum('purchasedetail__quantity'),
        total_expense=Sum('sub_total'),
    )

    context = {
        "breadcrumb": {"parent": "Transaksi", "child": "Pembelian (Barang Masuk)"},
        "active_icon": "purchases",
        "purchases": purchases,
        "totals": totals,
    }
    return render(request, "purchases/purchases.html", context=context)


# Helper function untuk membersihkan input angka
def clean_num(value):
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    # Hapus karakter selain angka, titik, dan minus
    val_str = str(value).replace("Rp", "").replace(".", "").replace(",", ".").strip()
    try:
        return float(val_str)
    except ValueError:
        return 0.0


def get_user_instance(user_input):
    if isinstance(user_input, User):
        return user_input
    if hasattr(user_input, 'pk'):
        try:
            return User.objects.get(pk=user_input.pk)
        except Exception:
            pass
    try:
        return User.objects.get(pk=int(user_input))
    except Exception:
        return User.objects.first()


@login_required(login_url="/accounts/login/")
def purchase_add_view(request):
    if request.method == 'POST' and request.headers.get('x-requested-with') == 'XMLHttpRequest':
        try:
            current_user = request.user

            data = json.loads(request.body)
            supplier_name = data.get('supplier_name', '').strip() or 'Umum'
            note = data.get('note', '').strip()

            sub_total = clean_num(data.get('sub_total', 0.0))
            amount_payed = clean_num(data.get('amount_payed', 0.0))
            amount_change = clean_num(data.get('amount_change', 0.0))
            ongkos_muat = clean_num(data.get('ongkos_muat', 0.0))
            gaji_pegawai = clean_num(data.get('gaji_pegawai', 0.0))
            biaya_lain = clean_num(data.get('biaya_lain', 0.0))
            susutan_persen = clean_num(data.get('susutan_persen', 0.0))
            tabungan_persen = clean_num(data.get('tabungan_persen', 30.0))

            if sub_total <= 0 or not data.get('products'):
                return JsonResponse({
                    'success': False, 
                    'message': 'Transaksi tidak valid (Total nol atau tanpa produk).'
                }, status=400)

            from zetaapp.models import Profito2

            with transaction.atomic():
                # Pre-process products to get buy prices and calculate totals
                processed_items = []
                total_qty = 0.0
                total_modal = 0.0

                for product in data['products']:
                    price_float = clean_num(product.get('price')) # Selling price per kg/unit
                    qty_float = clean_num(product.get('quantity'))
                    if qty_float <= 0:
                        qty_float = 1.0

                    total_det = clean_num(product.get('total_product'))
                    if total_det <= 0:
                        total_det = price_float * qty_float

                    product_id = product.get('id')
                    if not product_id or str(product_id).lower() in ['null', 'none', '']:
                        product_name = product.get('name', '').strip()
                        if not product_name:
                            raise ValueError("Nama produk baru tidak boleh kosong.")

                        existing_product = Product.objects.filter(
                            name__iexact=product_name, owner=current_user
                        ).first()

                        if existing_product:
                            product_obj = existing_product
                        else:
                            default_category, _ = Category.objects.get_or_create(
                                name='Uncategorized',
                                owner=current_user,
                                defaults={'description': '', 'status': 'ACTIVE'}
                            )
                            product_obj = Product.objects.create(
                                name=product_name,
                                price=price_float,
                                owner=current_user,
                                description='Deskripsi Produk Baru',
                                status='ACTIVE',
                                category=default_category
                            )
                    else:
                        try:
                            product_obj = Product.objects.get(
                                id=int(product_id), owner=current_user
                            )
                        except (Product.DoesNotExist, ValueError):
                            raise ValueError(f'Produk dengan ID {product_id} tidak ditemukan.')

                    avg_buy_price = clean_num(product.get('avg_buy_price')) or float(product_obj.price or 0.0)
                    total_modal += avg_buy_price * qty_float
                    total_qty += qty_float

                    processed_items.append({
                        'product_obj': product_obj,
                        'price_float': price_float,
                        'qty_float': qty_float,
                        'total_det': total_det,
                        'avg_buy_price': avg_buy_price,
                    })

                profit_kotor = sub_total - total_modal
                susutan_val = sub_total * (susutan_persen / 100.0)
                total_biaya_op = ongkos_muat + gaji_pegawai + biaya_lain + susutan_val
                net_profit = profit_kotor - total_biaya_op
                tabungan_amount = max(0.0, net_profit) * (tabungan_persen / 100.0)

                new_purchase = Purchase.objects.create(
                    supplier_name=supplier_name,
                    note=note,
                    sub_total=sub_total,
                    grand_total=sub_total,
                    amount_payed=amount_payed,
                    amount_change=amount_change,
                    owner=current_user,
                    ongkos_muat=ongkos_muat,
                    gaji_pegawai=gaji_pegawai,
                    biaya_lain=biaya_lain,
                    susutan_persen=susutan_persen,
                    tabungan_persen=tabungan_persen,
                    profit_kotor=profit_kotor,
                    net_profit=net_profit,
                    tabungan_amount=tabungan_amount
                )

                for item in processed_items:
                    product_obj = item['product_obj']
                    price_float = item['price_float']
                    qty_float = item['qty_float']
                    total_det = item['total_det']
                    avg_buy_price = item['avg_buy_price']

                    detail = PurchaseDetail.objects.create(
                        purchase=new_purchase,
                        product=product_obj,
                        cost_price=price_float,
                        quantity=qty_float,
                        total_detail=total_det
                    )

                    # Barang Keluar (Jual) -> stok berkurang dan tercatat di ledger.
                    record_stock_movement(
                        product=product_obj,
                        owner=request.user,
                        direction=StockMovement.OUT,
                        quantity=qty_float,
                        source_type="PURCHASE_DETAIL",
                        source_id=detail.pk,
                        idempotency_key=f"purchase-detail:{detail.pk}:initial",
                        reference=new_purchase.transaction_number,
                        note="Barang Keluar ke pembeli/pabrik",
                    )

                    # SYNC KE PROFIT MODULE (Profito2)
                    portion = (qty_float / total_qty) if total_qty > 0 else (1.0 / len(processed_items))
                    item_ongkos_muat = (ongkos_muat * portion) / qty_float if qty_float > 0 else 0
                    item_gaji_pegawai = (gaji_pegawai * portion) / qty_float if qty_float > 0 else 0
                    item_biaya_lain = (biaya_lain * portion) / qty_float if qty_float > 0 else 0

                    Profito2.objects.create(
                        owner=request.user,
                        nama_barang=product_obj.name,
                        berat_input=qty_float,
                        harga_beli_per_kg=avg_buy_price,
                        harga_jual_per_kg=price_float,
                        solar=item_biaya_lain,
                        karung=0,
                        ongkos_kirim=0,
                        ongkos_sortir=0,
                        ongkos_giling=0,
                        ongkos_muat=item_ongkos_muat,
                        gaji_pegawai=item_gaji_pegawai,
                        susutan_persen=susutan_persen,
                        tabungan_persen=tabungan_persen,
                        keterangan=f"Otomatis dari Barang Keluar (Jual) #{new_purchase.transaction_number} (Pabrik: {supplier_name})",
                        purchase=new_purchase
                    )

            return JsonResponse({
                'success': True,
                'message': f'Transaksi Barang Keluar #{new_purchase.transaction_number} berhasil disimpan dan dicatat ke Profit!',
                'redirect_url': '/purchases/'
            })

        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'message': 'Format data JSON tidak valid.'}, status=400)

        except ValueError as e:
            return JsonResponse({'success': False, 'message': f'Validasi Data Gagal: {str(e)}'}, status=400)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return JsonResponse({'success': False, 'message': f'Terjadi kesalahan server: {str(e)}'}, status=500)

    initial_items = []
    from_sale_id = request.GET.get('from_sale') or request.GET.get('copy_from_sale')
    source_sale = None
    if from_sale_id:
        from sales.models import Sale, SaleDetail
        source_sale = Sale.objects.filter(id=from_sale_id, owner=request.user).first()
        if source_sale:
            for d in source_sale.saledetail_set.select_related('product').all():
                p = d.product
                total_masuk = SaleDetail.objects.filter(product=p, sale__owner=request.user).aggregate(total=Sum('quantity'))['total'] or 0
                total_keluar = PurchaseDetail.objects.filter(product=p, purchase__owner=request.user).aggregate(total=Sum('quantity'))['total'] or 0
                stock_qty = float(total_masuk) - float(total_keluar)

                selling_p = float(p.selling_price) if p.selling_price and float(p.selling_price) > 0 else float(p.price or 0)
                buy_p = float(d.price)

                initial_items.append({
                    'id': p.id,
                    'name': p.name,
                    'price': selling_p,
                    'quantity': float(d.quantity),
                    'total_product': selling_p * float(d.quantity),
                    'stock_qty': stock_qty,
                    'avg_buy_price': buy_p,
                })

    from sales.models import Sale
    recent_sales = Sale.objects.filter(owner=request.user).order_by('-id')[:20]

    context = {
        "breadcrumb": {"parent": "Transaksi", "child": "Tambah Barang Keluar (Jual)"},
        "active_icon": "purchases",
        "initial_items_json": json.dumps(initial_items),
        "source_sale": source_sale,
        "recent_sales": recent_sales,
    }
    return render(request, "purchases/purchases_add.html", context=context)


@login_required(login_url="/accounts/login/")
def get_sale_items_ajax_view(request, sale_id):
    from sales.models import Sale, SaleDetail
    sale = get_object_or_404(Sale, id=sale_id, owner=request.user)
    items = []
    for d in sale.saledetail_set.select_related('product').all():
        p = d.product
        total_masuk = SaleDetail.objects.filter(product=p, sale__owner=request.user).aggregate(total=Sum('quantity'))['total'] or 0
        total_keluar = PurchaseDetail.objects.filter(product=p, purchase__owner=request.user).aggregate(total=Sum('quantity'))['total'] or 0
        stock_qty = float(total_masuk) - float(total_keluar)

        selling_p = float(p.selling_price) if p.selling_price and float(p.selling_price) > 0 else float(p.price or 0)
        buy_p = float(d.price)

        items.append({
            'id': p.id,
            'name': p.name,
            'price': selling_p,
            'quantity': float(d.quantity),
            'total_product': selling_p * float(d.quantity),
            'stock_qty': stock_qty,
            'avg_buy_price': buy_p,
        })
    return JsonResponse({
        'success': True, 
        'items': items, 
        'supplier_name': sale.customer.first_name if sale.customer else ''
    })

@login_required(login_url="/accounts/login/")
def purchase_details_view(request, purchase_id):
    try:
        purchase = Purchase.objects.get(id=purchase_id, owner=request.user)
        details = PurchaseDetail.objects.filter(purchase=purchase)

        context = {
            "breadcrumb": {"parent": "Transaksi", "child": "Detail Barang Keluar (Jual)"},
            "active_icon": "purchases",
            "purchase": purchase,
            "details": details,
        }
        return render(request, "purchases/purchases_details.html", context=context)
    except Exception as e:
        messages.error(request, 'Terjadi kesalahan saat mengambil data.')
        return redirect('purchases:purchase_list')


@login_required(login_url="/accounts/login/")
def delete_purchase(request, purchase_id):
    purchase = get_object_or_404(Purchase, id=purchase_id, owner=request.user)

    if request.method == "POST":
        # Batalkan setiap pergerakan keluar dengan catatan reversal.
        details = PurchaseDetail.objects.filter(purchase=purchase).select_related("product")
        for detail in details:
            movement = StockMovement.objects.filter(
                source_type="PURCHASE_DETAIL", source_id=detail.pk,
                owner=request.user, direction=StockMovement.OUT,
            ).first()
            if movement:
                reverse_stock_movement(
                    movement=movement,
                    idempotency_key=f"reversal:stockmovement:{movement.pk}",
                    note=f"Pembatalan transaksi barang keluar {purchase.transaction_number}",
                )
            else:
                # Kompatibilitas transaksi lama sebelum ledger diterapkan.
                record_stock_movement(
                    product=detail.product, owner=request.user,
                    direction=StockMovement.IN, quantity=detail.quantity,
                    source_type="LEGACY_PURCHASE_DELETE", source_id=detail.pk,
                    idempotency_key=f"legacy-purchase-delete:{detail.pk}",
                    reference=purchase.transaction_number,
                    note="Koreksi pembatalan transaksi lama sebelum ledger",
                )

        details.delete()
        purchase.delete()

        messages.success(request, "Transaksi berhasil dihapus dan stok telah dikembalikan!")
        return redirect('purchases:purchase_list')

    messages.error(request, "Permintaan tidak valid.")
    return redirect('purchases:purchase_list')


def render_to_pdf(template_src, context_dict={}):
    template = get_template(template_src)
    html = template.render(context_dict)
    result = BytesIO()
    pdf = pisa.pisaDocument(BytesIO(html.encode("ISO-8859-1")), result)
    if not pdf.err:
        return HttpResponse(result.getvalue(), content_type='application/pdf')
    return None


class ViewPDF(LoginRequiredMixin, View):
    login_url = "/accounts/login/"
    def get(self, request, purchase_id, *args, **kwargs):
        purchase = get_object_or_404(Purchase, id=purchase_id, owner=request.user)
        details = PurchaseDetail.objects.filter(purchase=purchase)

        data = {
            "purchase": purchase,
            "details": details
        }

        pdf_response = render_to_pdf('purchases/purchases_receipt_pdf.html', data)
        if pdf_response:
            pdf_response['Content-Disposition'] = 'inline'
            return pdf_response
        return HttpResponse("Gagal membuat PDF nota.", status=500)
