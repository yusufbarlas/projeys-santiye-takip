# -*- coding: utf-8 -*-
"""Ekranlar (views) paketi.

Eskiden tek bir views.py idi ve 3283 satıra ulaştığında VS Code yanıt
vermez oldu — dosya, üzerinde çalışılamadığı için bölündü.

Bu dosya alt modüllerin TAMAMINI yeniden dışa açar; böylece urls.py,
tests.py ve context_processors.py `from .views import X` demeye devam
edebilir. Bölme sırasında hiçbir çağıranın değişmemesi bilinçliydi:
davranış değişikliği olmadığını testlerin kanıtlayabilmesi için.

Yeni ekran eklerken ilgili modüle yaz; yeni bir iş alanıysa yeni modül
aç ve buraya ekle. Bir modül 800 satırı geçtiyse tekrar böl.
"""

from .kapsam import *  # noqa: F401,F403
from .ortak import *  # noqa: F401,F403
from .baypas import *  # noqa: F401,F403
from .duzenle import *  # noqa: F401,F403
from .panel import *  # noqa: F401,F403
from .kusur import *  # noqa: F401,F403
from .konum import *  # noqa: F401,F403
from .oturum import *  # noqa: F401,F403
from .ekip import *  # noqa: F401,F403
from .cimer import *  # noqa: F401,F403
from .santiye import *  # noqa: F401,F403
from .puantaj import *  # noqa: F401,F403
from .raporlar import *  # noqa: F401,F403
from .bildirim import *  # noqa: F401,F403
from .personel import *  # noqa: F401,F403
from .talep import *  # noqa: F401,F403
from .medya import *  # noqa: F401,F403
from .pwa import *  # noqa: F401,F403
