# -*- coding: utf-8 -*-
"""tests/b5712_jim_yop.py — 5712: yopilgan buyurtma qayta so'ralmaydi; holat bot qayta yonsa ham qoladi (Sheets orqali);
admin «yop» + jim=1 — mijozga xabar ham, Store sotuv yozuvi ham yo'q; Sheets navbati bo'shamasa — adminga bitta ogohlantirish.
Ishga tushirish:  python tests/b5712_jim_yop.py   (repo ildizidan). Tarmoqqa hech narsa ketmaydi."""
import asyncio
import json
import os
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
for k in ('BOT_TOKEN', 'MAIN_CHANNEL_ID', 'WEBHOOK_SECRET', 'POST_CHANNEL_ID', 'POST_KANALLAR', 'TEST_CHANNEL_ID',
          'CHANNEL_ID', 'GURUH_KANAL_ID', 'ESKI_BOT_TOKEN', 'RENDER_URL', 'ADMIN_GURUH', 'SHEET_URL'):
    os.environ.pop(k, None)
import requests


def _tarmoq_yoq(*a, **kw):
    raise AssertionError(f'tarmoq so\'rovi: {a[:1]}')


requests.post = requests.get = _tarmoq_yoq
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bot  # noqa: E402

N = [0, 0]


def sinov(nom, shart, sabab=''):
    N[0 if shart else 1] += 1
    print(('✓ ' if shart else '✗ ') + nom + ('' if shart else f' — {sabab}'))


bot.MIJOZ_FAYL = os.path.join(tempfile.mkdtemp(), 'mijoz.json')
bot.SHEET_URL, bot.API_KEY = 'https://sinov', 'k'
SHEET = {}            # (uid, order) → buyurtmaYoz ma'lumoti (soxta «Buyurtmalar» varag'i)
CHAQ = {'mijozga': 0, 'sotuv': 0, 'tg': [], 'holat_tugma': 0}


def soxta_sheet(action, timeout=30, **p):
    if action == 'buyurtmaYoz':
        d = json.loads(p['data'])
        SHEET[(d['user_id'], d['order'])] = d
        return {'ok': True}
    return {'ok': True}


def soxta_tg(metod, par, urinish=1):
    CHAQ['tg'].append((metod, par))
    return 'yuborildi', {'result': {'message_id': 1}}


bot._kk_sheet = soxta_sheet
bot._kk_tg = soxta_tg
bot._buyurtma_mijozga = lambda *a, **k: (CHAQ.__setitem__('mijozga', CHAQ['mijozga'] + 1), 'yuborildi')[1]
bot._sotuv_sheet_yoz = lambda *a, **k: CHAQ.__setitem__('sotuv', CHAQ['sotuv'] + 1)
bot.check_init_data = lambda s, *a, **k: bot.ADMIN_ID if s == 'admin' else None


async def _xb(*a, **k):
    return None


async def _holat_tugma(*a, **k):
    CHAQ['holat_tugma'] += 1


bot._admin_xb_holat = _xb
bot.buyurtma_holat_tugma = _holat_tugma

UID, ORD = '799996947', 'S2DBE5'
bot._MIJOZ.clear()
bot._MIJOZ[UID] = {'tels': {}, 'buyurtma': [{'order': ORD, 'ts': 1796700000, 'holat': 'tolandi', 'holat_ts': 1796747036.2,
                                             'tur': 'yandex', 'jami': 0, 'tovar': [{'num': 1, 'nom': 'Spigen', 'narx': 0}],
                                             'yetkaz': {}}]}


class Sorov:
    def __init__(self, d):
        self.d = d

    async def post(self):
        return self.d


async def yop(jim):
    r = await bot.admin_buyurtma_endpoint(Sorov({'initData': 'admin', 'uid': UID, 'order': ORD, 'amal': 'yop',
                                                  **({'jim': '1'} if jim else {})}))
    await asyncio.sleep(0.05)
    return r.status, json.loads(r.body)


async def main():
    # 1. jim yopish
    st, j = await yop(True)
    b = bot._yolda_buyurtma(UID, ORD)
    sinov('jim yop → 200, yopildi', st == 200 and j.get('holat') == 'yopildi', f'{st} {j}')
    sinov('jim yop — mijozga xabar yo\'q', CHAQ['mijozga'] == 0 and j.get('mijozga') is False, CHAQ)
    sinov('jim yop — Store sotuv yozuvi yo\'q (Ombor soni tushmaydi)', CHAQ['sotuv'] == 0, CHAQ)
    sinov('jim yop — Sheets navbatiga tushdi', ('b', UID, ORD) in bot._MIJOZ_SYNC, bot._MIJOZ_SYNC)
    # 2. qayta yop (jimsiz ham) — eski, mijozga yana ketmaydi
    st, j = await yop(False)
    sinov('yana yop → takror, mijozga xabar yo\'q', st == 200 and j.get('takror') and CHAQ['mijozga'] == 0, f'{j} {CHAQ}')
    # 3. Sheets'ga yozildi → bot qayta yondi → Sheets'dan yuklandi: yopildi qoladi
    n = bot._mijoz_sync_yubor()
    sinov('navbat Sheets\'ga yozildi', n >= 1 and not bot._MIJOZ_SYNC and SHEET.get((UID, ORD), {}).get('holat') == 'yopildi',
          f'{n} {SHEET}')
    bot._MIJOZ.clear()   # Render qayta yondi — disk ham, xotira ham bo'sh
    bot._mijoz_sheet_birlash({'tels': [], 'buyurtma': list(SHEET.values())})
    b = bot._yolda_buyurtma(UID, ORD)
    sinov('qayta yongandan keyin — yopildi', b and b.get('holat') == 'yopildi', b)
    # 4. eski «Yo'lda» tugmasi — yopilgan buyurtmaga savol yo'q
    tg0 = len(CHAQ['tg'])
    await bot.buyurtma_yolda_soroq(bot.ADMIN_ID, 55, f'bh:yolda:{UID}:{ORD}')
    savol = [p for m, p in CHAQ['tg'][tg0:] if 'taksi havolasi yoki chek rasmini yuboring' in str(p.get('text', ''))]
    sinov('yopilgan buyurtma — chek savoli yo\'q', not savol and CHAQ['holat_tugma'] == 1, f'{savol} {CHAQ["holat_tugma"]}')
    # 4b. nazorat: to'langan buyurtmaga savol bor
    bot._MIJOZ[UID]['buyurtma'].append({'order': 'SAAAA1', 'ts': 1, 'holat': 'tolandi', 'tur': 'yandex', 'tovar': [], 'yetkaz': {}})
    tg0 = len(CHAQ['tg'])
    await bot.buyurtma_yolda_soroq(bot.ADMIN_ID, 56, f'bh:yolda:{UID}:SAAAA1')
    savol = [p for m, p in CHAQ['tg'][tg0:] if 'taksi havolasi yoki chek rasmini yuboring' in str(p.get('text', ''))]
    sinov('nazorat: to\'langan buyurtma — savol bor', len(savol) == 1, CHAQ['tg'][tg0:])
    # 5. Sheets'ga yozilmasa — adminga bitta ogohlantirish
    bot._kk_sheet = lambda *a, **k: None   # eski Apps Script (amal yo'q) — javobda ok yo'q
    bot._MIJOZ_SYNC.add(('b', UID, 'SAAAA1'))
    bot._MIJOZ_SYNC_HOL.update(oxirgi=time.time(), ogoh=False)
    bot._mijoz_sync_yubor()
    tg0 = len(CHAQ['tg'])
    bot._mijoz_sync_ogoh()
    await asyncio.sleep(0.05)
    sinov('hali erta — ogohlantirish yo\'q', len(CHAQ['tg']) == tg0)
    bot._MIJOZ_SYNC_HOL['oxirgi'] = time.time() - bot.MIJOZ_SYNC_OGOH_S - 1
    bot._mijoz_sync_ogoh()
    bot._mijoz_sync_ogoh()
    await asyncio.sleep(0.1)
    og = [p for m, p in CHAQ['tg'][tg0:] if '⚠️ Sheets' in str(p.get('text', ''))]
    sinov('30 daq bo\'shamadi — adminga bitta ogohlantirish', len(og) == 1 and og[0]['chat_id'] == bot.ADMIN_ID, CHAQ['tg'][tg0:])
    bot._MIJOZ_SYNC.clear()
    bot._mijoz_sync_ogoh()
    sinov('navbat bo\'shadi — qayta qurollandi', bot._MIJOZ_SYNC_HOL['ogoh'] is False)


asyncio.run(main())
print(f'{N[0]} ✓, {N[1]} ✗')
sys.exit(1 if N[1] else 0)
