"""4825: havola ochildi / «Sotib olish» → eslab qolinadi; 5716: Owner'ga «⏳ Chala qoldi» YUBORILMAYDI (faqat Boss ro'yxati — «Sotib olish» bosganlar);
«✅ Sotildi» → sotuvYoz (soxta Store); raqam yo'q → savol. Tarmoq — hammasi soxta. python tests/b4825_chala.py → «OK»"""
import asyncio
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402

bot.CHALA_FAYL = os.path.join(tempfile.mkdtemp(), 'chala.json')
TG, SH, FON = [], [], []
_mid = [100]
SH_JAVOB = [{'ok': True, 'yozildi': 1}]


def tg(usul, payload, **k):
    TG.append((usul, payload))
    _mid[0] += 1
    return 'yuborildi', {'result': {'message_id': _mid[0]}}


def sheet(action, timeout=30, **p):
    SH.append((action, json.loads(p.get('data') or '{}')))
    return SH_JAVOB[0]


bot._kk_tg = tg
bot._kk_sheet = sheet
bot._fonda = lambda fn, *a: FON.append((fn, a))
bot.time.sleep = lambda s: None
_TUN_ASL = bot._chek_tun
bot._chek_tun = lambda ts: False
bot._ELON_CACHE['by_num']['328'] = {'num': '328', 'nameUz': 'iPhone 13', 'price': '450'}
bot._ELON_CACHE['by_num']['330'] = {'num': '330', 'nameUz': 'Redmi', 'price': '120.0'}
U1 = {'id': 5001, 'ism': 'Ali', 'username': 'ali_x'}
U2 = {'id': 5002, 'ism': 'Vali', 'username': ''}
ADM = {'id': bot.ADMIN_ID, 'ism': 'Owner', 'username': ''}
bot._MIJOZ['5001'] = {'tels': {'akkaunt': '+998 90 123 45 67'}, 'buyurtma': []}
_USER = {}
bot._init_data_user = lambda s: _USER.get(s)
_USER.update({'i1': U1, 'i2': U2, 'ia': ADM})


class So:
    def __init__(self, d):
        self.d = d
        self.headers = {}

    async def json(self):
        return self.d


async def sinov():
    # 1) havola ochildi → yozuv (kim, qaysi e'lon, vaqt)
    r = await bot.havola_ochildi_endpoint(So({'initData': 'i1', 'param': 'elon_328'}))
    assert r.status == 200
    r = await bot.havola_ochildi_endpoint(So({'initData': 'yoq', 'param': 'elon_328'}))
    assert r.status == 401
    r = await bot.havola_ochildi_endpoint(So({'initData': 'ia', 'param': 'elon_330'}))   # admin — yozilmaydi
    assert r.status == 200
    r = await bot.havola_ochildi_endpoint(So({'initData': 'i2', 'param': 'savat_abc123', 'nums': ['330', 'x']}))
    assert r.status == 200
    await asyncio.sleep(0.3)
    x1, x2 = bot._CHALA.get('5001'), bot._CHALA.get('5002')
    assert x1 and x1['nums'] == ['328'] and x1['param'] == 'elon_328' and x1['nik'] == 'ali_x' and x1['ts'], x1
    assert x2 and x2['nums'] == ['330'] and x2['param'] == 'savat_abc123', x2
    assert str(bot.ADMIN_ID) not in bot._CHALA
    # 2) «Sotib olish» (/bron_tekshir) → raqamlar qo'shiladi
    r = await bot.bron_tekshir_endpoint(So({'initData': 'i1', 'num': '330', 'nums': ['330', '328']}))
    assert r.status == 200
    await asyncio.sleep(0.3)
    assert bot._CHALA['5001']['nums'] == ['328', '330'], bot._CHALA['5001']
    assert json.load(open(bot.CHALA_FAYL, encoding='utf-8'))['5001']['nums'] == ['328', '330']   # faylga ham

    # 3) 5716: vaqt o'tsa ham Owner'ga xabar YO'Q; buyurtma bergan — o'chiriladi; Boss ro'yxati — faqat «Sotib olish» bosganlar
    t0 = max(x1['ts'], x2['ts'])
    assert bot._CHALA['5001'].get('sotib') == 1 and not bot._CHALA['5002'].get('sotib')
    bot._chala_yoz({'id': 5003, 'ism': 'G', 'username': ''}, 'elon_328', None, t0, sotib=True)
    bot._MIJOZ['5003'] = {'tels': {}, 'buyurtma': [{'order': 'AB12CD', 'ts': t0 + 100}]}
    assert bot._chala_ish(t0 + bot.CHALA_S + 1) == 1 and not TG, TG
    assert '5003' not in bot._CHALA and '5001' in bot._CHALA and '5002' in bot._CHALA
    bm = bot._chala_boss_matn(None, t0 + 3600)
    assert bm['ok'] and bm['soni'] == 1 and 'Ali @ali_x · tg://user?id=5001' in bm['matn'], bm
    assert '+998 90 123 45 67' in bm['matn'] and '№328 · iPhone 13 · $450' in bm['matn'] and '№330 · Redmi · $120' in bm['matn']
    assert 'Vali' not in bm['matn'] and not TG
    assert bot._chala_boss_matn(3, t0 + 4 * 86400)['soni'] == 0          # 3 kundan eski — ro'yxatda yo'q
    assert bot._chala_boss_matn(5, t0 + 4 * 86400)['soni'] == 1          # kun sozlamasi
    assert bot._chala_ish(t0 + 8 * 86400) >= 2 and not bot._CHALA      # 7 kundan keyin o'chadi
    r = await bot.havola_ochildi_endpoint(So({'initData': 'i1', 'param': 'elon_328'}))
    r = await bot.havola_ochildi_endpoint(So({'initData': 'i2', 'param': 'savat_abc123', 'nums': ['330', 'x']}))
    r = await bot.bron_tekshir_endpoint(So({'initData': 'i1', 'num': '330', 'nums': ['330', '328']}))
    await asyncio.sleep(0.3)
    for u in ('5001', '5002'):
        bot._CHALA[u]['mid'] = 900 + int(u[-1])   # endi Owner'ga xabar yo'q — eski xabar tugmalari (cs:) hali ishlaydi

    # 4) «✅ Sotildi» (raqam bor) → sotuvYoz, kanal tahriri, tugma holati
    mid1 = bot._CHALA['5001']['mid']
    assert bot._chala_tugma_ish(bot.ADMIN_ID, mid1, 'cs:ok:5001') == 'ok'
    act, d = SH[-1]
    assert act == 'sotuvYoz' and d['user_id'] == '5001' and d['nik'] == 'ali_x' and d['tel'] == '+998 90 123 45 67', d
    assert d['order'].startswith('Q') and len(d['order']) == 8 and d['order'].isalnum() and d['order'].isupper()
    assert d['tovar'] == [{'num': '328', 'soni': 1, 'narx': 450.0, 'chegirma': 0}, {'num': '330', 'soni': 1, 'narx': 120.0, 'chegirma': 0}]
    assert FON[-1] == (bot.sotuv_kanal_yangila, (['328', '330'],))
    assert TG[-1][0] == 'editMessageReplyMarkup' and TG[-1][1]['message_id'] == mid1
    TG.clear()
    n = len(SH)
    assert bot._chala_tugma_ish(bot.ADMIN_ID, mid1, 'cs:ok:5001') == 'eski' and len(SH) == n   # qayta bosish — takror yo'q

    # 5) raqam yo'q → savol; noto'g'ri javob; to'g'ri javob → sotuvYoz shu raqam bilan
    mid2 = bot._CHALA['5002']['mid']
    SH_JAVOB[0] = None   # avval Store javob bermaydi
    assert bot._chala_tugma_ish(bot.ADMIN_ID, mid2, 'cs:ok:5002') == 'savol'
    u, p = TG[-1]
    assert p['chat_id'] == bot.ADMIN_ID and p['text'] == "📞 Raqam yo'q — raqamni yozasizmi yoki raqamsiz kiritaymi?", p
    assert [t['callback_data'] for t in p['reply_markup']['inline_keyboard'][0]] == ['cs:bez:5002', 'cs:bek:5002']
    sid = _mid[0]
    msg = {'text': 'salom', 'reply_to_message': {'message_id': sid}}
    ck = bot._chala_tel_javobmi(msg, 'salom')
    assert ck and ck[0] == sid and bot._chala_tel_qabul(bot.ADMIN_ID, ck[0], ck[1], 'salom') == 'notogri'
    assert bot._chala_tel_javobmi({'text': 'salom'}, 'salom') is None            # reply'siz oddiy matn — olinmaydi
    ck = bot._chala_tel_javobmi({'text': '93 111 22 33'}, '93 111 22 33')        # reply'siz, yagona savol, raqam — olinadi
    assert ck and ck[0] == sid
    assert bot._chala_tel_qabul(bot.ADMIN_ID, ck[0], ck[1], '93 111 22 33') == 'xato'   # Store javob bermadi — ogohlantirish
    assert "qayta bosing" in TG[-1][1]['text'] and bot._CHALA['5002'].get('holat') is None
    SH_JAVOB[0] = {'ok': True}
    order = bot._CHALA['5002']['order']
    assert bot._chala_sotuv(bot.ADMIN_ID, '5002', bot._CHALA['5002']['tel']) == 'ok'
    act, d = SH[-1]
    assert d['tel'] == '+998 93 111 22 33' and d['order'] == order and d['nik'] == '' and d['tovar'][0]['num'] == '330'   # o'sha order — takror yozilmaydi

    # 6) «📵 Raqamsiz kiritish» va «Yo'q»
    bot._chala_yoz({'id': 5004, 'ism': 'H', 'username': 'h1'}, 'guruh_330', None, t0)
    bot._chala_yoz({'id': 5005, 'ism': 'J', 'username': ''}, 'elon_328', None, t0)
    TG.clear()
    bot._chala_ish(t0 + bot.CHALA_S + 1)
    assert not TG, TG   # 5716: Owner'ga xabar yo'q
    assert bot._chala_tugma_ish(bot.ADMIN_ID, 777, 'cs:bez:5004') == 'ok' and SH[-1][1]['tel'] == '' and SH[-1][1]['nik'] == 'h1'
    n = len(SH)
    assert bot._chala_tugma_ish(bot.ADMIN_ID, 778, 'cs:yoq:5005') == 'yoq' and len(SH) == n
    assert bot._CHALA['5005']['holat'] == 'yoq' and TG[-1][1]['reply_markup']['inline_keyboard'][0][0]['text'] == "✖️ Yo'q"
    assert bot._chala_tugma_ish(bot.ADMIN_ID, 1, 'cs:ok:abc') == 'yoq_tugma'

    # 7) tunda (Toshkent 02:00) xabar ketmaydi
    bot._chek_tun = _TUN_ASL
    bot._chala_yoz({'id': 5006, 'ism': 'K', 'username': ''}, 'elon_328', None, t0)
    tun = 1764622800   # 2025-12-01 21:00 UTC = 02:00 Toshkent
    assert bot._kk_vaqt(tun)[-5:] == '02:00'
    bot._CHALA['5006']['ts'] = tun - bot.CHALA_S - 5
    assert bot._chala_ish(tun) == 0 and not bot._CHALA['5006'].get('esl')
    print('OK')


asyncio.run(sinov())
