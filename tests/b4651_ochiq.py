"""4651: ochiq buyurtmalar ro'yxati — har 3 kunda adminga; 📦 → yopildi + Store/Ombor sotuvi; ❌ → tasdiq → bekor. Mijozga hech narsa.
Jonli yozuv yo'q (Telegram, Sheets, fayl — soxta). python tests/b4651_ochiq.py → «OK»"""
import asyncio
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402

tg, xabar, sotuv, sinx = [], [], [], []
bot._kk_tg = lambda usul, p, **k: (tg.append((usul, p)) or ('yuborildi', {'ok': True}))
bot.send_msg = lambda chat, t, *a, **k: xabar.append((chat, t))
bot._kk_sheet = lambda action, **k: ({'ok': True, 'rows': [{'raqam': '285', 'nomi': 'Anker', 'sana': '2026-11-20', 'narx': 40,
                                                               'qayerda': "qo'lda"}]} if action == 'omborXaridorsiz' else None)
bot._mijoz_saqlash = lambda: None
bot._mijoz_sync_belgila = lambda *k: sinx.append(k)
bot._sotuv_sheet_yoz = lambda uid, b: sotuv.append((uid, b.get('order'), b.get('holat'))) or True
bot._fonda = lambda fn, *a: None
bot._bron_saqlash = lambda: None
bot._buyurtma_mijozga = lambda *a: (_ for _ in ()).throw(AssertionError('mijozga xabar ketmasin'))
bot.OCHIQ_FAYL = os.path.join(tempfile.mkdtemp(), 'ochiq.json')

H = 1795000000 - 1795000000 % 86400 + 7 * 3600   # Toshkent 12:00
while (bot._ochiq_kun(H) + 3) % 7 != 0:   # 4845: dushanba
    H += 86400
D = 86400
bot._MIJOZ.clear()
bot._MIJOZ.update({
    '111': {'tels': {}, 'buyurtma': [
        {'order': 'S3CZVC', 'holat': 'kutilmoqda', 'ts': H - 40 * D, 'tovar': [{'num': '285', 'soni': 1, 'narx': 120}], 'ism': 'Ali'},
        {'order': 'SV7R3L', 'holat': 'yolda', 'ts': H - 5 * D, 'tovar': [{'num': '300', 'soni': 1, 'narx': 80}]},
        {'order': 'SYANGI', 'holat': 'kutilmoqda', 'ts': H - 1 * D, 'tovar': [{'num': '301', 'soni': 1, 'narx': 10}]},
        {'order': 'SYOPIQ', 'holat': 'yopildi', 'ts': H - 30 * D, 'tovar': [{'num': '302', 'soni': 1, 'narx': 10}]},
        {'order': 'SSINOV', 'holat': 'kutilmoqda', 'ts': H - 30 * D, 'sinov': True, 'tovar': []}]},
    str(bot.ADMIN_ID): {'tels': {}, 'buyurtma': [{'order': 'SADMIN', 'holat': 'kutilmoqda', 'ts': H - 30 * D, 'tovar': []}]},
})
bot._BRON.clear()
bot._BRON['300'] = {'order': 'SV7R3L', 'uid': 111}


async def sinov():
    r = bot._ochiq_royxat(H)
    assert [b['order'] for _, _, b in r] == ['S3CZVC', 'SV7R3L'], r          # 3+ kun, eski tepada; yopiq / sinov / admin yo'q
    # vaqt: ro'yxat kuni emas / 10:00 dan oldin — yo'q; bugun bir marta
    assert not bot._ochiq_eslatma_ish(H + D) and not bot._ochiq_eslatma_ish(H - 3 * 3600) and not tg
    assert bot._ochiq_eslatma_ish(H) and len(tg) == 1
    assert not bot._ochiq_eslatma_ish(H + 3600) and len(tg) == 1                # shu kun ikkinchi marta — yo'q
    assert not bot._ochiq_eslatma_ish(H + 2 * D) and len(tg) == 1               # 4845: chorshanba — yo'q
    usul, p = tg[0]
    assert usul == 'sendMessage' and p['chat_id'] == bot.ADMIN_ID
    # 4687: bitta qisqa xabar — son (yangisi bilan) + saytdagi ro'yxat; batafsil matn va tugmalar — _ochiq_matn_klava
    assert p['text'] == '📋 Ochiq buyurtmalar: 3 ta', p
    och = p['reply_markup']['inline_keyboard']
    assert len(och) == 1 and och[0][0]['web_app']['url'] == bot.SAYT_URL + '?p=buyurtma', och
    t, klava = bot._ochiq_matn_klava(r, bot._ochiq_xaridorsiz())
    assert t.index('🔴 №S3CZVC') < t.index('№SV7R3L') and '🔴 №SV7R3L' not in t and 'Xaridor yozilmagan — 1' in t, t
    kl = klava['inline_keyboard']
    assert [x['callback_data'] for x in kl[0]] == ['bo:y:111:S3CZVC', 'bo:b:111:S3CZVC'], kl
    msg = {'message_id': 5, 'reply_markup': klava}
    # 📦 → yopildi, Store/Ombor sotuvi, qator olib tashlanadi
    await bot.ochiq_tugma(bot.ADMIN_ID, msg, 'bo:y:111:S3CZVC')
    b = bot._MIJOZ['111']['buyurtma'][0]
    assert b['holat'] == 'yopildi' and sotuv == [(111, 'S3CZVC', 'yopildi')], (b, sotuv)
    ed = tg[-1][1]['reply_markup']['inline_keyboard']
    assert len(ed) == 1 and ed[0][0]['callback_data'] == 'bo:y:111:SV7R3L', ed
    # ❌ → avval tasdiq, ↩ — qaytadi, holat o'zgarmaydi
    msg['reply_markup'] = tg[-1][1]['reply_markup']
    await bot.ochiq_tugma(bot.ADMIN_ID, msg, 'bo:b:111:SV7R3L')
    assert bot._MIJOZ['111']['buyurtma'][1]['holat'] == 'yolda'
    assert tg[-1][1]['reply_markup']['inline_keyboard'][0][0]['callback_data'] == 'bo:bh:111:SV7R3L'
    await bot.ochiq_tugma(bot.ADMIN_ID, msg, 'bo:bh:111:SV7R3L')
    b = bot._MIJOZ['111']['buyurtma'][1]
    assert b['holat'] == 'bekor' and '300' not in bot._BRON and ('b', 111, 'SV7R3L') in sinx, (b, sinx)
    assert tg[-1][1]['reply_markup']['inline_keyboard'] == []
    # qayta bosish — o'zgarmaydi
    await bot.ochiq_tugma(bot.ADMIN_ID, msg, 'bo:y:111:SV7R3L')
    assert bot._MIJOZ['111']['buyurtma'][1]['holat'] == 'bekor' and len(sotuv) == 1
    assert [b['order'] for _, _, b in bot._ochiq_royxat(H)] == []
    await asyncio.sleep(0.05)


asyncio.run(sinov())
# 5518: Boss matni — oddiy matn, HTML yo'q; avtomatik sikl ishga tushmaydi
j = bot._ochiq_boss_matn()
assert j['ok'] and j['soni'] >= 1 and 'Ochiq buyurtmalar' in j['matn'] and '<b>' not in j['matn'], j
assert 'asyncio.create_task(ochiq_eslatma_loop())' not in open(bot.__file__, encoding='utf-8').read()
assert asyncio.run(bot._ochiq_boss_yop('XXXX', 'yopildi')) == {'ok': False, 'xato': 'topilmadi'}
assert not asyncio.run(bot._ochiq_boss_yop('S3CZVC', 'nimadir'))['ok']
print('OK')
