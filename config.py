"""Read deployment configuration and locate persistent application data."""
import os
import re
import warnings
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / '.env', interpolate=False)

DATA_DIR = os.getenv('DATA_DIR', '/app/data')
DATA_PATH = (BASE_DIR / DATA_DIR).resolve()
DATABASE_PATH = DATA_PATH / 'hub.db'
LEGACY_DATABASE_PATH = BASE_DIR / 'hub.db'
BANNER_PATH = DATA_PATH / 'banner.jpg'
DEFAULT_BANNER_PATH = BASE_DIR / 'banner.jpg'

BOT_TOKEN = os.getenv('BOT_TOKEN', '').strip()
CRYPTO_TOKEN = os.getenv('CRYPTO_TOKEN', '').strip()
XROCKET_TOKEN = os.getenv('XROCKET_TOKEN', '').strip()

_channel = os.getenv('CHANNEL', '@workerHubs').strip()
CHANNEL = int(_channel) if re.fullmatch(r'-?[0-9]+', _channel) else _channel
CHANNEL_URL = os.getenv('CHANNEL_URL', '').strip()
if not CHANNEL_URL and _channel.startswith('@'):
    CHANNEL_URL = 'https://t.me/' + _channel[1:]

PREMIUM_EMOJI = os.getenv('PREMIUM_EMOJI', '1').strip().lower() not in ('0', 'false', 'no', 'off')


def normalize_admin_ids(value):
    """Accept a single ID, a collection of IDs, or a comma-separated string."""
    if isinstance(value, str):
        value = value.strip()
        if len(value) >= 2 and (value[0], value[-1]) in (('[', ']'), ('(', ')')):
            value = value[1:-1].strip()
        value = [item.strip() for item in value.split(',') if item.strip()]
    elif type(value) is int:
        value = (value,)
    if not isinstance(value, (tuple, list, set)):
        return ()
    result = []
    for item in value:
        if isinstance(item, str) and re.fullmatch(r'[0-9]+', item.strip()):
            try:
                item = int(item.strip())
            except ValueError:
                return ()
        if type(item) is not int or item <= 0:
            return ()
        if item not in result:
            result.append(item)
    return tuple(result)


ADMIN_IDS = ()
for key in ('ADMIN_IDS', 'ADMIN_ID'):
    value = os.getenv(key, '').strip()
    if value:
        ADMIN_IDS = normalize_admin_ids(value)
        if ADMIN_IDS:
            break
        warnings.warn(f'Invalid {key} value in the environment.', RuntimeWarning)

SETTINGS_DEFAULTS = {
    'TRC20': os.getenv('TRC20', '').strip(),
    'BEP20': os.getenv('BEP20', '').strip(),
    'ui_banner': '1',
    'ui_colors': '1',
    'ui_welcome': 'Добро пожаловать! Здесь собраны наши материалы и информация о вступлении в команду.',
    'manuals': 'catalog',
    'team': CHANNEL_URL,
}


def validate():
    if not BOT_TOKEN:
        raise SystemExit('Укажите BOT_TOKEN в .env или в окружении хостинга.')
    if not ADMIN_IDS:
        raise SystemExit('Укажите числовые ID администраторов в ADMIN_IDS.')
    try:
        channel_link = urlsplit(CHANNEL_URL)
    except ValueError:
        raise SystemExit('Проверьте формат CHANNEL_URL.') from None
    if not CHANNEL or channel_link.scheme != 'https' or not channel_link.hostname or not channel_link.path.strip('/'):
        raise SystemExit('Укажите CHANNEL и действительную HTTPS-ссылку на канал в CHANNEL_URL.')
    if not DATA_DIR.strip():
        raise SystemExit('Укажите папку хранения в DATA_DIR, например /app/data.')
