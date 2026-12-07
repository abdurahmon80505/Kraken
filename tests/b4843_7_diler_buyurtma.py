# -*- coding: utf-8 -*-
"""tests/b4843_7_diler_buyurtma.py — 4843.7: diler savati → POST /diler_buyurtma → «Buyurtmalarim» + 🤝 Dilerlar kartasi
[✅ Qabul] [❌ Rad] [💬 Yozish]; qabul → bron (faqat nalichka) + oddiy holat tugmalari; rad → bekor.

Ishga tushirish:  python tests/b4843_7_diler_buyurtma.py   (repo ildizidan)
Tarmoqqa HECH NARSA ketmaydi; saqlash — vaqtinchalik papkada; diler soxta (uid 777047).
"""
import asyncio
import atexit
import html
import json
import logging
import os
import re
import shutil
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

for k in ('BOT_TOKEN', 'MAIN_CHANNEL_ID', 'WEBHOOK_SECRET', 'POST_CHANNEL_ID', 'POST_KANALLAR', 'TEST_CHANNEL_ID',
          'CHANNEL_ID', 'GURUH_KANAL_ID', 'ESKI_BOT_TOKEN', 'RENDER_URL', 'ADMIN_GURUH', 'SHEET_URL'):
    os.environ.pop(k, None)
_VAQT = tempfile.mkdtemp(prefix='dlb-')
atexit.register(shutil.rmtree, _VAQT, True)
os.environ['BRON_FAYL'] = os.path.join(_VAQT, 'bron.json')
os.environ['MIJOZ_FAYL'] = os.path.join(_VAQT, 'mijoz.json')

import requests


def _tarmoq_yoq(*a, **kw):
    raise AssertionError(f'tarmoq so\'rovi: {a[:1]}')


requests.post = requests.get = _tarmoq_yoq
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402

logging.disable(logging.CRITICAL)
NATIJA = [0, 0]
SOROV = []
DILER, ADMIN = 777047, bot.ADMIN_ID
MID = [100]


def sinov(nom, shart, sabab=''):
    NATIJA[0 if shart else 1] += 1
    print(f'  ✓ {nom}' if shart else f'  ✗ {nom} — {sabab}')


class Javob:
    def __init__(self, kod=200, j=None):
        self.status_code, self._j = kod, j or {}
        self.text = json.dumps(self._j)

    def json(self):
        return self._j


def _post(url, **kw):
    usul = url.rsplit('/', 1)[-1]
    d = kw.get('json') or kw.get('data') or {}
    SOROV.append((usul, d))
    if usul == 'sendMessage':
        MID[0] += 1
        return Javob(200, {'ok': True, 'result': {'message_id': MID[0], 'entities': [],
                                                  'text': html.unescape(re.sub(r'<[^>]+>', '', d.get('text', '')))}})
    if usul == 'editMessageText':
        return Javob(200, {'ok': True, 'result': {'message_id': d['message_id'], 'text': d['text']}})
    return Javob(200, {'ok': True, 'result': True})


KAT = {'ok': True, 'diler': {'ism': 'Ali', 'dokon': 'Ali Mobile', 'shahar': 'Samarqand', 'tel': '+998901112233'},
       'katalog': [{'num': '21', 'nameUz': 'iPhone 13', 'dilerNarx': 400, 'min': 2, 'qadam': 2, 'soni': 5},
                   {'num': '22', 'nameUz': 'AirPods', 'dilerNarx': 35.5, 'min': 1, 'soni': 3}],
       'zakaz': [{'num': '90', 'nameUz': 'Pixel 8', 'dilerNarx': 250, 'min': 5}]}
SHEET = []
KAT_JAVOB = [KAT]


def _sheet(action, timeout=30, **p):
    SHEET.append(action)
    return KAT_JAVOB[0] if action == 'dilerKatalog' else {'ok': True}


bot.req.post = _post
bot.req.get = _post
bot.BOT_TOKEN = 'SINOV:TOKEN'
bot.TG_API = 'https://api.telegram.org/botSINOV:TOKEN'
bot._mijoz_saqlash = lambda: None
bot._mijoz_sync_belgila = lambda *a: None
bot._mijoz_sync_yoqilgan = lambda: False
SOTUV = []
bot._sotuv_sheet_yoz_asl = bot._sotuv_sheet_yoz
bot._kk_sheet = _sheet
bot.time.sleep = lambda s: None
bot.check_init_data = lambda s, max_age=86400: {'admin': ADMIN, 'diler': DILER, 'diler2': DILER + 1}.get(s)


def _fonsiz(self, ex, f, *a):
    fut = self.create_future()
    try:
        fut.set_result(f(*a))
    except Exception as e:
        fut.set_exception(e)
    return fut


asyncio.SelectorEventLoop.run_in_executor = _fonsiz
if hasattr(asyncio, 'ProactorEventLoop'):
    asyncio.ProactorEventLoop.run_in_executor = _fonsiz


class Sorov:
    def __init__(self, d):
        self._d = d

    async def json(self):
        return self._d


def yubor(init, savat, til='uz'):
    SOROV.clear()
    bot._DLB_OXIRGI.clear()
    r = asyncio.run(bot.diler_buyurtma_endpoint(Sorov({'initData': init, 'savat': savat, 'til': til})))
    return r.status, json.loads(r.body)


def sorov(usul):
    return [d for u, d in SOROV if u == usul]


def tugma_bos(data, kim=ADMIN):
    SOROV.clear()

    async def ish():
        await bot.handle_update({'update_id': 9000 + MID[0], 'callback_query': {
            'id': 'q1', 'data': data, 'from': {'id': kim}, 'message': {'message_id': 5, 'chat': {'id': kim}, 'text': KARTA[0]}}})
        for _ in range(20):
            await asyncio.sleep(0)
            v = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            if not v:
                break
            await asyncio.gather(*v, return_exceptions=True)
    MID[0] += 1
    asyncio.run(ish())


def yozuv(order, uid=DILER):
    return next((x for x in bot._mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)


def tugmalar(kb):
    return [t.get('callback_data') or t.get('url') for q in (kb or {}).get('inline_keyboard', []) for t in q]


# ── A. Savat tekshiruvi — sayt savat.js bilan bir xil ──────────────────────────────────────────────────────────────────
print('— A. dlb_togri / dlb_savat_tekshir')
l = {'min': 2, 'qadam': 2, 'soni': 5}
sinov('min 2, qadam 2, qoldiq 5 → 2 va 4 to\'g\'ri', bot.dlb_togri('nal', l, 2) and bot.dlb_togri('nal', l, 4))
sinov('… 1 (min dan kam), 3 (qadamga mos emas), 6 (qoldiqdan ko\'p) — xato',
      not any(bot.dlb_togri('nal', l, n) for n in (1, 3, 6)))
sinov('zakazda qoldiq cheklamaydi (min 5 → 500 to\'g\'ri)', bot.dlb_togri('zak', {'min': 5}, 500))
sinov('0, manfiy, True — xato', not any(bot.dlb_togri('nal', l, n) for n in (0, -2, True)))
nat, x = bot.dlb_savat_tekshir({'nal': {'21': 4, '22': '1'}, 'zak': {'90': 5.0}}, KAT)
sinov('to\'g\'ri savat → nal 2 qator, zak 1 qator, xato yo\'q', not x and len(nat['nal']) == 2 and len(nat['zak']) == 1, repr((nat, x)))
sinov('narx / nom — katalogdan (savatdagi narx e\'tiborga olinmaydi)',
      nat['nal'][0] == {'num': '21', 'nom': 'iPhone 13', 'narx': 400.0, 'soni': 4})
sinov('jami: 4 × 400 + 1 × 35.5 = 1635.5', bot.dlb_jami(nat['nal']) == 1635.5, bot.dlb_jami(nat['nal']))
sinov("katalogda yo'q → 'yoq:55'", bot.dlb_savat_tekshir({'nal': {'55': 1}}, KAT)[1] == 'yoq:55')
sinov("zakaz raqami nalichkada → 'yoq:90'", bot.dlb_savat_tekshir({'nal': {'90': 5}}, KAT)[1] == 'yoq:90')
sinov("son mos emas → 'son:21'", bot.dlb_savat_tekshir({'nal': {'21': 3}}, KAT)[1] == 'son:21')
sinov("kasr son → 'son:22'", bot.dlb_savat_tekshir({'nal': {'22': 1.5}}, KAT)[1] == 'son:22')
sinov("bo'sh / 0 → 'bosh'", bot.dlb_savat_tekshir({'nal': {'21': 0}}, KAT)[1] == 'bosh')
sinov("buzuq → 'savat'", bot.dlb_savat_tekshir('x', KAT)[1] == 'savat' and bot.dlb_savat_tekshir({'nal': [1]}, KAT)[1] == 'savat')

# ── B. Endpoint ────────────────────────────────────────────────────────────────────────────────────────────────────────
print('— B. POST /diler_buyurtma')
sinov('imzosiz → 401', yubor('yoq', {'nal': {'21': 2}})[0] == 401)
KAT_JAVOB[0] = {'ok': False, 'msg': 'ruxsat'}
sinov('tasdiqlanmagan diler → 403, yozuv yo\'q', yubor('diler2', {'nal': {'21': 2}})[0] == 403 and not bot._mijoz_ol(DILER + 1)['buyurtma'])
KAT_JAVOB[0] = None
sinov('jadval javob bermadi → 503', yubor('diler', {'nal': {'21': 2}})[0] == 503)
KAT_JAVOB[0] = KAT
k, j = yubor('diler', {'nal': {'21': 3}})
sinov("son xato → 400 'son:21', karta ketmadi", k == 400 and j.get('error') == 'son:21' and not sorov('sendMessage'), repr(j))
k, j = yubor('diler', {'nal': {'21': 4, '22': 1}, 'zak': {'90': 5}})
sinov('to\'g\'ri savat → 200, ikki buyurtma (nalichka + zakaz)', k == 200 and j.get('ok') and
      [b['tur'] for b in j['buyurtma']] == ['nalichka', 'zakaz'], repr(j))
NAL, ZAK = j['buyurtma'][0]['order'], j['buyurtma'][1]['order']
sinov('raqam — D + 6 belgi, har xil', re.fullmatch(r'D[A-Z0-9]{6}', NAL) and re.fullmatch(r'D[A-Z0-9]{6}', ZAK) and NAL != ZAK)
sinov('jami javobda: 1635.5 va 1250', [b['jami'] for b in j['buyurtma']] == [1635.5, 1250])
b = yozuv(NAL)
sinov("«Buyurtmalarim» yozuvi: manba diler, holat kutilmoqda, tur nalichka", b and b['manba'] == 'diler' and
      b['holat'] == 'kutilmoqda' and b['tur'] == 'nalichka' and b['dlb'] == 'yangi', repr(b)[:200])
sinov("admin_xabar — HH:MM (fon sikli qayta yubormaydi)", re.fullmatch(r'\d\d:\d\d', b['admin_xabar'] or '')
      and b['admin_xabar'] not in bot._BUYURTMA_KUTADI, b.get('admin_xabar'))
sinov('ism / do\'kon / tel — diler varag\'idan', b['ism'] == 'Ali' and b['diler'] == {'dokon': 'Ali Mobile', 'shahar': 'Samarqand'}
      and b['tel'] == '+998901112233')
kartalar = sorov('sendMessage')
sinov('ikki karta, ikkalasida [✅ Qabul] [❌ Rad] [💬 Yozish]', len(kartalar) == 2 and all(
    tugmalar(c.get('reply_markup')) == [f'dlb_ok:{DILER}:{o}', f'dlb_no:{DILER}:{o}', f'tg://user?id={DILER}']
    for c, o in zip(kartalar, (NAL, ZAK))), repr(kartalar)[:300])
t = kartalar[0]['text']
sinov("karta matni: №, 📦 Nalichka, do'kon, tovar qatori, jami, holat bloki",
      f'Diler buyurtma №{NAL}' in t and '📦 Nalichka' in t and 'Ali Mobile' in t and '№21 · iPhone 13 — 4 × 400$' in t
      and 'Jami: 1635.5$' in t and "⏳ To'lov kutilmoqda" in t and '🕒 Buyurtma:' in t, t)
sinov('ketma-ket ikkinchi yuborish (10 s ichida) → 429', asyncio.run(
    bot.diler_buyurtma_endpoint(Sorov({'initData': 'diler', 'savat': {'nal': {'22': 1}}}))).status == 429)
sinov('mijoz_holat «Buyurtmalarim» da ikkala buyurtma', [x['order'] for x in json.loads(asyncio.run(
    bot.mijoz_holat_endpoint(Sorov({'initData': 'diler'}))).body)['buyurtma']][:2] in ([ZAK, NAL], [NAL, ZAK]))
sinov('mijoz_holat — diler buyurtmasida dlb bor', {x['order']: x.get('dlb') for x in json.loads(asyncio.run(
    bot.mijoz_holat_endpoint(Sorov({'initData': 'diler'}))).body)['buyurtma']}.get(NAL) in ('yangi', 'qabul', 'rad'))

# ── C. Admin sinovi (3490) ─────────────────────────────────────────────────────────────────────────────────────────────
print('— C. Admin — faqat 🧪 SINOV kartasi')
oldin = len(bot._mijoz_ol(ADMIN)['buyurtma'])
k, j = yubor('admin', {'nal': {'21': 2}})
sinov('200, sinov: true', k == 200 and j.get('sinov'), repr(j))
sinov('yozuv yo\'q', len(bot._mijoz_ol(ADMIN)['buyurtma']) == oldin)
c = sorov('sendMessage')
sinov('karta — SINOV boshi, tugmasiz', len(c) == 1 and c[0]['text'].startswith(html.unescape(bot._SINOV_BOSH)[:4]) or
      c[0]['text'].startswith(bot._SINOV_BOSH[:4]) and not c[0].get('reply_markup'), repr(c)[:200])

# ── D. Qabul / Rad tugmalari ───────────────────────────────────────────────────────────────────────────────────────────
print('— D. Karta tugmalari')
KARTA = [kartalar[0]['text']]
tugma_bos(f'dlb_ok:{DILER}:{NAL}', kim=DILER)
sinov('diler o\'zi bossa — hech narsa o\'zgarmaydi', yozuv(NAL)['dlb'] == 'yangi')
tugma_bos(f'dlb_ok:{DILER}:{NAL}')
b = yozuv(NAL)
sinov('Qabul → dlb qabul, holat kutilmoqda', b['dlb'] == 'qabul' and b['holat'] == 'kutilmoqda', repr(b)[:200])
sinov('nalichka tovarlari band (21, 22)', bot._BRON.get('21', {}).get('order') == NAL and bot._BRON.get('22', {}).get('order') == NAL)
e = sorov('editMessageText')
sinov("karta yangilandi: «✅ Qabul qilindi» + oddiy holat tugmalari (bh:)", e and '✅ Qabul qilindi' in e[0]['text'] and
      any(str(x).startswith(f'bh:tolandi:{DILER}:{NAL}') for x in tugmalar(e[0]['reply_markup'])), repr(e)[:300])
d = [x for x in sorov('sendMessage') if x.get('chat_id') == DILER]
sinov('dilerga «✅ Buyurtma №… qabul qilindi» (uz)', d and f'Buyurtma №{NAL} qabul qilindi' in d[0]['text'], repr(d)[:200])
tugma_bos(f'dlb_no:{DILER}:{NAL}')
sinov('qayta bosish (rad) — o\'zgarmaydi, «allaqachon»', yozuv(NAL)['dlb'] == 'qabul' and
      any('allaqachon' in x.get('text', '') for x in sorov('sendMessage')))

KARTA[0] = kartalar[1]['text']
tugma_bos(f'dlb_no:{DILER}:{ZAK}')
b = yozuv(ZAK)
sinov('Rad → holat bekor, dlb rad', b['dlb'] == 'rad' and b['holat'] == 'bekor' and b.get('bekor_ts'))
e = sorov('editMessageText')
sinov("karta: «❌ Rad etildi», holat bloki yo'q, faqat [💬 Yozish]", e and '❌ Rad etildi' in e[0]['text'] and
      "To'lov kutilmoqda" not in e[0]['text'] and tugmalar(e[0]['reply_markup']) == [f'tg://user?id={DILER}'], repr(e)[:300])
sinov('zakaz tovari band qilinmadi', '90' not in bot._BRON)

# ── E. Qabuldan keyin oddiy holat oqimi + Sheets / Store ───────────────────────────────────────────────────────────────
print('— E. Holat tugmalari, Sheets joy, Store')
KARTA[0] = e and kartalar[0]['text']
tugma_bos(f'bh:tolandi:{DILER}:{NAL}')
sinov("bh:tolandi → holat tolandi", yozuv(NAL)['holat'] == 'tolandi', yozuv(NAL)['holat'])
sj = bot._buyurtma_sheet_joy(yozuv(NAL))
sinov("Sheets: manba diler, joy ichida _dlb / _dlr", sj.get('manba') == 'diler' and '"_dlb": "qabul"' in sj.get('joy', '')
      and 'Ali Mobile' in sj.get('joy', ''), repr(sj))
yz = {}
bot._buyurtma_joy_ol({'joy': sj['joy']}, yz)
sinov('Sheets → bot: dlb va diler tiklanadi, joy bo\'sh', yz == {'dlb': 'qabul', 'diler': {'dokon': 'Ali Mobile', 'shahar': 'Samarqand'}, 'joy': {}}, repr(yz))
SHEET.clear()
sinov("zakaz — Store'ga sotuv yozilmaydi (True, jadvalga so'rov yo'q)",
      bot._sotuv_sheet_yoz_asl(DILER, dict(yozuv(ZAK), holat='tolandi')) is True and not SHEET, repr(SHEET))

print(f'\n{NATIJA[0]} ✓, {NATIJA[1]} ✗')
sys.exit(1 if NATIJA[1] else 0)
