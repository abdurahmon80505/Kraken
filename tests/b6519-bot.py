"""6519: guruh posti ko'rinishi, qisqa nom, bo'lim / tartib / sozlama amallari, telefon aylanmasi. Yurgizish: python tests/b6519-bot.py [bot papkasi]"""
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

if not hasattr(bot, 'guruh_bolimlari'):
    print("  · 6519: o'tkazildi — bu bot.py da hali yo'q")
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

# 1–3, 5. Post
rang = ['Qora', 'Oq', "Ko'k", 'Yashil', 'Qizil', 'Sariq', 'Pushti', 'Kulrang', 'Binafsha', 'Jigarrang']


def post(n, nom='Pixel 9 Pro uchun magnitli g‘ilof', **k):
    a = [e(100 + i, nom, rang[i]) for i in range(n)]
    return bot.guruh_post_qur({'nomUz': nom}, a, {}, {}, **k)


h = post(3)
i = h.index
teng('tartib: rasm → nom → narx → holati → ranglar → aloqa → tugma',
     i('<tg-slideshow>') < i('magnitli g‘ilof</b>') < i('Narxi / Цена') < i('Holati:') < i('QORA') < i('📞') < i('🛒'))
teng("«Ranglari» sarlavhasi yo'q", 'Ranglari' in h, False)
teng('«Sotib olish» yashil', 'style="success"' in h and 'startapp=guruh_100">🛒' in h)
teng("sayt va kanal qatorlari bor", '🌐 Saytimiz' in h and h.count('style="danger"') == 2)
tepa = lambda h: h[:h.index('<p>')]
for n, kut in ((2, (0, 2)), (3, (0, 2)), (4, (1, 4)), (5, (0, 10)), (10, (0, 10))):
    t = tepa(post(n))
    teng(f'{n} rang — tepa rasm (kollaj, soni)', (t.count('<tg-collage>'), t.count('<img')), kut)
teng('2 rang — birlashtirilgan old va orqa', 'K-100-0_101-0' in tepa(post(2)) and 'K-100-1_101-1' in tepa(post(2)))
teng('5 tagacha — ochiladigan', [post(n).count('<details>') for n in (2, 5, 10)], [2, 5, 0])
teng("qo'lda: nom / och", (post(3, pastki='nom').count('<details>'), post(10, pastki='och').count('<details>')), (0, 10))
teng("jami rasm ≤ 50", post(10, pastki='och').count('<img') <= 50)
oz = bot.guruh_post_qur({'nomUz': 'X', 'rasmlar': ['https://ik.imagekit.io/x/oz.jpg']}, [e(1, 'X', 'Qora'), e(2, 'X', 'Oq')], {}, {})
teng("guruhning o'z rasmi", ('oz.jpg' in tepa(oz), 'K-' in tepa(oz)), (True, False))
rs = bot.guruh_post_qur({'nomUz': 'X'}, [e(1, 'X', 'Qora'), e(2, 'X', 'Oq', rasm=0)], {}, {})
# Owner #5120 (ish 6315): rasmi yo'q tovar ham ochiladi, ichida guruhning (post tepasidagi) rasmi
blok = lambda h, nom: next((x.split('</details>')[0] for x in h.split('<details>')[1:] if x.startswith(f'<summary>{nom}')), None)
rasmi = lambda x: re.findall(r'<img src="([^"]*)"/>', x or '')
teng("rasmi yo'q rang ham ochiladi — guruh rasmi bilan", (rs.count('<details>'), '<p>• OQ' in rs, rasmi(blok(rs, 'OQ')) == rasmi(tepa(rs)) != []), (2, False, True))
teng("rasmi bor rang — o'z rasmi", [u.split('?')[0][-7:] for u in rasmi(blok(rs, 'QORA'))], ['1-0.jpg', '1-1.jpg'])
for joy in ('kanal', 'tc'):
    h = bot.guruh_post_qur({'nomUz': 'Kabel'}, [e(k, f'Anker kabel {k}W', rasm=0 if k == 240 else 2) for k in (60, 100, 140, 240)], {}, {}, aralash=True, joy=joy)
    b = blok(h, 'kabel 240W')
    teng(f'{joy}: 4 tovar, biri rasmsiz — guruh rasmi, havolasi', (h.count('<details>'), rasmi(b) == rasmi(tepa(h)) != [], 'startapp=elon_240' in (b or '')), (4, True, True))
h = bot.guruh_post_qur({'nomUz': 'X', 'rasmlar': ['https://ik.imagekit.io/x/oz.jpg']}, [e(1, 'X', 'Qora', rasm=0), e(2, 'X', 'Oq', rasm=0)], {}, {})
teng("hammasi rasmsiz, guruhning o'z rasmi bor — ikkalasi ochiladi", (h.count('<details>'), 'oz.jpg' in blok(h, 'QORA'), 'oz.jpg' in blok(h, 'OQ')), (2, True, True))
h = bot.guruh_post_qur({'nomUz': 'X'}, [e(1, 'X', 'Qora', rasm=0), e(2, 'X', 'Oq', rasm=0)], {}, {})
teng("umuman rasm yo'q — faqat nomlar", (h.count('<details>'), h.count('<img'), '<p>• OQ' in h), (0, 0, True))
h = bot.guruh_post_qur({'nomUz': 'X'}, [e(1, 'X', 'Qora'), e(2, 'X', 'Oq', rasm=0, status='sold')], {}, {})
teng('sotilgan — ochilmaydi', (h.count('<details>'), '<s>OQ' in h), (1, True))
h = bot.guruh_post_qur({'nomUz': 'X'}, [e(1 + k, 'X', r, rasm=0 if k > 4 else 10) for k, r in enumerate(rang)], {}, {}, pastki='och')
teng('10 rang, yarmi rasmsiz — hammasi ochiladi, jami ≤ 50', (h.count('<details>'), h.count('<img') <= 50, len(rasmi(blok(h, 'JIGARRANG'))) > 0), (10, True, True))
h = bot.guruh_post_qur({'nomUz': 'X'}, [e(1, 'X', 'Qora'), e(2, 'X', 'Oq', rasm=0)], {}, {}, pastki='nom')
teng("qo'lda «nom» — ochilmaydi", h.count('<details>'), 0)
h = bot.guruh_post_qur({'nomUz': 'P'}, [e(200 + k, f'Pixel {m} uchun g‘ilof', r, rasm=2 if k < 2 else 0) for k, (m, r) in enumerate((m, r) for m in ('9', '9 Pro') for r in ('Qora', 'Oq'))], {}, {})
teng("2 model, biri rasmsiz — bo'limida guruh rasmi", (h.count('<details>'), rasmi(blok(h, 'Pixel 9 Pro')) == rasmi(tepa(h)) != []), (2, True))
m2 = [e(200 + k, f'Pixel {m} uchun g‘ilof', r) for k, (m, r) in enumerate((m, r) for m in ('9', '9 Pro') for r in ('Qora', 'Oq'))]
h = bot.guruh_post_qur({'nomUz': 'Pixel 9 / 9 Pro uchun g‘ilof'}, m2, {}, {})
teng('2 model: har rasmda ikkalasi', 'K-200-0_202-0' in tepa(h) and 'K-201-0_203-0' in tepa(h))
teng("2 model — 2 bo'lim, ichida ranglari", (h.count('<details>'), h.count('• QORA')), (2, 2))

# 4. Qisqa nom
q = bot.qisqa_nomlar
teng('shaffof g‘ilof — model qoladi', q([f'Shaffof g‘ilof Pixel {x}' for x in ('9', '9 Pro', '10 Pro XL')]), ['Pixel 9', 'Pixel 9 Pro', 'Pixel 10 Pro XL'])
teng('sig‘im qoladi', q(['Samsung T7 1 TB', 'Samsung T7 2 TB']), ['1 TB', '2 TB'])
teng("kesib bo'lmasa — to'liq", q(['Sim kabel', 'Zaryadlagich 45W']), ['Sim kabel', 'Zaryadlagich 45W'])

k2 = lambda *m: [f'Karbon g‘ilof Google Pixel {x} uchun' for x in m]
teng("ikki modelli nom — sarlavha to'liq", bot.umumiy_nom(k2('10 / 10 Pro', '11 / 11 Pro')), 'Karbon g‘ilof Google Pixel 10 / 10 Pro / 11 / 11 Pro uchun')
teng("ikki modelli nom — bo'lim nomi", q(k2('10 / 10 Pro', '11 / 11 Pro')), ['Pixel 10 / 10 Pro', 'Pixel 11 / 11 Pro'])
teng('10 / 10 Pro va 10 Pro XL', (bot.umumiy_nom(k2('10 / 10 Pro', '10 Pro XL')), q(k2('10 / 10 Pro', '10 Pro XL'))),
     ('Karbon g‘ilof Google Pixel 10 / 10 Pro / 10 Pro XL uchun', ['Pixel 10 / 10 Pro', 'Pixel 10 Pro XL']))

# 2. Birlashtirish — oddiy kutubxona
try:
    from PIL import Image
except ImportError:
    print("  · Pillow yo'q — rasm birlashtirish o'tkazildi")
else:
    def r(c):
        f = io.BytesIO()
        Image.new('RGB', (300, 400), c).save(f, 'JPEG')
        return f.getvalue()
    im = Image.open(io.BytesIO(bot.kollaj_yasa([r('red'), r('blue')])))
    chap, ong = im.getpixel((400, 900)), im.getpixel((1500, 900))
    teng('birlashtirilgan rasm: chapda 1-, o‘ngda 2-', im.size == (2560, 1920) and chap[0] > 200 > chap[2] and ong[2] > 200 > ong[0])

# 6–7. Ro'yxat, bo'lim, tartib, pastki, sozlama
ELON = {str(n): e(n, f'Chexol {n}', tashco='aksessuar') for n in (50, 51, 60, 61)}
ELON.update({str(n): e(n, f'Pixel {n}', tur='phone', tashco='telefon') for n in range(1, 26)})
bot.elon_cache_get = lambda n: (ELON.get(str(n)), {})
bot.elon_cache_hammasi = lambda: (ELON, {})
bot._KARTALAR['tc'].update(r=[{'num': '50,51', 'nomi': 'G'}, {'num': '60', 'nomi': 'A'}, {'num': '61', 'nomi': 'B'}], t=time.time(), u=time.time())
A = bot.sardor_amal
tart = lambda b='aksessuar': [k['num'] for k in A({'amal': 'royxat', 'joy': 'tc'})['kartalar'] if k['b'] == b]
teng('royxat', tart(), [[50, 51], [60], [61]])
teng('tartib saqlanadi', (A({'amal': 'tartib', 'joy': 'tc', 'bolim': 'aksessuar', 'kartalar': [[61], [50, 51], [60]]})['ok'], tart()), (True, [[61], [50, 51], [60]]))
H = bot._TC_JOY['h']
H['tn'] = [{'n': [60]}, {'n': [61]}]
A({'amal': 'tartib', 'joy': 'tc', 'bolim': 'aksessuar', 'kartalar': [[61], [50, 51], [60]]})
teng('navbat ham shu tartibda', [x['n'] for x in H['tn']], [[61], [60]])
H['tn'] = []
teng("bo'lim almashadi (bitta a'zo bilan — butun karta)", (A({'amal': 'bolim', 'joy': 'tc', 'num': [50], 'bolim': 'periferiya'})['ok'], tart('periferiya')), (True, [[50, 51]]))
teng("noto'g'ri bo'lim rad", A({'amal': 'bolim', 'joy': 'tc', 'num': [50], 'bolim': 'yoq'})['ok'], False)
A({'amal': 'bolim', 'joy': 'tc', 'num': [50], 'bolim': ''})
A({'amal': 'pastki', 'joy': 'tc', 'num': [50], 'tur': 'nom'})
teng('pastki saqlandi', bot.karta_pastki('tc', ['51']), 'nom')
s = A({'amal': 'sozlama'})['sozlama']
teng('sukut (Owner #4799)', (s['bosh'], s['oxir'], s['oraliq'], s['telefon']['qayta'], s['aksessuar']['qayta'], s['aksessuar']['yoq']), (9, 23, 75, 5, 5, False))
teng("xato bo'lsa hech biri yozilmaydi", (A({'amal': 'sozlama', 'yoz': {'bosh': 8, 'oraliq': 5}}).get('xato'), H['bosh']), ('oraliq', 9))
eski = bot._tc_tozala({'bosh': 9, 'oxir': 21, 'kun': 14, 'ay': {'n': 5, 'r': ['1', '2'], 'b': 0, 'd': '', 's': 0}})
teng('jonli eski holat: aylanma saqlanadi, 23 gacha', (eski['ay']['n'], eski['ay']['r'], eski['oxir'], eski['kun'], eski['ak']['y']), (5, ['1', '2'], 23, 14, 0))
teng("holat qayta o'qilganda yo'qolmaydi", {k: bot._tc_tozala(json.loads(json.dumps(H)))[k] for k in ('tr', 'pk', 'q', 'or', 'ak')}, {k: H[k] for k in ('tr', 'pk', 'q', 'or', 'ak')})


# Aylanma: 7 kun, har 5 daqiqada tick — soxta soat
class Soat:
    t = 0

    def time(self):
        return self.t

    def __getattr__(self, k):
        return getattr(time, k)


soat = bot.time = Soat()
tz = timezone(timedelta(hours=5))
bot._tc_soniya = lambda: int((soat.t + 5 * 3600) % 86400)


def bugun(h):
    s = datetime.fromtimestamp(soat.t, tz).strftime('%Y-%m-%d')
    if (h.get('kunlik') or {}).get('sana') != s:
        h['kunlik'] = {'sana': s, 's': 0, 'b': {}}
    return h['kunlik']


bot._tc_bugun = bugun


def yurgiz(kun=7, aks=False, navbat=0):
    k0 = bot._tc_kun0(time.time())
    h = bot._TC_JOY['h'] = bot._tc_sukut()
    h.update(kun=14, tn=[{'n': [n]} for n in range(1000, 1000 + navbat)])
    h['ay'].update(n=5, r=[str(n) for n in range(1, 26)])
    h['ak']['y'] = int(aks)
    for n in range(1000, 1080):
        ELON[str(n)] = e(n, f'Chexol {n}', tashco='aksessuar')
    bot._KARTALAR['tc'].update(r=[{'num': str(n), 'nomi': 'x'} for n in range(1000, 1061)], t=soat.t, u=soat.t)
    out = []
    for q in range(kun * 288):
        soat.t = k0 + q * 300
        bot._KARTALAR['tc'].update(t=soat.t, u=soat.t)
        if bot._tc_aylanma_tick(h) or bot._sn_tc_tick(h) or bot._tc_aks_tick(h):
            ish = h['ish']
            for n in ish.get('n') or [ish['num']]:
                h['log'][str(n)] = int(soat.t)
            bot._tc_qayd(h, ish['num'], ish['k'], 1, 's')
            h['tn'] = [x for x in h['tn'] if str(x['n'][0]) != str(ish['num'])]
            h['ish'] = {}
            out.append((soat.t, int(ish['num']), ish['k']))
    return out


def tahlil(out):
    tel = [x for x in out if x[2] == 'telefon']
    kunlik = {}
    for t, _, _ in tel:
        kunlik[bot._tc_kun0(t)] = kunlik.get(bot._tc_kun0(t), 0) + 1
    ora = min(b[0] - a[0] for a, b in zip(out, out[1:]))
    return sorted(set(kunlik.values())), ora >= 75 * 60, all(9 <= (x[0] + 18000) % 86400 / 3600 < 23 for x in out)


teng('aylanma: kuniga 5 telefon, ≥ 75 daqiqa, 9–23', tahlil(yurgiz()), ([5], True, True))
teng("aksessuar o'chiq — chiqmaydi", {x[2] for x in yurgiz(2)}, {'telefon'})
o = yurgiz(navbat=60)   # 6318: navbat to'plam bilan — ichida qisqa tanaffus, to'plamlar va telefon orasi eskicha
teng('uzun navbat aylanmani to‘xtatmaydi', tahlil(o)[::2], ([5], True))
tplar = []
for x, oldingi in zip(o, [None] + o):
    if oldingi and x[0] - oldingi[0] < 75 * 60:
        tplar[-1].append(x)
    else:
        tplar.append([x])
teng("6318: to'plam 5 tadan oshmaydi, telefon aylanmasi to'plam ichiga aralashmaydi",
     (max(map(len, tplar)), any(len(t) > 1 and any(x[2] == 'telefon' for x in t) for t in tplar)), (5, False))
o = yurgiz(12, aks=True)
teng('aksessuar yoqilsa ham telefon 5 ta', tahlil(o), ([5], True, True))
ak = [x for x in o if x[2] == 'aksessuar']
oxir, erta = {}, 0
for t, n, _ in ak:
    erta += t - oxir.get(n, 0) < 5 * 86400
    oxir[n] = t
teng('aksessuar 5 kundan oldin qaytmaydi, hammasi chiqadi', (erta, len(oxir)), (0, 61))
print(f'  · 12 kunda {len(ak)} aksessuar posti, kuniga jami {len(o) / 12:.1f}')
print('❌ %d xato' % xato if xato else "✅ hammasi to'g'ri (b6519)")
sys.exit(1 if xato else 0)
