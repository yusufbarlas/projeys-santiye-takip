# -*- coding: utf-8 -*-
"""G5 — açılmış kaydı düzeltme (kusur + CİMER ikizi).

Kullanıcının isteği: *"bir şeyler unutursak düzeltebilelim."* Bugüne kadar
yanlış girilen bir başlık/daire yalnızca kaydı SİLİP yeniden açarak
düzeltilebiliyordu — bu da kaydın geçmişini ve fotoğraflarını yok ediyordu.

Kendi iş alanı olduğu için baştan kendi modülünde açıldı (CLAUDE.md).

## EN KRİTİK KURAL — usta işe başladıysa kayıt KİLİTLENİR

Düzenleme yalnız `PENDING_ASSIGN` ve `OPEN` durumlarında açıktır. Sebebi
yetki değil **kanıt bütünlüğü**: usta sahaya girip "İşe Başla" fotoğrafını
yükledikten sonra kaydın tanımı değişirse, o fotoğraf artık BAŞKA bir işi
belgeliyor duruma düşer. Fotoğraflar TOKİ'ye karşı kanıttır; bir yıl sonra
kayda bakan kişi "bu foto bu işin mi?" diye sorabilmemeli.

Bu yüzden kural rol yetkisiyle DE aşılamaz — admin bile geçemez. Yetki
"düzeltebilir mi", durum "düzeltilebilir mi" sorusudur; ikisi ayrıdır.

## İZ BIRAKIR

Her düzenleme geçmişe bir satır düşer ve NELERİN değiştiğini yazar. Sessiz
düzeltme, düzeltmenin kendisinden tehlikelidir: kayıt hep öyleymiş gibi
görünür.
"""
from django.contrib import messages
from django.shortcuts import redirect, render

from .kapsam import can_access_record, creatable_santiyeler, is_admin

#: Usta sahaya girmeden önceki iki durum. Başka hiçbir durumda düzenleme yok.
DUZENLENEBILIR_DURUMLAR = {'PENDING_ASSIGN', 'OPEN'}

#: Geçmiş satırında insan diliyle görünecek alan adları.
_ALAN_ADLARI = {
    'title': 'Başlık', 'baslik': 'Başlık',
    'description': 'Açıklama', 'detay': 'Açıklama',
    'ada': 'Ada', 'blok': 'Blok', 'daire': 'Daire', 'mahal': 'Mahal',
    'atanan_ustalar': 'Atanan ustalar',
    'sikayet_no': 'Şikayet No', 'hak_sahibi': 'Hak Sahibi',
    'telefon': 'Telefon', 'resmi_sure_sonu': 'Resmi Süre Sonu',
}


def _durum(kayit):
    """İkizlerde alan adı farklı: Kusur.status ↔ CimerSikayet.durum."""
    return getattr(kayit, 'durum', None) or getattr(kayit, 'status', None)


def duzenlenebilir_mi(user, kayit):
    """Bu kullanıcı bu kaydı ŞU AN düzeltebilir mi?

    Üç koşul birden: yetki + şantiye erişimi + durum. Detay ekranındaki buton
    da bunu sorar — buton ile görünüm ayrışırsa kullanıcı görünen bir butona
    basıp hata alır (bkz. `silebilir_mi`, aynı kalıp).
    """
    profile = getattr(user, 'userprofile', None)
    yetkili = is_admin(user) or bool(profile and profile.can_edit_defect)
    if not yetkili:
        return False
    if not can_access_record(user, kayit):
        return False
    return _durum(kayit) in DUZENLENEBILIR_DURUMLAR


def _degisenler(form):
    """Değişen alanların insan diliyle adları. Boşsa hiçbir şey değişmemiştir."""
    return [_ALAN_ADLARI.get(alan, alan) for alan in form.changed_data]


def kayit_duzenle_akisi(request, kayit, form_sinifi, detay_url):
    """GET formu gösterir, POST kaydeder. İkizlerin İKİSİ de buradan geçer.

    Tek kopya olması şart: yetki kapısı, durum kilidi ve geçmiş satırı iki
    yerde yazılsaydı biri gün gelir güncellenmeden kalırdı.
    """
    if not duzenlenebilir_mi(request.user, kayit):
        # Neden reddedildiğini AYIRT EDEREK söyle: "yetkin yok" ile "artık geç"
        # farklı sorunlardır ve kullanıcı ikisine farklı tepki verir.
        if _durum(kayit) not in DUZENLENEBILIR_DURUMLAR:
            messages.error(
                request, "Usta işe başladıktan sonra kayıt düzenlenemez — "
                         "yüklenen kanıtın hangi işe ait olduğu belirsizleşir.")
        else:
            messages.error(request, "Bu kaydı düzenleme yetkiniz bulunmuyor.")
        return redirect(detay_url, pk=kayit.pk)

    if request.method == 'POST':
        form = form_sinifi(request.POST, instance=kayit,
                           santiye_qs=creatable_santiyeler(request.user))
        if form.is_valid():
            degisenler = _degisenler(form)
            form.save()
            if degisenler:
                durum = _durum(kayit)
                kayit.history.create(
                    old_status=durum, new_status=durum,
                    changed_by=request.user,
                    rejection_reason="DÜZENLEME — {} şu alanları düzeltti: {}.".format(
                        request.user.get_full_name() or request.user.username,
                        ", ".join(degisenler)),
                    revizyon=kayit.revizyon_no)
                messages.success(request, "Kayıt güncellendi: " + ", ".join(degisenler) + ".")
            else:
                # Hiçbir şey değişmediyse geçmişe satır YAZILMAZ; yoksa zaman
                # çizelgesi anlamsız "düzenledi" satırlarıyla dolar.
                messages.info(request, "Hiçbir alan değişmedi.")
            return redirect(detay_url, pk=kayit.pk)
    else:
        form = form_sinifi(instance=kayit,
                           santiye_qs=creatable_santiyeler(request.user))

    return render(request, 'kayit_duzenle.html', {
        'form': form,
        'kayit': kayit,
        'cimer': hasattr(kayit, 'durum'),
        'geri_url': detay_url,
    })
