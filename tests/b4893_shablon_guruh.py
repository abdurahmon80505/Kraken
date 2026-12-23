# -*- coding: utf-8 -*-
"""tests/b4893_shablon_guruh.py — 4893: Proverka «Kanal» / «TashComp» ko'rinishi.

(a) shablon o'zgarmagan bo'lsa post avvalgidek; umumiysi hammada, e'lonniki ustun; kanal va TashComp alohida.
(b) guruhdagi har a'zoda bitta umumiy post: rang guruhi, bitta kanal posti, TashComp guruhi, Store kartasi.

Ishga tushirish:  python tests/b4893_shablon_guruh.py   (repo ildizidan). Tarmoqqa HECH NARSA ketmaydi.
"""
import os
import sys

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

NATIJA = [0, 0]


def sinov(nom, shart, sabab=''):
    if shart:
        NATIJA[0] += 1
        print(f'  ✓ {nom}')
    else:
        NATIJA[1] += 1
        print(f'  ✗ {nom} — {sabab}')


MODELS = {'p7': {'id': 'p7', 'nameUz': 'Pixel 7', 'nameRu': 'Pixel 7', 'category': 'phone', 'specUz': 'Ekran: 6.3', 'specRu': 'Экран: 6.3'}}


def elon(n, **k):
    return {'num': n, 'specId': 'p7', 'nameUz': f'Pixel 7 {n}', 'price': 200 + n, 'status': 'active', 'condition': 'used',
            'images': f'https://x.uz/{n}.jpg', 'category': 'phone', **k}


E = [elon(1), elon(2), elon(3, guruh='g1'), elon(4, guruh='g1'), elon(5, channel_message_id='77'), elon(6, channel_message_id='77'),
     elon(7, tashco='telefon'), elon(8, tashco='telefon')]
C = bot._ELON_CACHE
C.update(by_num={str(e['num']): e for e in E}, models=MODELS, guruhlar={'g1': {'id': 'g1', 'nomUz': 'Pixel 7', 'azolar': [3, 4]}})
C['time'] = C['last_try'] = bot.time.time()
bot._TC_JOY.update(h={**bot._tc_sukut(), 'tg': {'7': ['7', '8']}}, yuklandi=True)

asl = bot.build_rich_html(E[0], MODELS, premium=False)
sinov('hamma shablon qatori postda bor', all(b + q + o in asl for q, b, o in bot.POST_SHABLON),
      [q for q, b, o in bot.POST_SHABLON if b + q + o not in asl])
C['shablon'] = {'kanal': {'Holati:': 'Ahvoli <x>:'}, 'tc': {'🌐 Saytimiz': 'Do‘kon'}}
h = bot.build_rich_html(E[0], MODELS, premium=False)
sinov('umumiy shablon — faqat shu qator o\'zgaradi', h == asl.replace(' Holati: <b>', ' Ahvoli &lt;x&gt;: <b>'), h)
E[0]['kanal_shablon'] = '{"Holati:": "Yangi:"}'
sinov('e\'lonniki ustun', ' Yangi: <b>' in bot.build_rich_html(E[0], MODELS, premium=False))
sinov('TashComp — o\'z shabloni', bot.build_rich_html(E[0], MODELS, premium=False, joy='tc') == asl.replace('🌐 Saytimiz', 'Do‘kon'))
E[1]['kanal_shablon'] = 'buzuq{'
sinov('buzuq JSON — umumiysi', 'Ahvoli' in bot.build_rich_html(E[1], MODELS, premium=False))

k = bot.kanal_kor(1, almash={})
sinov('kor: guruhsiz — o\'zi, qatorlar ro\'yxati', k['azo'] == [1] and k['html'] == asl and len(k['shablon']) == 6, k)
a, b = bot.kanal_kor(3), bot.kanal_kor(4)
sinov('rang guruhi — ikkala a\'zoda bitta post', a['azo'] == [3, 4] and a['html'] == b['html'] and 'Ahvoli' in a['html'], (a, b))
a, b = bot.kanal_kor(5), bot.kanal_kor(6)
sinov('bitta kanal posti — ikkalasida bitta', a['azo'] == b['azo'] and sorted(a['azo']) == [5, 6] and a['html'] == b['html'], a)
a, b = bot.kanal_kor(7, joy='tc'), bot.kanal_kor(8, joy='tc')
sinov('TashComp guruhi — bitta post, o\'z shabloni', a['azo'] == [7, 8] and a['html'] == b['html'] and 'Do‘kon' in a['html'], a)
sinov('TashComp guruhi kanalda — alohida', bot.kanal_kor(7)['azo'] == [7])
sinov('Store kartasi — chiqmagan guruh', bot.kanal_kor(1, karta=['1', '2'])['azo'] == [1, 2])
sinov('begona karta — o\'zi', bot.kanal_kor(1, karta=['7', '8'])['azo'] == [1])
sinov('yo\'q e\'lon — xato', bot.kanal_kor(99)['error'] and not bot.kanal_kor(99)['html'])

print(f'\n{NATIJA[0]} o\'tdi, {NATIJA[1]} xato')
sys.exit(1 if NATIJA[1] else 0)
