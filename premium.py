"""Telegram custom emoji UI; no external runtime dependencies beyond aiogram."""
import config
import logging
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, MessageEntity
from aiogram.exceptions import TelegramBadRequest

# Public custom emoji catalog, TgAndroidIcons / RestrictedEmoji.
# IDs are strings, never floats. See README for the source and how to override.
DEFAULTS = {
    'welcome': ('🤖', '5372981976804366741'),
    'manuals': ('📖', '5258328383183396223'),
    'team': ('👥', '5258513401784573443'),
    'subscribe': ('🔒', '5258476306152038031'),
    'success': ('✅', '5920052658743283381'),
    'error': ('❌', '5258226313285607065'),
    'warning': ('⚠️', '5258474669769497337'),
    'admin': ('⚙️', '5258420634785947640'),
    'products': ('📁', '5875206779196935950'),
    'add': ('✨', '5877318502947229960'),
    'edit': ('✏️', '5839380464116175529'),
    'delete': ('🗑', '5258130763148172425'),
    'links': ('📎', '5260730055880876557'),
    'wallet': ('💳', '5258260149037965799'),
    'broadcast': ('🚀', '5875506366050734240'),
    'stats': ('📊', '5877485980901971030'),
    'orders': ('📄', '5258477770735885832'),
    'back': ('⬅️', '5877536313623711363'),
    'pay': ('🪙', '5258368777350816286'),
    'check': ('🔄', '5260687119092817530'),
    'pending': ('⏳', '5451732530048802485'),
    'info': ('ℹ️', '5258503720928288433'),
    'rocket': ('🚀', '5445284980978621387'),
}
LABELS = {
    'Мануалы':'manuals', 'Вступить в команду':'team', 'Подписаться':'subscribe',
    'Проверить подписку':'check', 'Товары':'products', 'Добавить':'add',
    'Ссылки':'links','Кошельки':'wallet','Рассылка':'broadcast','Статистика':'stats',
    'Заказы':'orders','Редактировать':'edit','Удалить':'delete','Подтвердить':'success',
    'Назад':'back','crypto':'pay','xrocket':'rocket','TRC20':'wallet','BEP20':'wallet',
    'Оплатить':'pay','Проверить оплату':'check','Отправить TXID':'orders',
    'Premium-эмодзи':'admin', 'Админ-панель':'admin', 'Главное меню':'back', 'Оформление':'edit', 'Баннер':'info', 'Приветствие':'welcome', 'Отмена':'back', 'Цвет кнопок':'edit', '‹ Предыдущая':'back', 'Следующая ›':'back',
}
PRETTY = {'crypto':'Crypto Bot','xrocket':'xRocket'}
PREFIXES = (
    ('Подпишитесь','subscribe'), ('Добро пожаловать','welcome'),
    ('Админ-панель','admin'), ('Каталог','manuals'), ('Удалено','delete'),
    ('Отправьте 4','edit'), ('Отправьте ключ','admin'), ('Отправьте текст','broadcast'),
    ('Пользователи:','stats'), ('Подтверждено','success'), ('Товар недоступен','warning'),
    ('Заказ','orders'), ('Не удалось','error'), ('Отправьте TXID','orders'),
    ('Оплата пока','pending'), ('Ошибка','error'), ('Оплата подтверждена','success'),
    ('Отменено','error'), ('Новый перевод','wallet'), ('Доставлено','success'),
    ('Сохранено','success'),
)

def utf16(s):
    return len(s.encode('utf-16-le')) // 2

class PremiumUI:
    def __init__(self, bot, setting):
        self.bot, self.setting = bot, setting
        self.enabled = config.PREMIUM_EMOJI
        self.alts = {}
        self.unavailable = set()

    def emoji(self, role):
        alt, default_id = DEFAULTS[role]
        ident = self.setting('emoji:'+role, default_id)
        return self.alts.get(ident, alt), ident

    async def validate(self):
        if not self.enabled: return
        ids = list({self.emoji(role)[1] for role in DEFAULTS})
        try:
            stickers = await self.bot.get_custom_emoji_stickers(custom_emoji_ids=ids)
            self.alts.update({s.custom_emoji_id:s.emoji for s in stickers if s.custom_emoji_id and s.emoji})
            self.unavailable = set(ids) - {s.custom_emoji_id for s in stickers}
            if self.unavailable: logging.warning('Some custom emoji IDs unavailable: %s', self.unavailable)
        except Exception as exc:
            logging.warning('Custom emoji startup validation failed: %s', type(exc).__name__)

    def keyboard(self, *rows):
        out = []
        for row in rows:
            buttons = []
            for label, target in row:
                role = LABELS.get(label, 'manuals' if target.startswith('p:') else 'info')
                alt, ident = self.emoji(role)
                title = PRETTY.get(label, label)
                data = {'url':target} if target.startswith('https://') else {'callback_data':target}
                if self.setting('ui_colors', '1') == '1':
                    if role == 'delete': data['style'] = 'danger'
                    elif label in ('Подтвердить','Оплатить','Проверить подписку','Вступить в команду','Добавить'): data['style'] = 'success'
                    elif role in ('manuals','pay','rocket','subscribe'): data['style'] = 'primary'
                if self.enabled and ident not in self.unavailable:
                    buttons.append(InlineKeyboardButton(text=title, icon_custom_emoji_id=ident, **data))
                else:
                    buttons.append(InlineKeyboardButton(text=alt+' '+title, **data))
            out.append(buttons)
        return InlineKeyboardMarkup(inline_keyboard=out)

    def fallback_keyboard(self, markup):
        if not markup: return None
        fallback = []
        for row in markup.inline_keyboard:
            new = []
            for b in row:
                ident = getattr(b, "icon_custom_emoji_id", None)
                alt = next((self.emoji(r)[0] for r in DEFAULTS if self.emoji(r)[1]==ident), '')
                new.append(b.model_copy(update={'icon_custom_emoji_id':None, 'style':None, 'text':(alt+' ' if ident and alt else '')+b.text}))
            fallback.append(new)
        return InlineKeyboardMarkup(inline_keyboard=fallback)

    async def send(self, destination, text, *, reply_markup=None, role=None, entities=None, decorate=True, edit=False, rich=False):
        # Explicit UTF-16 entities avoid HTML injection from catalog text, links, etc.
        entities = list(entities or [])
        if rich:
            first = text.split('\n', 1)[0]
            if first:
                entities.append(MessageEntity(type='bold', offset=0, length=utf16(first)))
            offset = 0
            for i, line in enumerate(text.split('\n')):
                if i and line.startswith(('Цена:', 'Статус:', 'Пользователи:', 'Заказы:', 'Оплачено:', 'На проверке:', 'Сеть:', 'Сумма:', 'Адрес:')):
                    entities.append(MessageEntity(type='bold', offset=offset, length=utf16(line.split(':',1)[0]+':')))
                offset += utf16(line+'\n')
        if decorate:
            role = role or next((r for prefix,r in PREFIXES if text.startswith(prefix)), 'info')
            alt, ident = self.emoji(role)
            prefix = alt+' '
            text = prefix + text
            entities = [e.model_copy(update={'offset':e.offset+utf16(prefix)}) for e in entities]
            if self.enabled and ident not in self.unavailable:
                entities.insert(0, MessageEntity(type='custom_emoji',offset=0,length=utf16(alt),custom_emoji_id=ident))
        can_edit = edit and hasattr(destination, 'edit_text') and bool(getattr(destination, 'text', None))
        async def sender(text, **kw):
            if can_edit:
                try:
                    return await destination.edit_text(text, **kw)
                except TelegramBadRequest as exc:
                    reason = str(exc).lower()
                    if 'message is not modified' in reason: return destination
                    if not any(x in reason for x in ('message can\'t be edited', 'message to edit not found', 'message author required')): raise
            if hasattr(destination,'answer'): return await destination.answer(text, **kw)
            return await self.bot.send_message(destination,text,**kw)
        if not self.enabled:
            entities = [e for e in entities if e.type!='custom_emoji']
        try:
            return await sender(text, entities=entities or None, reply_markup=reply_markup)
        except TelegramBadRequest as exc:
            # Retry a rejected request without custom emoji, not network failures.
            if not any(e.type=='custom_emoji' for e in entities) and not (reply_markup and any(getattr(b, "icon_custom_emoji_id", None) or getattr(b, "style", None) for row in reply_markup.inline_keyboard for b in row)):
                raise
            logging.warning('Telegram rejected decorated message, trying plain emoji: %s', exc)
            return await sender(text, entities=[e for e in entities if e.type!='custom_emoji'] or None, reply_markup=self.fallback_keyboard(reply_markup))
