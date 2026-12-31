# -*- coding: utf-8 -*-
"""tests/b4909_navbat.py — 4909: Sardor sayti navbati (kanal, guruh, TashComp).

Tartib, uzilish, takror, to'xtatish, qo'lda o'zgargan karta, TashComp navbati, kalit.
Ishga tushirish:  python tests/b4909_navbat.py   (repo ildizidan). Tarmoqqa HECH NARSA ketmaydi.
"""
import copy
import hashlib
import json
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
    NATIJA[0 if shart else 1] += 1
    print(f'  ✓ {nom}' if shart else f'  ✗ {nom} — {sabab}')


MODELS = {'p7': {'id': 'p7', 'nameUz': 'Pixel 7', 'nameRu': 'Pixel 7', 'category': 'phone', 'specUz': 'Ekran: 6.3', 'specRu': 'Экран: 6.3'}}
JADVAL, KETDI, BELGI, UXLA = {}, [], [], []
C = bot._ELON_CACHE


def elon(n, **k):
    return {'num': n, 'specId': 'p7', 'nameUz': f'Pixel 7 {n}', 'price': 200 + n, 'status': 'active', 'condition': 'used',
            'images': f'https://x.uz/{n}.jpg#nb=0.1,0.2', 'category': 'phone', **k}


def karta(joy, nums, **k):
    return {'joy': joy, 'karta': nums[0], 'num': nums, 'post': '', 'qolda': '', **k}


def saqla():
    if JADVAL.get('buzuq'):
        return False
    JADVAL['h'] = json.loads(json.dumps(bot._TC_JOY['h']))
    return True


def boshla(kanal=(), tc=(), qosh=()):
    """Toza holat: e'lonlar 1–9 (3+4 — rang guruhi, 5 — kanalda), kartalari."""
    KETDI.clear(), BELGI.clear(), UXLA.clear(), JADVAL.clear()
    E = [elon(1), elon(2), elon(3, guruh='g1'), elon(4, guruh='g1'), elon(5, channel_message_id='77'),
         elon(6, status='sold'), elon(7, tashco='telefon'), elon(8, tashco='telefon'), elon(9, tashco='telefon')] + list(qosh)
    C.update(by_num={str(e['num']): e for e in E}, models=MODELS, guruhlar={'g1': {'id': 'g1', 'nomUz': 'Pixel 7', 'azolar': [3, 4]}})
    C['time'] = C['last_try'] = bot.time.time()
    bot._KARTALAR['kanal'].update(r=list(kanal) or [karta('kanal', n) for n in ([1], [2], [3, 4], [5], [6], [7], [8], [9], [1, 2])],
                                  t=bot.time.time(), u=bot.time.time())
    bot._KARTALAR['tc'].update(r=list(tc) or [karta('tc', [n]) for n in (7, 8, 9)], t=bot.time.time(), u=bot.time.time())
    bot._TC_JOY.update(h=bot._tc_sukut(), yuklandi=True, iflos=False)
    bot._SN['ish'] = False
    saqla()


def yubor(x):
    n = [3, 4] if x.get('gid') else [int(x['num'])]
    sinov(f'№{n}: yuborishdan oldin jadvalga «ketyapti» yozilgan', any(y['n'] == n and y.get('h') == 'y' for y in JADVAL['h']['kn']))
    KETDI.append(n)
    if n[0] in XATO:
        if XATO[n[0]] == 'uzil':
            raise RuntimeError('uzildi')
        return None, XATO[n[0]]
    for i in n:
        C['by_num'][str(i)]['channel_message_id'] = str(1000 + n[0])
    if x.get('gid'):
        C['guruhlar']['g1']['kanal_post'] = '1003'
    return 1000 + n[0], ''


XATO = {}
YANGI = [True]
bot.tashco_saqla = saqla
bot.elon_cache_load = lambda *a, **k: YANGI[0]
bot.kartalar_yukla = lambda joy, eskisi_s=0: YANGI[0]
bot.karta_belgila = lambda joy, r: BELGI.append((joy, r)) or True
bot._fonda = lambda fn, *a: None if fn is not bot.karta_belgila else fn(*a)
bot._uxla = UXLA.append
bot._navbat_yubor = yubor
bot.navbat_test_xato = lambda n: ''
bot.kollaj_nusxa_fonda = lambda mid: None
bot.send_msg = lambda *a, **k: None
bot.guruh_kanal_oqi = lambda g: {'m': 1003} if (g or {}).get('kanal_post') else {}
bot.guruh_ol = lambda gid, yangila=False: (C['guruhlar'][gid], [C['by_num']['3'], C['by_num']['4']], MODELS)


def kn():
    return bot._TC_JOY['h']['kn']


print('— tartib')
boshla()
r = bot.sardor_amal({'amal': 'yubor', 'joy': 'kanal', 'kartalar': [[2], [3, 4], [1]]})
sinov('uchta navbatga', r['ok'] and r['qoshildi'] == 3, r)
sinov('bosishning o\'zida hech narsa ketmaydi (fonda)', KETDI == [])
bot.sardor_navbat_ishla()
sinov('Owner tartibida: 2, guruh 3+4, 1', KETDI == [[2], [3, 4], [1]], KETDI)
sinov('orasida pauza, birinchisidan oldin yo\'q', UXLA == [bot.OMMAVIY_ORALIQ_S] * 3 or UXLA == [bot.OMMAVIY_ORALIQ_S] * 2, UXLA)
sinov('navbat bo\'sh, jadvalda ham', kn() == [] and JADVAL['h']['kn'] == [], kn())
sinov('kartalarga posti yozildi', [b[1][0]['post'] for b in BELGI] == ['1002', '1003', '1001'], BELGI)

print('— takror')
bot.sardor_navbat_ishla()
r = bot.sardor_yubor('kanal', [[2], [3, 4], [5]])
sinov('chiqqani qayta qo\'yilmaydi', r['qoshildi'] == 0 and all(x['xato'] == 'allaqachon chiqqan' for x in r['natija']), r)
sinov('hech biri ikki marta ketmadi', len(KETDI) == 3, KETDI)
boshla()
r = bot.sardor_yubor('kanal', [[1], [1], [1, 2]])
sinov('bitta bosishdagi takror — bittasi', r['qoshildi'] == 1 and r['natija'][1]['xato'] == 'navbatda turibdi', r)
r = bot.sardor_yubor('kanal', [[1]])
sinov('navbatdagisi qayta qo\'shilmaydi', r['qoshildi'] == 0 and len(kn()) == 1, r)
C['by_num']['1']['channel_message_id'] = '900'
bot.sardor_navbat_ishla()
sinov('navbatda turganda boshqa yo\'l bilan chiqqan — yuborilmaydi, chiqqan', KETDI == [] and kn() == [] and BELGI[-1][1][0]['post'] == '900', (KETDI, kn()))
boshla(kanal=[karta('kanal', [1], post='ochirildi')])
bot.sardor_yubor('kanal', [[1], [2]])
bot.sardor_navbat_ishla()
sinov('kanaldan o\'chirilgani va kartasizi yuborilmaydi', KETDI == [] and [x.get('h') for x in kn()] == ['x', 'x'], (KETDI, kn()))
boshla()
r = bot.sardor_yubor('kanal', [[6]])
sinov('sotilgani — qo\'shilmaydi', r['natija'][0]['xato'] == 'faol emas', r)

print('— uzilish')
boshla()
bot.sardor_yubor('kanal', [[1], [2], [7]])
h = bot._TC_JOY['h']
h['kn'][0].update(h='y', t=1)
saqla()
bot._TC_JOY['h'] = bot._tc_tozala(copy.deepcopy(JADVAL['h']))   # qayta ishga tushdi
sinov('navbat saqlanib qolgan', [x['n'] for x in kn()] == [[1], [2], [7]] and kn()[0]['h'] == 'y', kn())
bot.sardor_navbat_ishla()
sinov('qolganidan davom etdi, natijasi noma\'lumi qayta ketmadi', KETDI == [[2], [7]], KETDI)
sinov('noma\'lumi — xato bilan ko\'rinadi', len(kn()) == 1 and 'uzildi' in kn()[0]['x'], kn())
boshla()
bot.sardor_yubor('kanal', [[1], [2]])
kn()[0]['h'] = 'y'
C['by_num']['1']['channel_message_id'] = '901'
bot.sardor_navbat_ishla()
sinov('uzilgani aslida chiqqan bo\'lsa — chiqqan', KETDI == [[2]] and kn() == [] and BELGI[0][1][0]['post'] == '901', (KETDI, BELGI))
boshla()
XATO[1] = 'uzil'
bot.sardor_yubor('kanal', [[1], [2]])
bot.sardor_navbat_ishla()
bot.sardor_navbat_ishla()
XATO.clear()
sinov('yuborishda istisno — bir marta urinildi, keyingisi ketdi', KETDI == [[1], [2]] and kn()[0]['h'] == 'x', (KETDI, kn()))
bot.sardor_yubor('kanal', [[1]])
bot.sardor_navbat_ishla()
sinov('Owner xatosini qayta bossa — ketadi', KETDI == [[1], [2], [1]] and kn() == [], (KETDI, kn()))
boshla()
JADVAL['buzuq'] = True
r = bot.sardor_yubor('kanal', [[1]])
sinov('saqlanmasa — navbatga olinmaydi', not r['ok'] and kn() == [], (r, kn()))
JADVAL.pop('buzuq')
bot.sardor_yubor('kanal', [[1]])
JADVAL['buzuq'] = True
bot.sardor_navbat_ishla()
sinov('«ketyapti» saqlanmasa — yuborilmaydi, kutadi', KETDI == [] and not kn()[0].get('h'), (KETDI, kn()))
JADVAL.pop('buzuq')
YANGI[0] = False
bot.sardor_navbat_ishla()
YANGI[0] = True
sinov('yangi ma\'lumotsiz yuborilmaydi', KETDI == [] and len(kn()) == 1, KETDI)
bot._TC_JOY['h']['kw'] = ['boshqa', int(bot.time.time())]
bot.sardor_navbat_ishla()
sinov('eski nusxa hali yuritayotgan bo\'lsa — kutadi', KETDI == [], KETDI)
bot._TC_JOY['h']['kw'] = ['boshqa', int(bot.time.time()) - 500]
bot._kk_sheet = lambda a, timeout=30, **p: {'ok': True, 'j': json.dumps({**JADVAL['h'], 'kn': [{'n': [2]}], 'kw': ['boshqa', 1]})}
bot.sardor_navbat_ishla()
sinov('eski nusxadan keyin — jadvaldagi so\'nggi navbat', KETDI == [[2]], KETDI)

print('— to\'xtatish')
boshla()
bot.sardor_yubor('kanal', [[1], [2]])
bot.sardor_amal({'amal': 'toxta'})
bot.sardor_navbat_ishla()
sinov('to\'xtatilgan — ketmaydi', KETDI == [] and bot.sardor_holat()['kanal']['toxta'])
bot.sardor_amal({'amal': 'ol', 'joy': 'kanal', 'num': [1]})
bot.sardor_amal({'amal': 'davom'})
bot.sardor_navbat_ishla()
sinov('olingani ketmaydi, davom — qolgani', KETDI == [[2]], KETDI)
boshla(kanal=[karta('kanal', [n]) for n in range(11, 18)], qosh=[elon(n) for n in range(11, 18)])
XATO.update({n: 'Bad Request' for n in range(11, 18)})
bot.sardor_yubor('kanal', [[n] for n in range(11, 18)])
bot.sardor_navbat_ishla()
XATO.clear()
sinov('ketma-ket 5 xato — to\'xtaydi, qolgani kutadi', len(KETDI) == 5 and bot._TC_JOY['h']['kt'] == 1 and sum(not x.get('h') for x in kn()) == 2, (KETDI, kn()))
sinov('xato sababi saytga', bot.sardor_holat()['kanal']['navbat'][0]['xato'] == 'Bad Request')
bot.navbat_test_xato = lambda n: 'test'
boshla()
bot.sardor_yubor('kanal', [[1]])
bot.sardor_navbat_ishla()
bot.navbat_test_xato = lambda n: ''
sinov('asosiy kanal sozlanmagan bo\'lsa — yuborilmaydi', KETDI == [] and 'test' in kn()[0]['x'], kn())

print('— qo\'lda o\'zgargan karta')
boshla()
asl = bot.build_rich_html(C['by_num']['1'], MODELS, premium=False)
e, m = bot._karta_ustiga(C['by_num']['1'], MODELS, 'kanal')
sinov('o\'zgarmagan karta — post avvalgidek', bot.build_rich_html(e, m, premium=False) == asl)
Q = dict(nomi='Yangi nom', narx='199$', spec='Batareya: 100%', rasm='https://x.uz/z.jpg\nhttps://x.uz/1.jpg',
         qolda=json.dumps({'nomi': 'a', 'narx': 'b', 'spec': 'c', 'rasm': 'd'}))
boshla(kanal=[karta('kanal', [1], **Q), karta('kanal', [3, 4], **Q)], tc=[karta('tc', [7], **{**Q, 'narx': '150$'})])
h = bot.kanal_kor(1)['html']
sinov('kanal posti — nomi, narxi, tavsifi', 'Yangi nom' in h and '199' in h and 'Batareya' in h and 'Ekran' not in h, h)
e, m = bot._karta_ustiga(C['by_num']['1'], MODELS, 'kanal')
sinov('rasm tartibi, belgi joyi saqlanadi', e['images'] == ['https://x.uz/z.jpg', 'https://x.uz/1.jpg#nb=0.1,0.2'], e['images'])
sinov('e\'lonning o\'zi o\'zgarmadi', C['by_num']['1']['price'] == 201 and MODELS['p7']['specUz'] == 'Ekran: 6.3')
h = bot.kanal_kor(3)['html']
sinov('guruh posti ham', 'Yangi nom' in h and '199' in h and 'Batareya' in h, h)
h = bot.kanal_kor(7, joy='tc')['html']
sinov('TashComp — faqat o\'z kartasi', '150' in h and 'Yangi nom' in h and '150' not in bot.kanal_kor(7)['html'], h)
q = bot._karta_qolda(karta('kanal', [1], narx='250–300$', nomi='A', qolda='{"narx": "1"}'))
sinov('narx oralig\'i va belgisiz maydon — tegilmaydi', q == {}, q)
sinov('ming ajratgich', bot._karta_qolda(karta('kanal', [1], narx='1 250 $', qolda='{"narx": "1"}')) == {'narx': 1250.0})
sinov('buzuq qolda — tegilmaydi', bot._karta_qolda(karta('kanal', [1], narx='1', qolda='{')) == {})
bot.sardor_amal({'amal': 'yangila', 'joy': 'kanal', 'num': [1]})
sinov('tahrirdan keyin karta matni yangilanadi', BELGI and 'Yangi nom' in BELGI[-1][1][0]['izoh'] and set(BELGI[-1][1][0]) == {'num', 'izoh'}, BELGI)

print('— TashComp')
boshla()
vaqt = [12 * 3600]
bot._tc_soniya = lambda *a: vaqt[0]
H = bot._TC_JOY['h']
H['korildi'] = True
r = bot.sardor_yubor('tc', [[8], [7], [9]])
sinov('navbatga', r['qoshildi'] == 3, r)
bot.tashco_tick()
sinov('birinchisi Jasurga', H['ish'].get('num') and str(H['ish']['num']) == '8' and H['ish']['sabab'] == 'sardor', H['ish'])
bot.tashco_tick()
sinov('ish turganda keyingisi kutadi', [x['n'] for x in H['tn']] == [[7], [9]], H['tn'])
bot.tashco_natija(8, 555, 'f')
sinov('chiqdi — karta havolasi', BELGI[-1] == ('tc', [{'num': [8], 'chiqqan': True, 'post': '555'}]), BELGI)
bot.tashco_tick()
sinov('oraliq o\'tmaguncha keyingisi ketmaydi', not H['ish'], H['ish'])
H['oxirgi'][-1][0] -= bot._tc_oraliq()   # 6519: oraliq — sozlama
vaqt[0] = 3 * 3600
bot.tashco_tick()
sinov('ish soatidan tashqarida ketmaydi', not H['ish'], H['ish'])
vaqt[0] = 12 * 3600
H['pauza'] = True
bot.tashco_tick()
sinov('pauzada ketmaydi', not H['ish'])
H['pauza'] = False
bot.tashco_tick()
sinov('keyingisi — 7', str(H['ish'].get('num')) == '7', H['ish'])
bot.tashco_natija(7, 0, 'f', 'CHAT_WRITE_FORBIDDEN')
sinov('xato — sababi bilan', H['tn'][-1] == {'n': [7], 'h': 'x', 'x': 'CHAT_WRITE_FORBIDDEN', 't': H['tn'][-1]['t']}, H['tn'])
sinov('qayta bosilsa — olinadi', bot.sardor_yubor('tc', [[7]])['qoshildi'] == 1 and all(not x.get('h') for x in H['tn']), H['tn'])
sinov('chiqqani qayta olinmaydi', bot.sardor_yubor('tc', [[8]])['natija'][0]['xato'] == 'yaqinda chiqqan')   # 6519: muddat — bo'lim sozlamasi
H['kunlik'] = {**bot._tc_bugun(H), 's': H['kun']}
bot.tashco_tick()
sinov('kunlik son to\'lsa — ketmaydi', not H['ish'], H['ish'])
H['kunlik']['s'] = 0
bot.tashco_tick()
ish = H['ish']
ish['ts'] = bot.time.time() - 3 * 3600
bot._tc_ish_eskir(H)
sinov('Jasur olmasa — navbat boshiga qaytadi', H['tn'][0]['n'] == [9] and not H['tn'][0].get('h') and not H['ish'], H['tn'])
kun = H['kun']
sinov('sozlama: kuniga nechta', bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'kun-'})['ok'] and H['kun'] == kun - 1, H['kun'])
hol = bot.sardor_holat()['tc']
sinov('holat: soatlar, son, navbat', hol['kun'] == H['kun'] and hol['bosh'] == H['bosh'] and len(hol['tn']) == 2, hol)
sinov('begona buyruq — yo\'q', not bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'bir'})['ok'])

print("— To'plam bilan (6318)")
asl = bot.time.time, bot._tc_soniya, bot._tc_bugun
SOAT = [bot._tc_kun0(1_800_000_000) + 9 * 3600.0]   # Toshkent 09:00
bot.time.time = lambda: SOAT[0]
bot._tc_soniya = lambda *a: SOAT[0] - bot._tc_kun0(SOAT[0])
KUNLAR = {}
bot._tc_bugun = lambda h: KUNLAR.setdefault(bot._tc_kun0(SOAT[0]), {'sana': str(bot._tc_kun0(SOAT[0])), 's': 0, 'b': {}})


def toplam_boshla(nechta, **k):
    KUNLAR.clear()
    SOAT[0] = bot._tc_kun0(SOAT[0]) + 86400 + 9 * 3600
    boshla(qosh=[elon(n, tashco='telefon') for n in range(20, 20 + nechta)])
    h = bot._TC_JOY['h']
    h.update({'korildi': True, 'kun': 60, 'tn': [{'n': [n]} for n in range(20, 20 + nechta)], **k})
    return h


def yur(daqiqa, javob=lambda n: ('ok', ''), chiq=None):
    """Har daqiqa tick; Jasur ishni oladi va javob beradi. [(daqiqa, №)] — Telegram'ga chiqqanlari."""
    chiq, bosh = [] if chiq is None else chiq, SOAT[0]
    while SOAT[0] < bosh + daqiqa * 60:
        bot.tashco_tick()
        ish = bot._TC_JOY['h']['ish']
        if ish.get('holat') == 'kut' and not bot._TC_JOY['h']['pauza']:
            ish['holat'], ish['bt'] = 'berildi', int(SOAT[0])
            hol, xato = javob(ish['num'])
            if hol == 'ok':
                chiq.append((round((SOAT[0] - bosh) / 60), ish['num']))
            if hol != 'jim':
                bot.tashco_natija(ish['num'], 900 + ish['num'] if hol == 'ok' else 0, 'f', xato)
        SOAT[0] += 60
    return chiq


def qayta_yur():
    """Bot o'chib yondi: holat jadvaldan o'qiladi."""
    bot._TC_JOY['h'] = bot._tc_tozala(json.loads(json.dumps(bot._TC_JOY['h'])))
    return bot._TC_JOY['h']


H = toplam_boshla(12)
c = yur(300)
sinov("5 tadan, 2 soatda bir, orasida tanaffus", [x[0] for x in c] == [0, 1, 2, 3, 4, 120, 121, 122, 123, 124, 240, 241], c)
sinov("tartib saqlanadi, takror yo'q", [x[1] for x in c] == list(range(20, 32)), c)

H = toplam_boshla(8, kun=3)
c = yur(14 * 60)
sinov("kunlik chegara to'plam o'rtasida tugaydi", [x[0] for x in c] == [0, 1, 2] and len(H['tn']) == 5, c)
SOAT[0] = bot._tc_kun0(SOAT[0]) + 86400 + 9 * 3600
c = yur(60)
sinov("ertasiga qolganidan davom etadi", [x[1] for x in c] == [23, 24, 25], c)

H = toplam_boshla(5)
XATO = ['A wait of 600 seconds is required', "Jasur qo'riqchisi: 15 daqiqa o‘tmagan"]
sorov = []


def kuting(n):
    sorov.append(n)
    return ('xato', XATO.pop(0)) if n in (22, 23) and XATO and sorov.count(n) == 1 else ('ok', '')


c = yur(60, kuting)
sinov("«kuting» — aytilgancha kutadi, o'sha postdan davom etadi", [x[1] for x in c] == [20, 21, 22, 23, 24] and c[2][0] >= 12 and c[3][0] >= c[2][0] + 15, c)
sinov("«kuting» — xato deb belgilanmaydi", not H['tn'] and len(sorov) == 7, (H['tn'], sorov))

H = toplam_boshla(7)
c = yur(2)
H = qayta_yur()
sinov("uzilganda qolgani saqlangan", H['tp']['q'] == 3 and len(H['tn']) == 5, H['tp'])
c = yur(30, chiq=c)
sinov("uzilgandan keyin to'plam 5 taga yetadi, takror yo'q", [x[1] for x in c] == [20, 21, 22, 23, 24], c)

H = toplam_boshla(5)
c = yur(100, lambda n: ('jim', '') if n == 21 else ('ok', ''))
sinov("natija yetmadi — shu post qayta yuborilmaydi", [x[1] for x in c] == [20] and H['ish']['num'] == 21, c)
c = yur(60, chiq=c)
sinov("keyin qolgani chiqadi", [x[1] for x in c] == [20, 22, 23, 24] and H['tn'][-1].get('h') == 'x' and H['tn'][-1]['n'] == [21], c)

H = toplam_boshla(6)
c = yur(5, lambda n: ('xato', 'CHAT_WRITE_FORBIDDEN') if n == 21 else ('ok', ''))
sinov("yaroqsiz post to'plam o'rnini yemaydi", yur(5, chiq=c) and [x[1] for x in c] == [20, 22, 23, 24, 25], c)

H = toplam_boshla(6, pauza=True)
sinov("pauzada hech narsa ketmaydi", yur(300) == [] and len(H['tn']) == 6 and H['pauza'] is True and H['tp']['q'] == 0, H['tp'])
H = toplam_boshla(6)
c = yur(2)
H['pauza'] = True
sinov("to'plam o'rtasida pauza — to'xtaydi", yur(60) == [] and len(H['tn']) == 4, H['tn'])

eski = {k: v for k, v in bot._tc_sukut().items() if k != 'tp'}
eski.update(pauza=True, kun=57, bosh=8, oxir=22, **{'or': 90})
t = bot._tc_tozala(eski)
sinov("eski holatga sukut qo'shiladi, qolgani o'zgarmaydi", {k: v for k, v in t.items() if k != 'tp'} == eski and (t['tp']['n'], t['tp']['s']) == (5, 2), t)
sinov("buzuq sozlama — chegarada", bot._tc_tozala({'tp': {'n': 99, 's': 0, 'q': 'x'}})['tp'] == {'n': 10, 's': 1, 'q': 0, 'b': 0, 'k': 0})
H = toplam_boshla(9)
bot._sozlama_saqla = lambda eski: ''
r = bot.sardor_amal({'amal': 'sozlama', 'yoz': {'toplam': 3, 'soat': 4}})
sinov("sozlama yoziladi", r['ok'] and (r['sozlama']['toplam'], r['sozlama']['soat']) == (3, 4), r)
c = yur(300)
sinov("sozlama ishlaydi: 3 tadan, 4 soatda bir", [x[0] for x in c] == [0, 1, 2, 240, 241, 242], c)
sinov("chegaradan tashqari — yo'q", [bot.sardor_amal({'amal': 'sozlama', 'yoz': y}).get('xato') for y in ({'toplam': 11}, {'toplam': 0}, {'soat': 25}, {'soat': True})]
      == ['toplam', 'toplam', 'soat', 'soat'])
bot.time.time, bot._tc_soniya, bot._tc_bugun = asl

print('— TashComp aylanmasi (#4250)')
boshla()
H = bot._TC_JOY['h']
soat = [1_800_000_000.0]
asl_vaqt, bot.time.time = bot.time.time, lambda: soat[0]
bot.elon_status = lambda e: e.get('status')
bosh_kun, H['bosh'], H['oxir'], H['kun'] = H['bosh'], 9, 23, 56


def bir_kun(kun, jasur=True):
    ketdi = []
    bugun = {'sana': f'2027-01-{kun:02d}', 's': 0, 'b': {}}
    bot._tc_bugun = lambda h: bugun
    for daq in range(0, 24 * 60, 5):
        vaqt[0], soat[0] = daq * 60, 1_800_000_000.0 + kun * 86400 + daq * 60
        bot.tashco_tick()
        if H['ish'] and jasur:
            ketdi.append((str(H['ish']['num']), round(daq / 60, 1)))
            bot.tashco_natija(H['ish']['num'], 900 + daq, 'f')
    return ketdi


asl_bugun = bot._tc_bugun
sinov('sukut — o\'chiq', bir_kun(1) == [], H['ay'])
bot.sardor_amal({'amal': 'aylanma', 'num': [7, 8, 9, 6], 'boshi': 1_800_000_000 + 3 * 86400})
sinov('richag: kuniga 2 ta', bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'aylanma=2'})['ok'] and H['ay']['n'] == 2, H['ay'])
sinov('boshlanish kunigacha jim', bir_kun(2) == [], H['ay'])
k = bir_kun(3)
sinov('kuniga 2 ta, kun bo\'yi yoyilgan', k == [('7', 9.0), ('8', 16.0)], k)
k = bir_kun(4)
sinov('sotilgani (6) o\'tadi, qaytadan boshlanadi', [x[0] for x in k] == ['9', '7'], k)
bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'aylanma=9'})
k = bir_kun(5)
sinov('bir kunda bir telefon ikki marta emas', sorted(x[0] for x in k) == ['7', '8', '9'], k)
bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'pauza'})
sinov('pauzada ketmaydi', bir_kun(6) == [])
bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'davom'})
bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'aylanma=2'})
bosh = [n for n in H['ay']['r'] if n != '6'][0]
bir_kun(7, jasur=False)
sinov('kompyuter o\'chiq — e\'lon yo\'qolmaydi', bosh in ([str(H['ish'].get('num'))] + H['ay']['r'][:1]), (bosh, H['ay'], H['ish']))
sinov('saqlab-o\'qish aynan', bot._tc_tozala(json.loads(json.dumps(H)))['ay'] == H['ay'], H['ay'])
sinov('holatda ko\'rinadi', bot.sardor_holat()['tc'].get('aylanma', {}).get('n') == 2, bot.sardor_holat()['tc'].keys())
H['ish'] = {}
sinov('0 — o\'chadi', bot.sardor_amal({'amal': 'boshqar', 'buyruq': 'aylanma=0'})['ok'] and bir_kun(8) == [], H['ay'])
bot.time.time, bot._tc_bugun = asl_vaqt, asl_bugun

print('— chegara, kalit')
t = bot._tc_tozala(json.loads(json.dumps(H)))
sinov('saqlab-o\'qish aynan', t['tn'] == H['tn'] and t['kn'] == H['kn'] and t['kt'] == H['kt'])
sinov('axlat tozalanadi', bot._sn_tozala([1, {}, {'n': 'x'}, {'n': ['a', 5], 'h': 'z', 'x': 'q' * 99}]) == [{'n': [5], 'x': 'q' * 60}])
boshla(kanal=[karta('kanal', [n]) for n in range(101, 180)], qosh=[elon(n) for n in range(101, 180)])
r = bot.sardor_yubor('kanal', [[n] for n in range(101, 180)])
sinov('60 tadan ko\'pi olinmaydi', r['qoshildi'] == 60 and len(json.dumps(bot._TC_JOY['h'])) < 8500, r['qoshildi'])
sinov('kalit: bo\'sh va noto\'g\'ri — yo\'q', not bot.sardor_kalit_togri('') and not bot.sardor_kalit_togri('x') and not bot.sardor_kalit_togri(None))
asl_hash, bot.OLX_VARAQ_KALIT_SHA256 = bot.OLX_VARAQ_KALIT_SHA256, hashlib.sha256(b'sinov').hexdigest()
sinov('kalit: to\'g\'risi — ha', bot.sardor_kalit_togri('sinov') and len(asl_hash) == 64)

print(f'\n{NATIJA[0]} o\'tdi, {NATIJA[1]} xato')
sys.exit(1 if NATIJA[1] else 0)
