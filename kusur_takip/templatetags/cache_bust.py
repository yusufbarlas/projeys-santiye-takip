import os

from django import template
from django.conf import settings
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def static_v(path):
    """Statik dosya URL'sine dosyanın değişiklik zamanını (?v=) ekler.

    Böylece CSS/JS her değiştiğinde URL değişir ve tarayıcı önbelleği yerine
    güncel dosyayı indirir. Dosya bulunamazsa sade URL döner.
    """
    url = static(path)
    try:
        full_path = os.path.join(settings.BASE_DIR, 'static', *path.split('/'))
        mtime = int(os.path.getmtime(full_path))
        sep = '&' if '?' in url else '?'
        return f"{url}{sep}v={mtime}"
    except OSError:
        return url
