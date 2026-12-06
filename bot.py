import asyncio, sqlite3, logging, sys

if __name__ == "__main__":
 print("[WORKERS HUB] bot.py 2.2.3 started", flush=True)
 logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s: %(message)s", force=True)

log = logging.getLogger("workers_hub")
from decimal import Decimal
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, FSInputFile
from aiogram.utils.token import TokenValidationError
import aiohttp
from premium import PremiumUI, DEFAULTS
import config
config.validate()
try:
 bot = Bot(config.BOT_TOKEN)
except TokenValidationError:
 raise SystemExit('Некорректный формат BOT_TOKEN. Проверьте .env или окружение хостинга.') from None
dp = Dispatcher()
ADMINS=set(config.ADMIN_IDS); CHANNEL=config.CHANNEL
if config.LEGACY_DATABASE_PATH.is_file() and not config.DATABASE_PATH.exists():
 raise SystemExit(f'Найдена прежняя БД. Перенесите {config.LEGACY_DATABASE_PATH} в {config.DATABASE_PATH} и запустите бота снова.')
try:
 config.DATA_PATH.mkdir(parents=True, exist_ok=True)
 db = sqlite3.connect(config.DATABASE_PATH)
except (OSError, sqlite3.Error) as exc:
 raise SystemExit(f'Не удалось открыть БД {config.DATABASE_PATH}: {type(exc).__name__}') from None
db.row_factory=sqlite3.Row
db.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY); CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY,v TEXT); CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,price TEXT,description TEXT,delivery TEXT); CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,product INTEGER,provider TEXT,invoice TEXT,amount TEXT,delivery TEXT,status TEXT DEFAULT 'pending');''')
def run(sql,args=()):
 c=db.execute(sql,args); db.commit(); return c

def setting(k,default=''):
 r=db.execute('SELECT v FROM settings WHERE k=?',(k,)).fetchone(); return r[0] if r else config.SETTINGS_DEFAULTS.get(k,default)

ui=PremiumUI(bot,setting)
kb=ui.keyboard
send=ui.send
async def subscribed(uid):
 try:
  member = await asyncio.wait_for(bot.get_chat_member(CHANNEL,uid), timeout=12)
  return member.status in ('member','administrator','creator') or (member.status=='restricted' and getattr(member,'is_member',False))
 except Exception as exc:
  log.warning('Subscription check failed for channel %s: %s', CHANNEL, type(exc).__name__)
  return None
async def screen(m,text,**kwargs):
 await send(m,text,rich=True,**kwargs)

async def check_access(m, uid, edit=False):
 status = await subscribed(uid)
 retry = [('Проверить подписку', 'home')]
 if status is None:
  await screen(m, 'Сейчас не удалось проверить подписку. Попробуйте ещё раз позже.',
               role='warning', edit=edit, reply_markup=kb(retry))
 elif not status:
  await screen(m, 'Доступ к WORKERS HUB\n\nДля доступа к материалам подпишитесь на наш официальный канал.\n\n1. Откройте канал\n2. Подпишитесь\n3. Нажмите «Проверить подписку»',
               role='subscribe', edit=edit, reply_markup=kb([('Подписаться', config.CHANNEL_URL)], retry))
 return status is True

async def home(m,uid,edit=False):
 run('INSERT OR IGNORE INTO users VALUES(?)',(uid,))
 if not await check_access(m, uid, edit):
  return
 await screen(m, 'WORKERS HUB  /  MAIN MENU\n\n'+setting('ui_welcome','Добро пожаловать! Здесь собраны наши материалы и информация о вступлении в команду.')+'\n\nВыберите нужный раздел ниже.',role='welcome',edit=edit,reply_markup=kb([('Мануалы',setting('manuals','catalog'))],[('Вступить в команду',setting('team'))]))
@dp.message(Command('start'), F.from_user)
async def start(m):
 log.info('Received /start')
 if setting('ui_banner','1')=='1':
  try:
   banner = config.BANNER_PATH if config.BANNER_PATH.is_file() else config.DEFAULT_BANNER_PATH
   if banner.is_file():
    await asyncio.wait_for(m.answer_photo(FSInputFile(banner)), timeout=15)
  except Exception as exc: log.warning('Optional banner failed: %s',type(exc).__name__)
 await home(m, m.from_user.id)
 log.info('/start completed')
@dp.message(Command('admin'), F.from_user)
async def admin(m):
 if m.from_user.id not in ADMINS:return
 await admin_menu(m)

async def admin_menu(m,edit=False):
 await screen(m, 'WORKERS HUB  /  CONTROL PANEL\n\nСтатус: Администратор\n\nУправляйте каталогом, настройками и заказами в одном месте.',role='admin',edit=edit,reply_markup=kb([('Товары','a:products'),('Добавить','a:add')],[('Ссылки','a:links'),('Кошельки','a:wallets')],[('Рассылка','a:broadcast'),('Статистика','a:stats')],[('Заказы','a:orders'),('Оформление','a:design')],[('Premium-эмодзи','a:emoji')],[('Главное меню','home')]))
state={}
async def api(provider,method,data):
 if provider=='crypto':
  url='https://pay.crypt.bot/api/'+method; headers={'Crypto-Pay-API-Token':config.CRYPTO_TOKEN}
 else:
  url='https://pay.xrocket.tg/'+method; headers={'Rocket-Pay-Key':config.XROCKET_TOKEN}
 async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
  async with s.post(url,json=data,headers=headers) if provider=='crypto' or method=='tg-invoices' else s.get(url,headers=headers) as r:
   r.raise_for_status(); j=await r.json(); return j['result'] if provider=='crypto' else j['data']
@dp.callback_query()
async def callback(c):
 await c.answer(); uid=c.from_user.id; m=c.message; d=c.data
 if not d or not isinstance(m, Message):
  return
 if d.startswith('a:'):
  if uid not in ADMINS:return
  action=d[2:]
  if action=='menu':
   state.pop(uid,None)
   await admin_menu(m,edit=True)
  elif action=='design':
   await screen(m,'Оформление  /  DESIGN\n\nБаннер: '+('включён' if setting('ui_banner','1')=='1' else 'выключен')+'\nЦветные кнопки: '+('включены' if setting('ui_colors','1')=='1' else 'выключены')+'\n\nВыберите параметр оформления.',role='edit',edit=True,reply_markup=kb([('Баннер','a:toggle:banner'),('Цвет кнопок','a:toggle:colors')],[('Приветствие','a:welcome')],[('Premium-эмодзи','a:emoji')],[('Назад','a:menu')]))
  elif action in ('toggle:banner','toggle:colors'):
   key='ui_'+action.split(':')[1]; run('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,'0' if setting(key,'1')=='1' else '1'))
   await screen(m,'Настройка сохранена.',role='success',edit=True,reply_markup=kb([('Назад','a:design')]))
  elif action=='welcome':
   state[uid]='welcome'; await screen(m,'Приветствие\n\nОтправьте новый текст (до 800 символов). /cancel — отмена.',role='welcome',reply_markup=kb([('Отмена','a:menu')]))
  elif action=='emoji':
   await emoji_help(m)
  elif action=='products' or action.startswith('products:'):
   page=max(0,int(action.split(':')[1])) if ':' in action else 0
   count=db.execute('SELECT count(*) FROM products').fetchone()[0]; pages=max(1,(count+7)//8); page=min(page,pages-1)
   rows=[[(f"#{p['id']} {p['name'][:42]}",f"a:product:{p['id']}")] for p in db.execute('SELECT * FROM products ORDER BY id LIMIT 8 OFFSET ?',(page*8,))]
   nav=[]
   if page:nav.append(('‹ Предыдущая',f'a:products:{page-1}'))
   if page+1<pages:nav.append(('Следующая ›',f'a:products:{page+1}'))
   if nav: rows.append(nav)
   await screen(m,f'Товары  /  MANAGEMENT\n\nВсего: {count}  •  Страница {page+1}/{pages}\n\nВыберите товар для редактирования.',role='products',edit=True,reply_markup=kb(*rows,[('Добавить','a:add')],[('Назад','a:menu')]))
  elif action.startswith('product:'):
   p=db.execute('SELECT * FROM products WHERE id=?',(int(action.split(':')[1]),)).fetchone()
   if not p:return await screen(m,'Товар не найден.',role='warning',edit=True,reply_markup=kb([('Назад','a:products')]))
   await screen(m,f"#{p['id']}  {p['name']}\n\n{p['description']}\n\nЦена: {p['price']} USDT",role='products',edit=True,reply_markup=kb([('Редактировать',f"a:edit:{p['id']}"),('Удалить',f"a:delete_confirm:{p['id']}")],[('Назад','a:products')]))
  elif action.startswith('delete_confirm:'):
   pid=int(action.split(':')[1]);await screen(m,'Удаление товара\n\nПодтвердите удаление из каталога.',role='warning',edit=True,reply_markup=kb([('Удалить',f'a:delete:{pid}')],[('Назад',f'a:product:{pid}')]))
  elif action.startswith('delete:'):run('DELETE FROM products WHERE id=?',(int(action.split(':')[1]),)); await screen(m, 'Товар удалён.',role='success',edit=True,reply_markup=kb([('Назад','a:products')]))
  elif action=='add' or action.startswith('edit:'):
   state[uid]=action; await screen(m, 'Редактор товара\n\nОтправьте 4 строки:\n1. Название\n2. Цена USDT\n3. Описание\n4. Ссылка или текст выдачи\n\n/cancel — отмена.',role='edit',edit=True,reply_markup=kb([('Отмена','a:menu')]))
  elif action in ('links','wallets'):
   state[uid]=action; await send(m, 'Отправьте ключ и значение через пробел. '+('manuals (catalog или HTTPS URL), team (HTTPS URL)' if action=='links' else 'TRC20 или BEP20 и адрес; знак - отключает кошелёк'))
  elif action=='broadcast':state[uid]=action; await send(m, 'Отправьте текст рассылки. /cancel — отмена.')
  elif action=='stats':await screen(m, f"Статистика  /  OVERVIEW\n\nПользователи: {db.execute('SELECT count(*) FROM users').fetchone()[0]}\nЗаказы: {db.execute('SELECT count(*) FROM orders').fetchone()[0]}\nОплачено: {db.execute('SELECT count(*) FROM orders WHERE status=?',('paid',)).fetchone()[0]}\nНа проверке: {db.execute('SELECT count(*) FROM orders WHERE status=?',('review',)).fetchone()[0]}",role='stats',edit=True,reply_markup=kb([('Назад','a:menu')]))
  elif action=='orders':
   orders = db.execute("SELECT * FROM orders WHERE status='review' ORDER BY id LIMIT 50").fetchall()
   if not orders:
    await screen(m, 'На проверке нет заказов.', role='orders', edit=True, reply_markup=kb([('Назад','a:menu')]))
   for o in orders:
    await send(m, f"Заказ #{o['id']} | {o['provider']} | {o['amount']} USDT | TX: {o['invoice']}",reply_markup=kb([('Подтвердить',f"a:approve:{o['id']}")]))
  elif action.startswith('approve:'):
   o=db.execute("SELECT * FROM orders WHERE id=? AND status='review'",(int(action.split(':')[1]),)).fetchone()
   if o and await deliver(o):
    await send(m, 'Подтверждено')
   else:
    await send(m, 'Заказ уже обработан или недоступен')
  return
 if d=='home':
  state.pop(uid,None);return await home(m,uid,edit=True)
 if not await check_access(m, uid, edit=True):
  return
 if d=='catalog' or d.startswith('catalog:'):
  page=max(0,int(d.split(':')[1])) if ':' in d else 0
  count=db.execute('SELECT count(*) FROM products').fetchone()[0]; pages=max(1,(count+7)//8); page=min(page,pages-1)
  rows=[[(f"{p['name'][:45]} — {p['price']} USDT",f"p:{p['id']}")] for p in db.execute('SELECT * FROM products ORDER BY id LIMIT 8 OFFSET ?',(page*8,))]
  nav=[]
  if page:nav.append(('‹ Предыдущая',f'catalog:{page-1}'))
  if page+1<pages:nav.append(('Следующая ›',f'catalog:{page+1}'))
  if nav: rows.append(nav)
  await screen(m,f'Мануалы  /  CATALOG\n\nМатериалов: {count}  •  Страница {page+1}/{pages}\n\n'+('Выберите материал, чтобы открыть описание.' if count else 'Каталог пока пуст.'),role='manuals',edit=True,reply_markup=kb(*rows,[('Назад','home')]))
 elif d.startswith('p:'):
  p=db.execute('SELECT * FROM products WHERE id=?',(int(d.split(':')[1]),)).fetchone()
  if not p:return await send(m, 'Товар недоступен')
  methods=[x for x in ('crypto','xrocket') if (config.CRYPTO_TOKEN if x=='crypto' else config.XROCKET_TOKEN)]+[x for x in ('TRC20','BEP20') if setting(x) not in ('','-')]
  await screen(m, f"{p['name']}\n\n{p['description']}\n\nЦена: {p['price']} USDT\n\nВыберите способ оплаты.",role='manuals',edit=True,reply_markup=kb(*[[(x,f"buy:{p['id']}:{x}")] for x in methods],[('Назад','catalog')]))
 elif d.startswith('buy:'):
  _,pid,provider=d.split(':'); p=db.execute('SELECT * FROM products WHERE id=?',(int(pid),)).fetchone()
  if not p:return
  try:
   if provider=='crypto':
    r=await api(provider,'createInvoice',{'asset':'USDT','amount':p['price']}); inv=str(r['invoice_id']); url=r['bot_invoice_url']
   elif provider=='xrocket':
    r=await api(provider,'tg-invoices',{'currency':'USDT','amount':float(p['price']),'numPayments':1,'description':p['name']}); inv=str(r['id']); url=r['link']
   elif provider in ('TRC20','BEP20') and setting(provider) not in ('','-'):inv='';url=None
   else:return
   oid=run('INSERT INTO orders(uid,product,provider,invoice,amount,delivery) VALUES(?,?,?,?,?,?)',(uid,pid,provider,inv,p['price'],p['delivery'])).lastrowid
   if url:await screen(m, f"Заказ #{oid}  /  PAYMENT\n\nСумма: {p['price']} USDT\nСтатус: Ожидает оплаты\n\nПосле перевода нажмите «Проверить оплату».",role='pay',reply_markup=kb([('Оплатить',url)],[('Проверить оплату',f'check:{oid}')],[('Главное меню','home')]))
   else:await screen(m, f"Заказ #{oid}  /  TRANSFER\n\nСеть: {provider}\nСумма: {p['price']} USDT\nАдрес:\n{setting(provider)}\n\nПосле перевода отправьте TXID.",role='wallet',reply_markup=kb([('Отправить TXID',f'tx:{oid}')],[('Главное меню','home')]))
  except Exception:await send(m, 'Не удалось создать счёт. Обратитесь к администратору.')
 elif d.startswith(('check:','tx:')):
  o=db.execute('SELECT * FROM orders WHERE id=? AND uid=?',(int(d.split(':')[1]),uid)).fetchone()
  if not o or o['status']!='pending':return await send(m, 'Заказ уже обработан или недоступен')
  if d.startswith('tx:') and o['provider'] in ('TRC20','BEP20'):state[uid]=f"tx:{o['id']}";return await send(m, 'Отправьте TXID транзакции')
  try:
   if o['provider']=='crypto':r=(await api('crypto','getInvoices',{'invoice_ids':o['invoice']}))['items'][0]
   elif o['provider']=='xrocket':r=await api('xrocket','tg-invoices/'+o['invoice'],{})
   else:return
   if r['status']=='paid' and Decimal(str(r['amount']))==Decimal(o['amount']):await deliver(o)
   else:await send(m, 'Оплата пока не подтверждена')
  except Exception:await send(m, 'Ошибка проверки. Попробуйте позже.')
async def deliver(o):
 if not run("UPDATE orders SET status='sending' WHERE id=? AND status=?", (o['id'], o['status'])).rowcount:
  return False
 try:
  await send(o['uid'], 'Оплата подтверждена!\n'+o['delivery'])
 except Exception:
  run('UPDATE orders SET status=? WHERE id=?', (o['status'], o['id']))
  raise
 run("UPDATE orders SET status='paid' WHERE id=?", (o['id'],))
 return True
@dp.message(Command('cancel'), F.from_user)
async def cancel(m):state.pop(m.from_user.id,None);await send(m, 'Отменено')
async def emoji_help(m):
 await send(m, 'Premium-эмодзи\n\n/emoji роль — назначить эмодзи из следующего сообщения\n/emoji роль reset — восстановить исходный эмодзи\n\nРоли: '+', '.join(DEFAULTS),role='admin')

@dp.message(Command('emoji'), F.from_user)
async def emoji_command(m):
 uid=m.from_user.id
 if uid not in ADMINS:return
 args=m.text.split()
 if len(args)==1:return await emoji_help(m)
 if len(args) not in (2,3) or args[1] not in DEFAULTS or (len(args)==3 and args[2]!='reset'):
  return await send(m,'Неизвестная роль или команда. /emoji — список.',role='error')
 role=args[1]
 if len(args)==3:
  run('DELETE FROM settings WHERE k=?',('emoji:'+role,))
  state.pop(uid,None)
  return await send(m,'Эмодзи восстановлен.',role=role)
 state[uid]='emoji:'+role
 await send(m,'Отправьте один Premium-эмодзи для этой роли. /cancel — отмена.',role=role)

@dp.message(F.text, F.from_user)
async def input_text(m):
 uid=m.from_user.id; a=state.get(uid); t=m.text
 if not a:return
 try:
  if a.startswith('emoji:') and uid in ADMINS:
   role=a.split(':',1)[1]
   ids=[e.custom_emoji_id for e in (m.entities or []) if e.type=='custom_emoji' and e.custom_emoji_id]
   if len(ids)!=1:return await send(m,'Отправьте ровно один Premium-эмодзи, не стикер.',role='warning')
   stickers=await bot.get_custom_emoji_stickers(custom_emoji_ids=ids)
   if not stickers or not stickers[0].emoji:return await send(m,'Эмодзи не найден. Попробуйте другой.',role='error')
   ident=ids[0]; ui.alts[ident]=stickers[0].emoji; ui.unavailable.discard(ident)
   run('INSERT OR REPLACE INTO settings VALUES(?,?)',('emoji:'+role,ident))
   state.pop(uid,None)
   return await send(m,'Premium-эмодзи сохранён.',role=role)
  elif a.startswith('tx:'):
   if not await check_access(m, uid):
    return
   if len(t)!=64 or any(x not in '0123456789abcdefABCDEF' for x in t):raise ValueError('Нужен TXID из 64 hex-символов')
   if db.execute("SELECT 1 FROM orders WHERE lower(invoice)=lower(?) AND provider IN ('TRC20','BEP20')",(t,)).fetchone():raise ValueError('TXID уже использован')
   updated = run("UPDATE orders SET invoice=?,status='review' WHERE id=? AND uid=? AND status='pending' AND provider IN ('TRC20','BEP20')",
                 (t, int(a.split(':')[1]), uid)).rowcount
   state.pop(uid, None)
   if not updated:
    return await send(m, 'Заказ уже обработан или недоступен')
   for admin_id in ADMINS:
    try:await send(admin_id,'Новый перевод на проверку: /admin')
    except Exception:pass
   return await send(m, 'TXID отправлен на проверку.')
  elif uid not in ADMINS:return
  elif a=='welcome':
   if len(t)>800:raise ValueError('Слишком длинный текст')
   run('INSERT OR REPLACE INTO settings VALUES(?,?)',('ui_welcome',t))
  elif a=='add' or a.startswith('edit:'):
   name,price,desc,delivery=t.split('\n',3); p=Decimal(price)
   if not name.strip() or len(name)>100 or len(desc)>3000:raise ValueError('Название или описание вне лимита')
   if not p.is_finite() or p<=0 or p>100000 or p.as_tuple().exponent < -6:raise ValueError('Некорректная цена')
   if a=='add':run('INSERT INTO products(name,price,description,delivery) VALUES(?,?,?,?)',(name,str(p),desc,delivery))
   else:run('UPDATE products SET name=?,price=?,description=?,delivery=? WHERE id=?',(name,str(p),desc,delivery,int(a.split(':')[1])))
  elif a in ('links','wallets'):
   k,v=t.split(' ',1)
   if a=='links' and not ((k=='manuals' and v=='catalog') or (k in ('manuals','team') and v.startswith('https://'))):raise ValueError('Неверная ссылка')
   if a=='wallets' and k not in ('TRC20','BEP20'):raise ValueError('Неверная сеть')
   run('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,v))
  elif a=='broadcast':
   state.pop(uid,None); n=0
   for u in list(db.execute('SELECT id FROM users')):
    try:await send(u[0],t,entities=m.entities,decorate=False);n+=1
    except Exception:pass
    await asyncio.sleep(.06)
   return await send(m, f'Доставлено: {n}')
  state.pop(uid,None);await screen(m, 'Сохранено',role='success',reply_markup=kb([('Админ-панель','a:menu')]) if uid in ADMINS else kb([('Главное меню','home')]))
 except Exception as e:await send(m, 'Не удалось обработать ввод. Проверьте формат и повторите.')
async def main():
 log.info('Database: %s', config.DATABASE_PATH)
 try:
  log.info('Connecting to Telegram (getMe)')
  me = await asyncio.wait_for(bot.get_me(),timeout=20)
  log.info('Telegram connected: @%s (bot id %s)',me.username,me.id)
  webhook = await asyncio.wait_for(bot.get_webhook_info(),timeout=20)
  if webhook.url:
   log.warning('Webhook is configured; disabling it to use polling (pending updates retained)')
   await asyncio.wait_for(bot.delete_webhook(drop_pending_updates=False),timeout=20)
  try:
   membership = await asyncio.wait_for(bot.get_chat_member(CHANNEL,me.id),timeout=12)
   log.info('Channel %s: bot status %s',CHANNEL,membership.status)
   if membership.status not in ('administrator','creator'):
    log.warning('Make the bot an administrator of the subscription channel')
  except Exception as exc:
   log.warning('Channel preflight failed: %s; check channel username and bot admin rights',type(exc).__name__)
  try:
   await asyncio.wait_for(ui.validate(),timeout=8)
  except Exception as exc:
   log.warning('Premium emoji preflight skipped: %s',type(exc).__name__)
  log.info('POLLING STARTED; send /start to @%s',me.username)
  await dp.start_polling(bot,allowed_updates=dp.resolve_used_update_types(),close_bot_session=False)
  log.info('Polling stopped')
 finally:
  await bot.session.close()
if __name__=='__main__':
 try:
  asyncio.run(main())
 except KeyboardInterrupt:
  log.info('Stopped by operator')
 except Exception as exc:
  log.error('Startup failed: %s',type(exc).__name__)
  raise SystemExit(1) from None
