"""5716: tashlab ketilgan savat — eslatma MIJOZGA (Store boti), Owner'ga emas. Soxta vaqt va soxta Telegram:
1 soat / 1 kun / 3 kun → 3 ta eslatma, keyin to'xtaydi; tunda (22–09) yo'q; buyurtma / bo'sh savat / bloklash / hammasi sotildi →
to'xtaydi; sotilgan tovar eslatmada yo'q; uz/ru; «Savatga qaytish» tugmasi. Haqiqiy mijozga hech narsa ketmaydi.
python tests/b5716_savat.py → «OK»"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402

bot.SAVAT_FAYL = os.path.join(tempfile.mkdtemp(), 'savat.json')
bot.CHALA_FAYL = os.path.join(tempfile.mkdtemp(), 'chala.json')
TG = []
JAVOB = {}   # chat_id → natija ('bloklagan' / 'xato')


def tg(usul, payload, **k):
    TG.append((usul, payload))
    return JAVOB.get(payload.get('chat_id'), 'yuborildi'), {'result': {'message_id': 1}}


bot._kk_tg = tg
bot.time.sleep = lambda s: None
bot._ELON_CACHE['by_num'].update({
    '501': {'num': '501', 'nameUz': 'iPhone 13', 'name': 'iPhone 13 RU', 'price': '450', 'status': 'active', 'images': 'https://ik.imagekit.io/x/a.jpg'},
    '502': {'num': '502', 'nameUz': 'Redmi Note', 'price': '120.0', 'status': 'active'},
    '503': {'num': '503', 'nameUz': 'Sotilgan', 'price': '99', 'status': 'sold'},
})
USERS = {'i1': {'id': 9001, 'ism': 'Sinov1', 'username': ''}, 'i2': {'id': 9002, 'ism': 'Sinov2', 'username': ''},
         'ia': {'id': bot.ADMIN_ID, 'ism': 'Owner', 'username': ''}}
bot._init_data_user = lambda s: USERS.get(s)
for u in ('9001', '9002', '9003', '9004', '9005', '9006'):
    bot._MIJOZ[u] = {'tels': {}, 'buyurtma': []}
T0 = 1764651600   # 2025-12-02 10:00 Toshkent
assert bot._kk_vaqt(T0)[-5:] == '10:00'
S = bot.SAVAT_ESLATMA_S
assert S == [3600, 86400, 259200], S


class So:
    def __init__(self, d):
        self.d = d
        self.headers = {}

    async def json(self):
        return self.d


def yuborilgan(uid):
    return [p for u, p in TG if p.get('chat_id') == uid]


async def sinov():
    # 1) sayt → /savat_holat
    r = await bot.savat_holat_endpoint(So({'initData': 'yoq', 'nums': ['501']}))
    assert r.status == 401
    r = await bot.savat_holat_endpoint(So({'initData': 'i1', 'nums': 'x'}))
    assert r.status == 400
    r = await bot.savat_holat_endpoint(So({'initData': 'ia', 'nums': ['501']}))
    assert r.status == 200 and str(bot.ADMIN_ID) not in bot._SAVAT   # admin — yozilmaydi
    assert bot._savat_yoz(USERS['i1'], ['501', '502', 'x', '501'], 'uz', T0) == 'yozildi'
    assert bot._SAVAT['9001']['nums'] == ['501', '502'] and bot._SAVAT['9001']['n'] == 0
    assert bot._savat_yoz(USERS['i1'], ['502', '501'], 'uz', T0 + 1800) == 'bir_xil' and bot._SAVAT['9001']['ts'] == T0   # sayt qayta ochildi

    # 2) 1 soat / 1 kun / 3 kun → 3 eslatma, keyin to'xtaydi
    assert bot._savat_ish(T0 + S[0] - 60) == 0 and not TG
    assert bot._savat_ish(T0 + S[0] + 1) == 1
    p = yuborilgan(9001)[-1]
    assert TG[-1][0] == 'sendPhoto' and p['photo'].startswith('https://ik.imagekit.io/x/a.jpg'), TG[-1]
    assert 'Savatingizda tovar qoldi' in p['caption'] and 'iPhone 13 — $450' in p['caption'] and '+ 1 ta tovar' in p['caption'], p
    tug = p['reply_markup']['inline_keyboard'][0][0]
    assert tug['text'] == '🛒 Savatga qaytish' and tug['web_app']['url'].endswith('?p=cart'), tug
    assert bot._savat_ish(T0 + S[0] + 120) == 0           # qayta — yo'q
    assert bot._savat_ish(T0 + S[1] + 1) == 1             # 1 kun
    assert bot._savat_ish(T0 + S[2] + 1) == 1             # 3 kun
    assert bot._savat_ish(T0 + 10 * 86400) == 0 and len(yuborilgan(9001)) == 3   # hammasi — to'xtadi

    # 3) tunda (22:00–09:00) — yo'q; ertalab 09:00 dan keyin ketadi; ikkinchisi darrov emas
    TG.clear()
    bot._savat_yoz({'id': 9002, 'ism': 'B'}, ['502'], 'ru', T0 + 11 * 3600)      # 21:00 da savat
    assert bot._savat_ish(T0 + 13 * 3600) == 0 and not TG                         # 23:00 — tun
    assert bot._kk_vaqt(T0 + 22 * 3600 + 1800)[-5:] == '08:30' and bot._savat_ish(T0 + 22 * 3600 + 1800) == 0
    assert bot._savat_ish(T0 + 23 * 3600 + 60) == 1                              # 09:01
    p = yuborilgan(9002)[-1]
    assert TG[-1][0] == 'sendMessage' and 'В вашей корзине остался товар' in p['text'] and 'Вернуться в корзину' in str(p['reply_markup'])
    bot._SAVAT['9002']['esl_ts'] = T0 + 11 * 3600 + S[1] - 6 * 3600              # 1-si kech (6 soat oldin) ketgan bo'lsa
    assert bot._savat_ish(T0 + 11 * 3600 + S[1] + 60) == 0                        # 2-si darrov emas (oraliq ≥ 12 soat)
    assert bot._savat_oraliq(0) == 600 and bot._savat_oraliq(1) == (S[1] - S[0]) // 2 and bot._savat_oraliq(2) == 12 * 3600

    # 4) buyurtma berdi → o'chadi, xabar yo'q
    TG.clear()
    bot._savat_yoz({'id': 9003, 'ism': 'C'}, ['501'], 'uz', T0)
    bot._MIJOZ['9003']['buyurtma'].append({'order': 'AB12CD', 'ts': T0 + 600})
    bot._savat_ish(T0 + S[0] + 1)
    assert '9003' not in bot._SAVAT and not yuborilgan(9003)

    # 5) savat bo'shatildi → o'chadi
    r = await bot.savat_holat_endpoint(So({'initData': 'i2', 'nums': []}))
    assert r.status == 200 and '9002' not in bot._SAVAT

    # 6) botni bloklagan / /start bosmagan (403) → to'xtaydi, qayta urinmaydi
    JAVOB[9004] = 'bloklagan'
    bot._savat_yoz({'id': 9004, 'ism': 'D'}, ['501'], 'uz', T0)
    bot._savat_ish(T0 + S[0] + 1)
    assert bot._SAVAT['9004']['blok'] == 'bloklagan'
    n = len(TG)
    assert bot._savat_ish(T0 + S[2] + 1) == 0 and len(TG) == n

    # 7) sotilgan tovar eslatmada yo'q; hammasi sotilgan → to'xtaydi, xabar yo'q
    TG.clear()
    bot._savat_yoz({'id': 9005, 'ism': 'E'}, ['503', '502'], 'uz', T0)
    bot._savat_yoz({'id': 9006, 'ism': 'F'}, ['503'], 'uz', T0)
    assert bot._savat_ish(T0 + S[0] + 1) == 1
    p = yuborilgan(9005)[-1]
    assert 'Redmi Note — $120' in p['text'] and 'Sotilgan' not in p['text'] and '+ ' not in p['text'], p
    assert bot._SAVAT['9006']['blok'] == 'sotildi' and not yuborilgan(9006)

    # 8) Owner'ga hech qachon savat xabari ketmaydi; fayl saqlanadi
    assert all(p.get('chat_id') != bot.ADMIN_ID for u, p in TG)
    bot._SAVAT.clear()
    bot._savat_yukla()
    assert '9005' in bot._SAVAT and bot._SAVAT['9005']['n'] == 1
    # eski 3184 (24 soat, Apps Script) — yangisi yoqiq bo'lsa darrov chiqadi (ikki xabar yo'q); yangisi o'chiq bo'lsa — kutadi
    assert bot.SAVAT_ESLATMA_S
    await asyncio.wait_for(bot.savat_eslatma_loop(), 1)
    eski = bot.SAVAT_ESLATMA_S
    bot.SAVAT_ESLATMA_S = []
    try:
        await asyncio.wait_for(bot.savat_loop(), 1)   # o'chiq — darrov chiqadi
        try:
            await asyncio.wait_for(bot.savat_eslatma_loop(), 0.3)
            assert False, '3184 ishlashi kerak edi'
        except asyncio.TimeoutError:
            pass
    finally:
        bot.SAVAT_ESLATMA_S = eski
    print('OK')


asyncio.run(sinov())
