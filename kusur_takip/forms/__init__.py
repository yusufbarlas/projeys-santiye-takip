# -*- coding: utf-8 -*-
"""Formlar konuya göre modüllere bölünmüştür (bkz. CLAUDE.md — modül boyutu kuralı).

Tek dosya 800 satırı aştığı için bölündü. Buradaki yeniden dışa açma sayesinde
`from .forms import X` her yerde çalışmaya devam eder; yeni bir form eklerken
ilgili modüle yaz ve aşağıya ekle — yoksa import eden ekran onu bulamaz.
"""
from .ortak import (EK_MEDYA_TURLERI, AtanacakKisiSelect, CokluUstaSelect,
                    EkMedyaForm, KonumAlanlariMixin, MultipleFileInput,
                    MultipleImageField, MultipleVideoField, UstaYonetForm,
                    coklu_usta_dogrula, en_az_bir_medya, kullanici_santiye_adlari,
                    santiyelere_gore_filtrele, usta_havuzu)
from .kusur import (GorevAtaForm, KurumKusurBildirimForm, KusurBaslaForm,
                    KusurDuzenleForm, KusurEkleForm, KusurKontrolForm,
                    KusurRedForm, KusurTamamlaForm)
from .cimer import (CimerSikayetBaslaForm, CimerSikayetDuzenleForm,
                    CimerSikayetEkleForm, CimerSikayetKontrolForm,
                    CimerSikayetRedForm, CimerSikayetTamamlaForm,
                    KurumCimerBildirimForm, TalepAtamaForm, TalepRedForm)
from .personel import EkipDuzenleForm, EkipEkleForm, PersonelAyrilForm, PersonelFormBase
from .santiye import SantiyeForm, SantiyeRoluForm
