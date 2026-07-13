"""Python 3.14 + Django 5.0 uyumluluk yaması.

Django 5.0'ın `django.template.context.BaseContext.__copy__` metodu `copy(super())`
kullanır. Python 3.14'te bu, "'super' object has no attribute 'dicts'" hatası verir ve
şablon Context kopyalayan yerleri (Django admin liste sayfaları, test istemcisi) çökertir.

Aşağıdaki yama, aynı sığ kopyalama davranışını Python 3.14 uyumlu biçimde yeniden yazar.
Django, Python 3.14'ü resmi destekleyen bir sürüme yükseltilirse bu yama kaldırılabilir.
"""
from django.template.context import BaseContext


def _patched_copy(self):
    duplicate = self.__class__.__new__(self.__class__)
    duplicate.__dict__.update(self.__dict__)
    duplicate.dicts = self.dicts[:]
    return duplicate


def apply():
    BaseContext.__copy__ = _patched_copy
