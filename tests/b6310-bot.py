"""6310: Sardor — rasm turi, rang guruhini ajratish, eski postlini qayta chiqarish, logotipsiz. Yurgizish: python tests/b6310-bot.py [bot papkasi]"""
import json
import os
import re
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ILDIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath((sys.argv[1] if len(sys.argv) > 1 else '') or os.environ.get('BOT_PAPKA') or os.path.join(ILDIZ, 'Kraken_bot')))
_TMP = tempfile.mkdtemp()
for _k, _v in {'BOT_TOKEN': '123456:SINOV', 'BOT_USERNAME': 'sinov_bot', 'SHEET_URL': '', 'API_KEY': '',
               'CHANNEL_ID': '@sinov_kanal', 'ADMIN_ID': '777', 'ADMIN_USERNAME': 'nuqta_tech_admin',
               'MIJOZ_FAYL': os.path.join(_TMP, 'mijoz.json'), 'BRON_FAYL': os.path.join(_TMP, 'bron.json')}.items():
    os.environ[_k] = _v
for _k in ('ADMIN_GURUH', 'RENDER_INSTANCE_ID', 'ESKI_BOT_TOKEN'):
    os.environ.pop(_k, None)

import bot  # noqa: E402


import io  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timedelta, timezone  # noqa: E402

if not hasattr(bot, 'karta_rasmturi'):
    print("  · 6310: o'tkazildi — bu bot.py da hali yo'q")
    sys.exit(0)
xato = 0


def teng(nom, bor, kerak=True):
    global xato
    ok = bor == kerak
    xato += not ok
    print(('  ✓ ' if ok else '  ✗ ') + nom + ('' if ok else f' — {bor!r} (kerak {kerak!r})'))


def e(n, nom, rang='', rasm=2, tur='accessory', **k):
    return dict({'num': str(n), 'price': '9', 'nameUz': nom, 'color': rang, 'status': 'active', 'type': tur, 'condition': 'new',
                 'images': [f'https://ik.imagekit.io/x/{n}-{i}.jpg' for i in range(rasm)]}, **k)


SAQLA = []
bot.tashco_yukla = lambda: True
bot.tashco_saqla = lambda *a, **k: SAQLA.append(1) or True
bot.kartalar_yukla = lambda *a, **k: True
bot._fonda = lambda *a: None
bot._tc_karta_bolim = lambda n: ''
bot._TC_JOY['yuklandi'] = True
bot._TC_JOY['h'] = bot._tc_sukut()
bot.birlashtir = lambda us, yasa=True: 'https://ik.imagekit.io/x/K-' + '_'.join(u.rsplit('/', 1)[1][:-4] for u in us) + '.jpg'


G = {'g1': {'id': 'g1'}, 'g2': {'id': 'g2', 'post': 77}}
ELON = {str(n): e(n, 'Anker kabel', r, guruh=g) for n, r, g in ((1, 'Qora', 'g1'), (2, 'Oq', 'g1'), (3, "Ko'k", 'g1'), (5, 'Qora', 'g2'), (6, 'Oq', 'g2'))}
ELON.update({'4': e(4, 'Anker kabel', 'Sariq', guruh='g1', status='sold'), '6010': e(6010, 'Noutbuk', channel_message_id='96'), '7': e(7, 'Sichqoncha')})
ELON.update({'8': e(8, 'G‘ilof', 'Qora', guruh='g3'), '9': e(9, 'G‘ilof', 'Oq', guruh='g3')})
G['g3'] = {'id': 'g3'}
bot._ELON_CACHE['guruhlar'] = G
bot.elon_cache_get = lambda n: (ELON.get(str(n)), {})
bot.elon_cache_hammasi = lambda: (ELON, {})
bot.guruh_idsi = lambda x: str((x or {}).get('guruh') or '')
bot.guruh_ol = lambda gid, yangila=False: (G.get(gid), [x for x in ELON.values() if x.get('guruh') == gid], {})
bot.guruh_kanal_oqi = lambda g: {'m': g.get('post')} if g and g.get('post') else {}
bot.guruh_kanaldan_ochirilganmi = lambda g: False
L = lambda *n: [ELON[str(i)] for i in n]

# rang guruhini ajratish
teng("guruh to'liq (sotilgani hisobmas) — guruh posti", bot._sn_guruh(L(1, 2, 3)), 'g1')
teng('bir qismi — alohida', (bot._sn_guruh(L(1)), bot._sn_guruh(L(1, 2))), ('', ''))
teng('guruh posti chiqqan — bir qismi ham guruhniki', bot._sn_guruh(L(5)), 'g2')
K = lambda n, **k: [sorted(map(int, x['num'])) for x in bot.kanal_karta_royxat(n, birga=True, **k)[0]]
teng('karta: yakka rang', K([1], aynan=True), [[1]])
teng('karta: ikki rang', K([1, 2], aynan=True), [[1, 2]])
teng('karta: sotuvdagi yagona a’zo, qolgani sotilgan — ajraladi', (ELON['8'].update(status='sold'), K([9], aynan=True))[1], [[9]])
teng("Store'dan (aynan emas) — avvalgidek butun guruh", len(K([1])[0]) > 1)

OCH, YOP = [], []
bot._sardor_karta_yop = lambda j, n: YOP.append(n) or True
bot._sardor_karta_och = lambda j, g, b=None: OCH.append(g) or ''
def ajrat(r, g):
    OCH.clear(); YOP.clear()
    bot._KARTALAR['kanal']['r'] = r
    return bot.sardor_guruh('kanal', g)
teng('ajratish: sotilgani chiqib ketadi', (ajrat([{'num': [1, 2, 3, 4]}], [[1], [2], [3], [4]])['ok'], OCH), (True, [[[1], [2], [3]]]))
teng("bazada topilmagan e'lon — karta yopilmaydi", (ajrat([{'num': [1, 99]}], [[1], [99]])['ok'], YOP), (False, []))
teng('chiqqan karta — ajratilmaydi', (ajrat([{'num': [1, 2], 'post': '5'}], [[1], [2]])['ok'], YOP), (False, []))
teng('eski postli — guruhlanadi', (ajrat([{'num': [6010], 'post': '96'}, {'num': [7]}], [[6010, 7]])['ok'], OCH), (True, [[[6010, 7]]]))

# qayta chiqarish
bot._yangi_yil_oldi = lambda: False
teng('eski postli — muddatsiz qayta', [bot._sn_qayta_mumkin(x) for x in ([6010], [6010, 7], [7], [153])], [True, True, False, False])
def yubor(j, n, q):
    bot._TC_JOY['h'] = bot._tc_sukut()
    return bot.sardor_yubor(j, [n], q)['natija'][0]['xato']
teng('kanal: qaytasiz — «chiqqan», qayta — navbatda', (yubor('kanal', [6010], False), yubor('kanal', [6010], True), bot._TC_JOY['h']['kn'][0].get('q')), ('allaqachon chiqqan', '', 96))
bot._sn_tc_tekshir = lambda h, n: 'yaqinda chiqqan'
teng('TashComp: Owner qayta bossa — navbatda', (yubor('tc', [7], False), yubor('tc', [7], True)), ('yaqinda chiqqan', ''))
bot._sn_tc_tekshir = lambda h, n: "bo'lim o'chirilgan"
teng("TashComp: o'chirilgan bo'lim — qaytasida ham yo'q", yubor('tc', [7], True), "bo'lim o'chirilgan")

# rasm turi
bot._TC_JOY['h'] = bot._tc_sukut()
def tepa(n, tur, joy='kanal'):
    bot.sardor_amal({'amal': 'rasmturi', 'joy': joy, 'num': n, 'tur': tur})
    if len(n) > 1:
        h = bot.guruh_post_qur({'nomUz': 'X'}, L(*n), {}, {}, joy=joy)
    else:
        h = bot.kanal_rich(ELON[str(n[0])], {}, joy=joy)[0]
    h = h[:h.index('<p>')]
    return h.count('<tg-collage>'), h.count('<img')
teng('3 rang: o‘zi / kollaj / svayp / bitta', [tepa([1, 2, 3], x) for x in ('', 'kollaj', 'svayp', 'bitta')], [(0, 2), (1, 4), (0, 6), (0, 1)])
teng('yakka: o‘zi / kollaj / svayp / bitta', [tepa([7], x) for x in ('', 'kollaj', 'svayp', 'bitta')], [(0, 2), (1, 2), (0, 2), (0, 1)])
KOP = [e(100 + i, f'Tovar {i}', '') for i in range(12)]
def kop(n):
    h = bot.guruh_post_qur({'nomUz': 'X'}, KOP[:n], {}, {}, joy='tc', aralash=True)
    return h[:h.index('<p>')].count('<tg-collage>'), h[:h.index('<p>')].count('<img')
teng('sukut 3 / 4 / 5 / 6 / 12 tovar — hech biri tushib qolmaydi (chegara 10)', [kop(n) for n in (3, 4, 5, 6, 12)], [(0, 2), (1, 4), (0, 10), (0, 6), (0, 10)])
teng('TashComp alohida saqlanadi', (tepa([7], 'kollaj', 'tc'), tepa([7], '')), ((1, 2), (0, 2)))
teng("noto'g'ri tur — rad", bot.sardor_amal({'amal': 'rasmturi', 'num': [7], 'tur': 'x'})['ok'], False)
bot.sardor_amal({'amal': 'rasmturi', 'num': [7], 'tur': 'bitta'})
teng('saqlab-o‘qishda qoladi', bot._tc_tozala(json.loads(json.dumps(bot._TC_JOY['h'])))['rt']['kanal'].get('7'), 'bitta')
logo = lambda n, joy: [i for i, u in enumerate(re.findall(r'<img src="([^"]*)"', bot.guruh_post_qur({'nomUz': 'X'}, L(*n), {}, {}, joy=joy) if len(n) > 1 else bot.kanal_rich(ELON[str(n[0])], {}, joy=joy)[0])) if 'avatar' in u]
teng('logotip: TashComp — faqat 1-rasm, kanal — yo‘q (Owner #4968)', [logo(n, j) for n in ([7], [1, 2, 3]) for j in ('tc', 'kanal')], [[0], [], [0], []])
# kanal posti bor tovar ham TashComp'ga logotipli o'z posti bilan ketadi — kanal posti forward qilinmaydi (Owner #4968)
TG = []
bot.MAIN_KANALLAR = bot.MAIN_KANALLAR or {'mobile': '@kanal_sinov'}
bot.req._asl.post = lambda url, **kw: TG.append((url.rsplit('/', 1)[-1], kw.get('json'))) or type('R', (), {'json': lambda s: {'ok': True, 'result': {'message_id': 88}}})()
bot._tg_j = lambda usul, j: TG.append((usul, j)) or {'ok': True, 'result': {'message_id': 99}}


def tc_ish(nums):
    TG.clear()
    h = bot._TC_JOY['h'] = bot._tc_sukut()
    h['klon'] = {'id': -100123, 'm': {'aksessuar': 5}}
    h['ish'] = {'num': nums[0], 'k': 'aksessuar', 'holat': 'kut', 'ts': int(time.time()), 't': int(time.time()), **({'n': nums} if len(nums) > 1 else {})}
    for n in nums:
        ELON[str(n)]['channel_message_id'] = 'mobile:a915'
    v = bot.tashco_ish_ber()['ish'] or {}
    rasm = re.findall(r'<img src="([^"]*)"', json.dumps(TG[0][1]).replace('\\"', '"')) if TG else []
    media = json.dumps((TG[0][1].get('rich_message') or {}).get('media') or '') if TG else ''
    return [u for u, _ in TG], (v.get('kanal'), v.get('kanal_mid')), 'avatar' in (rasm[0] if rasm else media)


teng('TashComp: kanal posti bor yakka tovar — logotipli nusxa', tc_ish([7]), (['sendRichMessage'], (-100123, 88), True))
teng('TashComp: kanalda bitta postdagi guruh — logotipli nusxa', tc_ish([1, 2, 3]), (['sendRichMessage'], (-100123, 88), True))
teng('holat yozildi', bool(SAQLA))
print(f"✅ hammasi to'g'ri (b6310)" if not xato else f'❌ {xato} xato')
sys.exit(bool(xato))
