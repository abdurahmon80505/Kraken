# -*- coding: utf-8 -*-
"""tests/b4807-bot.py — 4807 (Owner 2026-11-27): mijozning GPS joyi buyurtmada (BTS ham).

Ishga tushirish:  python tests/b4807-bot.py <bot papkasi>   (sukut — BOT_PAPKA yoki Kraken_bot)
  Internetsiz. Tekshiriladi: /buyurtma da 'uy' {lat, lon, aniq} → yozuvdagi joy['uy']; yaroqsiz — jim tashlanadi (200);
  Owner xabarida «🏠 Mijoz joyi» (±m) va tugma; uy yo'q — eskicha.
"""
import os
import sys
import json
import time
import hmac
import asyncio
import hashlib
import logging
import tempfile
import urllib.parse

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ILDIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_KB = os.path.join(ILDIZ, 'Kraken_bot')
sys.path.insert(0, os.path.abspath((sys.argv[1] if len(sys.argv) > 1 else '') or os.environ.get('BOT_PAPKA')
                                   or (_KB if os.path.isdir(_KB) else ILDIZ)))   # Kraken repo: tests/ ning ota papkasi
_TMP = tempfile.mkdtemp()
TOKEN = '123456:SINOV'
for _k, _v in {'BOT_TOKEN': TOKEN, 'BOT_USERNAME': 'sinov_bot', 'SHEET_URL': '', 'API_KEY': '',
               'CHANNEL_ID': '@sinov_kanal', 'ADMIN_ID': '777', 'ADMIN_USERNAME': 'nuqta_tech_admin',
               'MIJOZ_FAYL': os.path.join(_TMP, 'mijoz.json'), 'BRON_FAYL': os.path.join(_TMP, 'bron.json')}.items():
    os.environ[_k] = _v
for _k in ('ADMIN_GURUH', 'RENDER_INSTANCE_ID', 'ESKI_BOT_TOKEN'):
    os.environ.pop(_k, None)

import bot  # noqa: E402

if not hasattr(bot, '_buyurtma_uy'):
    print("  · 4807: o'tkazildi — bu bot.py da mijoz joyi yo'q (GitHub Kraken bot bilan: BOT_PAPKA=<klon> yoki argument)")
    sys.exit(0)

logging.disable(logging.CRITICAL)
xato = 0


def sinov(nom, fn):
    global xato
    try:
        fn()
        print('  ✓ ' + nom)
    except Exception as e:
        xato += 1
        print('  ✗ %s — %s: %s' % (nom, type(e).__name__, str(e)[:600]))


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

MIJOZ, ADMIN = 42, 777
sheet = []       # (action, params)
admin_xabar = []
bron = []
tel_qosh = []

bot._kk_sheet = lambda action, timeout=30, **p: (sheet.append((action, p)), {'ok': True})[1]
bot._mijoz_sync_yoqilgan = lambda: True
bot._buyurtma_tayyorla = lambda uid, num, order, *a, **k: {'matn': f'🛒 <b>Yangi buyurtma</b> №{order}', 'bron': True}
bot._mijoz_tovarlar = lambda num, qolgan, *a, **k: [{'num': n, 'nom': 'Anker hub', 'narx': 25, 'soni': 1} for n in [num] + list(qolgan)]
bot._buyurtma_sovga_qoy = lambda *a, **k: None
bot._chek_mijozga_xabar = lambda *a, **k: None
bot._bron_olish = lambda num: None
_asl_bron_qoy_haqiqiy = bot._bron_qoy
bot._bron_qoy = lambda num, uid, order: bron.append((num, uid, order))
_asl_tel = bot._mijoz_tel_qosh
bot._mijoz_tel_qosh = lambda uid, tel, tur: tel_qosh.append((uid, tel))


def _yubor(uid, num, order, *a, tayyor=None, **k):
    admin_xabar.append(tayyor['matn'])
    return True, None


bot._buyurtma_yubor = _yubor
mijoz_xabar = []
bot._chek_mijozga_xabar = lambda uid, order: mijoz_xabar.append((uid, order))
if hasattr(bot, '_admin_sinov_xabar'):   # 3490: admin sinovi — tugmasiz alohida xabar
    bot._admin_sinov_xabar = lambda matn, *a, **k: (admin_xabar.append(matn), True)[1]


def _imzo(uid, til='uz'):
    p = {'auth_date': str(int(time.time())), 'query_id': 'Q1',
         'user': json.dumps({'id': uid, 'first_name': 'Sinov', 'language_code': til})}
    chek = '\n'.join(f'{k}={v}' for k, v in sorted(p.items()))
    secret = hmac.new(b'WebAppData', TOKEN.encode(), hashlib.sha256).digest()
    p['hash'] = hmac.new(secret, chek.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(p)


class _So:
    def __init__(self, jsn):
        self.jsn = jsn

    async def json(self):
        return self.jsn


def _yangi():
    for x in (sheet, admin_xabar, bron, tel_qosh, mijoz_xabar):
        x.clear()
    bot._MIJOZ.clear(), bot._MIJOZ_SYNC.clear(), bot._BUYURTMA_KORILGAN.clear(), bot._BUYURTMA_SONI.clear()


def _buy(uid, order):
    r = asyncio.run(bot.buyurtma_endpoint(_So({
        'initData': _imzo(uid), 'num': '261', 'nums': ['261', '262'], 'order': order, 'name': 'Sinov', 'phone': '+998 90 123 45 67',
        'tur': 'emu', 'manzil': 'Toshkent, Chilonzor', 'kurs': 12700})))
    return r.status, json.loads(r.text)


def _b(uid, order):
    return next(x for x in bot._mijoz_ol(uid)['buyurtma'] if x['order'] == order)



def _buy(order, **q):
    r = asyncio.run(bot.buyurtma_endpoint(_So(dict({
        'initData': _imzo(MIJOZ), 'num': '261', 'order': order, 'name': 'Sinov', 'phone': '+998 90 123 45 67',
        'tur': 'bts', 'manzil': 'Samarqand, Markaz filiali', 'kurs': 12700}, **q))))
    return r.status, json.loads(r.text)


def _joy(order):
    return next(x for x in bot._mijoz_ol(MIJOZ)['buyurtma'] if x['order'] == order).get('joy') or {}


def t_uy():
    _yangi()
    kod, j = _buy('UY001', uy={'lat': 39.6542123456, 'lon': 66.9597, 'aniq': 23.6})
    assert kod == 200 and j.get('ok'), (kod, j)
    jy = _joy('UY001')
    assert jy.get('tur') == 'bts' and jy.get('uy') == {'lat': 39.654212, 'lon': 66.9597, 'aniq': 23}, jy
    m = bot._buyurtma_joy_matn(jy)
    assert 'Samarqand, Markaz filiali' in m and '🏠 <a href="https://yandex.uz/maps/?pt=66.9597,39.654212' in m and '±23 m' in m and 'joyi taxminan' in m, m   # 4868
    t = bot._buyurtma_joy_tugma(jy)
    assert t[-1] == [{'text': '🏠 Mijoz joyi', 'url': bot._yandex_havola(jy['uy'])}] and len(t) == 2, t   # filial nusxasi + uy


def t_yaroqsiz():
    _yangi()
    for i, uy in enumerate(({'lat': 91, 'lon': 60}, {'lat': 'x', 'lon': 1}, 'matn', {'lat': 41.3}, None)):
        bot._BUYURTMA_SONI.clear()   # 10 daqiqada buyurtma chegarasi — har biri alohida mijoz kabi
        kod, j = _buy('YQ%02d' % i, uy=uy)
        assert kod == 200 and j.get('ok'), (uy, kod, j)
        assert 'uy' not in _joy('YQ%02d' % i), (uy, _joy('YQ%02d' % i))
    bot._BUYURTMA_SONI.clear()
    kod, j = _buy('YQ09', uy={'lat': 41.3, 'lon': 69.2, 'aniq': 10 ** 9})   # aniqlik aqldan tashqari — joy bor, ± yo'q
    jy = _joy('YQ09')
    assert jy['uy'] == {'lat': 41.3, 'lon': 69.2} and '±' not in bot._buyurtma_joy_matn(jy), jy


def t_eskicha():
    for jy in ({'tur': 'bts', 'manzil': 'Buxoro'}, {'tur': 'yandex', 'lat': 41.3, 'lon': 69.2}, {'manzil': 'eski'}):
        assert '🏠' not in bot._buyurtma_joy_matn(jy), jy
        assert not any(x.get('text', '').startswith('🏠') for q in bot._buyurtma_joy_tugma(jy) for x in q), jy


sinov("BTS + uy → yozuvda joy.uy (6 xona, aniq butun), Owner xabarida «🏠 Mijoz joyi» (±23 m) va tugma", t_uy)
sinov("yaroqsiz uy (chegaradan tashqari / matn / yarim) — buyurtma o'tadi, uy yozilmaydi; aniqlik juda katta — ± yo'q", t_yaroqsiz)
sinov("uy yo'q — xabar va tugmalar eskicha", t_eskicha)
print('  %s 4807 bot: %s' % ('✓' if not xato else '✗', '0 xato' if not xato else '%d xato' % xato))
sys.exit(1 if xato else 0)
