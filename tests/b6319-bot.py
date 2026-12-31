"""6319: Kanal kartasida tanlangan tayyor kollaj (bitta rasm, tovar ko'p) postga kiradi — Store guruhi kabi.
Yurgizish: python tests/b6319-bot.py [bot papkasi]. Tarmoqqa HECH NARSA ketmaydi: Telegram soxta."""
import json
import os
import re
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ILDIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BOT = (sys.argv[1] if len(sys.argv) > 1 else '') or os.environ.get('BOT_PAPKA') or \
    next(p for p in (os.path.join(ILDIZ, 'Kraken_bot'), ILDIZ) if os.path.exists(os.path.join(p, 'bot.py')))
sys.path.insert(0, os.path.abspath(_BOT))
_TMP = tempfile.mkdtemp()
for _k, _v in {'BOT_TOKEN': '123456:SINOV', 'BOT_USERNAME': 'sinov_bot', 'SHEET_URL': '', 'API_KEY': '',
               'CHANNEL_ID': '@sinov_kanal', 'ADMIN_ID': '777', 'ADMIN_USERNAME': 'nuqta_tech_admin',
               'MIJOZ_FAYL': os.path.join(_TMP, 'mijoz.json'), 'BRON_FAYL': os.path.join(_TMP, 'bron.json')}.items():
    os.environ[_k] = _v
for _k in ('ADMIN_GURUH', 'RENDER_INSTANCE_ID', 'ESKI_BOT_TOKEN'):
    os.environ.pop(_k, None)

import requests  # noqa: E402

TARMOQ = []


class Javob:
    status_code, ok, text = 200, True, '{}'

    def json(self):
        return {'ok': True, 'result': {'message_id': 55}}


def _soxta(url, *a, **k):
    TARMOQ.append((url, k.get('json') or k.get('data')))
    return Javob()


requests.post = requests.get = _soxta
import bot  # noqa: E402

xato = 0


def teng(nom, bor, kerak=True):
    global xato
    ok = bor == kerak
    xato += not ok
    print(('  ✓ ' if ok else '  ✗ ') + nom + ('' if ok else f' — {bor!r} (kerak {kerak!r})'))


def e(n, nom, rang='', rasm=2, **k):
    return dict({'num': str(n), 'price': '9', 'nameUz': nom, 'color': rang, 'status': 'active', 'condition': 'new',
                 'images': [f'https://ik.imagekit.io/x/{n}-{i}.jpg' for i in range(rasm)]}, **k)


bot.tashco_yukla = lambda: True
bot.kartalar_yukla = lambda *a, **k: True
bot._fonda = lambda *a: None
bot._TC_JOY['yuklandi'] = True
bot._TC_JOY['h'] = bot._tc_sukut()
bot.birlashtir = lambda us, yasa=True: 'https://ik.imagekit.io/x/K-' + '_'.join(u.rsplit('/', 1)[1][:-4] for u in us) + '.jpg'

TAYYOR = 'https://ik.imagekit.io/x/TAYYOR.jpg'


def karta(joy, items, rasm=None, **k):
    nums = [int(x['num']) for x in items]
    q = {**({'rasm': 'a'} if rasm else {}), **{m: 'a' for m in k}}
    bot._KARTALAR[joy].update(r=[{'joy': joy, 'karta': nums[0], 'num': nums, 'rasm': '\n'.join(rasm or []), 'qolda': json.dumps(q), **k}],
                              t=time.time(), u=time.time())


def tepa(h):
    return [u.split('?')[0].rsplit('/', 1)[1] for u in re.findall(r'<img src="([^"]*)"', h[:h.index('<p>')])]


# e'lon turi model → lineykadan olinadi
bot._ELON_CACHE['series'] = [{'key': 'ak', 'type': 'accessory'}, {'key': 'km', 'type': 'camera'}]
M = {'ak': {'id': 'ak', 'series': 'ak'}, 'km': {'id': 'km', 'series': 'km'}}
BIR = [e(101 + i, 'Pixel 9 Pro uchun magnitli g‘ilof', r, specId='ak') for i, r in enumerate(('Qora', 'Oq', 'Yashil'))]   # id'siz guruh posti
XIL = [e(201, 'Pixel 9'), e(202, 'Anker kabel 60W', specId='ak'), e(203, 'Canon R6', specId='km')]             # «Yangi keldi»
teng("BIR — guruh posti, XIL — to'plam posti", (bool(bot.bir_xil_tovar(BIR, M)), bot.bir_xil_tovar(XIL, M)), (True, None))

for nom, items in (("id'siz guruh", BIR), ("to'plam", XIL)):
    karta('kanal', items)
    asl = bot.build_toplam_html(items, M)
    karta('kanal', items, [TAYYOR])
    h = bot.build_toplam_html(items, M)
    teng(f"{nom}: tanlanmagan — o'zi yig'iladi", 'TAYYOR.jpg' in asl, False)
    teng(f'{nom}: tayyor kollaj — post tepasida yolg‘iz shu', tepa(h), ['TAYYOR.jpg'])
    teng(f'{nom}: matni (rasmdan keyin) o‘zgarmadi', re.sub('<img [^>]*>', '', h[h.index('<p>'):]), re.sub('<img [^>]*>', '', asl[asl.index('<p>'):]))
    teng(f"{nom}: tovarlarning o'z rasmi joyida", [x['images'][0][-9:] for x in items], [f"{x['num']}-0.jpg" for x in items])
    karta('kanal', items, [TAYYOR, items[0]['images'][1]])
    teng(f'{nom}: ikkita rasm, uch tovar — ikkalasi, tartibi bilan', tepa(bot.build_toplam_html(items, M)), ['TAYYOR.jpg', f"{items[0]['num']}-1.jpg"])
    karta('kanal', items, [x['images'][1] for x in items])
    h = bot.build_toplam_html(items, M)
    teng(f"{nom}: har tovarga bittadan — eskicha (o'z tovariga)", all(f"{x['num']}-1" in ' '.join(tepa(h)) and f"{x['num']}-0" not in ' '.join(tepa(h)) for x in items))
    karta('kanal', items[:2], [TAYYOR])
    teng(f"{nom}: boshqa a'zoli karta — rasmi olinmaydi", 'TAYYOR.jpg' in bot.build_toplam_html(items, M), False)
    karta('kanal', items, [TAYYOR], nomi='Yangi nom', narx='15$')
    h = bot.build_toplam_html(items, M)
    teng(f'{nom}: nomi va narxi ham birga', (tepa(h), 'Yangi nom' in h, '15$' in h), (['TAYYOR.jpg'], True, True))

# Ko'rinish (Sardor sayti) va yuborish — bitta HTML
ELON = {x['num']: x for x in BIR + XIL}
bot.elon_cache_get = lambda n: (ELON.get(str(n)), M)
bot.elon_cache_hammasi = lambda: (ELON, M)
for items in (BIR, XIL):
    karta('kanal', items, [TAYYOR])
    k = bot.kanal_kor(items[0]['num'], karta=[int(x['num']) for x in items])
    teng("ko'rinish: tayyor kollaj, hamma tovar", (k['error'], tepa(k['html']), len(k['azo'])), ('', ['TAYYOR.jpg'], 3))
    TARMOQ.clear()
    bot.send_rich('@sinov_kanal', bot.build_toplam_html(items, M))
    yub = json.dumps(TARMOQ, ensure_ascii=False)
    teng('soxta Telegram: yuborilganida ham shu rasm', (len(TARMOQ), 'TAYYOR.jpg' in yub, f"{items[0]['num']}-0.jpg" in yub.split('<p>')[0]), (1, True, False))

# Namuna va o'zgarmasligi keraklar
karta('kanal', BIR, [TAYYOR])
teng('Store guruhi — avvalgidek', tepa(bot.guruh_post_qur({'id': 'g1', 'nomUz': 'X'}, BIR, M, {})), ['TAYYOR.jpg'])
karta('tc', BIR, [TAYYOR])
teng('TashComp guruhi — avvalgidek', tepa(bot.guruh_post_qur({'nomUz': 'X'}, BIR, M, {}, aralash=True, joy='tc')), ['TAYYOR.jpg'])
karta('kanal', BIR[:1], [TAYYOR])
teng("yakka e'lon — avvalgidek", bot._karta_ustiga(BIR[0], M, 'kanal')[0]['images'], [TAYYOR])
print('❌ %d xato' % xato if xato else "✅ hammasi to'g'ri (b6319)")
sys.exit(1 if xato else 0)
