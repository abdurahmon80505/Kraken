"""5713: (1) /admin_tikla — yo'qolgan buyurtma jim qayta yoziladi: tasdiqlangan → bitta sotuvYoz, bekor → sotuv yo'q, xabar yo'q,
takror chaqiruv qayta yozmaydi; (2) Yandex Go «yo'lga chiqaryapsizmi?» da raqam nusxalash tugmasi; (3) «⏳ Chala qoldi» savat_
kodi → tarkib + narx + jami, o'qilmasa xabar yo'q. Tarmoq — soxta. python tests/b5713_tikla.py → «OK»"""
import asyncio
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402

TG, SH = [], []
SAVAT = {}


def tg(usul, payload, **k):
    TG.append((usul, payload))
    return 'yuborildi', {'result': {'message_id': 900 + len(TG)}}


def sheet(action, timeout=30, **p):
    SH.append((action, p))
    if action == 'savatOl':
        return SAVAT.get(p.get('kod'))
    return {'ok': True}


bot._kk_tg = tg
bot._kk_sheet = sheet
bot._mijoz_saqlash = lambda: None
bot._chek_tun = lambda ts: False
bot.time.sleep = lambda s: None
bot.CHALA_FAYL = os.path.join(tempfile.mkdtemp(), 'chala.json')
bot.check_init_data = lambda s, max_age=86400: {'ia': bot.ADMIN_ID, 'iu': 777}.get(s)
bot._ELON_CACHE['by_num']['1010'] = {'num': '1010', 'nameUz': 'Pixel 11 Pro gilof', 'price': '4'}
bot._ELON_CACHE['by_num']['1011'] = {'num': '1011', 'nameUz': 'Kabel', 'price': '3'}
bot._mijoz_tovarlar = lambda num, qolgan, *a, **k: [{'num': n, 'soni': 1, 'narx': float(bot._ELON_CACHE['by_num'][n]['price']),
                                                    'chegirma': 0} for n in [num] + list(qolgan) if n in bot._ELON_CACHE['by_num']]


class So:
    def __init__(self, d):
        self.d = d
        self.headers = {}

    async def json(self):
        return self.d


def sotuvlar():
    return [json.loads(p['data']) for a, p in SH if a == 'sotuvYoz']


async def sinov():
    U = 6000001
    asos = {'initData': 'ia', 'uid': str(U), 'nums': ['1010'], 'ism': 'Mijoz', 'nik': 'mj_1', 'tel': '+998 90 000 00 00'}
    # ruxsat / parametr
    assert (await bot.admin_tikla_endpoint(So(dict(asos, initData='iu', order='AAAA11', holat='bekor')))).status == 401
    assert (await bot.admin_tikla_endpoint(So(dict(asos, order='AAAA11', holat='nimadir')))).status == 400
    assert (await bot.admin_tikla_endpoint(So(dict(asos, order='AAAA11', holat='bekor', nums=['9999'])))).status == 404
    # 1) ikki bekor — sotuv yo'q
    for o, t in (('S2RKTH', 1000), ('SLFD4Z', 2000)):
        r = await bot.admin_tikla_endpoint(So(dict(asos, order=o, holat='bekor', ts=t, tolov='naqd' if t == 2000 else '')))
        j = json.loads(r.text)
        assert r.status == 200 and j['ok'] and not j['bor'] and j['sotuv'] is None, j
    # 2) to'langan, yo'lda (Yandex) — bitta sotuv
    r = await bot.admin_tikla_endpoint(So(dict(asos, order='SMMWKZ', holat='yolda', tur='yandex', ts=3000)))
    j = json.loads(r.text)
    assert r.status == 200 and j['sotuv'] is True and not j['bor'], j
    s = sotuvlar()
    assert len(s) == 1 and s[0]['order'] == 'SMMWKZ' and s[0]['tovar'] == [{'num': '1010', 'soni': 1, 'narx': 4.0, 'chegirma': 0}], s
    m = bot._MIJOZ[str(U)]['buyurtma']
    assert [b['order'] for b in m] == ['SMMWKZ', 'SLFD4Z', 'S2RKTH'] and [b['holat'] for b in m] == ['yolda', 'bekor', 'bekor']
    assert m[1]['tolov'] == 'naqd' and m[1].get('bekor_ts') and m[0]['tur'] == 'yandex' and m[0]['jami'] == 4.0
    # takror chaqiruv — qayta yozilmaydi (sotuvYoz o'zi ham order bo'yicha bir marta)
    j = json.loads((await bot.admin_tikla_endpoint(So(dict(asos, order='S2RKTH', holat='yolda')))).text)
    assert j['bor'] and j['holat'] == 'bekor' and j['sotuv'] is None and len(sotuvlar()) == 1
    assert not [u for u, p in TG if u in ('sendMessage', 'sendPhoto')], TG   # hech kimga xabar yo'q

    # 3) Yandex Go — raqam nusxalash tugmasi; BTS — yo'q
    bot._yolda_buyurtma = lambda uid, order: {'order': order, 'holat': 'tolandi', 'tur': 'yandex', 'tel': '+998 90 000 00 00'}
    bot._ozimmi = lambda b: False
    TG.clear()
    await bot.buyurtma_yolda_soroq(bot.ADMIN_ID, 55, f'bh:yolda:{U}:SMMWKZ')
    klava = next(p for u, p in TG if u == 'sendMessage')['reply_markup']['inline_keyboard']
    assert klava[0] == [{'text': '📋 +998 90 000 00 00 — nusxalash', 'copy_text': {'text': '+998 90 000 00 00'}}], klava
    assert klava[1][0]['callback_data'].startswith('bhy:skip:')
    bot._yolda_buyurtma = lambda uid, order: {'order': order, 'holat': 'tolandi', 'tur': 'bts', 'tel': '+998 90 000 00 00'}
    TG.clear()
    await bot.buyurtma_yolda_soroq(bot.ADMIN_ID, 55, f'bh:yolda:{U}:SMMWKZ')
    klava = next(p for u, p in TG if u == 'sendMessage')['reply_markup']['inline_keyboard']
    assert len(klava) == 1 and 'copy_text' not in klava[0][0]

    # 4) «Chala qoldi» — savat_ kodi → tarkib, kelishilgan narx, jami, «✅ Sotildi»; o'qilmasa — yuborilmaydi
    SAVAT['ab12cd'] = {'ok': True, 'nums': ['1010', '1011'], 'narxlar': {'1010': {'narx': 3.5}}}
    t0 = 1765000000
    bot._chala_yoz({'id': 7001, 'ism': 'Savatchi', 'username': 'sv1'}, 'savat_ab12cd', None, t0)
    bot._chala_yoz({'id': 7002, 'ism': 'Bosh', 'username': ''}, 'savat_eskikod', None, t0)
    TG.clear()
    assert bot._chala_ish(t0 + bot.CHALA_S + 1) == 1, TG
    p = next(p for u, p in TG if u == 'sendMessage')
    assert '№1010 · Pixel 11 Pro gilof · $3.5' in p['text'] and '№1011 · Kabel · $3' in p['text'] and '🛒 Jami: $6.5' in p['text'], p['text']
    assert 'savat_' not in p['text']
    tug = p['reply_markup']['inline_keyboard']
    assert tug[0][0]['callback_data'] == 'cs:ok:7001' and tug[1][0]['url'] == 'tg://user?id=7001'
    assert bot._CHALA['7002']['esl'] == '-' and bot._chala_ish(t0 + bot.CHALA_S + 60) == 0   # tovarsiz — jim, qayta ham yo'q
    bot._MIJOZ['7001'] = {'tels': {}, 'buyurtma': []}
    SH.clear()
    assert bot._chala_tugma_ish(bot.ADMIN_ID, bot._CHALA['7001']['mid'], 'cs:bez:7001') == 'ok'
    d = sotuvlar()[-1]
    assert [(x['num'], x['narx']) for x in d['tovar']] == [('1010', 3.5), ('1011', 3.0)], d
    print('OK')


asyncio.run(sinov())
