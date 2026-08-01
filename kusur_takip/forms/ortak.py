# -*- coding: utf-8 -*-
"""Formların paylaştığı altyapı: konum alanları, çoklu dosya alanları, kullanıcı
süzgeçleri.

Buradaki hiçbir sınıf tek başına bir ekrana ait değildir; kusur, CİMER, personel
ve şantiye formlarının hepsi bunları kullanır.
"""
from django import forms
from django.db.models import Q
from django.contrib.auth.models import User

from ..models import Santiye, Ada, Blok, Daire, Mahal, UserProfile


class KonumAlanlariMixin(forms.Form):
    """Ada / Blok / Daire / Mahal bağımlı (cascading) seçim alanları.

    Konum artık serbest metin DEĞİL; adminin tanımladığı master-data'dan seçilir.
    __init__'te `_konum_kur(santiye_qs)` çağrılır → queryset'ler şantiye kapsamına
    daraltılır (izolasyon). `clean` hiyerarşi tutarlılığını sunucuda doğrular —
    JS bypass edilse bile başka şantiyenin/adanın bloğu-dairesi kabul edilmez.
    """
    ada = forms.ModelChoiceField(
        queryset=Ada.objects.none(), label="Ada", empty_label="— Ada seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_ada', 'data-konum': 'ada'}))
    blok = forms.ModelChoiceField(
        queryset=Blok.objects.none(), label="Blok", empty_label="— Önce ada seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_blok', 'data-konum': 'blok'}))
    daire = forms.ModelChoiceField(
        queryset=Daire.objects.none(), label="Daire", empty_label="— Önce blok seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_daire', 'data-konum': 'daire'}))
    mahal = forms.ModelChoiceField(
        queryset=Mahal.objects.none(), label="Mahal", empty_label="— Mahal seçiniz —",
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'id_mahal', 'data-konum': 'mahal'}))

    def _konum_kur(self, santiye_qs):
        ids = list(santiye_qs.values_list('id', flat=True)) if santiye_qs is not None else []
        # Queryset'ler TÜM kapsam kadar geniştir (POST doğrulaması için); daraltmayı JS/AJAX yapar.
        self.fields['ada'].queryset = Ada.objects.filter(santiye_id__in=ids).select_related('santiye')
        self.fields['blok'].queryset = Blok.objects.filter(ada__santiye_id__in=ids)
        self.fields['daire'].queryset = Daire.objects.filter(blok__ada__santiye_id__in=ids)
        self.fields['mahal'].queryset = Mahal.objects.filter(santiye_id__in=ids)
        # Açılır listede yalnızca adın kendisi görünsün (şantiye/hiyerarşi parantezi değil);
        # şantiye zaten ayrıca seçildiğinden __str__'in ekstra bağlamı burada gereksiz.
        for alan in ('ada', 'blok', 'daire', 'mahal'):
            self.fields[alan].label_from_instance = lambda obj: obj.ad
        # C17: ÇİZİMİ daralt. queryset'e DOKUNULMAZ (yukarıdaki satırlar geniş kalır).
        for alan in ('ada', 'blok', 'daire', 'mahal'):
            self._cizimi_daralt(alan)

    def _cizimi_daralt(self, alan):
        """HTML'e yalnız boş etiket + SEÇİLİ kaydı basar (C17, 31 Tem 2026).

        ÖLÇÜM: Görev Ata sayfası 1.269 `<option>` çiziyordu — 48 KB HTML,
        tarayıcıda 174 ms. Bu emeğin TAMAMI boşa gidiyordu:
        `parts/konum_cascading.html` sayfa yüklenir yüklenmez
        (`:59 yenileAdaMahal()`) her select'in `innerHTML`'ini siliyor (`:25`)
        ve seçenekleri AJAX'tan yeniden dolduruyor. Dördü de (ada/blok/daire/
        mahal) her koşulda siliniyor — yani sunucunun bastığı option'lar
        indiriliyor, ayrıştırılıyor ve anında çöpe atılıyordu.

        ⚠️ EN KRİTİK AYRIM — `field.queryset` GENİŞ KALIR.
        Daraltılan yalnızca `widget.choices`, yani ÇİZİM. Doğrulama
        `queryset` üzerinden yapıldığı için JS bypass edilse bile başka
        şantiyenin dairesi REDDEDİLMEYE devam eder (bkz. `clean` ve
        şantiye izolasyonu testleri). Bu ayrım kaybolursa izolasyon delinir.

        Seçili kayıt neden yine de basılıyor: form hatayla geri döndüğünde JS,
        o an seçili değeri `sel.value` ile okuyup koruyor
        (`konum_cascading.html:21`) — ve okuma SİLMEDEN ÖNCE oluyor. Yani
        seçili option'ın HTML'de bulunması şart; basılmazsa kullanıcının
        girdiği daire sessizce kaybolur.

        ⚠️ Kabul edilen bedel: JS kapalıysa bu dört alan boş kalır (önceden
        doluydu). Uygulama zaten PWA ve cascading tasarımı baştan JS'e dayanıyor.
        """
        alan_obj = self.fields[alan]
        ham = (self.data.get(self.add_prefix(alan)) if self.is_bound
               else self.initial.get(alan, alan_obj.initial))

        secenekler = []
        if alan_obj.empty_label is not None:
            secenekler.append(('', alan_obj.empty_label))
        if ham:
            pk = getattr(ham, 'pk', ham)
            try:
                nesne = alan_obj.queryset.filter(pk=pk).first()
            except (ValueError, TypeError):
                nesne = None          # elle kurcalanmış POST: geçersiz pk
            if nesne is not None:
                secenekler.append((nesne.pk, alan_obj.label_from_instance(nesne)))
        alan_obj.widget.choices = secenekler

    def clean(self):
        cleaned = super().clean()
        ada = cleaned.get('ada')
        blok = cleaned.get('blok')
        daire = cleaned.get('daire')
        mahal = cleaned.get('mahal')
        if ada and blok and blok.ada_id != ada.id:
            self.add_error('blok', "Seçilen blok bu adaya ait değil.")
        if blok and daire and daire.blok_id != blok.id:
            self.add_error('daire', "Seçilen daire bu bloğa ait değil.")
        if ada and mahal and mahal.santiye_id != ada.santiye_id:
            self.add_error('mahal', "Seçilen mahal bu şantiyeye ait değil.")
        return cleaned


def santiyelere_gore_filtrele(qs, santiye_ids):
    """Kullanıcı queryset'ini verilen şantiyelere göre süzer.
    Bir kişi birden fazla şantiyede çalışabilir (çoklu atama) — birincil şantiyesi,
    ek atamaları ve şeflik yaptığı şantiyelerin tümü dikkate alınır.

    ⚡ İKİ ADIMLI — ölçümle gelen bir düzeltme (1 Ağu, canlı).
    Eskiden tek sorguydu: üç ilişki üzerinden `OR` + `distinct()`. İkisi
    çoğa-çok olduğu için PostgreSQL iki M2M tablosunu çaprazlıyor, şişen ara
    sonucu sonra `DISTINCT` ile tekilleştiriyordu.

    ÖLÇÜLDÜ — `/gorev/ata/`:
        ADMIN         78 ms / 18 sorgu   ← bu süzgece HİÇ uğramaz (kapsam yok)
        Şantiye Şefi  1938 ms / 26 sorgu ← sorgu sayısı aynı, süre 25 KAT
    Sorgu sayısı düşük olduğu için bu bir N+1 DEĞİLDİ; tek sorgunun ağırlığıydı.
    Bu yüzden çözümü de `select_related`/`prefetch_related` değil.

    Şimdi: önce id'ler toplanıyor (üç küçük, indeksli sorgu), sonra tek bir
    `id__in`. JOIN kurulmadığı için ne satır çoğalması ne `DISTINCT` maliyeti
    kalıyor. `DISTINCT` de gereksizleşti — küme zaten tekil.
    """
    ids = list(santiye_ids) or [0]
    kisi_ids = set()
    kisi_ids.update(
        UserProfile.objects.filter(santiyeler__id__in=ids).values_list('user_id', flat=True))
    kisi_ids.update(
        UserProfile.objects.filter(santiye_id__in=ids).values_list('user_id', flat=True))
    kisi_ids.update(
        Santiye.sefler.through.objects.filter(santiye_id__in=ids)
        .values_list('user_id', flat=True))
    return qs.filter(id__in=kisi_ids or [0])


def kullanici_santiye_adlari(user):
    """Kişinin çalıştığı şantiyelerin adı, etiketlerde göstermek için.

    Adlar ELDEKİ NESNELERDEN okunuyor, id'lerle yeniden sorgulanmıyor.
    Eski hâli `Santiye.objects.filter(id__in=prof.santiye_ids)` idi ve kişi başına
    3 sorgu ediyordu (santiye_ids'in 2'si + bu 1). Bu fonksiyon seçenek
    etiketlerinde HER KİŞİ için çağrıldığından maliyet kişi sayısıyla çarpılıyordu
    — /gorev/ata/'nın 1,758 sn sürmesinin yarısı buydu (ölçüm: 28 Tem).

    Çağıran `prefetch_related('userprofile__santiyeler', 'sef_santiyeler')` derse
    buradaki `.all()`lar ek sorgu ATMAZ; demezse davranış aynı kalır."""
    prof = getattr(user, 'userprofile', None)
    if not prof:
        return '—'
    santiyeler = {s.id: s.name for s in prof.santiyeler.all()}
    santiyeler.update({s.id: s.name for s in user.sef_santiyeler.all()})
    if prof.santiye_id and prof.santiye_id not in santiyeler:
        # Birincil şantiye M2M'lerde yoksa tek sorguyla tamamlanır (nadir hâl).
        santiyeler[prof.santiye_id] = prof.santiye.name
    # Ada göre sıralanır: eski hâli Santiye sorgusunun kendi sıralamasını
    # kullanıyordu; sözlük ekleme sırası bırakılsaydı etiket metni kişiden
    # kişiye rastgele sıralanırdı.
    return ', '.join(sorted(santiyeler.values())) if santiyeler else '—'


def usta_havuzu():
    """Sahada işi YAPIP atanan işi görebilen kullanıcılar.

    Bu iki yetkinin birlikte aranması bilinçlidir: şef/kısım şefi denetler
    (işi yapmaz), denetçi (TOKİ/UBM) yalnızca izler, personel ise yalnızca
    puantaj tutar (`can_view_defects=False`). Üçü de havuzun dışında kalır.
    """
    # prefetch_related BURADA, tek yerde: bu havuzu kullanan her form seçenek
    # başına `santiye_ids` (şantiye haritası) ve/veya `kullanici_santiye_adlari`
    # (etiket) çağırıyor. İkisi de `.all()` kullandığı için prefetch'i GÖRÜR ve
    # ek sorgu atmaz. Prefetch olmadan kişi başına 5 sorgu çıkıyordu; ~30 kişide
    # ~150 sorgu ve /gorev/ata/ 1,758 saniye sürüyordu (ölçüm: 28 Tem).
    #
    # Her forma tek tek eklemek yerine kaynağa konuldu — biri yeni bir form
    # yazarken eklemeyi unutursa sayfa sessizce yavaşlardı.
    # Maliyeti yok: yalnız sayılan/`exists()` edilen sorgularda prefetch hiç
    # çalışmaz (Django prefetch'i nesneler getirilirken yürütür).
    return User.objects.filter(
        is_active=True,
        userprofile__role__can_upload_completed_image=True,
        userprofile__role__can_view_defects=True,
    ).prefetch_related('userprofile__santiyeler', 'sef_santiyeler')


class AtanacakKisiSelect(forms.Select):
    """Görev atama listesinde her kişi seçeneğine çalıştığı şantiye id'lerini
    `data-santiyeler` olarak ekler; şablon JS'i seçilen şantiyeye göre kişi
    listesini daraltır (sadece o şantiyede çalışanlar görünür)."""
    santiye_haritasi = {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        try:
            uid = int(str(value))
        except (TypeError, ValueError):
            uid = None
        if uid is not None:
            ids = self.santiye_haritasi.get(uid, [])
            option['attrs']['data-santiyeler'] = ','.join(str(i) for i in ids)
        return option


class CokluUstaSelect(forms.CheckboxSelectMultiple):
    """G9 — bir göreve BİRDEN FAZLA usta seçimi (AtanacakKisiSelect'in çoklu
    karşılığı). Her checkbox'a çalıştığı şantiye id'lerini `data-santiyeler`
    olarak ekler; şablon JS'i seçilen şantiyeye göre listeyi daraltır. Checkbox
    listesi bilerek: mobilde `<select multiple>`'dan çok daha kullanışlıdır."""
    santiye_haritasi = {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        try:
            uid = int(str(value))
        except (TypeError, ValueError):
            uid = None
        if uid is not None:
            ids = self.santiye_haritasi.get(uid, [])
            option['attrs']['data-santiyeler'] = ','.join(str(i) for i in ids)
        return option


def coklu_usta_dogrula(ustalar, santiye):
    """G9 — atama formlarının ortak kuralı. Seçilen ustaların HEPSİ (a) verilen
    şantiyede çalışmalı, (b) AYNI kısım şefine (parent_manager) bağlı olmalı —
    sahada birlikte giden ustalar aynı kısım şefine raporlar; farklı kısım
    şeflerinin ustaları tek göreve karışamaz (kullanıcı kararı).

    Döner: hata mesajı (str) — sorun yoksa ''. Çağıran uygun alana ekler.
    Boş liste burada SORUN DEĞİLDİR: "en az bir usta" zorunluluğu alanın
    `required` bayrağına bırakılır (GorevAta'da zorunlu, KusurEkle'de opsiyonel).
    """
    ustalar = list(ustalar or [])
    if not ustalar:
        return ""
    if santiye is not None:
        for u in ustalar:
            prof = getattr(u, 'userprofile', None)
            if prof and santiye.id not in prof.santiye_ids:
                ad = u.get_full_name() or u.username
                return (f"{ad} bu şantiyede çalışmıyor. Önce Şantiye Yönetimi'nden "
                        "bu şantiyeye atayın ya da listeden çıkarın.")
    kisim_sefleri = set()
    for u in ustalar:
        prof = getattr(u, 'userprofile', None)
        kisim_sefleri.add(prof.parent_manager_id if prof else None)
    if len(kisim_sefleri) > 1:
        return ("Seçilen ustalar farklı kısım şeflerine bağlı. Aynı göreve yalnız "
                "aynı kısım şefine bağlı ustalar birlikte atanabilir.")
    return ""


class UstaYonetForm(forms.Form):
    """G9 — açık bir göreve sonradan usta ekle/çıkar. Kusur ve CİMER ikizi
    ortak kullanır; kayıt tek şantiyeye bağlı olduğundan daraltma JS'i gerekmez.
    En az bir usta kalmalıdır (atamayı düzenlemek içindir, tamamen kaldırmak için değil)."""
    ustalar = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(),
        widget=CokluUstaSelect(),
        label="Atanan Ustalar",
    )

    def __init__(self, *args, santiye=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._santiye = santiye
        self.fields['ustalar'].queryset = santiyelere_gore_filtrele(
            usta_havuzu(), [santiye.id] if santiye else [])
        self.fields['ustalar'].label_from_instance = lambda u: u.get_full_name() or u.username

    def clean(self):
        cleaned = super().clean()
        hata = coklu_usta_dogrula(cleaned.get('ustalar'), self._santiye)
        if hata:
            self.add_error('ustalar', hata)
        return cleaned


class MultipleFileInput(forms.FileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'multiple': True, 'class': 'form-control', 'accept': 'image/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            result = [single_file_clean(d, initial) for d in data]
        else:
            result = single_file_clean(data, initial)
        return result


# --- Video yükleme (iki aşamalı kanıt akışı) ---
# Video SIKIŞTIRILMAZ; yalnızca boyut + tip doğrulaması yapılır. nginx tarafında
# client_max_body_size da yükseltilmelidir (bkz. deploy/nginx-santiye.conf).
VIDEO_AZAMI_BOYUT = 200 * 1024 * 1024  # 200 MB
VIDEO_IZINLI_UZANTILAR = ('.mp4', '.mov', '.m4v', '.webm')
VIDEO_IZINLI_TIPLER = ('video/mp4', 'video/quicktime', 'video/webm', 'video/x-m4v', '')


def _video_dogrula(dosya):
    """Tek bir yüklenen video dosyasını boyut ve tip açısından doğrular."""
    if dosya.size > VIDEO_AZAMI_BOYUT:
        mb = VIDEO_AZAMI_BOYUT // (1024 * 1024)
        raise forms.ValidationError(f"Video en fazla {mb} MB olabilir. Lütfen daha kısa/küçük bir video yükleyin.")
    ad = (dosya.name or '').lower()
    tip = getattr(dosya, 'content_type', '') or ''
    # Mobil tarayıcılar content_type'ı boş/yanlış gönderebildiğinden uzantı ile de kontrol edilir.
    if not ad.endswith(VIDEO_IZINLI_UZANTILAR) and tip not in VIDEO_IZINLI_TIPLER:
        raise forms.ValidationError("Geçersiz video biçimi. Yalnızca MP4, MOV, M4V veya WEBM kabul edilir.")
    return dosya


class MultipleVideoField(forms.FileField):
    """Çoklu video yükleme alanı (MultipleImageField'in video karşılığı)."""
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'multiple': True, 'class': 'form-control', 'accept': 'video/*'}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [_video_dogrula(single_file_clean(d, initial)) for d in data]
        return _video_dogrula(single_file_clean(data, initial))


def en_az_bir_medya(cleaned, foto_alani, video_alani, mesaj):
    """Kanıt zorunluluğunun ortak kuralı: foto VEYA video, en az biri.

    İki aşamada da (işe başlama, işi bitirme) ve iki iş alanında da (kusur,
    CİMER) aynı kural geçerli olduğu için tek yerde durur; birinde değişip
    diğerinde unutulmasın."""
    fotolar = cleaned.get(foto_alani) or []
    videolar = cleaned.get(video_alani) or []
    if not fotolar and not videolar:
        raise forms.ValidationError(mesaj)
    return cleaned


# --- G11 Bölüm 6: her adıma isteğe bağlı ek medya --------------------------
# Şef/kısım şefi, kaydın DURUMUNU DEĞİŞTİRMEDEN kanıt ekleyebilir. Baypastan
# ayrı bir ihtiyaç: iş akışı ilerlemiş olsa bile eksik kalan bir fotoğraf
# sonradan konulabilmeli (TOKİ dosyası tamamlansın diye).
#
# Form ikizlerin İKİSİNE de hizmet eder (kusur + CİMER): alanlar birebir aynı,
# iki kopya olsaydı biri gün gelir güncellenmeden kalırdı.
EK_MEDYA_TURLERI = [
    ('baslangic', 'İşe Başlama Kanıtı'),
    ('onarim', 'Onarım (Son Hali)'),
    ('kontrol', 'Kontrol (Mühendis İncelemesi)'),
]


class EkMedyaForm(forms.Form):
    tur = forms.ChoiceField(
        choices=EK_MEDYA_TURLERI, label="Hangi bölüme eklensin",
        widget=forms.Select(attrs={'class': 'form-control'}))
    foto = MultipleImageField(required=False, label="Fotoğraf (çoklu seçilebilir)")
    video = MultipleVideoField(required=False, label="Video (isteğe bağlı)")

    def clean(self):
        cleaned = en_az_bir_medya(
            super().clean(), 'foto', 'video',
            "Eklemek için en az bir fotoğraf veya video seçin.")
        # Kontrol görseli modelinde video alanı YOKTUR (yalnız image). Sessizce
        # yutulursa kullanıcı videoyu yükledim sanır ve kanıt kaybolur.
        if cleaned.get('tur') == 'kontrol' and cleaned.get('video'):
            raise forms.ValidationError(
                "Kontrol bölümü video taşımaz; videoyu 'Onarım' bölümüne ekleyin.")
        return cleaned
