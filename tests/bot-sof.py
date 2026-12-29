# -*- coding: utf-8 -*-
"""tests/bot-sof.py — botning SOF funksiyalarini ishga tushirmasdan sinaydi.

Ishga tushirish:  python tests/bot-sof.py   (yoki `node tekshir.js` ichida o'zi)

Nega kerak:
  * elon_status  — bot kanalga nima yozishini hal qiladi. Sayt bilan AYNAN bir
    xil bo'lishi shart (sayt: sayt/js/02-yordamchi.js elonStatus). Farq qilsa
    sotilgan telefon kanalda narxi bilan chiqadi (REJA B5).
  * _parse_end_time — konkurs qachon tugashini hisoblaydi. QOIDALAR T1: server
    UTC, hisob Toshkent (+05:00). Bir marta sindirilgan: 'Z' bilan tugagan vaqt
    ALLAQACHON UTC, qayta -5 qilinmaydi.

QOIDALAR T3: sinovda qat'iy SANA yozilmaydi (bu kompyuter Pacific, hisob
Toshkent — 12 soat farq). Sana joriy vaqtdan olinadi, SOAT esa qotirilgan.

Chiqish: har sinov uchun bitta qator — «✓ nom» yoki «✗ nom — sabab».
"""
import sys
import os
import calendar
import json
from datetime import datetime, timedelta, timezone

# 🔴 Windows konsoli cp1252 — '✓', '✗', '—' va o'zbekcha belgilar chiqmaydi
# (UnicodeEncodeError bilan yiqiladi). Shuning uchun chiqishni UTF-8 ga o'tkazamiz.
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

ILDIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# BUGUN3081: bot.py — JONLI kod (GitHub Kraken · main), tekshir.js uni BOT_PAPKA ga yuklab beradi. Lokal Kraken_bot/ — eski nusxa.
BOT_PAPKA = os.path.abspath(os.environ.get('BOT_PAPKA') or os.path.join(ILDIZ, 'Kraken_bot'))
sys.path.insert(0, BOT_PAPKA)

try:
    import bot
except Exception as e:                                    # pragma: no cover
    print('  ✗ bot.py import qilinmadi — %s' % e)
    sys.exit(1)
# Bayroq ortidagi oqimlar (sukut o'chiq) shu yerda sinaladi: OLX_ALBOM (6209), RASM_ELON (4881)
bot.OLX_ALBOM = True
bot.RASM_ELON = True

_ASL_RICH = (bot.send_rich, bot.edit_rich)        # haqiqiylari (kanal sinovlari almashtirib qo'yadi)
xato = 0


def sinov(nom, fn):
    global xato
    try:
        fn()
        print('  ✓ ' + nom)
    except Exception as e:
        xato += 1
        print('  ✗ %s — %s' % (nom, e))


def teng(bor, kutilgan, izoh=''):
    if bor != kutilgan:
        raise AssertionError('%s kutilgan %r, keldi %r' % (izoh, kutilgan, bor))


# ═══ 1. elon_status — sayt bilan bir xil qoida ═══
def _status_ustuni():
    teng(bot.elon_status({'status': 'sold', 'price': 500, 'specId': 'm1'}), 'sold')
    teng(bot.elon_status({'status': 'DELETED', 'price': 500, 'specId': 'm1'}), 'deleted', 'katta harf')
    teng(bot.elon_status({'status': '  active ', 'price': 0}), 'active', "bo'shliqlar")


def _narx_nol():
    teng(bot.elon_status({'price': 0, 'specId': 'm1'}), 'sold')
    teng(bot.elon_status({'price': '0', 'specId': 'm1'}), 'sold', 'matn "0"')


def _chala():
    teng(bot.elon_status({'price': 500}), 'waited')
    teng(bot.elon_status({'price': 500, 'specId': '   '}), 'waited', "faqat bo'shliq")


def _oddiy():
    teng(bot.elon_status({'price': 500, 'specId': 'm1'}), 'active')
    teng(bot.elon_status(None), 'active', 'None')
    teng(bot.elon_status({'price': 'salom', 'specId': 'm1'}), 'active', "narx son emas")


sinov("elon_status: status ustuni bo'lsa — o'sha ishlatiladi", _status_ustuni)
sinov("elon_status: status bo'sh — narx 0 bo'lsa sotilgan", _narx_nol)
sinov("elon_status: status bo'sh, specId yo'q — chala (waited)", _chala)
sinov("elon_status: oddiy e'lon — active", _oddiy)


# ═══ 2. _parse_end_time — UTC / Toshkent tuzog'i (QOIDALAR T1) ═══
# Sana joriy kundan, SOAT qat'iy 16:10 — sinov sutkasiga ikki marta qizarmasin.
_bugun = datetime.now(timezone.utc).date()
_ISO_Z = '%sT16:10:00.000Z' % _bugun.isoformat()
_NAIVE = '%s 16:10:00' % _bugun.isoformat()


def _z_bilan():
    """'Z' bilan tugasa — ALLAQACHON UTC, qayta -5 qilinmaydi."""
    kutilgan = calendar.timegm(datetime(_bugun.year, _bugun.month, _bugun.day, 16, 10, 0).timetuple())
    teng(bot._parse_end_time(_ISO_Z), kutilgan, "'Z' li vaqt")


def _z_siz():
    """Z'siz — Toshkent (UTC+5) deb qabul qilinadi, -5 soat."""
    tosh = datetime(_bugun.year, _bugun.month, _bugun.day, 16, 10, 0)
    kutilgan = calendar.timegm((tosh - timedelta(hours=5)).timetuple())
    teng(bot._parse_end_time(_NAIVE), kutilgan, "Z'siz vaqt")


def _farq_besh_soat():
    """Ikki format orasidagi farq AYNAN 5 soat bo'lishi shart."""
    teng(bot._parse_end_time(_ISO_Z) - bot._parse_end_time(_NAIVE), 5 * 3600, 'farq')


def _bosh():
    teng(bot._parse_end_time(''), None)
    teng(bot._parse_end_time(None), None, 'None')


sinov("_parse_end_time: 'Z' li vaqt UTC deb olinadi (qayta -5 QILINMAYDI)", _z_bilan)
sinov("_parse_end_time: Z'siz vaqt Toshkent deb olinadi (-5 soat)", _z_siz)
sinov('_parse_end_time: ikki format farqi aynan 5 soat', _farq_besh_soat)
sinov("_parse_end_time: bo'sh qiymat — None", _bosh)


# ═══ 3. build_stat_text — F1 hisobot matni ═══
_NAMUNA = {
    'ok': True, 'days': 1, 'yangiMijoz': 3, 'kirish': 41, 'unikalMijoz': 17,
    'korish': 88, 'savat': 5, 'aloqa': 2, 'ulashish': 1,
    'topElon': [{'nom': '№226 Google Pixel 10 Pro', 'soni': 12}],
    'topQidiruv': [{'nom': 'pixel 10', 'soni': 7}],
    'jamiMijoz': 221, 'faolElon': 60, 'sotilgan': 30, 'chala': 2, 'yangiElon': 4,
}


def _matn_toliq():
    t = bot.build_stat_text(_NAMUNA)
    for kutilgan in ['Oxirgi 24 soat', '41', '17', '88', 'Pixel 10 Pro', 'pixel 10', '221']:
        if kutilgan not in t:
            raise AssertionError('matnda yo\'q: %r' % kutilgan)


def _matn_kun():
    teng('Oxirgi 7 kun' in bot.build_stat_text(dict(_NAMUNA, days=7)), True, '7 kun')


def _matn_bosh():
    """Ma'lumot bo'lmasa ham yiqilmasin — bot admin'ga bo'sh hisobot yuborsin."""
    t = bot.build_stat_text({'ok': True, 'days': 1})
    teng('Oxirgi 24 soat' in t, True, 'sarlavha')
    teng('🔥' in t, False, "bo'sh ro'yxat bo'lim ochmasin")


def _matn_html_xavfsiz():
    """Qidiruv so'rovini mijoz yozadi — '<' bo'lsa Telegram xabarni RAD ETADI (E5)."""
    t = bot.build_stat_text(dict(_NAMUNA, topQidiruv=[{'nom': '<b>hack</b>', 'soni': 1}]))
    teng('&lt;b&gt;hack&lt;/b&gt;' in t, True, 'escape')


sinov('build_stat_text: hamma son va ro\'yxat matnga tushadi', _matn_toliq)
sinov('build_stat_text: kun soni sarlavhada ko\'rinadi', _matn_kun)
sinov("build_stat_text: bo'sh ma'lumotda ham yiqilmaydi", _matn_bosh)
sinov('build_stat_text: mijoz yozgan qidiruv HTML sifatida yopiladi', _matn_html_xavfsiz)


# ═══ 5. Sinov e'loni ═══
_ELON = {
    'num': 200, 'nameUz': 'Google Pixel 8 Pro', 'storage': '128GB',
    'color': 'Obsidian Black (Qora)', 'price': '465.0', 'condition': 'used',
    'cycle': '', 'status': 'active', 'specId': 'm1',
    'images': '["https://ik.imagekit.io/ekayxctnc/kraken/a.jpg"]',
}


# ═══ 4. G10.3 — e'lon xotirasi (ulashish Sheets'ga bormasdan) ═══
# Sheets va Telegram O'RNIGA soxta funksiyalar: qancha marta chaqirilgani sanaladi.
class _Hisob:
    def __init__(self):
        self.products = 0
        self.fetch = 0
        self.tg = []


def _xotira_muhiti(listings, models):
    h = _Hisob()

    def soxta_products():
        h.products += 1
        return listings, models

    def soxta_fetch(num):
        h.fetch += 1
        for it in listings:
            if str(it.get('num')) == str(num):
                return it, {m['id']: m for m in models}
        return None, {}

    class _Javob:
        def __init__(self, d): self._d = d
        def json(self): return self._d

    def soxta_post(url, json=None, timeout=0):
        h.tg.append(json)
        return _Javob({'ok': True, 'result': {'id': 'prep_1'}})

    bot.get_products = soxta_products
    bot.fetch_elon_by_num = soxta_fetch
    bot.req.post = soxta_post
    bot.rasm_navbatga = lambda urls, ishga=True: bot._RASM_FID.update({u: 'fid' for u in urls})   # rasm «yuklandi»
    bot._RASM_FID.clear()
    bot._ELON_CACHE.update({'by_num': {}, 'models': {}, 'time': 0.0, 'last_try': 0.0})
    return h


_MODELS = [{'id': 'p10p', 'nameUz': 'Google Pixel 10 Pro'}]
# G12: e'lon nomi = model nomi (jonli ma'lumotdagidek; e'lonning o'z nomi ustun — elon_nomi)
_L1 = dict(_ELON, num=201, specId='p10p', price=700, nameUz='Google Pixel 10 Pro')
_L2 = dict(_ELON, num=202, specId='p10p', price=800, nameUz='Google Pixel 10 Pro')


_ASL_NAVBAT = bot.rasm_navbatga


def _ulash_html(h):
    r = h.tg[-1]['result']
    teng(r['type'], 'article', 'rich post')
    return r['input_message_content']['rich_message']['html']


def _ulash_faqat_rich():
    """Owner #4618: eski karta («Ko'rish / Открыть») hech qaysi holatda chiqmaydi."""
    h = _xotira_muhiti([_L1], _MODELS)
    bot.elon_cache_load()
    teng(bot.save_prepared_share(1, '201')[0], 'prep_1', "rasmi yuklanmagan e'lon — yuklab, rich")
    teng("Ko'rish / Открыть" in str(h.tg), False, "eski tugma yo'q")
    n = len(h.tg)
    teng(bot.save_prepared_share(1, '201', True)[0], None, 'eski bot — havola')
    bot._RASM_FID.clear()
    bot.rasm_navbatga = lambda urls, ishga=True: None
    teng(bot.save_prepared_share(1, '201'), (None, 'rasmsiz'), 'yuklanmadi — havola')
    teng(len(h.tg), n, "xabar yasalmadi")


sinov("ulashish: faqat kanal rich posti, eski karta yo'q", _ulash_faqat_rich)


def _xotira_yuklanadi_va_share_sheetsga_bormaydi():
    h = _xotira_muhiti([_L1, _L2], _MODELS)
    teng(bot.elon_cache_load(), True, 'yuklash')
    teng(h.products, 1, 'bir marta')
    mid, sabab = bot.save_prepared_share(1, '201')
    teng(mid, 'prep_1', 'id')
    teng(h.fetch, 0, 'Sheets getElon CHAQIRILMADI')
    teng('700$' in _ulash_html(h), True, 'narx xotiradan')
    teng('Google Pixel 10 Pro' in _ulash_html(h), True, 'model nomi xotiradan')


def _xotirada_yoq_elon_sheetsdan_olinadi():
    h = _xotira_muhiti([_L1], _MODELS)
    bot.elon_cache_load()
    mid, _ = bot.save_prepared_share(1, '999')
    teng(mid, None, 'topilmadi')
    teng(h.fetch, 1, 'bir marta Sheets')
    # yangi e'lon keyin Sheets'da paydo bo'ldi (sayt xabari yetib kelmagan holat)
    h2 = _xotira_muhiti([_L1, dict(_L2, num=999)], _MODELS)
    bot._ELON_CACHE['by_num'] = {'201': _L1}; bot._ELON_CACHE['models'] = {'p10p': _MODELS[0]}; bot._ELON_CACHE['time'] = 1.0
    mid, _ = bot.save_prepared_share(1, '999')
    teng(mid, 'prep_1', 'Sheets\'dan olindi')
    teng(h2.fetch, 1, 'bir marta')
    teng('999' in bot._ELON_CACHE['by_num'], True, 'xotiraga qo\'shildi')
    mid, _ = bot.save_prepared_share(1, '999')
    teng(h2.fetch, 1, 'ikkinchi ulashish xotiradan')


def _admin_saqlashi_xotirani_yangilaydi():
    h = _xotira_muhiti([_L1], _MODELS)
    bot.elon_cache_load()
    # sayt payload'i: price/cycle MATN, images JSON matn — aynan elonPayload shakli
    bot.elon_cache_put({'num': 201, 'specId': 'p10p', 'nameUz': 'Google Pixel 10 Pro', 'price': '650',
                        'oldPrice': '700', 'color': 'Qora', 'colorRu': '', 'storage': '256GB',
                        'condition': 'new', 'cycle': '', 'status': 'active',
                        'images': '["https://ik.imagekit.io/x/a.jpg"]'})
    bot.save_prepared_share(1, '201')
    teng('650$' in _ulash_html(h), True, 'yangi narx')
    teng('256GB' in _ulash_html(h), True, 'yangi xotira')
    teng(h.fetch, 0, 'Sheets\'ga borilmadi')


def _ochirilgan_yoki_sotilgan_xotiradan_ham_togri():
    """🔴 Eng xavfli joy: admin o'chirgan e'lon xotirada 'active' qolib ulashilmasin."""
    h = _xotira_muhiti([_L1], _MODELS)
    bot.elon_cache_load()
    bot.elon_cache_put(dict(_L1, status='deleted'))
    mid, sabab = bot.save_prepared_share(1, '201')
    teng((mid, sabab), (None, 'yopiq'), 'o\'chirilgan')
    bot.elon_cache_put(dict(_L1, status='sold'))
    bot.save_prepared_share(1, '201')
    teng('SOTILDI' in _ulash_html(h), True, 'sotilgan')


def _yuklanmagan_xotira_sheetsga_tushadi():
    """Ishga tushganda Sheets javob bermagan bo'lsa — ulashish baribir ishlaydi (eski yo'l)."""
    h = _xotira_muhiti([_L1], _MODELS)
    bot.get_products = lambda: (None, None)      # Sheets yotibdi
    mid, _ = bot.save_prepared_share(1, '201')
    teng(mid, 'prep_1', 'ulashildi')
    teng(h.fetch, 1, 'getElon bilan')
    teng(bot._ELON_CACHE['time'], 0.0, 'xotira hali yuklanmagan deb qoladi')


# ═══ 5. G11.0 — build_rich_html (kanal posti uchun Rich HTML) ═══
_RICH_MODELS = {'p10p': {'id': 'p10p', 'nameUz': 'Google Pixel 10 Pro',
                         'specUz': '• Ekran: 6.3 dyum\n• Batareya: 4870 mAh', 'specRu': '• Экран: 6.3'}}
_RICH_ELON = dict(_ELON, num=248, specId='p10p', nameUz='Google Pixel 10 Pro', price=1350, oldPrice=1400, storage='512GB',
                  color='Obsidian Black (Qora)', condition='openbox', cycle=5,
                  images='["https://ik.imagekit.io/x/a.jpg","https://ik.imagekit.io/x/b.jpg"]')


def _rich_slideshow():
    """v6: faqat slideshow. v8 (2026-09-18): «N ta rasm — suring» izohi YO'Q. 3189 (A60): Admin / Kanal tugmalari yo'q."""
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS)
    teng('<tg-slideshow><img src="https://ik.imagekit.io/x/a.jpg"/><img src="https://ik.imagekit.io/x/b.jpg"/></tg-slideshow>' in h, True, 'slideshow, izohsiz')
    teng('<figcaption>' in h, False, "«suring» izohi yo'q")
    teng('<tg-collage>' in h, False, "collage yo'q")
    teng('🪐 Kanal' in h or '✉️ Admin' in h, False, "A60: Admin va Kanal tugmalari yo'q")


YANGI_6519 = hasattr(bot, 'guruh_bolimlari')   # 6519: nom → narx → holati → xarakteristika → ranglar (merge'gacha — eski tartib)


def _rich_tartib():
    """v9 tartib: rasm → sarlavha (bo'shliqsiz, B21) → spec (bitta jadval) → holati → narx → aloqa → tugmalar.
    3191.1: bo'sh paragraf yo'q — bloklar orasida faqat Telegram'ning o'z paragraf oralig'i (Owner namunasi)."""
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS)
    BOSH = '<p> </p>'
    i = lambda x: h.index(x)
    teng(i('<tg-slideshow>') < i('Google Pixel 10 Pro (512GB) Obsidian Black</b>') < (i('Narxi') if YANGI_6519 else i('<details>')) < i('Holati:') < (i('<details>') if YANGI_6519 else i('Narxi')) < i('<tg-button-row>'), True, 'tartib')
    teng(h.count(BOSH), 0, "3191.1: bo'sh paragraf yo'q (namunadek yarim qatorcha oraliq)")
    teng(h[i('</tg-slideshow>') + len('</tg-slideshow>'):].startswith('<p><b>'), True, "B21: rasm tagida bo'sh joy YO'Q — darrov sarlavha")
    teng(h[i('<details>') - len(BOSH):i('<details>')] == BOSH, False, "spec TEPASIDA bo'sh joy YO'Q (juda katta edi)")
    teng(h[i('Holati:'):i('Состояние:')].count('</p>'), 0, "3191: holat ikki tilda YOPISHIQ (bitta paragraf)")
    # 3200: sukut — 6 (narx bullet bilan, divider va quote yo'q)
    if YANGI_6519:
        teng(h[i('</b><br/>#'):i('Narxi')].count('</p><ul><li>'), 1, '6519: nom, keyin darrov narx bullet')
        teng(h[i('Narxi'):i('Holati:')].count('</li></ul><p>'), 1, '6519: narx, keyin darrov holat')
        teng(h[i('Состояние:'):i('<details>')].count('<p>'), 0, "6519: holat va xarakteristika orasida bo'sh paragraf yo'q")
    else:
        teng(h[i('Holati:'):i('Narxi')].count('</p><ul><li>'), 1, "3200: holat, keyin darrov narx bullet — orada bo'sh paragraf yo'q")
        teng(h[i('Narxi'):i('📞')].count('</li></ul><p>'), 1, "3200: narx bullet, keyin darrov aloqa — orada bo'sh paragraf yo'q")
        teng(h[i('</details>'):i('Holati:')].count('<p>'), 1, "3191.1: spec va holat orasida faqat paragraf oralig'i")
    teng(h[i('📞'):i('📩')].count('</p>'), 0, "3191: raqam va admin YOPISHIQ (bitta paragraf)")
    teng('<h3>' in h, False, 'sarlavha teg emas (serif shrift yoqmadi)')
    teng('🇺🇿' in h or '🇷🇺' in h, False, "ichki sarlavha yo'q")
    teng(h.count('<table bordered compact>'), 1, 'v7: uz+ru BITTA jadval (chiziq bir xil joyda)')
    teng('<hr/>' in h[i('<details>'):i('</details>')], False, "v7: jadvallar orasida chiziq yo'q")
    teng(h.count('<hr/>') + h.count('<aside>'), 0, "3200: divider ham, pull quote ham yo'q")
    teng(i('<td><b>Ekran</b></td><td>6.3 dyum</td>') < i('<td><b>Экран</b></td><td>6.3</td>'), True, 'uz qatorlar, keyin ru qatorlar')
    ora = h[i('<td><b>Ekran</b></td>'):i('<td><b>Экран</b></td>')]
    teng(ora.count('<tr><td colspan="2">\u00a0</td></tr>'), 1, "v8: uz va ru orasida bitta bo'sh qator")
    faqat_uz = bot.build_rich_html(_RICH_ELON, {'p10p': dict(_RICH_MODELS['p10p'], specRu='')})
    teng('\u00a0</td>' in faqat_uz, False, "faqat uz bo'lsa bo'sh qator yo'q")
    teng('#phone #248' in h, True, 'teg')
    teng(h[h.index('Narxi') - 300:h.index('Narxi')].rsplit('<li>', 1)[-1].startswith('<b><tg-emoji') and 'Narxi / Цена: <s>1400$</s> 1350$</b></li></ul><p>' in h,
         True, '3200: narx bullet (premium emoji bilan), eski narx chizilgan; 3247: butun qator qalin')
    teng('<tg-emoji emoji-id="5330169502279690330">📱</tg-emoji>' in h, True, 'premium=True — teg bor')
    teng('startapp=elon_248">🛒 Sotib olish</tg-button>' in h and 'align=' not in h, True, "A60: «Sotib olish» — shu e'lon")
    teng('startapp=bosh">🌐 Saytimiz</tg-button>' in h, True, "A60 / 4863: «🌐 Saytimiz» — bosh sahifa")
    teng(i('Narxi') < i('📞') < i('<tg-button-row>'), True, 'A60: aloqa matn oxirida, tugmalardan oldin')
    teng('@%s' % bot.ADMIN_USERNAME in h and 'href="tel:+998' in h, True, 'A60: admin telefoni va @')


def _a60_shablon():
    """3189 (A60) / 3191: post oxiri — ikkala kanal tugmada, matnda yo'q (4816: tanlanmagan shablon 1 / 3 olib tashlangan)."""
    MOB, YAN = '📱 Nuqta tech Mobile', '💡 Nuqta tech • Yangiliklar'
    aloqa, tug = bot.post_oxiri('elon_7', 'mobile')
    teng([n for n in (MOB, YAN) if n in aloqa], [], "matnda kanal yo'q")
    teng([n for n in (MOB, YAN) if '>%s</tg-button>' % n in tug], [MOB, YAN], 'ikkala kanal tugmada')
    teng(tug.count('<tg-button '), 4, 'tugmalar soni — 4')
    teng(aloqa.startswith('<p>📞 <a href="tel:') and '<br/>📩 @%s' % bot.ADMIN_USERNAME in aloqa, True, 'aloqa — 📞 va 📩 yopishiq')
    teng('t.me/nuqta_tech"' in tug, True, 'Yangiliklar — @nuqta_tech')
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS)
    teng(MOB + '</tg-button>' in h and YAN + '</tg-button>' in h, True, "build_rich_html post oxirini qo'shadi")


def _a61_ommaviy():
    """3189 (A61): /ommaviy — faqat smartfon, ikki yarim (eskisi birinchi); juft guruhdan g'ilof chiqmaydi."""
    _kanal_muhit()
    by = bot._ELON_CACHE['by_num']
    try:
        teng(bot.kanal_navbat(), [{'num': 302, 'tur': 'phone'}], "aksessuar (303) ommaviyga kirmaydi")
        teng([x['num'] for x in bot.kanal_navbat('tomchi')], [302, 303], 'tomchi — hamma tur')
        for n in (305, 306, 307):
            by[str(n)] = {'num': n, 'specId': 'p10', 'price': 400, 'status': 'active', 'images': '[]'}
        # faol telefonlar 301 302 305 306 307 → chegara 305 (toq — 1-yarim bittaga ko'p); 301 kanalda bo'lsa ham sanaladi
        teng([x['num'] for x in bot.kanal_navbat(yarim=1)], [302, 305], '1-yarim — eskilari')
        teng([x['num'] for x in bot.kanal_navbat(yarim=2)], [306, 307], '2-yarim — yangilari')
        # juft guruh: 307 telefon + 303 aksessuar — ommaviyda telefon o'zi, aksessuar yo'q
        by['307']['guruh'] = by['303']['guruh'] = 'g1'
        bot._ELON_CACHE['guruhlar'] = {'g1': {'id': 'g1', 'azolar': [307, 303]}}
        teng([x['num'] for x in bot.kanal_navbat()], [302, 305, 306, 307], "juft guruhdan faqat telefon")
        teng(any(x.get('gid') for x in bot.kanal_navbat()), False, 'guruh posti ommaviyda emas')
    finally:
        bot._ELON_CACHE['guruhlar'] = {}
        _kanal_tozala()


def _a62_guruh_post():
    """3189 (A62): guruh posti to'liq — holati, narx, aloqa; juft (telefon + aksessuar) — har qatorda nom + narx.
    6519 ko'rinishi — tests/b6519-bot.py."""
    if YANGI_6519:
        return
    _kanal_muhit()
    by, m = bot._ELON_CACHE['by_num'], bot._ELON_CACHE['models']
    try:
        a = dict(by['302'], color='Obsidian (Qora)', condition='new')
        b = dict(by['302'], num=308, color='Porcelain (Oq)', condition='new')
        # 3435: rang bloki ko'rinishi — jonli bot.py da bo'lsa (PR merge'dan keyin); bu yerda 3413 ko'rinishi tekshiriladi
        yangi = 'rang_rasm' in __import__('inspect').signature(bot.guruh_post_qur).parameters
        eski = {'rang_rasm': False} if yangi else {}
        h = bot.guruh_post_qur({'nomUz': 'Pixel 9 Pro'}, [a, b], m, **eski)
        teng(h.count('Holati:'), 1, 'holati bir xil — bitta qator')
        teng('<p><b>500$</b></p>' in h and 'Ranglari / Цвета:' in h, True, 'narx va ranglar')
        # 3413: rang guruhi — «Sotib olish» saytda guruhni ochadi (startapp=guruh_<raqam>), rang qatorida havola yo'q
        teng('📞' in h and 'startapp=guruh_302">🛒 Sotib olish' in h, True, "aloqa va «Sotib olish»")
        teng("Saytda ko'rish" in h, False, "eski tugma yo'q")
        j = bot.guruh_post_qur({'nomUz': 'Pixel 9 Pro + zaryad'}, [a, dict(by['303'], condition='new')], m)
        teng('Tanlang / Выберите:' in j and '$ dan' not in j, True, "juft — «Tanlang», «…$ dan» yo'q")
        teng('Google Pixel 9 Pro</a> — 500$' in j and 'Nano 45W</a> — 14$' in j, True, 'har qatorda nom va narx')
        f = bot.guruh_post_qur({'nomUz': 'Pixel 9 Pro'}, [a, dict(b, condition='used', cycle=12)], m, **eski)
        teng(f.count('Holati:'), 0, "holati farqli — umumiy qator yo'q")
        teng(sum(1 for q in f.split('<br/>') if q.startswith('• ') and ' · ' in q), 2, "har rang qatorida o'z holati (aloqa endi «<br/>📩», 3191; 3413 — havolasiz)")
        # 3435 (Owner 2026-11-11 23:10, yakuniy tartib): nomi → ranglar (ichida «Holati» yo'q) → holati → narxi → aloqa
        if yangi:
            x = bot.guruh_post_qur({'nomUz': 'Pixel 9 Pro'}, [a, b], m, rang_rasm=True)
            teng(x.count('<details>') == 2 and 'bosing' not in x and '<p> </p>' not in x, True, "3435: 2 blok, tushuntirish va bo'sh joy yo'q")
            teng('Holati' in ''.join(q.split('</details>')[0] for q in x.split('<details>')[1:]), False, "3435: rang bloki ichida «Holati» yo'q")
            teng(x.rindex('</details>') < x.index('Holati:') < x.index('Narxi / Цена: <b>500$</b>') < x.index('📞'), True, '3435: ranglar → holati → narxi → aloqa')
            teng(x.count('Holati:') == 1 and x.count('Narxi / Цена') == 1 and '$</summary>' not in x, True, '3435: holati va narxi bitta joyda')
            teng('startapp=guruh_302">🛒 Sotib olish' in x, True, '3435: «Sotib olish» saqlangan')
            # 3435 (Owner 23:15): boshi e'lon postidagidek; A — «Ranglari» sarlavhasiz, B — xarakteristikadan keyin
            ms = dict(m, p9p=dict(m['p9p'], specUz='Ekran: 6.3', specRu='Экран: 6.3'))
            sa, sb = (bot.guruh_post_qur({'nomUz': 'Pixel 9 Pro'}, [a, b], ms, rang_rasm=True, sarlavha_rang=k) for k in 'AB')
            teng('#phone #302</p>' in sa and sa.count('📋 Texnik xarakteristika') == 1, True, '3435: «#tur #raqam» va xarakteristika')
            teng('Ranglari / Цвета' in sa, False, "3435 A: «Ranglari» yo'q")
            teng(sb.index('📋 Texnik') < sb.index('Ranglari / Цвета') < sb.index('🎨'), True, '3435 B: «Ranglari» xarakteristikadan keyin')
            y = bot.guruh_post_qur({'nomUz': 'Pixel 9 Pro'}, [a, dict(b, price=550, condition='used', cycle=12)], m, rang_rasm=True)
            teng(y.count('$ · ') == 2 and y.count('</summary>') == 2 and '500$ dan' in y and y.count('Holati:') == 0, True, "3435: narx / holat farqli — rang nomi yonida")
    finally:
        _kanal_tozala()


def _rich_premiumsiz_va_sotilgan():
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS, premium=False)
    teng('<tg-emoji' in h, False, "premium=False — teg yo'q")
    teng('📱' in h and '💰' in h, True, 'oddiy emoji qoladi')
    s = bot.build_rich_html(dict(_RICH_ELON, status='sold'), _RICH_MODELS)
    teng('<s>1350$</s> ❗️SOTILDI❗️</b></li></ul>' in s, True, 'sotilgan (3200: narx bullet ichida, 3247: qalin)')


def _rich_xavfsiz():
    """Nom/rang Sheets'dan — '<' bo'lsa Telegram butun xabarni rad etadi."""
    h = bot.build_rich_html(dict(_RICH_ELON, color='<x> & y'), _RICH_MODELS)
    teng('&lt;x&gt; &amp; y' in h, True, 'escape')
    r = bot.build_rich_html(dict(_RICH_ELON, images='[]'), _RICH_MODELS)
    teng('<tg-slideshow>' in r, False, "rasmsiz — media blok yo'q, xabar baribir yasaladi")
    yoq = bot.build_rich_html(_RICH_ELON, {})
    teng('<details>' in yoq, False, "model topilmasa spec bloki yo'q, bo'sh joy ham ortiqcha emas")
    teng(yoq.count('<p>\u00a0</p>'), 0, "spec yo'q — bo'sh paragraf yo'q (3191.1); rasm tagida ham (B21)")


sinov('build_rich_html: slideshow + rasm izohi «suring»', _rich_slideshow)
def _b3191_tugma():
    """3191: tugmalar — har biri o'z qatorida (Sotib olish / Boshqa e'lonlar / ikki kanal) va ranglar (4816: variant 2 olib tashlangan)."""
    import re as _re
    qatorlar = lambda t: _re.findall(r'<tg-button-row>(.*?)</tg-button-row>', t)
    nomlar = lambda q: _re.findall(r'>([^<]+)</tg-button>', q)
    _, t1 = bot.post_oxiri('elon_7', 'mobile')
    teng([nomlar(q) for q in qatorlar(t1)], [['🛒 Sotib olish'], ['🌐 Saytimiz'], ['📱 Nuqta tech Mobile', '💡 Nuqta tech • Yangiliklar']], '3 qator')
    teng('style="success" url="https://t.me/%s?startapp=elon_7">🛒' % bot.BOT_USERNAME in t1, True, "Sotib olish — success (4863)")
    teng('style="primary" url="https://t.me/%s?startapp=bosh">🌐 Saytimiz' % bot.BOT_USERNAME in t1, True, "Saytimiz — primary (4863)")
    teng(t1.count('style="danger"'), 2, "kanal tugmalari — danger (to'q sariqqa eng yaqini)")
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS)
    teng(nomlar(qatorlar(h)[0]), ['🛒 Sotib olish'], 'build_rich_html: birinchi qator — Sotib olish')


def _b3247_narx_qalin():
    """3247 (Owner 2026-10-29): sukut (6) narx bullet qatori butunlay qalin — emoji, «Narxi / Цена:» va summa bitta <b> ichida;
    qoldiq («📦 N dona bor») — oddiy, boshqa qatorlar o'zgarmaydi."""
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS, premium=False)
    teng('<ul><li><b>💰 Narxi / Цена: <s>1400$</s> 1350$</b></li></ul>' in h, True, 'narx qatori butunlay qalin (eski narx chizilgan)')
    teng(h.count('<b>💰'), 1, 'qalin narx — bitta')
    oddiy = bot.build_rich_html(dict(_RICH_ELON, oldPrice=''), _RICH_MODELS, premium=False)
    teng('<ul><li><b>💰 Narxi / Цена: 1350$</b></li></ul>' in oddiy, True, 'chegirmasiz: «💰 Narxi / Цена: 1350$» — hammasi qalin')
    n_eski = '<li><b>💰 Narxi / Цена: <s>1400$</s> 1350$</b></li>'
    teng(h.replace(n_eski, '') == oddiy.replace('<li><b>💰 Narxi / Цена: 1350$</b></li>', ''), True,
         "boshqa qatorlar o'zgarmagan (chegirma faqat narx qatorida)")
    p = bot.build_rich_html(_RICH_ELON, _RICH_MODELS)
    teng('<ul><li><b><tg-emoji' in p and '1350$</b></li></ul>' in p, True, 'premium emoji ham qalin ichida')
    kop = dict(_RICH_ELON, soni=5, oldPrice='')
    soni = bot.soni_qatori(kop)
    if soni:
        teng(('1350$</b></li></ul><p>%s</p>' % soni) in bot.build_rich_html(kop, _RICH_MODELS, premium=False), True, 'qoldiq — oddiy, qalin emas')


def _b31912_narx():
    """3191.2 / 3200 / 4816: narx qatori — faqat bullet (<ul><li>), butun qatori qalin; h4, <hr/> divider, <aside> yo'q;
    qoldiq — tagida oddiy paragraf. 4816: tanlanmagan variantlar (narx_k 1–5, POST_NARX) jonli botdan olib tashlangan."""
    narx = '💰 Narxi / Цена: <s>1400$</s> 1350$'
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS, premium=False)
    teng('</p><ul><li><b>%s</b></li></ul><p>' % narx in h, True, "narx — bullet, oldi-ortida chiziq yo'q (3247: qalin)")
    teng('<hr/>' in h or '<aside>' in h or '<p><b>💰' in h or '<h4>' in h or '<h3>' in h, False,
         "divider, quote, h3 / h4 yo'q (qalin — faqat bullet ichida)")
    kop = dict(_RICH_ELON, soni=5, oldPrice='')
    soni = bot.soni_qatori(kop)
    teng(soni != '', True, "ko'p donali sinov e'loni")
    if soni:
        teng(('<ul><li><b>💰 Narxi / Цена: 1350$</b></li></ul><p>%s</p><p>' % soni + ('' if YANGI_6519 else '📞')) in
             bot.build_rich_html(kop, _RICH_MODELS, premium=False), True, 'qoldiq — narx tagida, oddiy paragraf (qalin emas)')


sinov("3191.2 / 3200: narx qatori — faqat bullet, qalin; h4 / divider / pull quote yo'q", _b31912_narx)
sinov("3247: narx bullet qatori butunlay qalin (emoji + «Narxi / Цена:» + summa)", _b3247_narx_qalin)
sinov("3191: tugmalar joylashuvi va ranglari", _b3191_tugma)
sinov("3189 A60: post oxiri — kanallar tugmada, «Sotib olish» + «Boshqa e'lonlar»", _a60_shablon)
sinov("build_rich_html: tartib, bo'sh joylar, jadval, tugmalar", _rich_tartib)
sinov('build_rich_html: premium=False va sotilgan', _rich_premiumsiz_va_sotilgan)
sinov('build_rich_html: HTML belgilari yopiladi, rasmsiz/modelsiz ham yasaladi', _rich_xavfsiz)

# ═══ 6. G12 — brend va mos qurilma (sayt 02-yordamchi.js bilan BIR XIL qoida) ═══
_G12_SER = [{'key': 'p10s', 'type': 'phone', 'labelUz': 'Pixel 10 Seriyasi', 'labelRu': 'Серия Pixel 10'},
            {'key': 'p9s', 'type': 'phone', 'labelUz': 'Pixel 9 Seriyasi'},
            {'key': 'zaryad', 'type': 'accessory', 'labelUz': 'Zaryadlovchilar'}]
_G12_MODELS = {
    'p10':  {'id': 'p10',  'series': 'p10s',   'nameUz': 'Google Pixel 10',     'brand': 'Google'},
    'p10p': {'id': 'p10p', 'series': 'p10s',   'nameUz': 'Google Pixel 10 Pro', 'brand': 'Google'},
    'p9p':  {'id': 'p9p',  'series': 'p9s',    'nameUz': 'Google Pixel 9 Pro',  'brand': 'Google'},
    'ch45': {'id': 'ch45', 'series': 'zaryad', 'nameUz': 'Nano 45W', 'brand': 'Anker', 'mos': 'phone'},
    'ch30': {'id': 'ch30', 'series': 'zaryad', 'nameUz': 'Google 30W', 'brand': 'Google', 'mos': 'p9s'},
    'sp1':  {'id': 'sp1',  'series': 'zaryad', 'nameUz': 'Ultra Hybrid', 'brand': 'Spigen', 'mos': 'p10, p10p'},
}


def _g12_parse_va_kengayish():
    teng(bot.parse_mos(' p10 , p10p ;phone '), ['p10', 'p10p', 'phone'])
    teng(bot.parse_mos('["p9p","p9"]'), ['p9p', 'p9'])
    teng(bot.parse_mos(''), [])
    teng(sorted(bot.mos_expand('phone', _G12_MODELS, _G12_SER)), ['p10', 'p10p', 'p9p'])
    teng(sorted(bot.mos_expand('p9s', _G12_MODELS, _G12_SER)), ['p9p'])
    teng(sorted(bot.mos_expand('p10, p10p', _G12_MODELS, _G12_SER)), ['p10', 'p10p'])
    teng(sorted(bot.mos_expand('p1o, phone', _G12_MODELS, _G12_SER)), ['p10', 'p10p', 'p9p'], "noma'lum kod buzmaydi")


def _g12_label_va_nom():
    teng(bot.mos_label('phone', _G12_MODELS, _G12_SER), 'Barcha telefonlar')
    teng(bot.mos_label('phone', _G12_MODELS, _G12_SER, 'ru'), 'Все телефоны')
    teng(bot.mos_label('p9s', _G12_MODELS, _G12_SER), 'Pixel 9 Seriyasi')
    teng(bot.mos_label('p10, p10p', _G12_MODELS, _G12_SER), 'Pixel 10 / 10 Pro')
    ser3 = _G12_SER + [{'key': 'p8s', 'type': 'phone', 'labelUz': 'Pixel 8 Seriyasi'},
                       {'key': 'p7s', 'type': 'phone', 'labelUz': 'Pixel 7 Seriyasi', 'labelRu': 'Серия Pixel 7'}]
    teng(bot.mos_label('p7s, p8s, p9s', _G12_MODELS, ser3), 'Pixel 7–9 seriyalari', 'ketma-ket oraliq')
    teng(bot.mos_label('p7s, p9s', _G12_MODELS, ser3, 'ru'), 'Pixel 7, 9 серии', 'uzilgan')
    teng(bot.model_display_name(_G12_MODELS['ch45']), 'Nano 45W', "BUGUN17: brend qo'shilmaydi")
    teng(bot.model_display_name(_G12_MODELS['ch30']), 'Google 30W', 'Google Google emas')
    # G12 daraxt: turkum → bo'lim (type ustuni bo'lmasa ham), brend lineykadan
    bot._ELON_CACHE['turkumlar'] = [{'key': 'camera', 'type': 'camera'}, {'key': 'charger', 'type': 'accessory'}]
    bot._ELON_CACHE['series'] = [{'key': 'insta-x', 'brand': 'Insta360', 'turkum': 'camera'}, {'key': 'anker-z', 'brand': 'Anker', 'turkum': 'charger', 'type': 'accessory'}]
    try:
        teng(bot.ser_type({'key': 'insta-x', 'turkum': 'camera'}), 'camera', 'turkumdan')
        teng(bot.ser_type({'key': 'eski', 'type': 'part'}), 'part', 'turkumsiz — type')
        teng(bot.model_brand({'nameUz': 'Nano 45W', 'series': 'anker-z'}), 'Anker', 'brend lineykadan')
        teng(bot.model_display_name({'nameUz': 'Nano 45W', 'series': 'anker-z'}), 'Nano 45W', 'nomga qo\'shilmaydi')
    finally:
        bot._ELON_CACHE['turkumlar'] = []
        bot._ELON_CACHE['series'] = []
    # G12: e'lonning o'z nomi (sayt elonNomi bilan bir xil)
    teng(bot.elon_nomi({'nameUz': 'Google Pixel 10 (GrapheneOS)'}, _G12_MODELS['p10']), 'Google Pixel 10 (GrapheneOS)', "o'z nomi")
    teng(bot.elon_nomi({'nameUz': ''}, _G12_MODELS['p10']), 'Google Pixel 10', "bo'sh — model nomi")
    teng(bot.elon_nomi({'nameUz': 'Nano 45W (yangi)'}, _G12_MODELS['ch45']), 'Nano 45W (yangi)', "BUGUN17: brend qo'shilmaydi")


def _g12_postda():
    """Rich va oddiy postda brend + «Mos:» qatori; telefonda (mos yo'q) qator chiqmaydi."""
    bot._ELON_CACHE['series'] = _G12_SER
    try:
        h = bot.build_rich_html(dict(_RICH_ELON, specId='sp1', nameUz='', storage='', color='Qora'), _G12_MODELS, premium=False)
        teng('Ultra Hybrid' in h and 'Spigen' not in h, True, "BUGUN17: sarlavha yozilganidek, brendsiz")
        g = bot.build_rich_html(dict(_RICH_ELON, specId='p10', nameUz='Google Pixel 10 (GrapheneOS)'), _G12_MODELS, premium=False)
        teng('Google Pixel 10 (GrapheneOS)' in g, True, "postda e'lonning o'z nomi")
        teng('🔗 Mos: Pixel 10 / 10 Pro' in h, True, 'mos qatori')
        tel = bot.build_rich_html(_RICH_ELON, _G12_MODELS, premium=False)
        teng('🔗 Mos' in tel, False, "telefonda mos qatori yo'q")
        _, matn, _ = bot.build_elon(dict(_RICH_ELON, specId='ch45', nameUz='Nano 45W'), _G12_MODELS)
        teng('Nano 45W' in matn and 'Anker' not in matn, True, "BUGUN17: oddiy postda ham brend qo'shilmaydi")
        teng('🔗 Mos: Barcha telefonlar' in matn, True, 'oddiy postda mos')
        # K2: izoh qatori — bo'lsa 📝, bo'lmasa yo'q; ru bo'sh bo'lsa uz
        iz = bot.build_rich_html(dict(_RICH_ELON, izoh='ekran singan'), _G12_MODELS, premium=False)
        # 4899: izoh xarakteristika kabi yopiq blok. tekshir.js JONLI botni (GitHub main) sinaydi — PR qo'shilguncha eski blockquote ham to'g'ri
        yangi = '<details><summary>📝 Izoh / Примечание</summary>' in iz
        teng(yangi or '<blockquote expandable>📝 Izoh' in iz, True, "rich postda izoh — yig'ilgan blok (3422, 4899)")
        teng('ekran singan' in iz.split('📝 Izoh')[1].split('</details>' if yangi else '</blockquote>')[0], True, 'izoh matni blok ichida')
        teng(iz.find('📝 Izoh') > iz.find('📋 Texnik xarakteristika'), True, 'izoh — xarakteristikaning ostida (4899)')
        teng('📝' in tel, False, "izohsiz — qator yo'q")
        teng(bot.izoh_matni({'izoh': 'a', 'izohRu': 'б'}, 'ru'), 'б')
        teng(bot.izoh_matni({'izoh': 'a'}, 'ru'), 'a', "ru bo'sh — uz")
    finally:
        bot._ELON_CACHE['series'] = []


sinov('G12 mos: parse va kengayish (phone / p9s / p10) — sayt bilan bir xil', _g12_parse_va_kengayish)
sinov('G12 mos: odam o\'qiydigan matn; nom yozilganidek (BUGUN17)', _g12_label_va_nom)
sinov('G12: postda nom yozilganidek + «Mos:» qatori, telefonda yo\'q', _g12_postda)

sinov('xotira: ishga tushganda yuklanadi, ulashish Sheets\'ga bormaydi', _xotira_yuklanadi_va_share_sheetsga_bormaydi)
sinov('xotira: yo\'q e\'lon Sheets\'dan olinib xotiraga qo\'shiladi', _xotirada_yoq_elon_sheetsdan_olinadi)
sinov('xotira: admin saqlagan e\'lon (sayt payload shakli) darrov ishlatiladi', _admin_saqlashi_xotirani_yangilaydi)
sinov('xotira: o\'chirilgan ulashilmaydi, sotilganda «Sotildi»', _ochirilgan_yoki_sotilgan_xotiradan_ham_togri)
sinov('xotira: Sheets yotgan bo\'lsa ham ulashish eski yo\'l bilan ishlaydi', _yuklanmagan_xotira_sheetsga_tushadi)
bot.rasm_navbatga = _ASL_NAVBAT
bot._RASM_FID.clear()

# ═══ G11.2 / B15 (2026-09-18): kanal mexanikasi — tarmoqsiz ═══
def _kanal_muhit():
    """Xotira: 2 telefon (biri postlangan), 2 aksessuar (biri postlangan). Tarmoq funksiyalari yozib olinadi."""
    bot._ELON_CACHE['series'] = _G12_SER
    bot._ELON_CACHE['models'] = dict(_G12_MODELS)
    bot._ELON_CACHE['by_num'] = {
        '301': {'num': 301, 'specId': 'p10p', 'price': 900, 'status': 'active', 'images': '[]', 'channel_message_id': 55},
        '302': {'num': 302, 'specId': 'p9p', 'price': 500, 'status': 'active', 'images': '[]'},
        '303': {'num': 303, 'specId': 'ch45', 'price': 14, 'status': 'active', 'images': '["https://ik.imagekit.io/x/c.jpg"]', 'soni': 5},
        '304': {'num': 304, 'specId': 'ch30', 'price': 20, 'status': 'sold', 'images': '[]', 'soni': 0, 'channel_message_id': 77},
    }
    bot._ELON_CACHE['time'] = 1.0
    log = []
    bot.send_rich = lambda chat, html, disable_notification=False, **k: (log.append(('send', chat)) or (900 + len(log), ''))
    bot.edit_rich = lambda chat, mid, html, **k: (log.append(('edit', mid, html)) or (True, ''))
    bot.delete_msg = lambda chat, mid: (log.append(('del', mid)) or (True, ''))
    bot._sheets_update = lambda payload: (log.append(('sheets', payload)) or True)
    bot.send_msg = lambda chat, text, keyboard=None: log.append(('msg', text))
    return log


def _kanal_tozala():
    bot._ELON_CACHE['series'] = []; bot._ELON_CACHE['models'] = {}; bot._ELON_CACHE['by_num'] = {}; bot._ELON_CACHE['time'] = 0.0


def _kanal_turi_va_soni():
    log = _kanal_muhit()
    try:
        m = bot._ELON_CACHE['models']
        teng(bot.elon_turi(bot._ELON_CACHE['by_num']['301'], m), 'phone')
        teng(bot.elon_turi(bot._ELON_CACHE['by_num']['303'], m), 'accessory')
        teng(bot.kanal_msg_id({'channel_message_id': '55.0'}), 55, 'id matn')
        teng(bot.kanal_msg_id({'channel_message_id': ''}), None, "id yo'q")
        teng(bot.soni_qatori({'soni': 5}), '📦 5 dona bor / 5 шт.')
        # 3297: «Oxirgi» — faqat ko'p donadan qolganda; jonli main'da oxirgi_mi bo'lmasa (merge'dan oldin) — eski xulq, chiqsa test o'zi ishlaydi
        if hasattr(bot, 'oxirgi_mi'):
            teng(bot.soni_qatori({'soni': 1, 'sotilgan': 3}), '📦 Oxirgi 1 ta / Последний')
            teng(bot.soni_qatori({'soni': 1}), '', "1 talik tovar — qator yo'q")
        else:
            teng(bot.soni_qatori({'soni': 1}), '📦 Oxirgi 1 ta / Последний')
        teng(bot.soni_qatori({'soni': ''}), '', "bitta tovar — qator yo'q")
        h = bot.build_rich_html(dict(_RICH_ELON, soni='5'), _RICH_MODELS, premium=False)
        teng('📦 5 dona bor' in h, True, 'rich postda qoldiq')
        q = bot.build_rich_html(dict(_RICH_ELON, soni='0', status='sold'), _RICH_MODELS, premium=False)
        teng('❗️QOLMADI❗️' in q and 'SOTILDI' not in q, True, "ko'p donali tugasa QOLMADI")
        s = bot.build_rich_html(dict(_RICH_ELON, status='sold'), _RICH_MODELS, premium=False)
        teng('❗️SOTILDI❗️' in s, True, 'bitta tovar — SOTILDI')
    finally:
        _kanal_tozala()


def _kanal_toplam():
    log = _kanal_muhit()
    try:
        items, models = bot.toplam_elonlar()
        teng([e['num'] for e in items], [303], "faqat postlanmagan aksessuar (304 da id bor)")
        h = bot.build_toplam_html(items + [bot._ELON_CACHE['by_num']['304']], models)
        teng('startapp=accessory' in h and 'startapp=case' not in h and 'startapp=part' not in h, True, "BUGUN31: faqat postdagi turlar tugmasi")
        teng('🧩 №303 Nano 45W — <b>14$</b> · 📦 5 dona bor' in h, True, 'qator: nom (yozilganidek, BUGUN17), narx, qoldiq; turkumsiz — 🧩 (3422)')
        teng('🧩 №304 Google 30W — <s>20$</s> Qolmadi' in h, True, "sotilgan (ko'p donali) — Qolmadi")
        # 6310: kanal posti rasmi — logotipsiz
        teng('<tg-slideshow><img src="%s"/></tg-slideshow><p><b>📦 Pixel 9 seriyasi uchun' % bot.belgili('https://ik.imagekit.io/x/c.jpg', 'yoq', bot.KANAL_RASM_TR) in h, True, "birinchi rasmlar, tagida bo'shliq yo'q (B21); ikkalasi Pixel 9 ga mos — B34 sarlavha")
        teng('#toplam' in h and '<p>2 ta tovar / 2 шт. · <b>14$</b></p>' in h, True, "A17 (a): soni va narx (sotilgan hisobga kirmaydi)")
        # to'plam tahriri: 304 (id 77) qayta yasalib tahrirlanadi; hech kim qolmasa o'chadi
        ok, _ = bot.toplam_tahrir(77)
        teng(ok and log[-1][0] == 'edit' and log[-1][1] == 77, True, "to'plam posti tahrirlandi")
        bot._ELON_CACHE['by_num']['304']['status'] = 'deleted'
        bot.toplam_tahrir(77)
        teng(log[-1], ('del', 77), "ichida hech kim qolmasa post o'chadi")
    finally:
        _kanal_tozala()


def _kanal_sinxron():
    log = _kanal_muhit()
    try:
        by = bot._ELON_CACHE['by_num']
        # (endpoint tartibi: avval xotira yangilanadi — elon_cache_put — keyin kanal_sinxron)
        def sinx(eski, yangi):
            bot.elon_cache_put(yangi); return bot.kanal_sinxron(eski, yangi)
        # 1) post bor, narx o'zgardi → tahrir
        teng(sinx(by['301'], dict(by['301'], price=850)), 'tahrir')
        teng(log[-1][0] == 'edit' and log[-1][1] == 55 and '850$' in log[-1][2], True, 'post 55 yangi narx bilan tahrirlandi')
        # 2) o'chirildi → post o'chadi, id tozalanadi
        teng(sinx(by['301'], dict(by['301'], status='deleted')), 'ochir')
        teng(('del', 55) in log and log[-1] == ('sheets', {'num': 301, 'channel_message_id': ''}), True, "post o'chdi, Sheets'da id bo'sh")
        # 3) eski telefon (active→active), id yo'q → HECH NARSA (93 eski e'lon o'z-o'zidan chiqmasin)
        n = len(log)
        teng(sinx(by['302'], dict(by['302'], price=480)), '')
        teng(len(log), n, "eski e'lon tahririda post yo'q")
        # 4) yangi telefon (waited→active) → 3452 dan keyin: avto-post YO'Q, adminga «📣 Kanalga yuborish» taklifi;
        #    3452 gacha (eski bot.py) — avto-post + id Sheets'ga
        if hasattr(bot, 'kanaldan_ochirilganmi'):   # jonli bot.py da 3452 bo'lsa
            n = len(log)
            taklif = sinx(dict(by['302'], status='waited'), by['302'])
            # 4909: jonli bot.py da Sardor navbati bo'lsa — taklif xabari ham yo'q, kartasi Sardor saytida kutadi
            teng([q[0] for q in log[n:]], [] if hasattr(bot, 'sardor_yubor') else ['msg'], "3452: kanalga hech narsa ketmadi, id yozilmadi")
            teng(taklif, 'taklif', 'natija')
        else:
            teng(sinx(dict(by['302'], status='waited'), by['302']), 'post')
            teng(log[-2][0] == 'sheets' and log[-2][1]['num'] == 302 and log[-2][1]['channel_message_id'] > 0, True, 'id yozildi')
            teng(log[-1][0] == 'msg' and 'kanalga chiqdi' in log[-1][1], True, 'adminga xabar')
        # 5) yangi aksessuar → avto-post YO'Q (faqat /toplam)
        n = len(log)
        teng(sinx(None, by['303']), '')
        teng(len(log), n, "aksessuar avto-postlanmaydi")
        # 6) yana keldi: eski o'chib yangisi
        by['302']['channel_message_id'] = 60
        mid, _ = bot.kanal_yana_keldi(302)
        teng(('del', 60) in log and bool(mid) and mid != 60, True, "eski post o'chdi, yangi id")
        # 7) chala e'lon postlanmaydi
        by['302']['status'] = 'waited'
        teng(bot.kanal_post(302)[0], None, "waited — post yo'q")
        # 8) 3228: OLX bo'limi e'loni (yashirin, faqat havola bilan) — kanalga chiqmaydi
        if 'olx' in bot.elon_yonalishlar({'yonalish': 'olx'}, {}):   # jonli bot.py da 3228 bo'lsa (merge'dan keyin)
            by['302'].update({'status': 'active', 'yonalish': 'olx'})
            teng(bot.kanal_post(302), (None, "OLX e'loni kanalga chiqmaydi"), "OLX — post yo'q")
    finally:
        _kanal_tozala()


sinov('G11.2: tur, post id, soni qatori, QOLMADI', _kanal_turi_va_soni)
sinov("G11.2: /toplam — postlanmaganlar, tugmalar, to'plam tahriri", _kanal_toplam)
sinov("G11.2: sinxron — tahrir / o'chirish / faqat yangi telefon avto-post / yana keldi", _kanal_sinxron)
sinov("3189 A61: /ommaviy — faqat smartfon, ikki yarim, juft guruhdan g'ilof chiqmaydi", _a61_ommaviy)
sinov("3189 A62: guruh posti to'liq — holati, narx, aloqa; juft guruh «Tanlang»", _a62_guruh_post)


# ═══ BUGUN31 (B28, B29, A17 a): kollaj tugmasi, saytdan belgilab to'plam, qisqa to'plam posti ═══
def _b28_kollaj():
    bot.KOLLAJ_YOQIQ = True   # 3244: kollaj hozircha o'chiq — sinov yoqilgan holatni tekshiradi
    try:
        _b28_kollaj_ichi()
    finally:
        bot.KOLLAJ_YOQIQ = False


def _b28_kollaj_ichi():
    rasm = ['https://ik.imagekit.io/x/%d.jpg' % k for k in range(6)]
    teng(bot.rich_media([]), '', "rasmsiz — bo'sh")
    teng(bot.rich_media(rasm[:2]).startswith('<tg-slideshow>'), True, 'sukut — slayd')
    k = bot.rich_media(rasm, kollaj=True)
    teng(k.count('<img '), 4, 'kollaj — 4 rasm')
    teng('<figcaption>📷 6 ta rasm — hammasi saytda</figcaption></tg-collage>' in k, True, "ko'p bo'lsa izoh")
    teng('<figcaption>' in bot.rich_media(rasm[:3], kollaj=True), False, '4 tagacha — izohsiz')
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS, premium=False, kollaj=True)
    teng('<tg-collage>' in h and '<tg-slideshow>' not in h and '#phone #248' in h, True, 'rich post kollaj bilan, matn o\'sha')
    teng(bot.kollaj_tugma(55)['inline_keyboard'][0][0]['callback_data'], 'kollaj:55')
    teng(bot.kollaj_tugma(55, True)['inline_keyboard'][0][0]['callback_data'], 'slayd:55')
    log = _kanal_muhit()
    asl_req = bot.req
    sorov = []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorov.append((url.rsplit('/', 1)[-1], json))
    bot.req = _Req
    by = bot._ELON_CACHE['by_num']
    by['301']['images'] = '["https://ik.imagekit.io/x/p.jpg"]'
    try:
        bot.kollaj_almashtir(bot.ADMIN_ID, 9, 'kollaj:55')
        teng(log[-1][0] == 'edit' and log[-1][1] == 55 and '<tg-collage>' in log[-1][2], True, 'post 55 kollajga tahrirlandi')
        teng(sorov[-1][0] == 'editMessageReplyMarkup' and sorov[-1][1]['reply_markup'] == bot.kollaj_tugma(55, True), True,
             'tugma «Slaydga qaytarish» ga almashdi')
        # 3238: holat xotirada emas — jadvalda (channel_message_id oxirida «k»); «bot qayta yonsa ham» saqlanadi
        teng(('sheets', {'num': 301, 'channel_message_id': '55k'}) in log, True, "kollajga o'tdi — jadvalga id oxirida «k» yozildi")
        teng(by['301']['channel_message_id'], '55k', "xotiradagi id ham «55k»")
        teng(bot.kollajmi(55) and bot.kanal_msg_id(by['301']) == 55, True, "«k» belgisi bor — kollajmi, post id o'zgarmadi")
        bot.kanal_tahrir(301)
        teng('<tg-collage>' in log[-1][2], True, 'keyingi tahrirda (narx) ham kollaj qoladi')
        teng(by['301']['channel_message_id'], '55k', "tahrirdan keyin ham «k» turibdi")
        bot.kollaj_almashtir(bot.ADMIN_ID, 9, 'slayd:55')
        teng('<tg-slideshow>' in log[-1][2] and not bot.kollajmi(55), True, 'slaydga qaytdi')
        teng(('sheets', {'num': 301, 'channel_message_id': 55}) in log and by['301']['channel_message_id'] == 55, True,
             "«↩ Qaytarish» — jadvaldan «k» olib tashlandi")
        bot.kanal_tahrir(301)
        teng('<tg-slideshow>' in log[-1][2], True, 'qaytgandan keyingi tahrir — slayd')
        n = len(log)
        bot.kollaj_almashtir(bot.ADMIN_ID, 9, 'kollaj:abc')
        teng(len(log), n, "noto'g'ri id — hech narsa")
        bot.kollaj_almashtir(bot.ADMIN_ID, 9, 'kollaj:12345')
        teng(log[-1][0] == 'msg' and "o'zgarmadi" in log[-1][1], True, "e'loni yo'q post — adminga sabab")
    finally:
        bot.req = asl_req
        _kanal_tozala()


def _b29_toplam():
    log = _kanal_muhit()
    xabar = []
    bot.send_msg = lambda chat, text, keyboard=None: xabar.append((text, keyboard))
    by = bot._ELON_CACHE['by_num']
    try:
        # 301 (id 55) va 304 (id 77) — kanalda bor → o'tkaziladi; 302 (telefon) + 303 (aksessuar) → bitta to'plam
        mid, xato, yub, ot = bot.kanal_toplam(['303', '301', '302', '302', '999'])
        teng(bool(mid) and xato == '', True, 'post yuborildi')
        teng(yub, [302, 303], 'yuborilgan: telefon avval, keyin aksessuar (takror yo\'q)')
        teng([o['num'] for o in ot], [301, 999], "o'tkazilgan: kanalda bor + topilmadi")
        teng([l for l in log if l[0] == 'sheets'], [('sheets', {'num': 302, 'channel_message_id': mid}),
                                                   ('sheets', {'num': 303, 'channel_message_id': mid})], "ikkalasiga bitta id")
        m = bot._ELON_CACHE['models']
        teng(bot.toplam_postmi(by['302'], m), True, "telefon to'plam ichida — to'plam posti")
        teng(bot.toplam_postmi(by['301'], m), False, 'yakka telefon posti — oddiy')
        # to'plamdagi telefon narxi o'zgardi → to'plam posti tahrirlanadi (yakka rich bilan ustidan yozilmaydi)
        bot.elon_cache_put(dict(by['302'], price=480))
        bot.kanal_tahrir(302)
        teng(log[-1][0] == 'edit' and log[-1][1] == mid and '#toplam' in log[-1][2] and '480$' in log[-1][2], True,
             "to'plam posti yangi narx bilan")
        # to'plamdagi telefon o'chirildi → butun post o'chmaydi, to'plam qayta yasaladi
        bot.elon_cache_put(dict(by['302'], status='deleted'))
        bot.kanal_ochir(302)
        teng(('del', mid) in log, False, "to'plam posti o'chmadi")
        teng(log[-1][0] == 'edit' and '№302' not in log[-1][2] and '№303' in log[-1][2], True, "302 chiqib ketdi, 303 qoldi")
        # bitta telefon tanlansa — oddiy rich post
        by['302'] = dict(by['302'], status='active', channel_message_id='')
        mid2, _, yub2, _ = bot.kanal_toplam(['302'])
        teng(yub2 == [302] and log[-1] == ('sheets', {'num': 302, 'channel_message_id': mid2}), True, 'yakka telefon — kanal_post')
        teng(bot.kanal_toplam(['301'])[:3], (None, "yuboriladigan e'lon yo'q", []), "hammasi kanalda — yuborilmaydi")
    finally:
        _kanal_tozala()


def _a17_qisqa():
    m = dict(_G12_MODELS)
    bot._ELON_CACHE['series'] = _G12_SER
    try:
        kop = [{'num': 400 + k, 'specId': 'ch45', 'price': 4 + k, 'status': 'active', 'images': '[]'} for k in range(8)]
        kop += [{'num': 390, 'specId': 'p10p', 'price': 900, 'status': 'active', 'images': '[]'}]
        h = bot.build_toplam_html(kop, m)
        teng('№40' in h, False, "5 tadan ko'p — nomma-nom ro'yxat YO'Q (A17: «chuvalchangdek po'ta» edi)")
        teng('📱 Smartfonlar — 1 ta<br/>🔌 Aksessuarlar — 8 ta' in h, True, 'tur bo\'yicha soni')
        teng('9 ta tovar / 9 шт. · <b>4–900$</b>' in h and 'Hammasi saytda' in h, True, 'soni, narx oralig\'i, «saytda»')
        teng('startapp=phone' in h and 'startapp=accessory' in h and 'startapp=case' not in h, True, 'faqat bor turlar tugmasi')
        teng(h.count('<tg-button-row>'), 2, "2 tur bitta qatorda + «Saytni ochish»")
        teng('Kraken' in h, False, "postda brend nomi qo'lda yozilmagan")
    finally:
        bot._ELON_CACHE['series'] = []


def _b29_endpoint():
    import asyncio
    asl = (bot.check_init_data, bot.kanal_toplam, bot.send_msg)
    chaqiruv, xabar = [], []

    class _So:
        def __init__(self, d): self.d = d
        async def json(self): return self.d
    bot.send_msg = lambda chat, text, keyboard=None: xabar.append((chat, keyboard))
    bot.kanal_toplam = lambda nums: (chaqiruv.append(nums) or (901, '', [int(n) for n in nums], []))
    try:
        ish = lambda d: asyncio.run(bot.kanal_toplam_endpoint(_So(d)))
        bot.check_init_data = lambda s: 12345
        teng(ish({'initData': 'x', 'nums': [1, 2]}).status, 401, 'admin emas — 401')
        bot.check_init_data = lambda s: bot.ADMIN_ID
        teng(ish({'initData': 'x', 'nums': []}).status, 400, "bo'sh ro'yxat — 400")
        teng(ish({'initData': 'x', 'nums': ['1; drop']}).status, 400, "raqam emas — 400")
        teng(ish({'initData': 'x', 'nums': list(range(51))}).status, 400, "50 tadan ko'p — 400")
        teng(chaqiruv, [], "rad etilganda kanalga hech narsa ketmadi")
        r = ish({'initData': 'x', 'nums': [248, '251']})
        teng((r.status, chaqiruv), (200, [['248', '251']]), 'admin — yuborildi')
        teng(xabar[-1] == (bot.ADMIN_ID, bot.kollaj_tugma(901)), True, 'adminga kollaj tugmasi bilan xabar (B28)')
    finally:
        bot.check_init_data, bot.kanal_toplam, bot.send_msg = asl


sinov("BUGUN31 B28: kollaj ↔ slayd — tugma admin lichkasida, post tahrirlanadi, keyingi tahrirda saqlanadi", _b28_kollaj)


# ═══ 3244 (Owner 2026-10-29): kollaj hozircha o'chiq (KOLLAJ_YOQIQ = False) — kod bor, ishlamaydi ═══
def _b3244_kollaj_ochiq():
    teng(bot.KOLLAJ_YOQIQ, False, "bayroq o'chiq")
    teng(bot.kollaj_tugma(55), None, "📢 Postlar — kollaj tugmasi ham, «🗑 Postni o'chirish» ham yo'q (3273)")
    log = _kanal_muhit()
    asl_req, asl_guruh = bot.req, bot.GURUH
    sorov = []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorov.append((url.rsplit('/', 1)[-1], json))
    bot.req = _Req
    bot.GURUH = {'id': -1001234567890, 'post': 12, 'kollaj': 16}
    by = bot._ELON_CACHE['by_num']
    by['301']['images'] = '["https://ik.imagekit.io/x/p.jpg"]'
    try:
        n = len(log)
        teng(bot.kollaj_nusxa(55), (None, "Kollaj hozircha o'chiq"), "Kollajlar mavzusiga nusxa yo'q")
        bot.kollaj_nusxa_fonda(55)
        for amal in ('kollaj:55', 'kg:55'):
            bot.kollaj_almashtir(bot.ADMIN_ID, 9, amal)
        teng((len(log), sorov), (n, []), "eski «Kollajga o'tkazish» / «Kanalda shunga o'tkazish» — post va tugma tegilmaydi")
        by['301']['channel_message_id'] = '55k'   # №306 kabi: allaqachon kollajga o'tgan post
        teng(bot.kollajmi(55), False, "eski «k» belgisi — baribir slayd")
        bot.kanal_tahrir(301)
        teng('<tg-slideshow>' in log[-1][2] and '<tg-collage>' not in log[-1][2], True, "tahrirda kanal posti slayd")
        bot.kollaj_almashtir(bot.ADMIN_ID, 9, 'kgq:55')
        teng('<tg-slideshow>' in log[-1][2] and ('sheets', {'num': 301, 'channel_message_id': 55}) in log, True,
             "«↩ Qaytarish» ishlaydi — slayd, jadvaldan «k» olinadi")
        teng(sorov[-1][1]['reply_markup'], {"inline_keyboard": [[{"text": "✅ Kanalda shunga o'tkazish", "callback_data": "kg:55"}]]},
             "qaytgach guruh tugmasi (bosilsa — «Kollaj hozircha o'chiq»)")
        teng((bot._cq_toast('kollaj:5'), bot._cq_toast('kg:55')), ("🖼 Kollaj hozircha o'chiq",) * 2,
             "eski tugma bosilsa — qisqa javob (toast)")
        nam = {k: (q, m, t) for k, q, m, t in bot.guruh_namunalar()}
        teng((nam['kollaj'][1], nam['post'][2]), (None, None),
             "/guruh namuna — Kollajlar mavzusiga xabar yo'q, Postlar namunasida tugma yo'q (3273)")
    finally:
        bot.req, bot.GURUH = asl_req, asl_guruh
        _kanal_tozala()


sinov("3244: kollaj o'chiq — nusxa / tugma yo'q, eski tugma javob oladi, kanal posti slayd, «↩ Qaytarish» ishlaydi", _b3244_kollaj_ochiq)
def _b34_seriya():
    m = dict(_G12_MODELS)
    bot._ELON_CACHE['series'] = _G12_SER
    e = lambda num, spec: {'num': num, 'specId': spec, 'price': 10, 'status': 'active', 'images': '[]'}
    try:
        teng(bot.toplam_seriya([e(1, 'p10'), e(2, 'p10p')], m), ('Pixel 10 Seriyasi', 'Серия Pixel 10'), 'telefonlar — bitta seriya')
        teng(bot.toplam_seriya([e(1, 'p10'), e(2, 'p9p')], m), None, "ikki seriya — sarlavha yo'q")
        teng(bot.toplam_seriya([e(1, 'sp1'), e(2, 'p10p')], m)[0], 'Pixel 10 Seriyasi', "g'ilof (mos p10, p10p) + telefon")
        teng(bot.toplam_seriya([e(1, 'ch30')], m), ('Pixel 9 Seriyasi', 'Pixel 9 Seriyasi'), "labelRu yo'q — uz")
        teng(bot.toplam_seriya([e(1, 'ch45')], m), None, "«phone» (hamma telefon) — bitta seriya emas")
        h = bot.build_toplam_html([e(1, 'p10'), e(2, 'p10p')], m)
        teng('<p><b>📱 Pixel 10 seriyasi / Серия Pixel 10</b><br/>#toplam</p>' in h, True, 'telefonlar sarlavhasi')
        h = bot.build_toplam_html([e(1, 'sp1')], m)
        teng('<p><b>📦 Pixel 10 seriyasi uchun / Для серии Pixel 10</b><br/>#toplam</p>' in h, True, "aksessuar — «uchun / Для серии»")
        h = bot.build_toplam_html([e(1, 'p10'), e(2, 'p9p')], m)
        teng('📦 Yangi keldi / Новое поступление' in h, True, 'aralash — eski sarlavha')
    finally:
        bot._ELON_CACHE['series'] = []


def _b34_post_ochir():
    log = _kanal_muhit()
    xabar = []
    bot.send_msg = lambda chat, text, keyboard=None: xabar.append((text, keyboard))
    by = bot._ELON_CACHE['by_num']
    asl = bot.req

    class _Req:
        def post(self, url, **kw):
            log.append(('tg', url.rsplit('/', 1)[-1], kw.get('json')))
    bot.req = _Req()
    try:
        mid, _, yub, _ = bot.kanal_toplam(['302', '303'])
        teng(bot.kollaj_tugma(mid), None, "yangi xabarda «🗑 Postni o'chirish» yo'q (3273); eski `pochir:` tugmasi ishlayveradi")
        n = len(log)
        bot.post_ochir_tugma(bot.ADMIN_ID, 9, f'pochir:{mid}')
        teng(('del', mid) in log[n:], False, "birinchi bosish — faqat «Ha / Yo'q» so'raladi")
        teng(log[-1][1] == 'editMessageReplyMarkup' and log[-1][2]['reply_markup']['inline_keyboard'][0][0]['callback_data'],
             f'pochir_ha:{mid}', "tugma «Ha, o'chirilsin» ga almashdi")
        bot.post_ochir_tugma(bot.ADMIN_ID, 9, 'pochir_ha:abc')
        teng(('del', mid) in log, False, "noto'g'ri id — hech narsa")
        bot.post_ochir_tugma(bot.ADMIN_ID, 9, f'pochir_ha:{mid}')
        teng(('del', mid) in log, True, "«Ha» — post o'chdi")
        teng(bot.kanal_msg_id(by['302']) is None and bot.kanal_msg_id(by['303']) is None, True, "ikkala e'lon id si tozalandi")
        teng(('sheets', {'num': 302, 'channel_message_id': ''}) in log and ('sheets', {'num': 303, 'channel_message_id': ''}) in log,
             True, "Sheets'da ham tozalandi")
        teng(bot.kanal_msg_id(by['301']), 55, "boshqa post e'loniga tegilmadi")
        teng(bool(xabar) and "o'chirildi" in xabar[-1][0] and "2 ta e'lon" in xabar[-1][0], True, 'adminga natija')
    finally:
        bot.req = asl
        _kanal_tozala()


sinov("B34: to'plam sarlavhasida seriya (Pixel 10 / 9 / 8 seriyasi)", _b34_seriya)
sinov("B34: «🗑 Postni o'chirish» — sinov posti o'chadi, e'lonlar id si tozalanadi", _b34_post_ochir)
sinov("BUGUN31 B29: saytda belgilanganlar → bitta to'plam; kanalda borlari o'tkaziladi; to'plamdagi telefon tahriri / o'chishi", _b29_toplam)
sinov("BUGUN31 A17 (a): qisqa to'plam posti — 5 tadan ko'p bo'lsa tur bo'yicha soni, narx oralig'i, bor turlar tugmasi", _a17_qisqa)
sinov("BUGUN31 B29: /kanal_toplam — faqat admin, raqamlar tekshiriladi, 50 tagacha", _b29_endpoint)


# ═══ 4894: `Kanal` varag'i kartasi — hech qayerga yuborilmaydi; aksessuar — mavzuli guruhga, telefon — o'z kanaliga ═══
def _b4894_karta():
    log = _kanal_muhit()
    asl = (bot.aks_guruh, bot.req, bot.SHEET_URL, bot.check_init_data)
    sorov = []

    class _Req:
        @staticmethod
        def post(url, data=None, headers=None, timeout=None, **k):
            sorov.append(json.loads(data))

            class R:
                @staticmethod
                def json(): return {'ok': True, 'natija': [{'karta': 'K1', 'yangi': True, 'bosqich': 'chala'}]}
            return R
    bot.aks_guruh = lambda: -100555
    try:
        b = bot._ELON_CACHE['by_num']
        b['305'] = {'num': 305, 'specId': 'ch45', 'price': 9, 'status': 'active', 'images': '["https://ik.imagekit.io/x/d.jpg"]', 'soni': 2}
        r, otk = bot.kanal_karta_royxat(['301', '302', '303', '304', '999'])
        teng([x['num'] for x in r], [[301], [302], [303], [304]], 'guruhsiz — har e'"'"'longa bitta karta')
        teng([o['num'] for o in otk], [999], "yo'q e'lon o'tkazildi")
        q = {x['num'][0]: x for x in r}
        teng(q[303]['qayer'].startswith('Aksessuar guruhi / '), True, 'aksessuar — mavzuli guruhga')
        teng('Aksessuar' in q[302]['qayer'] or not q[302]['qayer'], False, "telefon — o'z kanaliga")
        teng((q[303]['narx'], q[303]['kam'], q[303]['rasm']), ('14$', [], ['https://ik.imagekit.io/x/c.jpg']), 'narx, rasm')
        teng(q[302]['kam'], ['rasmi'], "rasmsiz — «kam» da")
        teng('№302' in q[302]['izoh'] or '302' in q[302]['izoh'], True, 'post matni bor')
        r, _ = bot.kanal_karta_royxat(['302', '303', '305'], True)
        teng(sorted(sorted(x['num']) for x in r), [[302], [303, 305]], "«Guruhlab» — bir joyga ketadiganlar bitta karta")
        teng(next(x for x in r if len(x['num']) == 2)['narx'], '9–14$', 'guruh narxi — oraliq')
        b['305']['channel_message_id'] = b['304']['channel_message_id']
        r, _ = bot.kanal_karta_royxat(['304', '305'])
        teng(sorted(r[0]['num']), [304, 305], "bitta postda turganlar — bitta karta")
        # 6510: tasdiqlangan guruh — turli rang guruhidagilar ham bitta karta; faqat bitta guruh bo'lsa — guruh kartasi
        b['305'].pop('channel_message_id')
        b['303']['guruh'], b['305']['guruh'] = 'g1', 'g2'
        bot._ELON_CACHE['guruhlar'] = {'g1': {'id': 'g1', 'azolar': [303]}, 'g2': {'id': 'g2', 'azolar': [305]}}
        teng(len(bot.kanal_karta_royxat(['303', '305'], True)[0]), 2, 'birga emas — har guruh alohida karta')
        r, _ = bot.kanal_karta_royxat(['303', '305'], False, True)
        teng([sorted(x['num']) for x in r], [[303, 305]], 'birga — bitta karta')
        teng('№303' in r[0]['izoh'] and '№305' in r[0]['izoh'], True, "matnda ikkalasi ham nomma-nom")
        teng(bot._guruh_postlimi(b['303']), False, 'guruh posti yo' + "'q")
        teng([o['sabab'][:4] for o in bot.kanal_toplam(['303', '305'])[3]], ['rang', 'rang'], 'oddiy to' + "'plam — rang guruhi kirmaydi")
        asl_oqi, bot.guruh_kanal_oqi = bot.guruh_kanal_oqi, lambda g: {'m': 77} if (g or {}).get('id') == 'g1' else {}
        teng(len(bot.kanal_karta_royxat(['303', '305'], False, True)[0]), 2, 'guruh posti bori boshqa kartaga qo' + "'shilmaydi")
        bot.guruh_kanal_oqi = asl_oqi
        b['303'].pop('guruh'), b['305'].pop('guruh')
        bot._ELON_CACHE['guruhlar'] = {}
        b['305']['channel_message_id'] = b['304']['channel_message_id']
        # jadval ulanmagan → xato, tarmoqqa hech narsa ketmaydi
        teng(bot.kanal_karta_och(['302'])[0], None, 'SHEET_URL yo'"'"'q — xato qaytadi')
        bot.req, bot.SHEET_URL = _Req, 'https://sheet.test/exec'
        n, xato, _ = bot.kanal_karta_och(['303'])
        teng((len(n), xato, sorov[0]['action'], sorov[0]['joy']), (1, '', 'kartaOch', 'kanal'), 'jadvalga kartaOch')
        # endpoint
        import asyncio

        class _So:
            def __init__(self, d): self.d = d
            async def json(self): return self.d
        ish = lambda d: asyncio.run(bot.kanal_karta_endpoint(_So(d)))
        bot.check_init_data = lambda s: 12345
        teng(ish({'initData': 'x', 'nums': [303]}).status, 401, 'admin emas — 401')
        bot.check_init_data = lambda s: bot.ADMIN_ID
        teng(ish({'initData': 'x', 'nums': []}).status, 400, "bo'sh — 400")
        teng(ish({'initData': 'x', 'nums': ['1;']}).status, 400, 'raqam emas — 400')
        teng(json.loads(ish({'initData': 'x', 'nums': [303]}).text)['ok'], True, 'admin — karta ochildi')
        teng(log, [], "kanalga ham, adminga ham hech narsa ketmadi")
    finally:
        bot.aks_guruh, bot.req, bot.SHEET_URL, bot.check_init_data = asl
        _kanal_tozala()


sinov("4894: Kanal kartasi — yuborilmaydi; aksessuar mavzuli guruhga; guruhlab; bitta postdagilar bitta karta; faqat admin", _b4894_karta)


# ═══ BUGUN6 §2 (2026-09-23): kanal xush kelibsiz — ephemeral, faqat TEST kanal, tarmoqsiz ═══
def _cm(username='Kraken_mobile_test', eski='left', yangi='member', uid=555, is_bot=False, chat_id=-100777):
    odam = {'id': uid, 'is_bot': is_bot, 'first_name': 'Ali'}
    return {'chat': {'id': chat_id, 'type': 'channel', 'username': username}, 'from': odam,
            'old_chat_member': {'status': eski, 'user': odam}, 'new_chat_member': {'status': yangi, 'user': odam}}


def _xush_kimga():
    teng(bot.XUSH_KANALLAR, (bot.TEST_CHANNEL,), 'faqat TEST kanal')
    teng(bot.xush_kimga(_cm()), 555, "TEST kanalga qo'shildi")
    teng(bot.xush_kimga(_cm(username='kraken_MOBILE_test')), 555, 'username harfi farqsiz')
    teng(bot.xush_kimga(_cm(eski='kicked')), 555, 'bloklangan edi, qaytdi')
    teng(bot.xush_kimga(_cm(username='boshqa_kanal')), None, "begona kanal — yo'q")
    # BUGUN213: uchala yo'nalish kanali (YON_KANAL) — har kimga o'z xush kelibsizi (oldin «asosiy kanal — yo'q» edi)
    teng(bot.xush_kimga(_cm(username='nuqta_tech_mobile')), 555, "yo'nalish kanali (mobile) — bor")
    teng(bot.yon_kanal_kaliti(_cm(username='nuqta_tech_mobile')['chat']), 'mobile', "yo'nalish kaliti")
    teng(bot.xush_kimga(_cm(username=None)), None, "username'siz boshqa chat")
    teng(bot.xush_kimga(_cm(eski='member', yangi='left')), None, 'chiqib ketdi')
    teng(bot.xush_kimga(_cm(eski='member', yangi='member')), None, "o'zgarish yo'q")
    teng(bot.xush_kimga(_cm(yangi='administrator')), None, 'admin qilib tayinlandi')
    teng(bot.xush_kimga(_cm(is_bot=True)), None, 'bot')
    teng(bot.xush_kimga({}), None, "bo'sh")
    eski_k = bot.XUSH_KANALLAR
    try:
        bot.XUSH_KANALLAR = ('-100777',)
        teng(bot.xush_kimga(_cm(username=None)), 555, 'raqamli id bilan sozlangan kanal')
    finally:
        bot.XUSH_KANALLAR = eski_k
    t = bot.XUSH_KB['inline_keyboard'][0][0]
    teng(t['text'], bot.START_KB['inline_keyboard'][0][0]['text'], '/start tugmasi bilan bir xil matn')
    teng('web_app' in t, False, "kanalda web_app ishlamaydi — url bo'lishi shart")
    teng(t['url'], 'https://t.me/%s?startapp=home' % bot.BOT_USERNAME)
    teng(all(u in bot.ALLOWED_UPDATES for u in ('chat_member', 'message', 'callback_query')), True, 'allowed_updates')
    teng(os.path.exists(bot.XUSH_RASM), True, 'rasm fayli bor')
    teng('🇺🇿' in bot.XUSH_MATN and '🇷🇺' in bot.XUSH_MATN and 'xabar bering' not in bot.XUSH_MATN, True,
         "2 tilda, «xabar bering» yo'q")


class _Javob:
    def __init__(self, d):
        self.d = d

    def json(self):
        return self.d


def _xush_yuborish():
    import json
    asl = (bot.req, bot.send_msg, bot.delete_msg)
    sorovlar, xabarlar, ochirilgan, javoblar = [], [], [], []

    class _Req:
        @staticmethod
        def post(url, json=None, data=None, files=None, timeout=None):
            sorovlar.append({'url': url, 'json': json, 'data': data, 'files': bool(files)})
            return _Javob(javoblar.pop(0))

    bot.req = _Req
    bot.send_msg = lambda chat, text, keyboard=None, **k: xabarlar.append((chat, text))
    bot.delete_msg = lambda chat, mid: (ochirilgan.append(mid) or (True, ''))
    bot._xush.update({'file_id': '', 'yuborilgan': {}, 'xato_vaqt': {}, 'ishladi': False, 'toxtatildi': False})
    try:
        eph = {'ok': True, 'result': {'message_id': 0, 'ephemeral_message_id': 7, 'receiver_user': {'id': 555},
                                      'photo': [{'file_id': 'kichik'}, {'file_id': 'KATTA'}]}}
        # 1) birinchi — rasm fayl bilan yuklanadi, parametrlar JSON matn bo'lib
        javoblar.append(eph)
        teng(bot.kanal_xush_kelibsiz(_cm()), 'yuborildi')
        s = sorovlar[-1]
        teng(s['url'].endswith('/sendPhoto') and s['files'], True, 'rasm fayl bilan')
        teng(json.loads(s['data']['ephemeral_message_parameters']), {'receiver_user_id': 555}, "faqat o'ziga")
        teng(s['data']['chat_id'], '-100777', 'kanal ichida')
        teng(json.loads(s['data']['reply_markup']), bot.XUSH_KB, 'tugma')
        teng(s['data']['caption'], bot.XUSH_MATN, 'matn')
        teng(bot._xush['file_id'], 'KATTA', 'file_id eslab qolindi')
        teng(len(xabarlar) == 1 and xabarlar[0][0] == bot.ADMIN_ID and 'ishladi' in xabarlar[0][1], True, 'adminga ✅ bir marta')
        # 2) shu odam 1 soat ichida yana — yuborilmaydi
        n = len(sorovlar)
        teng(bot.kanal_xush_kelibsiz(_cm()), '')
        teng(len(sorovlar), n, "takror yo'q")
        # 3) boshqa odam — file_id bilan (qayta yuklanmaydi), adminga yana ✅ yo'q
        javoblar.append(eph)
        teng(bot.kanal_xush_kelibsiz(_cm(uid=556)), 'yuborildi')
        s = sorovlar[-1]
        teng((s['files'], s['json']['photo'], s['json']['ephemeral_message_parameters']),
             (False, 'KATTA', {'receiver_user_id': 556}), 'file_id bilan')
        teng(len(xabarlar), 1, 'muvaffaqiyat haqida faqat birinchi marta')
        # 4) begona kanal — hech narsa
        n = len(sorovlar)
        teng(bot.kanal_xush_kelibsiz(_cm(username='boshqa_kanal', uid=557)), '')
        teng(len(sorovlar), n, 'begona kanalga yuborilmaydi')
        # 4b) BUGUN213: yo'nalish kanali — rasmsiz o'sha yo'nalish posti (sendMessage), faqat o'ziga
        javoblar.append({'ok': True, 'result': {'message_id': 0, 'receiver_user': {'id': 557}}})
        teng(bot.kanal_xush_kelibsiz(_cm(username='nuqta_tech_mobile', uid=557)), 'yuborildi')
        s = sorovlar[-1]
        teng(s['url'].endswith('/sendMessage') and not s['files'], True, "yo'nalish kanali — rasmsiz matn")
        teng((s['json']['text'], s['json']['ephemeral_message_parameters']),
             (bot.YON_POST_MATN['mobile'], {'receiver_user_id': 557}), "mobile posti, faqat o'ziga")
        # 5) Telegram xatosi — adminga matni bilan; bir xil xato 10 daqiqada bir marta
        javoblar.append({'ok': False, 'description': 'Bad Request: not enough rights'})
        teng(bot.kanal_xush_kelibsiz(_cm(uid=558)), 'xato')
        teng('not enough rights' in xabarlar[-1][1], True, 'xato matni adminga')
        javoblar.append({'ok': False, 'description': 'Bad Request: not enough rights'})
        n = len(xabarlar)
        teng(bot.kanal_xush_kelibsiz(_cm(uid=559)), 'xato')
        teng(len(xabarlar), n, 'bir xil xato qayta yozilmaydi')
        teng(bot._xush['file_id'], '', 'xatodan keyin rasm qayta yuklanadi')
        # 6) «faqat o'ziga» emas, oddiy post bo'lib chiqsa — darhol o'chiriladi va to'xtaydi
        javoblar.append({'ok': True, 'result': {'message_id': 91, 'photo': [{'file_id': 'X'}]}})
        teng(bot.kanal_xush_kelibsiz(_cm(uid=560)), 'xato')
        teng(ochirilgan, [91], "hammaga chiqqan post o'chirildi")
        n = len(sorovlar)
        teng(bot.kanal_xush_kelibsiz(_cm(uid=561)), '')
        teng(len(sorovlar), n, "to'xtatildi")
    finally:
        bot.req, bot.send_msg, bot.delete_msg = asl
        bot._xush.update({'file_id': '', 'yuborilgan': {}, 'xato_vaqt': {}, 'ishladi': False, 'toxtatildi': False})


def _xush_marshrut():
    import asyncio
    chaqirildi = []
    asl = bot.kanal_xush_kelibsiz
    bot.kanal_xush_kelibsiz = lambda cm: chaqirildi.append(cm) or 'yuborildi'
    try:
        async def ish():
            await bot.handle_update({'update_id': 1, 'chat_member': _cm()})
            await asyncio.sleep(0.3)
        asyncio.run(ish())
        teng(len(chaqirildi), 1, 'chat_member → xush kelibsiz (fonda)')
    finally:
        bot.kanal_xush_kelibsiz = asl


sinov("BUGUN6 §2: xush kelibsiz — kimga (faqat TEST, faqat yangi a'zo), tugma url, allowed_updates", _xush_kimga)
sinov("BUGUN6 §2: yuborish — rasm yuklanadi / file_id, takror yo'q, xato adminga, hammaga chiqsa o'chadi", _xush_yuborish)
sinov('BUGUN6 §2: webhook chat_member → xush kelibsiz', _xush_marshrut)


# ═══ BUGUN10 §3b (2026-09-24): istakka javob — admin «🔔 Yangi istak» xabariga reply → mijozga ═══
# Apps Script (IstakXabar.gs) yuboradigan xabarning Telegram'dagi ko'rinishi (HTML teglarsiz — reply_to_message.text)
ISTAK_XABAR = ("🔔 Yangi istak — karta · G'iloflar\n💬 Pixel 9 Pro uchun MagSafe g'ilof\n👤 Ali Valiyev · @ali\n"
               "📱 Telefoni: Google Pixel 9 Pro\n🌐 uz\n🆔 555\n↩️ Javob berish: shu xabarga «Reply» qilib yozing — bot mijozga yuboradi")


def _istak_reply(text=ISTAK_XABAR, username=None, is_bot=True):
    return {'message_id': 40, 'from': {'id': 1, 'is_bot': is_bot, 'username': username or bot.BOT_USERNAME}, 'text': text}


def _istak_manzil():
    # Xabarni Apps Script yozadi — belgi va qator boshlari ikkala tomonda bir xil bo'lishi shart
    with open(os.path.join(ILDIZ, 'apps-script', 'IstakXabar.gs'), encoding='utf-8') as f:
        kod = f.read()
    teng([("const ISTAK_XABAR_BELGI = '%s'" % bot.ISTAK_BELGI) in kod, "'🆔 <code>'" in kod, "'🌐 '" in kod, "'💬 '" in kod],
         [True, True, True, True], 'IstakXabar.gs bilan mos')
    teng(bot.istak_javob_manzil(_istak_reply()), {'id': 555, 'til': 'uz', 'matn': "Pixel 9 Pro uchun MagSafe g'ilof"})
    ru = ISTAK_XABAR.replace('🌐 uz', '🌐 ru')
    teng(bot.istak_javob_manzil(_istak_reply(ru))['til'], 'ru', 'til ru')
    # brauzer / imzosiz — 🆔 qatori yo'q: bizning xabar, lekin mijoz id si yo'q
    imzosiz = ISTAK_XABAR.replace('🆔 555\n', '')
    teng(bot.istak_javob_manzil(_istak_reply(imzosiz))['id'], None, "🆔 yo'q")
    # boshqa narsa — None (eski yo'l): oddiy bot xabari, begona bot, odam, bo'sh
    teng(bot.istak_javob_manzil(_istak_reply('✅ №248 kanalga chiqdi\n🆔 555')), None, 'boshqa bot xabari')
    teng(bot.istak_javob_manzil(_istak_reply(username='boshqa_bot')), None, 'begona bot')
    teng(bot.istak_javob_manzil(_istak_reply(is_bot=False)), None, "odam yozgan (masalan forward)")
    teng(bot.istak_javob_manzil(None), None, "reply yo'q")
    # 🆔 faqat o'z qatorida — matn ichidagi «🆔 999» hisobga olinmaydi
    teng(bot.istak_javob_manzil(_istak_reply(imzosiz.replace("g'ilof", "g'ilof 🆔 999")))['id'], None, "matn ichidagi 🆔")


def _istak_sarlavha():
    teng(bot.istak_javob_sarlavha({'til': 'uz', 'matn': 'Pixel <9>'}), "📩 <b>Nuqta tech javobi</b>\nSiz so'ragan: «Pixel &lt;9&gt;»")
    teng(bot.istak_javob_sarlavha({'til': 'ru', 'matn': 'Pixel 9'}), '📩 <b>Ответ Nuqta tech</b>\nНа ваш запрос: «Pixel 9»')
    teng(bot.istak_javob_sarlavha({'til': 'uz', 'matn': ''}), '📩 <b>Nuqta tech javobi</b>')


def _istak_yuborish():
    asl = bot.req
    sorovlar, javoblar = [], []

    class _Req:
        @staticmethod
        def post(url, json=None, data=None, files=None, timeout=None):
            sorovlar.append({'url': url.rsplit('/', 1)[1], 'json': json})
            return _Javob(javoblar.pop(0) if javoblar else {'ok': True})

    bot.req = _Req
    try:
        manzil = bot.istak_javob_manzil(_istak_reply())
        adm = bot.ADMIN_ID
        # 1) matn — mijozga bitta xabar (sarlavha + javob), adminga «✅», admin javobiga reply bo'lib
        teng(bot.istak_javob_yubor(adm, {'message_id': 41, 'text': 'Bor! 35$ <tez>'}, manzil), 'yuborildi')
        teng(sorovlar[0], {'url': 'sendMessage', 'json': {'chat_id': 555, 'parse_mode': 'HTML',
             'text': "📩 <b>Nuqta tech javobi</b>\nSiz so'ragan: «Pixel 9 Pro uchun MagSafe g'ilof»\n\nBor! 35$ &lt;tez&gt;"}})
        teng((sorovlar[1]['json']['chat_id'], sorovlar[1]['json']['text'], sorovlar[1]['json']['reply_parameters']['message_id']),
             (adm, '✅ Mijozga yuborildi', 41), 'adminga')
        # 2) rasm (izoh bilan) — copyMessage, sarlavha izohda
        del sorovlar[:]
        teng(bot.istak_javob_yubor(adm, {'message_id': 42, 'photo': [{'file_id': 'x'}], 'caption': 'Mana'}, manzil), 'yuborildi')
        teng((sorovlar[0]['url'], sorovlar[0]['json']['from_chat_id'], sorovlar[0]['json']['message_id'],
              sorovlar[0]['json']['caption'].endswith('\n\nMana')), ('copyMessage', adm, 42, True), 'rasm')
        # 3) ovozli xabar — avval sarlavha, keyin nusxa (izohsiz)
        del sorovlar[:]
        bot.istak_javob_yubor(adm, {'message_id': 43, 'voice': {'file_id': 'v'}}, manzil)
        teng([s['url'] for s in sorovlar], ['sendMessage', 'copyMessage', 'sendMessage'], 'ovozli')
        teng('caption' in sorovlar[1]['json'], False)
        # 4) mijoz botni bloklagan — adminga sababi
        del sorovlar[:]
        javoblar.append({'ok': False, 'description': 'Forbidden: bot was blocked by the user'})
        teng(bot.istak_javob_yubor(adm, {'message_id': 44, 'text': 'Salom'}, manzil), 'xato')
        teng(sorovlar[-1]['json']['text'], '❌ Yuborilmadi: mijoz botni bloklagan')
        # 5) 🆔 yo'q (brauzer) — mijozga hech narsa ketmaydi, adminga tushuntirish
        del sorovlar[:]
        teng(bot.istak_javob_yubor(adm, {'message_id': 45, 'text': 'Salom'}, {'id': None, 'til': 'uz', 'matn': 'x'}), 'id yoq')
        teng((len(sorovlar), sorovlar[0]['json']['chat_id'], 'brauzerdan' in sorovlar[0]['json']['text']), (1, adm, True))
    finally:
        bot.req = asl


def _istak_marshrut():
    import asyncio
    chaqirildi, rasm, oddiy = [], [], []
    asl = (bot.istak_javob_yubor, bot.handle_admin_photo, bot.send_msg)
    bot.istak_javob_yubor = lambda chat, msg, manzil: chaqirildi.append((chat, msg.get('message_id'), manzil['id'])) or 'yuborildi'
    bot.send_msg = lambda chat, text, keyboard=None: oddiy.append(chat)   # «Tushunmadim» javobi — tarmoqqa chiqmasin

    async def soxta_rasm(chat_id, file_id, mgid, mid=0):   # jonli kod: 4-parametr mid (xabar id)
        rasm.append(file_id)
    bot.handle_admin_photo = soxta_rasm
    adm = bot.ADMIN_ID
    try:
        async def ish(msg):
            await bot.handle_update({'update_id': 1, 'message': msg})
            await asyncio.sleep(0.3)
        # admin istakka rasm bilan javob — chala e'lon EMAS, mijozga
        asyncio.run(ish({'message_id': 50, 'chat': {'id': adm}, 'from': {'id': adm}, 'photo': [{'file_id': 'p1'}],
                         'reply_to_message': _istak_reply()}))
        teng((chaqirildi, rasm), ([(adm, 50, 555)], []), 'rasm bilan javob')
        # boshqa odam shu xabarga reply qilsa (imkoni yo'q, lekin) — javob ketmaydi
        asyncio.run(ish({'message_id': 51, 'chat': {'id': 777}, 'from': {'id': 777}, 'text': 'salom',
                         'reply_to_message': _istak_reply()}))
        teng((len(chaqirildi), oddiy), (1, [777]), "faqat admin (begona — oddiy «Tushunmadim» javobi)")
        # admin oddiy rasm (reply'siz) — eski yo'l: chala e'lon
        asyncio.run(ish({'message_id': 52, 'chat': {'id': adm}, 'from': {'id': adm}, 'photo': [{'file_id': 'p2'}]}))
        teng((len(chaqirildi), rasm), (1, ['p2']), "reply'siz rasm — eski yo'l")
    finally:
        bot.istak_javob_yubor, bot.handle_admin_photo, bot.send_msg = asl


sinov("BUGUN10 §3b: «🔔 Yangi istak» xabarini taniydi — mijoz id (🆔), til, istak; boshqa xabar / begona — yo'q", _istak_manzil)
sinov('BUGUN10 §3b: sarlavha mijoz tilida, istagi bilan, HTML xavfsiz', _istak_sarlavha)
sinov("BUGUN10 §3b: yuborish — matn bitta xabar, rasm nusxasi izohi bilan, ovozli — sarlavha + nusxa; natija adminga", _istak_yuborish)
sinov("BUGUN10 §3b: webhook — admin reply → mijozga (rasm chala e'lon bo'lmaydi); boshqa odam — yo'q", _istak_marshrut)


# ═══ BUGUN16 §1 — inline rejim («@bot 248», «@bot pixel 10 pro xl») ═══
# Nega kerak: admin kanaldagi postni istalgan chatga yuboradi. Sotilgan e'lon
# chiqsa — mijozga yo'q telefon taklif qilinadi; rasm URL bilan ketsa Telegram
# butun javobni rad etadi (inline'da faqat file_id).
_IN_MODELS = {
    'p10pxl': {'id': 'p10pxl', 'nameUz': 'Google Pixel 10 Pro XL', 'nameRu': 'Google Pixel 10 Pro XL'},
    'p9': {'id': 'p9', 'nameUz': 'Google Pixel 9', 'nameRu': 'Google Pixel 9'},
    'ip15': {'id': 'ip15', 'nameUz': 'iPhone 15', 'nameRu': 'Айфон 15'},
}


def _in_elon(num, spec, created, **k):
    e = dict(_ELON, num=num, specId=spec, nameUz='', nameRu='', created=created,
             images='["https://ik.imagekit.io/x/%d-a.jpg","https://ik.imagekit.io/x/%d-b.jpg"]' % (num, num))
    e.update(k)
    return e


_IN_BY_NUM = {str(e['num']): e for e in [
    _in_elon(248, 'p10pxl', '2026-09-20T10:00:00.000Z'),
    _in_elon(250, 'p10pxl', '2026-09-22T10:00:00.000Z', nameUz='Pixel 10 Pro XL (GrapheneOS)'),
    _in_elon(251, 'p9', '2026-09-23T10:00:00.000Z'),
    _in_elon(15, 'p9', '2026-09-01T10:00:00.000Z'),
    _in_elon(252, 'ip15', '2026-09-24T10:00:00.000Z'),
    _in_elon(253, 'p10pxl', '2026-09-24T11:00:00.000Z', status='sold'),
    _in_elon(254, 'p10pxl', '2026-09-24T12:00:00.000Z', status='deleted'),
    _in_elon(255, 'p10pxl', '2026-09-24T13:00:00.000Z', status='waited'),
]}


def _in_nums(q):
    return [e['num'] for e in bot.inline_topish(q, _IN_BY_NUM, _IN_MODELS)]


def _inline_topish():
    teng(_in_nums(''), [252, 251, 250, 248, 15], "bo'sh — hamma faol, yangisi birinchi; sotilgan/o'chirilgan/kutilayotgan yo'q")
    teng(_in_nums('248'), [248], 'raqam')
    teng(_in_nums('#250'), [250], '#raqam')
    teng(_in_nums('№ 251'), [251], '№raqam')
    teng(_in_nums('253'), [], "sotilgan raqam — yo'q")
    teng(_in_nums('#9999'), [], "yo'q raqam")
    teng(_in_nums('pixel 10 pro xl'), [250, 248], "nom — hamma Pixel 10 Pro XL (o'z nomi yoki model nomi)")
    teng(_in_nums('PIXEL 10 PRO XL'), [250, 248], 'katta harf')
    teng(_in_nums('pixel10proxl'), [250, 248], "bo'shliqsiz")
    teng(_in_nums('  xl   pixel '), [250, 248], "so'zlar tartibi, ortiqcha bo'shliq")
    teng(_in_nums('айфон 15'), [252], 'ruscha nom')
    teng(_in_nums('15'), [15, 252], 'son: №15 birinchi, keyin nomida 15 borlar')
    teng(_in_nums('grapheneos'), [250], "e'lonning o'z nomi")
    teng(_in_nums('samsung'), [], "yo'q")
    # BUGUN17 §1: nomga brend qo'shilmaydi, lekin «anker nano» qidiruvi baribir topadi
    ank = {'ch45': {'id': 'ch45', 'nameUz': 'Nano 45W', 'brand': 'Anker'}}
    nomlar = bot.inline_nomlari({'specId': 'ch45', 'nameUz': ''}, ank)
    teng(nomlar[0], 'Nano 45W', "ko'rinadigan nom — yozilganidek")
    teng('Anker Nano 45W' in nomlar, True, 'qidiruvda brend + nom')
    teng(any(n.startswith('NoName') for n in bot.inline_nomlari({'specId': 'g'}, {'g': {'nameUz': 'Gilof', 'brand': 'NoName'}})), False, "NoName qidiruvga qo'shilmaydi")


def _inline_tur():
    """9000: «@bot telefon» — nomda «telefon» yo'q, lekin bo'limi telefon; kamera, g'ilof, zaryad — o'z bo'limida."""
    asl = list(bot._ELON_CACHE.get('series') or [])
    asl_t = bot._ELON_CACHE.get('turkumlar')
    bot._ELON_CACHE['series'] = [{'key': 'p10s', 'type': 'phone'}, {'key': 'ins', 'type': 'camera'},
                                 {'key': 'gil', 'type': 'case'}, {'key': 'zar', 'type': 'accessory', 'turkum': 'charger'}]
    bot._ELON_CACHE['turkumlar'] = [{'key': 'charger', 'labelUz': 'Zaryadlovchilar', 'labelRu': 'Зарядные устройства',
                                     'type': 'accessory'}]
    md = {'p10': {'id': 'p10', 'series': 'p10s', 'nameUz': 'Google Pixel 10', 'nameRu': 'Google Pixel 10'},
          'x5': {'id': 'x5', 'series': 'ins', 'nameUz': 'Insta360 X5'},
          'g1': {'id': 'g1', 'series': 'gil', 'nameUz': 'Pixel 10 Spigen'},
          'z1': {'id': 'z1', 'series': 'zar', 'nameUz': 'Anker Nano 45W'}}
    bn = {str(e['num']): e for e in [_in_elon(301, 'p10', '2026-10-01T10:00:00.000Z'),
                                     _in_elon(302, 'x5', '2026-10-02T10:00:00.000Z'),
                                     _in_elon(303, 'g1', '2026-10-03T10:00:00.000Z'),
                                     _in_elon(304, 'z1', '2026-10-04T10:00:00.000Z'),
                                     _in_elon(305, 'p10', '2026-10-05T10:00:00.000Z', status='sold')]}
    n = lambda q: [e['num'] for e in bot.inline_topish(q, bn, md)]
    try:
        teng(n('telefon'), [301], "telefon — faqat telefon bo'limi, sotilgani yo'q")
        teng(n('Telefonlar'), [301], "ko'plik, katta harf")
        teng(n('смартфон'), [301], 'ruscha')
        teng(n('telefon pixel'), [301], "bo'lim + nom — g'ilof (nomida Pixel) kirmaydi")
        teng(n('pixel'), [303, 301], "nom bo'yicha — g'ilof ham")
        teng(n('telefon samsung'), [], "bo'lim bor, nom yo'q")
        teng(n('kamera'), [302], 'kamera')
        teng(n("g'ilof"), [303], "g'ilof (apostrof farqsiz)")
        teng(n('чехол'), [303], 'чехол')
        teng(n('aksessuar'), [304], 'aksessuar')
        teng(n('zaryad'), [304], "turkum nomi (Turkumlar varag'i) — nomda yo'q")
        teng(n('заряд'), [304], 'turkum — ruscha')
        teng(n('za'), [], "2 harf — turkum nomidan qidirilmaydi")
        # kesh: ikkinchi so'rov nomlarni qayta hisoblamaydi; jadval yangilansa — yangidan
        hisob = []
        asl_nom = bot.inline_nomlari
        bot.inline_nomlari = lambda e, m: hisob.append(1) or asl_nom(e, m)
        try:
            bot._INLINE_IDX['v'] = None
            n('telefon'); bir = len(hisob)
            n('kamera')
            teng(len(hisob), bir, "kesh — 2-so'rovda nomlar qayta hisoblanmadi")
            bot._ELON_CACHE['series'] = list(bot._ELON_CACHE['series'])
            n('telefon')
            teng(len(hisob), 2 * bir, 'seriyalar yangilansa — kesh yangidan')
        finally:
            bot.inline_nomlari = asl_nom
    finally:
        bot._ELON_CACHE['series'] = asl
        bot._ELON_CACHE['turkumlar'] = asl_t


def _inline_natija():
    asl = dict(bot._RASM_FID)
    asl_belgi = bot.KEYINGI_BELGI
    try:
        bot.KEYINGI_BELGI = False       # belgisiz (eski) holat; belgili — _keyingi_belgi / _fid_jadval
        bot._RASM_FID.clear()
        e = _IN_BY_NUM['248']
        # 4703: file_id yo'q — natija yo'q (boshqa ko'rinish — karta — yo'q; keyingi so'rovda rich)
        teng(bot.inline_natija(e, _IN_MODELS), None, "yuklanmagan — natija yo'q")
        teng(hasattr(bot, '_inline_karta') or hasattr(bot, '_inline_kanal_karta') or hasattr(bot, '_tc_tg_html'), False,
             "4703: eski karta ko'rinishi kodda qolmadi")
        # bitta rasm yuklangan — hali yo'q
        bot._RASM_FID['https://ik.imagekit.io/x/248-a.jpg'] = 'FA'
        teng(bot.inline_natija(e, _IN_MODELS), None, "yarim yuklangan — natija yo'q")
        bot._RASM_FID['https://ik.imagekit.io/x/248-b.jpg'] = 'FB'
        r = bot.inline_natija(e, _IN_MODELS)
        teng((r['type'], r['id'], r['title']), ('article', 'r248', 'Google Pixel 10 Pro XL (128GB) Obsidian Black'), 'rich')
        teng(r['thumbnail_url'], 'https://ik.imagekit.io/x/248-a.jpg?tr=w-200,q-70', 'kichik rasm')
        rm = r['input_message_content']['rich_message']
        teng(rm['media'], [{'id': 'r0', 'media': {'type': 'photo', 'media': 'FA'}},
                           {'id': 'r1', 'media': {'type': 'photo', 'media': 'FB'}}], 'media — tartib bilan file_id')
        kanal = bot.build_rich_html(e, _IN_MODELS, premium=False)
        kutilgan = kanal.replace('https://ik.imagekit.io/x/248-a.jpg', 'tg://photo?id=r0').replace(
            'https://ik.imagekit.io/x/248-b.jpg', 'tg://photo?id=r1')
        teng(rm['html'], kutilgan, "kanal posti bilan AYNAN bir xil (faqat rasm manzili file_id)")
        teng('ik.imagekit.io' in rm['html'], False, "html'da URL qolmadi")
        teng('<tg-emoji' in rm['html'], False, 'premium emoji yo\'q (kanaldagidek)')
        teng('https://t.me/%s"' % bot.YON_KANAL['mobile'][1] in rm['html'], True, "kanal havolasi sozlamadan (e'lon yo'nalishining kanali — YON_KANAL, 2026-10-07)")
        # rasmsiz e'lon — natija yo'q
        teng(bot.inline_natija(dict(e, images='[]'), _IN_MODELS), None, 'rasmsiz')
    finally:
        bot.KEYINGI_BELGI = asl_belgi
        bot._RASM_FID.clear()
        bot._RASM_FID.update(asl)


def _rich_rasm_src():
    """rasm_src berilmasa — eski natija (kanal posti o'zgarmaydi)."""
    teng(bot.build_rich_html(_RICH_ELON, _RICH_MODELS, rasm_src=None), bot.build_rich_html(_RICH_ELON, _RICH_MODELS), 'sukut')
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS, rasm_src={'https://ik.imagekit.io/x/b.jpg': 'tg://photo?id=r1'})
    teng('<img src="https://ik.imagekit.io/x/a.jpg"/><img src="tg://photo?id=r1"/>' in h, True, 'faqat berilgani almashadi')


def _rasm_yuklash():
    """Rasm ovozsiz yuboriladi → eng katta file_id → xabarlar darhol o'chiriladi."""
    asl = (bot.req, bot.time.sleep, dict(bot._RASM_FID), dict(bot._RASM_XATO))
    sorovlar, javoblar = [], []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob(javoblar.pop(0) if javoblar else {'ok': True, 'result': True})

    def foto(mid, fid):
        return {'message_id': mid, 'photo': [{'file_id': fid + '_kichik'}, {'file_id': fid}]}

    bot.req = _Req
    bot.time.sleep = lambda s: None
    try:
        bot._RASM_FID.clear(); bot._RASM_XATO.clear()
        a, b = 'https://ik.imagekit.io/x/a.jpg', 'https://ik.imagekit.io/x/b.jpg'
        # albom
        javoblar.append({'ok': True, 'result': [foto(11, 'FA'), foto(12, 'FB')]})
        bot._rasm_yubor([a, b])
        m, j = sorovlar[0]
        teng((m, j['chat_id'], j['disable_notification']), ('sendMediaGroup', bot.RASM_YUKLASH_CHAT, True), 'albom, ovozsiz')
        teng(j['media'][0], {'type': 'photo', 'media': a + '?tr=w-1600,q-85'}, 'katta, lekin kichraytirilgan')
        teng((bot._RASM_FID[a], bot._RASM_FID[b]), ('FA', 'FB'), 'eng katta file_id')
        teng(sorovlar[1], ('deleteMessages', {'chat_id': bot.RASM_YUKLASH_CHAT, 'message_ids': [11, 12]}), "darhol o'chirildi")
        teng(bot.CHANNEL in (j['chat_id'],), False, 'kanalga emas')
        # albom rad etildi (bitta buzuq rasm) — bittalab; buzuqi xato ro'yxatiga
        sorovlar.clear(); bot._RASM_FID.clear()
        c = 'https://ik.imagekit.io/x/c.jpg'
        javoblar.extend([{'ok': False, 'description': 'wrong file'},
                         {'ok': True, 'result': foto(21, 'FA2')}, {'ok': True, 'result': True},
                         {'ok': False, 'description': 'wrong file'}])
        bot._rasm_yubor([a, c])
        teng([s[0] for s in sorovlar], ['sendMediaGroup', 'sendPhoto', 'deleteMessages', 'sendPhoto'], 'bittalab')
        teng((bot._RASM_FID.get(a), c in bot._RASM_FID, c in bot._RASM_XATO), ('FA2', False, True), 'natija')
        # 429 — kutib qayta
        sorovlar.clear()
        javoblar.extend([{'ok': False, 'error_code': 429, 'parameters': {'retry_after': 3}},
                         {'ok': True, 'result': foto(31, 'FB3')}])
        bot._rasm_yubor([b])
        teng([s[0] for s in sorovlar], ['sendPhoto', 'sendPhoto', 'deleteMessages'], '429 dan keyin qayta')
        teng(bot._RASM_FID[b], 'FB3', 'olindi')
        # navbat: bori / xatosi (1 soat) qayta qo'yilmaydi
        with bot._rasm_lock:
            bot._rasm_navbat.clear(); bot._rasm_kutilmoqda.clear()
        bot.rasm_navbatga([a, b, c, 'https://ik.imagekit.io/x/d.jpg', 'https://ik.imagekit.io/x/d.jpg'], ishga=False)
        teng(bot._rasm_navbat, ['https://ik.imagekit.io/x/d.jpg'], "faqat yangisi, bir marta")
        bot._RASM_XATO[c] = bot.time.time() - 4000
        bot.rasm_navbatga([c], ishga=False)
        teng(bot._rasm_navbat[0], c, "1 soatdan keyin qayta, navbat boshiga")
        # fon ipi: 12 rasm → 10 + 2, navbat bo'shaydi, ip to'xtaydi
        sorovlar.clear(); bot._RASM_XATO.clear()
        with bot._rasm_lock:
            bot._rasm_navbat.clear(); bot._rasm_kutilmoqda.clear()
        urls = ['https://ik.imagekit.io/x/w%d.jpg' % i for i in range(12)]
        javoblar.extend([{'ok': True, 'result': [foto(100 + i, 'W%d' % i) for i in range(10)]}, {'ok': True, 'result': True},
                         {'ok': True, 'result': [foto(110 + i, 'W%d' % (10 + i)) for i in range(2)]}, {'ok': True, 'result': True}])
        bot.rasm_navbatga(urls)
        oxiri = bot.time.monotonic() + 5
        while bot._rasm_ishchi['bor'] and bot.time.monotonic() < oxiri:
            pass
        teng(bot._rasm_ishchi['bor'], False, "ip to'xtadi")
        teng([s[0] for s in sorovlar], ['sendMediaGroup', 'deleteMessages', 'sendMediaGroup', 'deleteMessages'], '10 + 2')
        teng([bot._RASM_FID.get(u) for u in urls], ['W%d' % i for i in range(12)], 'hammasi file_id')
        teng((bot._rasm_navbat, bot._rasm_kutilmoqda), ([], set()), "navbat bo'sh")
    finally:
        bot.req, bot.time.sleep = asl[0], asl[1]
        bot._RASM_FID.clear(); bot._RASM_FID.update(asl[2])
        bot._RASM_XATO.clear(); bot._RASM_XATO.update(asl[3])
        with bot._rasm_lock:
            bot._rasm_navbat.clear(); bot._rasm_kutilmoqda.clear()


def _inline_marshrut():
    """webhook: inline_query → answerInlineQuery; 50 tadan sahifa; jadvalga va kanalga hech narsa yozilmaydi."""
    import asyncio
    asl = (bot.req, bot.INLINE_KUTISH, bot.rasm_navbatga, dict(bot._ELON_CACHE), bot.get_products, dict(bot._RASM_FID))
    sorovlar = []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob({'ok': True, 'result': True})

    kop = {str(n): _in_elon(n, 'p9', '2026-09-%02dT10:00:00.000Z' % (1 + n % 28)) for n in range(1000, 1070)}
    bot.req = _Req
    bot.INLINE_KUTISH = 0.01
    bot.rasm_navbatga = lambda urls, ishga=True: None      # Telegram'ga rasm yuborilmaydi
    bot.get_products = lambda: (_ for _ in ()).throw(AssertionError("Sheets so'raldi"))
    bot._ELON_CACHE.update({'by_num': kop, 'models': _IN_MODELS, 'time': 1.0})
    try:
        # 4703: rasmi hali yuklanmagan e'lon natijada yo'q, kesh 0 (keyingi so'rovda chiqadi)
        asyncio.run(bot.handle_update({'update_id': 0, 'inline_query': {'id': 'q0', 'query': '', 'offset': '', 'from': {'id': 7}}}))
        j = sorovlar[0][1]
        teng((len(j['results']), j['cache_time']), (0, 0), "yuklanmagan — natija yo'q, kesh 0")
        sorovlar.clear()
        for e in kop.values():
            for k in bot.inline_kalitlari(e):
                bot._RASM_FID[k] = 'F'
        asyncio.run(bot.handle_update({'update_id': 1, 'inline_query': {'id': 'q1', 'query': '', 'offset': '', 'from': {'id': 7}}}))
        teng([s[0] for s in sorovlar], ['answerInlineQuery'], "faqat javob (kanalga/jadvalga hech narsa)")
        j = sorovlar[0][1]
        teng((j['inline_query_id'], len(j['results']), j['next_offset'], j['cache_time']), ('q1', 50, '50', 30), '1-sahifa')
        teng({'rich_message' in r['input_message_content'] for r in j['results']}, {True}, 'hammasi kanal rich posti')
        teng(len({r['id'] for r in j['results']}), 50, 'id takrorlanmaydi')
        sorovlar.clear()
        asyncio.run(bot.handle_update({'update_id': 2, 'inline_query': {'id': 'q2', 'query': '', 'offset': '50', 'from': {'id': 7}}}))
        j = sorovlar[0][1]
        teng((len(j['results']), j['next_offset']), (20, ''), "2-sahifa — oxirgi")
        sorovlar.clear()
        asyncio.run(bot.handle_update({'update_id': 3, 'inline_query': {'id': 'q3', 'query': '1005', 'offset': '', 'from': {'id': 7}}}))
        teng([r['id'] for r in sorovlar[0][1]['results']], ['r1005'], 'raqam bilan')
    finally:
        bot.req, bot.INLINE_KUTISH, bot.rasm_navbatga = asl[0], asl[1], asl[2]
        bot._ELON_CACHE.clear(); bot._ELON_CACHE.update(asl[3])
        bot.get_products = asl[4]
        bot._RASM_FID.clear(); bot._RASM_FID.update(asl[5])


def _inline_rad():
    """4703: Telegram rich natijani rad etsa — boshqa ko'rinishdagi karta bilan qayta javob YO'Q (faqat log)."""
    import asyncio
    asl = (bot.req, bot.INLINE_KUTISH, bot.rasm_navbatga, dict(bot._ELON_CACHE), dict(bot._RASM_FID), bot.KEYINGI_BELGI)
    bot.KEYINGI_BELGI = False
    sorovlar = []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob({'ok': False, 'description': 'Bad Request'} if len(sorovlar) == 1 else {'ok': True, 'result': True})

    bot.req = _Req
    bot.INLINE_KUTISH = 0.01
    bot.rasm_navbatga = lambda urls, ishga=True: None
    bot._ELON_CACHE.update({'by_num': {'248': _IN_BY_NUM['248']}, 'models': _IN_MODELS, 'time': 1.0})
    bot._RASM_FID.update({'https://ik.imagekit.io/x/248-a.jpg': 'FA', 'https://ik.imagekit.io/x/248-b.jpg': 'FB'})
    try:
        asyncio.run(bot.handle_update({'update_id': 9, 'inline_query': {'id': 'q9', 'query': '248', 'offset': '', 'from': {'id': 7}}}))
        teng([s[0] for s in sorovlar], ['answerInlineQuery'], 'rad — kartali qayta javob yo\'q')
        r1 = sorovlar[0][1]['results']
        teng([(r['type'], r['id'], 'rich_message' in r['input_message_content']) for r in r1], [('article', 'r248', True)], 'faqat rich')
    finally:
        bot.req, bot.INLINE_KUTISH, bot.rasm_navbatga = asl[0], asl[1], asl[2]
        bot._ELON_CACHE.clear(); bot._ELON_CACHE.update(asl[3])
        bot._RASM_FID.clear(); bot._RASM_FID.update(asl[4])
        bot.KEYINGI_BELGI = asl[5]


def _rasm_test_kanal():
    """BUGUN19 §1 (S130 = b): rasm TEST kanalga ovozsiz, darhol o'chiriladi; kanal rad etsa — lichkaga; rasm xatosida — yo'q."""
    asl = (bot.req, bot.time.sleep, dict(bot._RASM_FID), dict(bot._RASM_XATO), dict(bot._RASM_CHAT))
    sorovlar, javoblar = [], []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob(javoblar.pop(0) if javoblar else {'ok': True, 'result': True})

    def foto(mid, fid):
        return {'message_id': mid, 'photo': [{'file_id': fid + '_kichik'}, {'file_id': fid}]}

    bot.req = _Req
    bot.time.sleep = lambda s: None
    a = 'https://ik.imagekit.io/x/t19a.jpg'
    try:
        teng((bot.RASM_YUKLASH_CHAT, bot._RASM_ZAXIRA_CHAT), (bot.TEST_CHANNEL, bot.ADMIN_ID), 'TEST kanal, zaxira — lichka')
        teng(bot.RASM_YUKLASH_CHAT == bot.CHANNEL, False, 'asosiy kanalga emas')
        # oddiy: TEST kanal, ovozsiz, darhol o'chiriladi
        bot._RASM_FID.clear(); bot._RASM_XATO.clear(); bot._RASM_CHAT['id'] = bot.RASM_YUKLASH_CHAT
        javoblar.append({'ok': True, 'result': foto(501, 'T1')})
        bot._rasm_yubor([a])
        teng([(s[0], s[1]['chat_id']) for s in sorovlar], [('sendPhoto', bot.TEST_CHANNEL), ('deleteMessages', bot.TEST_CHANNEL)], 'TEST kanal')
        teng((sorovlar[0][1]['disable_notification'], sorovlar[1][1]['message_ids'], bot._RASM_FID[a]), (True, [501], 'T1'), "ovozsiz, o'chirildi, file_id")
        # rasm buzuq (chat emas) — lichkaga o'tmaydi
        sorovlar.clear(); bot._RASM_FID.clear()
        javoblar.append({'ok': False, 'error_code': 400, 'description': 'Bad Request: wrong file identifier/HTTP URL specified'})
        bot._rasm_yubor([a])
        teng(([s[0] for s in sorovlar], bot._RASM_CHAT['id'], a in bot._RASM_XATO), (['sendPhoto'], bot.TEST_CHANNEL, True), "rasm xatosi — kanal o'zgarmaydi")
        # kanal rad etdi (bot a'zo emas) — lichkaga, ovozsiz; keyingisi ham lichkaga
        sorovlar.clear(); bot._RASM_XATO.clear()
        javoblar.extend([{'ok': False, 'error_code': 403, 'description': 'Forbidden: bot is not a member of the channel chat'},
                         {'ok': True, 'result': foto(7, 'L1')}, {'ok': True, 'result': True}])
        bot._rasm_yubor([a])
        teng([(s[0], s[1]['chat_id']) for s in sorovlar],
             [('sendPhoto', bot.TEST_CHANNEL), ('sendPhoto', bot.ADMIN_ID), ('deleteMessages', bot.ADMIN_ID)], 'zaxira — lichka')
        teng((sorovlar[1][1]['disable_notification'], bot._RASM_FID[a], bot._RASM_CHAT['id']), (True, 'L1', bot.ADMIN_ID), 'ovozsiz, eslab qoldi')
        # o'chirib bo'lmadi (huquq yo'q) — file_id baribir olinadi, yiqilmaydi
        sorovlar.clear(); bot._RASM_FID.clear(); bot._RASM_CHAT['id'] = bot.RASM_YUKLASH_CHAT
        javoblar.extend([{'ok': True, 'result': foto(502, 'T2')}, {'ok': False, 'description': "Bad Request: message can't be deleted"}])
        bot._rasm_yubor([a])
        teng((bot._RASM_FID.get(a), [s[0] for s in sorovlar]), ('T2', ['sendPhoto', 'deleteMessages']), "o'chmasa ham file_id bor")
    finally:
        bot.req, bot.time.sleep = asl[0], asl[1]
        bot._RASM_FID.clear(); bot._RASM_FID.update(asl[2])
        bot._RASM_XATO.clear(); bot._RASM_XATO.update(asl[3])
        bot._RASM_CHAT.clear(); bot._RASM_CHAT.update(asl[4])


def _keyingi_belgi():
    """BUGUN148 §2: 2+ rasmli e'londa 1-rasmga «›››» belgisi (kanal posti + inline); 1 rasmli / ImageKit bo'lmagan — yo'q."""
    e = _IN_BY_NUM['248']                      # 2 rasm
    a, b = 'https://ik.imagekit.io/x/248-a.jpg', 'https://ik.imagekit.io/x/248-b.jpg'
    src = bot.belgi_src(e)
    # 3184.9: belgi — logo rangidagi doira + chizilgan strelka (ik_canvas layer'lari, pastki o'ngda); 3184.8 gacha «›››» matni edi
    B = 'i-ik_canvas,bg-134E4A'
    teng(B in src[a], True, '1-rasmda belgi')
    teng('ik_canvas' in src[b], False, '2-rasmda belgi yoq')
    teng('l-image,i-kraken@@' in src[a], False, '6310: kanalga logotipsiz')
    teng(':l-image,' + B in src[a] and ',l-image,' + B not in src[a], True, 'resize/logo dan keyin `:`')
    bitta = dict(e, images='["https://ik.imagekit.io/x/solo.jpg"]')
    teng('ik_canvas' in bot.belgi_src(bitta)['https://ik.imagekit.io/x/solo.jpg'], False, '1 rasm — belgi yoq')
    teng(bot.keyingi_belgi('https://boshqa.uz/a.jpg'), 'https://boshqa.uz/a.jpg', "ImageKit emas — o'zgarmaydi")
    h = bot.build_rich_html(e, _IN_MODELS, premium=False, belgi=True)
    teng(h.count(B), 1, 'kanal posti: faqat 1-rasm')
    teng(bot.inline_kalitlari(e), [a + '#b', b], 'inline kalit: 1-rasm belgili')
    teng(bot.inline_kalitlari(bitta), ['https://ik.imagekit.io/x/solo.jpg'], 'inline kalit: 1 rasm — oddiy')
    teng(B in bot._fid_manba(a + '#b') and 'ik_canvas' not in bot._fid_manba(b), True, 'yuklanadigan manzil')


def _fid_jadval():
    """BUGUN148 §1: file_id jadvalga yoziladi; restartdan keyin jadvaldan olinadi — QAYTA YUKLANMAYDI; rasm almashsa tashlanadi."""
    import json as _j
    asl = (bot.req, bot.time.sleep, dict(bot._RASM_FID), dict(bot._RASM_XATO), dict(bot._RASM_EGA), dict(bot._ELON_CACHE),
           bot._sheets_update, dict(bot._RASM_CHAT))
    sorovlar, yozildi = [], []
    javob = []

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorovlar.append(url.rsplit('/', 1)[-1])
            return _Javob(javob.pop(0) if javob else {'ok': True, 'result': True})

    def foto(mid, fid):
        return {'message_id': mid, 'photo': [{'file_id': fid}]}

    bot.req = _Req
    bot.time.sleep = lambda s: None
    bot._sheets_update = lambda d: yozildi.append(d) or True
    e = dict(_IN_BY_NUM['248'])
    e.pop('rasm_file_id', None)
    a, b = 'https://ik.imagekit.io/x/248-a.jpg', 'https://ik.imagekit.io/x/248-b.jpg'
    try:
        # 1) yangi e'lon: yuklanadi -> jadvalga yoziladi
        bot._RASM_FID.clear(); bot._RASM_XATO.clear(); bot._RASM_EGA.clear(); bot._RASM_CHAT['id'] = bot.RASM_YUKLASH_CHAT
        bot._ELON_CACHE.update({'by_num': {'248': e}, 'models': _IN_MODELS, 'time': 1.0})
        with bot._rasm_lock:
            bot._rasm_navbat.clear(); bot._rasm_kutilmoqda.clear()
        teng(bot._fid_jadvaldan(e), {}, "jadval bo'sh")
        kal = bot.inline_kalitlari(e)
        javob.extend([{'ok': True, 'result': [foto(1, 'NA'), foto(2, 'NB')]}, {'ok': True, 'result': True}])
        bot._rasm_yubor(kal)
        bot._fid_saqla(kal)
        teng(len(yozildi), 1, 'jadvalga bir marta yozildi')
        ha, hb = bot._fid_h(bot._fid_manba(a + '#b')), bot._fid_h(bot._fid_manba(b))
        teng((yozildi[0]['num'], _j.loads(yozildi[0]['rasm_file_id'])), (248, {ha: 'NA', hb: 'NB'}), 'rasm_file_id: manzil izi -> file_id')
        teng(len(yozildi[0]['rasm_file_id']) < 200, True, "qisqa (GET so'roviga sig'adi)")
        teng(_j.loads(e['rasm_file_id']), {ha: 'NA', hb: 'NB'}, "xotiradagi e'lon yangilandi")
        # 2) RESTART: xotira bo'sh, jadval to'la — hech narsa yuklanmaydi
        bot._RASM_FID.clear(); bot._RASM_EGA.clear(); sorovlar.clear(); yozildi.clear()
        bot._fid_jadvaldan(e)
        bot.rasm_navbatga(bot.inline_kalitlari(e), ishga=False)
        teng((bot._rasm_navbat, sorovlar), ([], []), "restartdan keyin rasm QAYTA YUKLANMAYDI (navbat bo'sh, Telegram'ga so'rov yo'q)")
        r = bot.inline_natija(e, _IN_MODELS)
        teng([m['media']['media'] for m in r['input_message_content']['rich_message']['media']], ['NA', 'NB'], 'inline — jadvaldagi file_id')
        teng((sorovlar, yozildi), ([], []), "inline natija ham yuklamadi, jadvalga ham qayta yozmadi")
        # 3) 2-rasm almashtirildi: eskisi tashlanadi, faqat yangisi yuklanadi
        c = 'https://ik.imagekit.io/x/248-c.jpg'
        e2 = dict(e, images=_j.dumps([a, c]))
        bot._RASM_FID.clear(); bot._RASM_EGA.clear()
        teng(bot._fid_jadvaldan(e2), {ha: 'NA'}, "almashgan rasmning file_id si tashlandi")
        bot.rasm_navbatga(bot.inline_kalitlari(e2), ishga=False)
        teng(bot._rasm_navbat, [c], 'faqat yangi rasm yuklanadi')
        teng(b in bot._RASM_FID, False, "eski file_id xotirada yo'q")
        # 4) bitta rasmga qaytdi: belgili file_id ishlatilmaydi
        e3 = dict(e, images=_j.dumps([a]))
        bot._RASM_FID.clear(); bot._RASM_EGA.clear()
        teng(bot._fid_jadvaldan(e3), {}, "belgili file_id 1 rasmli e'longa tegishli emas")
    finally:
        bot.req, bot.time.sleep = asl[0], asl[1]
        bot._RASM_FID.clear(); bot._RASM_FID.update(asl[2])
        bot._RASM_XATO.clear(); bot._RASM_XATO.update(asl[3])
        bot._RASM_EGA.clear(); bot._RASM_EGA.update(asl[4])
        bot._ELON_CACHE.clear(); bot._ELON_CACHE.update(asl[5])
        bot._sheets_update = asl[6]
        bot._RASM_CHAT.clear(); bot._RASM_CHAT.update(asl[7])
        with bot._rasm_lock:
            bot._rasm_navbat.clear(); bot._rasm_kutilmoqda.clear()


def _fid_kanal_albom():
    """BUGUN148 (2-urinish): kanal posti va OLX albomi — 1-marta manzil bilan, Telegram bergan file_id jadvalga;
    keyingi safar (restartdan keyin ham) file_id bilan; file_id rad etilsa — manzil bilan qayta."""
    import json as _j
    asl = (bot.req, dict(bot._URL_FID), dict(bot._RASM_FID), dict(bot._RASM_EGA), dict(bot._ELON_CACHE),
           bot._sheets_update, bot.fid_saqla_fonda, bot.admin_joy, bot.send_msg, bot.send_rich, bot.edit_rich)
    sorovlar, yozildi, javob = [], [], []
    bot.send_rich, bot.edit_rich = _ASL_RICH

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob(javob.pop(0) if javob else {'ok': True, 'result': {'message_id': 9}})

    def rich_natija(*fidlar):
        return {'ok': True, 'result': {'message_id': 7, 'rich_message': {'blocks': [
            {'type': 'slideshow', 'blocks': [{'type': 'photo', 'photo': [{'file_id': f + '-kichik'}, {'file_id': f}]}
                                             for f in fidlar]},
            {'type': 'paragraph', 'text': 'x'}]}}}

    bot.req = _Req
    bot._sheets_update = lambda d: yozildi.append(d) or True
    bot.fid_saqla_fonda = bot._fid_num_saqla          # sinovda fon ipi emas — darhol
    bot.admin_joy = lambda nom: 111
    bot.send_msg = lambda *a, **k: None
    e = dict(_IN_BY_NUM['248'])
    e.pop('rasm_file_id', None)
    try:
        bot._URL_FID.clear(); bot._RASM_FID.clear(); bot._RASM_EGA.clear()
        bot._ELON_CACHE.update({'by_num': {'248': e}, 'models': _IN_MODELS, 'time': 1.0})
        km = bot.kanal_manbalari(e)
        # 1) birinchi post — manzillar bilan; natijadagi file_id olinadi, jadvalga yoziladi
        javob.append(rich_natija('KA', 'KB'))
        m, x = bot.kanal_rich_yubor(248, e, _IN_MODELS, '@test')
        teng((m, x), (7, ''), 'post ketdi')
        rich = sorovlar[0][1]['rich_message']
        teng(('media' in rich, 'ik.imagekit.io' in rich['html']), (False, True), '1-marta — manzil bilan')
        teng([bot._URL_FID.get(u) for u in km], ['KA', 'KB'], "natijadan eng katta file_id olindi")
        teng(_j.loads(yozildi[-1]['rasm_file_id']), {bot._fid_h(km[0]): 'KA', bot._fid_h(km[1]): 'KB'}, 'jadvalga yozildi')
        # 2) restart: xotira bo'sh, jadvaldan — tahrir file_id bilan, qayta yozilmaydi
        bot._URL_FID.clear(); sorovlar.clear(); yozildi.clear()
        javob.append({'ok': True, 'result': {'message_id': 7}})
        ok, x = bot.kanal_rich_yubor(248, e, _IN_MODELS, '@test', 7)
        rich = sorovlar[0][1]['rich_message']
        teng((ok, sorovlar[0][0]), (True, 'editMessageText'), 'tahrir')
        teng([md['media']['media'] for md in rich['media']], ['KA', 'KB'], 'tahrir — jadvaldagi file_id')
        teng(('tg://photo?id=r0' in rich['html'], 'ik.imagekit.io' in rich['html']), (True, False), "html'da manzil yo'q")
        teng(yozildi, [], 'jadvalga qayta yozilmadi')
        # 3) file_id rad etildi — manzil bilan qayta, yangi file_id
        sorovlar.clear()
        javob.extend([{'ok': False, 'description': 'Bad Request: wrong file identifier'}, rich_natija('KA2', 'KB2')])
        m, x = bot.kanal_rich_yubor(248, e, _IN_MODELS, '@test')
        teng((m, len(sorovlar), 'media' in sorovlar[1][1]['rich_message']), (7, 2, False), 'rad — manzil bilan qayta')
        teng(bot._URL_FID.get(km[0]), 'KA2', 'yangi file_id olindi')
        # 4) OLX albomi: 1-marta manzil, keyin file_id (2-rasm logoli — kanal postidagi bilan bir xil)
        sorovlar.clear(); yozildi.clear()
        am = bot.albom_manbalari(e)
        teng((am[1] == km[1], 'l-image' in am[1], 'l-image' in km[1]), (False, True, False), "albom 2-rasmi logoli, kanal 2-rasmi toza (#4107)")
        javob.extend([{'ok': True, 'result': {'message_id': 1}},
                      {'ok': True, 'result': [{'message_id': 2, 'photo': [{'file_id': 'AA'}]},
                                              {'message_id': 3, 'photo': [{'file_id': 'AB'}]}]}])
        teng(bot.olx_albom(248), (True, ''), 'albom ketdi')
        media = [md['media'] for md in sorovlar[1][1]['media']]
        teng(media, am, "1-marta — ikkalasi manzil bilan (kanal rasmi boshqa: asl o'lcham, #4107)")
        teng(bot._URL_FID.get(am[0]), 'AA', 'albom 1-rasmi file_id olindi')
        teng(bot._fid_h(am[0]) in _j.loads(yozildi[-1]['rasm_file_id']), True, 'jadvalga yozildi')
        sorovlar.clear()
        javob.extend([{'ok': True, 'result': {'message_id': 1}}, {'ok': True, 'result': []}])
        bot.olx_albom(248)
        teng([md['media'] for md in sorovlar[1][1]['media']], ['AA', 'AB'], 'keyingi albom — hammasi file_id (oxirgi olingani)')
        # 5) sayt saqlagan nusxada rasm_file_id yo'q — eskisi qoladi
        bot.elon_cache_put(dict(_IN_BY_NUM['248'], rasm_file_id=''))
        teng(bool(bot._ELON_CACHE['by_num']['248'].get('rasm_file_id')), True, "sayt saqlagani file_id'ni o'chirmadi")
    finally:
        bot.req = asl[0]
        bot._URL_FID.clear(); bot._URL_FID.update(asl[1])
        bot._RASM_FID.clear(); bot._RASM_FID.update(asl[2])
        bot._RASM_EGA.clear(); bot._RASM_EGA.update(asl[3])
        bot._ELON_CACHE.clear(); bot._ELON_CACHE.update(asl[4])
        bot._sheets_update, bot.fid_saqla_fonda, bot.admin_joy, bot.send_msg = asl[5], asl[6], asl[7], asl[8]
        bot.send_rich, bot.edit_rich = asl[9], asl[10]


sinov("BUGUN16 §1: inline qidiruv — bo'sh: hamma faol (yangisi birinchi); raqam; nom (uz/ru, harf, bo'shliq farqsiz); sotilgan yo'q", _inline_topish)
sinov("9000: inline — bo'lim so'zi (telefon / kamera / g'ilof / aksessuar, uz + ru), nomlar keshi", _inline_tur)
sinov("BUGUN16 §1: inline natija — faqat kanal rich posti (file_id bilan); yuklanmagan — yo'q (4703)", _inline_natija)
sinov('BUGUN16 §1: build_rich_html rasm_src — sukut o\'zgarmaydi', _rich_rasm_src)
sinov("BUGUN16 §1: rasm yuklash — ovozsiz, eng katta file_id, darhol o'chiriladi; buzuq rasm bittalab; 429; navbat", _rasm_yuklash)
sinov("BUGUN16 §1: webhook inline_query → answerInlineQuery, 50 tadan sahifa (next_offset)", _inline_marshrut)
sinov("BUGUN16 §1: rich rad etilsa — boshqa ko'rinishdagi karta yuborilmaydi (4703)", _inline_rad)
sinov("BUGUN148 §2: 2+ rasmli e'londa 1-rasmga «›››» belgisi (kanal posti + inline kalit)", _keyingi_belgi)
sinov("BUGUN148 §1: file_id jadvalga yoziladi, restartdan keyin QAYTA YUKLANMAYDI, rasm almashsa tashlanadi", _fid_jadval)
sinov("BUGUN148 §1 (2-urinish): kanal posti / tahriri va OLX albomi — file_id bilan; rad etilsa manzil bilan", _fid_kanal_albom)
sinov("BUGUN19 §1: rasm TEST kanalga ovozsiz, darhol o'chiriladi; kanal rad etsa — lichkaga; rasm xatosida — o'zgarmaydi", _rasm_test_kanal)

def _b33_guruh():
    g = bot.guruh_oqi('-1001234567890 post=12 olx=13 stat=14 mijoz=15 kollaj=16')
    teng(g, {'id': -1001234567890, 'post': 12, 'olx': 13, 'stat': 14, 'mijoz': 15, 'kollaj': 16}, "env qatori o'qiladi")
    teng(bot.guruh_qator(g), '-1001234567890 post=12 olx=13 stat=14 mijoz=15 kollaj=16', "/guruh yozib beradigan qator — o'sha")
    teng(bot.guruh_oqi(''), {}, "bo'sh — {}")
    teng(bot.guruh_oqi('12345 post=1'), {}, "guruh id emas — {}")
    teng(bot.guruh_oqi('-1001234567890 post=x boshqa=3'), {'id': -1001234567890}, "buzuq bo'laklar tashlanadi")
    asl = bot.GURUH
    try:
        bot.GURUH = {}
        teng(bot.admin_joy('post'), bot.ADMIN_ID, "env bo'sh — eskicha lichka")
        teng(bot.admin_mi(bot.ADMIN_ID), True, 'lichka — admin joyi')
        teng(bot.admin_mi(-1001234567890), False, 'guruh sozlanmagan — admin joyi emas')
        bot.GURUH = g
        j = bot.admin_joy('olx')
        teng((int(j), j.thread), (-1001234567890, 13), 'guruh — OLX mavzusi')
        teng(bot.admin_mi(-1001234567890) and bot.admin_mi(bot.ADMIN_ID), True, 'guruh ham, lichka ham — admin joyi')
        teng(__import__('json').dumps({'chat_id': j}), '{"chat_id": -1001234567890}', 'Joy JSON da oddiy son')
    finally:
        bot.GURUH = asl


def _b33_tgreq():
    yub = []

    class _J:
        def __init__(self, kod, matn=''):
            self.status_code, self.text = kod, matn

    class _Asl:
        javob = []

        def post(self, url, **kw):
            yub.append((url.rsplit('/', 1)[-1], kw.get('json')))
            return self.javob.pop(0) if self.javob else _J(200)
    asl = _Asl()
    r = bot._TgReq(asl)
    r.post('x/sendMessage', json={'chat_id': bot.Joy(-100123, 7), 'text': 'a'})
    teng(yub[-1][1].get('message_thread_id'), 7, "mavzuli joy — message_thread_id qo'shildi")
    r.post('x/sendMessage', json={'chat_id': 555, 'text': 'a'})
    teng('message_thread_id' in yub[-1][1], False, "oddiy chat — o'zgarmaydi")
    r.post('x/editMessageText', json={'chat_id': bot.Joy(-100123, 7), 'text': 'a'})
    teng('message_thread_id' in yub[-1][1], False, "tahrirda mavzu qo'shilmaydi")
    asl.javob = [_J(400, '{"description":"Bad Request: message thread not found"}')]
    n = len(yub)
    r.post('x/sendMessage', json={'chat_id': bot.Joy(-100123, 9), 'text': 'a'})
    teng([('message_thread_id' in j) for _, j in yub[n:]], [True, False], "mavzu o'chirilgan — mavzusiz qayta yuborildi")


def _b33_marshrut():
    import asyncio as _a
    xab, chaq = [], []
    asl = (bot.GURUH, bot.send_msg, bot.handle_stat, bot.guruh_sozla, bot.req)
    g = {'id': -1001234567890, 'post': 12, 'olx': 13, 'stat': 14, 'mijoz': 15, 'kollaj': 16}

    async def _stat(chat, text):
        chaq.append(('stat', int(chat), getattr(chat, 'thread', None), text))

    class _Req:
        def post(self, url, **kw):
            return None
    bot.send_msg = lambda chat, text, keyboard=None: xab.append((int(chat), getattr(chat, 'thread', None), text))
    bot.handle_stat = _stat
    bot.guruh_sozla = lambda chat, forum, joy, yangi=False: chaq.append(('guruh', chat, forum, joy.thread, yangi))
    bot.req = _Req()

    def yubor(chat, uid, text, thread=None, turi='supergroup', forum=True):
        m = {'chat': {'id': chat, 'type': turi, 'is_forum': forum}, 'from': {'id': uid}, 'text': text, 'message_id': 1}
        if thread:
            m['message_thread_id'] = thread
        _a.run(bot.handle_update({'message': m}))
        _a.run(_a.sleep(0.05))
    try:
        bot.GURUH = {}
        yubor(-1009, 42, '/guruh')
        teng(chaq, [], "/guruh — begona odamdan: e'tiborsiz")
        yubor(-1009, bot.ADMIN_ID, '/guruh@nuqta_tech_store_bot', thread=3)
        teng(chaq[-1], ('guruh', -1009, True, 3, False), '/guruh (admin, @bot bilan) — mavzular ochiladi')
        yubor(-1009, bot.ADMIN_ID, '/guruh yangi')
        teng(chaq[-1], ('guruh', -1009, True, None, True), '3213.1: «/guruh yangi» — noldan')
        bot.GURUH = g
        chaq.clear()
        yubor(g['id'], 42, '/stat')
        teng((chaq, xab), ([], []), "sozlangan guruhda begona odam — javob yo'q")
        yubor(g['id'], bot.ADMIN_ID, '/stat@nuqta_tech_store_bot 7', thread=14)
        teng(chaq[-1], ('stat', g['id'], 14, '/stat 7'), "guruhda admin /stat — o'sha mavzuga javob")
        yubor(g['id'], bot.ADMIN_ID, 'shunchaki izoh', thread=12)
        teng(xab, [], "guruhdagi oddiy matn — bot jim")
        yubor(bot.ADMIN_ID, bot.ADMIN_ID, '/stat', turi='private')
        teng(chaq[-1][:3], ('stat', bot.ADMIN_ID, None), 'lichka — eskicha')
    finally:
        bot.GURUH, bot.send_msg, bot.handle_stat, bot.guruh_sozla, bot.req = asl


sinov("BUGUN42 B33: ADMIN_GURUH qatori, admin joyi (bo'sh — lichka)", _b33_guruh)
sinov("BUGUN42 B33: mavzuli yuborish — message_thread_id, mavzu yo'q bo'lsa mavzusiz", _b33_tgreq)
sinov("BUGUN42 B33: guruhdan faqat admin, /guruh, buyruq @bot bilan, javob o'sha mavzuga", _b33_marshrut)


def _b32141_namuna():
    import asyncio as _a
    asl = (bot.GURUH, bot.req, bot.send_msg, bot.elon_cache_hammasi, bot.build_olx_text, bot.guruh_namuna, bot.guruh_sozla,
           dict(bot._guruh_holat))
    gid = -1001234567890
    g = {'id': gid, **{k: 41 + i for i, (k, _) in enumerate(bot.GURUH_MAVZULAR)}}
    tg, xab, chaq = [], [], []
    rad = {'web_app': False}

    class _J:
        def __init__(s, j): s.j = j
        def json(s): return s.j

    class _Req:
        @staticmethod
        def post(url, json=None, **k):
            tg.append((url.rsplit('/', 1)[-1], json))
            if rad['web_app'] and 'web_app' in str(json.get('reply_markup')):
                return _J({'ok': False, 'description': 'Bad Request: BUTTON_TYPE_INVALID'})
            return _J({'ok': True, 'result': {'message_id': 5}})
    try:
        bot.req, bot.GURUH = _Req, dict(g)
        bot._guruh_holat.update(yuklandi=True, saqlanmagan=False)
        bot.send_msg = lambda chat, text, keyboard=None: xab.append((int(chat), getattr(chat, 'thread', None), text))
        bot.elon_cache_hammasi = lambda: ({'7': {'status': 'active'}, '9': {'status': 'sold'}, '3': {'status': 'active'}}, {})
        bot.build_olx_text = lambda e, m: ('', 'ELON RAQAMI: #7 <narx>')
        teng([k for k, *_ in bot.guruh_namunalar()], [k for k, _ in bot.GURUH_MAVZULAR], 'har mavzuga bittadan, tartibi o\'sha')
        bot.guruh_namuna(gid, bot.Joy(gid, None), kut=0)
        yub = [j for u, j in tg if u == 'sendMessage']
        n = len(bot.GURUH_MAVZULAR)
        teng(len(yub), n, 'har mavzuga bitta xabar')
        teng(sorted(j['message_thread_id'] for j in yub), sorted(v for k, v in g.items() if k != 'id'), 'har biri o\'z mavzusiga')
        teng({(type(j['chat_id']), j['chat_id'], j['disable_notification']) for j in yub}, {(int, gid, True)},
             "faqat shu guruhga, ovozsiz, chat_id oddiy son (General'ga ketib qolmaydi)")
        teng(all(j['text'].startswith('🧪 NAMUNA —') for j in yub), True, '«🧪 NAMUNA —» bilan boshlanadi')
        m = {j['message_thread_id']: j for j in yub}
        teng(('№7 kanalga chiqdi' in m[g['post']]['text'],
              m[g['post']]['reply_markup']['inline_keyboard'][1][0]['callback_data'] if bot.KOLLAJ_YOQIQ else m[g['post']].get('reply_markup')),
             (True, 'namuna' if bot.KOLLAJ_YOQIQ else None),
             "Postlar — eng katta faol e'lon (sotilgan №9 emas); tugma — faqat kollaj yoqiq bo'lsa (3244), ishlamaydi")
        teng('#7 &lt;narx&gt;' in m[g['olx']]['text'], True, 'OLX — haqiqiy OLX matni (HTML yopilgan)')
        teng(['hech narsa yubormaydi' in m[g[k]]['text'] for k in ('stat', 'kollaj', 'post')], [True, True, False],
             "Statistika, Kollajlar — «bot hech narsa yubormaydi»")
        teng(('Test Mijoz' in m[g['mijoz']]['text'], f"tg://user?id={bot.ADMIN_ID}" in m[g['mijoz']]['text']), (True, True),
             "Mijozlar — soxta «Test Mijoz» (havola — adminning o'zi)")
        teng(m[g['rasm_pc']]['reply_markup']['inline_keyboard'][0][0]['web_app']['url'], bot.SAYT_URL + '?p=y_pc',
             'Rasm · PC — haqiqiy «e\'lon yaratildi» javobi')
        teng(("So'nggi 5 soat" in m[g['ai']]['text'], 'Rasmlar omboriga' in m[g['rasmlar']]['text']), (True, True), 'AI, Rasmlar')
        teng((xab[-1][:2], f'{n}/{n}' in xab[-1][2], xab[-1][2].count('✅')), ((gid, None), True, n),
             "xulosa — buyruq yozilgan joyga, har mavzuga ✅")
        # guruh web_app tugmani rad etsa — matn tugmasiz yetadi, xulosada sababi
        tg.clear()
        rad['web_app'] = True
        bot.guruh_namuna(gid, bot.Joy(gid, None), kut=0)
        teng((len([u for u, _ in tg if u == 'sendMessage']), xab[-1][2].count('tugmasiz'), f'{n}/{n}' in xab[-1][2]), (n + 3, 3, True),
             "web_app rad — 3 rasm mavzusiga tugmasiz qayta, xulosada aytiladi")
        rad['web_app'] = False
        # mavzu saqlanmagan — yuborilmaydi, xulosada «mavzu yo'q»
        tg.clear()
        del bot.GURUH['ai']
        bot.guruh_namuna(gid, bot.Joy(gid, 3), kut=0)
        teng((len(tg), "AI yordamchi — mavzu yo'q" in xab[-1][2], xab[-1][1]), (n - 1, True, 3), "mavzusi yo'q — o'tkazib yuboriladi")
        # boshqa guruh — hech narsa yuborilmaydi
        tg.clear()
        bot.guruh_namuna(-1009, bot.Joy(-1009, None), kut=0)
        teng((tg, 'avval /guruh' in xab[-1][2]), ([], True), "saqlanmagan guruh — namuna yo'q, «avval /guruh»")

        # marshrut: faqat admin; «/guruh@bot namuna» — namuna (fonda), mavzu ochilmaydi
        bot.guruh_namuna = lambda chat, joy: chaq.append(('namuna', chat, joy.thread))
        bot.guruh_sozla = lambda *a: chaq.append(('guruh',) + a[:2])

        async def _yubor(uid, text, thread=None):
            m = {'chat': {'id': gid, 'type': 'supergroup', 'is_forum': True}, 'from': {'id': uid}, 'text': text, 'message_id': 1}
            if thread:
                m['message_thread_id'] = thread
            await bot.handle_update({'message': m})
            await _a.sleep(0.1)
        _a.run(_yubor(42, '/guruh namuna'))
        teng(chaq, [], "begona odam — rad (hech narsa)")
        _a.run(_yubor(bot.ADMIN_ID, '/guruh@nuqta_tech_store_bot namuna', thread=1))
        teng(chaq, [('namuna', gid, 1)], "admin — namuna, /guruh mavzu ochmaydi")
    finally:
        (bot.GURUH, bot.req, bot.send_msg, bot.elon_cache_hammasi, bot.build_olx_text, bot.guruh_namuna, bot.guruh_sozla) = asl[:7]
        bot._guruh_holat.clear()
        bot._guruh_holat.update(asl[7])


# 3214.1: jonli main'ga chiqmaguncha — ⭐ qator, chiqsa o'zi ishlaydi
if hasattr(bot, 'guruh_namuna'):
    sinov("3214.1: /guruh namuna — har mavzuga bittadan ovozsiz namuna, xulosa General'ga; faqat admin", _b32141_namuna)
else:
    print("  ⭐ 3214.1: o'tkazildi — bu bot.py da /guruh namuna yo'q; lokal: python tests/bot-sof.py Kraken_bot")


# ═══ A26 / B36 (2026-10-06): suv belgisi — joy manzil oxirida «#nb=X,Y», bot kesadi va ImageKit layer qo'yadi ═══
_IK = 'https://ik.imagekit.io/x/a.jpg'
_LAYER = 'l-image,i-kraken@@nuqta-tech_avatar-yashil.png,t-false,w-bw_mul_0.138,r-max,o-50,'   # 3184.6: logo 13.8% (Owner — 15% dan ~8% kichik)


def _a26_belgi():
    teng(bot.belgi_ajrat(_IK), (_IK, None), 'belgisiz — sukut')
    teng(bot.belgi_ajrat(_IK + '#nb=12.5,50'), (_IK, (0.125, 0.5)), 'joy (markaz, %)')
    teng(bot.belgi_ajrat(_IK + '#nb=0'), (_IK, 'yoq'), 'belgisiz rasm')
    teng(bot.belgi_ajrat(_IK + '#nb=abc'), (_IK, None), "buzuq — sukut, manzil baribir toza")
    teng(bot.belgi_ajrat(_IK + '#nb=150,20'), (_IK, None), "chegaradan tashqari — sukut")
    e = {'images': '["%s#nb=30,70", "%s#nb=0", "https://i.ibb.co/b.jpg"]' % (_IK, _IK)}
    teng(bot.images_of(e), [_IK, _IK, 'https://i.ibb.co/b.jpg'], "images_of — toza manzillar (hamma joy shuni oladi)")
    teng(bot.rasm_joylari(e)[0], (_IK, (0.3, 0.7)))
    teng(bot.belgili(_IK), _IK + '?tr=w-1600,q-85:' + _LAYER + 'lxc-bw_mul_0.109,lyc-bh_mul_0.500,l-end',
         'sukut: chap o\'rta, resize keyin layer (zanjir «:»)')
    teng(bot.belgili(_IK + '#nb=30,70', (0.3, 0.7)), _IK + '?tr=w-1600,q-85:' + _LAYER + 'lxc-bw_mul_0.300,lyc-bh_mul_0.700,l-end')
    teng(bot.belgili(_IK, 'yoq'), _IK + '?tr=w-1600,q-85', "belgisiz — faqat o'lcham")
    teng(bot.belgili('https://i.ibb.co/b.jpg'), 'https://i.ibb.co/b.jpg', "ImageKit emas — o'zgarmaydi")
    teng(bot.belgili(_IK + '?tr=w-100'), _IK + '?tr=w-100', "tr= bor — tegilmaydi")
    asl = bot.SUV_BELGI
    try:
        bot.SUV_BELGI = False
        teng(bot.belgili(_IK), _IK + '?tr=w-1600,q-85', "SUV_BELGI=0 — belgi yo'q")
    finally:
        bot.SUV_BELGI = asl
    # tr= yordamchilari buzilmaydi: belgi qismi avval kesiladi (aks holda «?tr=» fragmentdan keyin qolardi)
    teng(bot._ik_olcham(_IK + '#nb=10,50', 'w-800'), _IK + '?tr=w-800', '_ik_olcham — belgi kesiladi')
    teng(bot._ik_olcham(_IK, 'w-800'), _IK + '?tr=w-800', "_ik_olcham — oddiy manzil o'zgarmadi")
    # kanal posti: belgi=True — belgili src; sukut (inline, admin) — toza manzil
    re_ = dict(_RICH_ELON, images='["%s#nb=30,70"]' % _IK)
    teng('<img src="%s"/>' % bot.belgili(_IK, 'yoq', bot.KANAL_RASM_TR) in bot.build_rich_html(re_, _RICH_MODELS, premium=False, belgi=True), True,
         '6310: kanal posti — logotipsiz')
    teng('<img src="%s"/>' % _IK in bot.build_rich_html(re_, _RICH_MODELS, premium=False), True, "belgisiz chaqiruv — toza manzil")


def json_dumps(o):
    import json
    return json.dumps(o, ensure_ascii=False)


def _a26_olx():
    asl = (bot.req, bot.elon_cache_get, bot.send_msg)
    sorovlar, xabarlar, javob = [], [], {'ok': True}

    class _Req:
        @staticmethod
        def post(url, json=None, timeout=None, **kw):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob(javob)

    e = dict(_RICH_ELON, images='["%s#nb=30,70", "%s#nb=0"]' % (_IK, _IK))
    bot.req = _Req
    bot.elon_cache_get = lambda n: (e, _RICH_MODELS)
    bot.send_msg = lambda chat, text, keyboard=None: xabarlar.append(text)
    try:
        teng(bot.olx_albom(200), (True, ''))
        teng([s[0] for s in sorovlar], ['sendMessage', 'sendMediaGroup'], 'OLX matni, keyin albom')
        teng(sorovlar[0][1]['text'], bot.build_olx_text(e, _RICH_MODELS)[1], 'OLX matni')
        teng([m['media'] for m in sorovlar[1][1]['media']], [bot.belgili(_IK, (0.3, 0.7)), bot.belgili(_IK, 'yoq')],
             "oddiy albom (rich emas), har rasm o'z belgisi bilan")
        teng(sorovlar[1][1]['disable_notification'], False)
        sorovlar.clear()
        e['images'] = '["%s"]' % _IK
        bot.olx_albom(200, jim=True)
        teng([(s[0], s[1]['disable_notification']) for s in sorovlar], [('sendMessage', True), ('sendPhoto', True)], '1 rasm — sendPhoto, jim')
        javob['ok'] = False
        javob['description'] = 'Bad Request: wrong file'
        teng(bot.olx_albom(200)[0], False)
        teng('OLX albomi yuborilmadi' in xabarlar[-1], True, 'xato adminga')
    finally:
        bot.req, bot.elon_cache_get, bot.send_msg = asl


def _a26_kanal():
    import time as _t
    asl = (bot.send_rich, bot.kanal_id_yoz, bot.olx_albom, bot.elon_cache_get, bot.kanal_tahrir, bot.toplam_postmi, bot.send_msg)
    yuborilgan, olx = [], []
    e = dict(_RICH_ELON, images='["%s#nb=30,70"]' % _IK)
    bot.elon_cache_get = lambda n: (e, _RICH_MODELS)
    bot.send_rich = lambda chat, html, disable_notification=False, **k: (yuborilgan.append(html) or (91, ''))
    bot.kanal_id_yoz = lambda num, mid: True
    bot.olx_albom = lambda num, jim=False: olx.append((num, jim))
    bot.kanal_tahrir = lambda num: (True, '')
    bot.toplam_postmi = lambda elon, models: False
    bot.send_msg = lambda *a, **k: None
    try:
        teng(bot.kanal_post(200), (91, ''))
        teng(bot.belgili(_IK, 'yoq', bot.KANAL_RASM_TR) in yuborilgan[0], True, '6310: kanal posti — logotipsiz rasm')
        for _ in range(20):
            if olx:
                break
            _t.sleep(0.05)
        teng(olx, [(200, False)], "kanalga chiqdi — OLX albomi (fonda)")
        olx.clear()
        eski = dict(e, channel_message_id=91)
        yangi = dict(eski, images='["%s#nb=60,40"]' % _IK)
        teng(bot.kanal_sinxron(eski, yangi), 'tahrir')
        teng(olx, [(int(float(e['num'])), True)], 'belgi joyi o\'zgardi — OLX albomi qayta, JIM')
        olx.clear()
        teng(bot.kanal_sinxron(eski, dict(eski, price=1)), 'tahrir')
        teng(olx, [], "faqat narx o'zgardi — OLX albomi qayta yuborilmaydi")
    finally:
        (bot.send_rich, bot.kanal_id_yoz, bot.olx_albom, bot.elon_cache_get, bot.kanal_tahrir, bot.toplam_postmi,
         bot.send_msg) = asl


def _b38_hub():
    import json
    teng(bot.TECH_KANAL, '', "sukut — hub o'chiq (chiqarish kuni TECH_KANAL_ID)")
    # 3110 (PR #74): env bo'sh bo'lsa ham @nuqta_tech ga kirish kuzatiladi — adminga «kirdi», mijozga xush kelibsiz YO'Q
    teng(bot.xush_kimga(_cm(username='nuqta_tech')), 555, "hub o'chiq — tech kanal baribir kuzatiladi")
    asl = (bot.req, bot.send_msg, bot._mobile_rejalash)
    sorovlar, admin, rejalandi = [], [], []

    class _Req:
        @staticmethod
        def post(url, json=None, data=None, files=None, timeout=None):
            sorovlar.append((url.rsplit('/', 1)[-1], json))
            return _Javob({'ok': True, 'result': {'message_id': 0, 'receiver_user': {'id': 555}}})

    bot._xush.update({'file_id': '', 'yuborilgan': {}, 'xato_vaqt': {}, 'ishladi': False, 'toxtatildi': False})
    try:
        bot.req, bot.send_msg = _Req, (lambda chat, text, *a, **k: admin.append(text))
        bot._mobile_rejalash = lambda user: rejalandi.append(user['id'])
        teng(bot.kanal_xush_kelibsiz(_cm(username='nuqta_tech')), '', "hub o'chiq — xush kelibsiz yo'q")
        teng(sorovlar, [], "mijozga hech narsa ketmadi")
        teng((len(admin), 'tech kanalga kirdi' in admin[-1], 'Ali' in admin[-1]), (1, True, True), "adminga darhol «kirdi»")
        teng(rejalandi, [555], "1 daqiqadan keyin Mobile a'zoligi tekshiriladi")
        teng(bot._xush['ishladi'], False, "«xush kelibsiz ishladi» xabari tech uchun yo'q")
    finally:
        bot.req, bot.send_msg, bot._mobile_rejalash = asl
    tugmalar = bot.HUB_KB['inline_keyboard'][0]
    teng([(t['text'], t['url']) for t in tugmalar],
         [('💻 PC', 'https://t.me/nuqta_tech_PC'), ('📷 Kamera', 'https://t.me/nuqta_tech_camera'),
          ('📱 Smartfon', 'https://t.me/nuqta_tech_mobile')], "3 yo'nalish (K10; BUGUN206 — PC chapda, Smartfon o'ngda)")
    teng(any("Do'kon" in t['text'] for t in tugmalar), False, "K12 = b — «Do'kon» yo'q")
    asl = (bot.TECH_KANAL, bot.req, bot.send_msg, bot._mobile_rejalash)
    sorovlar = []
    bot._xush.update({'file_id': '', 'yuborilgan': {}, 'xato_vaqt': {}, 'ishladi': True, 'toxtatildi': False})
    try:
        bot.TECH_KANAL, bot.req, bot.send_msg = '@nuqta_tech', _Req, (lambda *a, **k: None)
        bot._mobile_rejalash = lambda user: None   # 3110: 60 s taymer sinovda ishga tushmasin
        teng(bot.xush_kimga(_cm(username='Nuqta_Tech')), 555, "tech kanalga qo'shildi")
        teng(bot.kanal_xush_kelibsiz(_cm(username='nuqta_tech')), 'yuborildi')
        usul, j = sorovlar[-1]
        teng(usul, 'sendMessage', 'rasmsiz matn')
        teng((j['text'], j['reply_markup'], j['ephemeral_message_parameters']), (bot.KANAL_HUB_MATN, bot.HUB_KB, {'receiver_user_id': 555}),   # BUGUN213: kanal hub matni alohida (HUB_MATN — botdagi /start)
             "faqat o'ziga ko'rinadigan hub")
        teng('caption' in j, False)
        teng(bot.kanal_xush_kelibsiz(_cm(uid=556)), 'yuborildi')
        teng(sorovlar[-1][0], 'sendPhoto', "TEST / Mobile kanal — eski sayt xush kelibsizi (rasm)")
        teng(json.loads(json.dumps(bot.HUB_MATN)).count('Nuqta tech'), 2, 'brend nomi 2 tilda')
    finally:
        bot.TECH_KANAL, bot.req, bot.send_msg, bot._mobile_rejalash = asl
        bot._xush.update({'file_id': '', 'yuborilgan': {}, 'xato_vaqt': {}, 'ishladi': False, 'toxtatildi': False})


def _rebrend():
    teng(bot.TUR_NOMI['part'][1], 'Ehtiyot qismlar', 'S100')
    _, matn, _ent = bot.build_elon(_RICH_ELON, _RICH_MODELS)
    teng(('@' + bot.ADMIN_USERNAME in matn, '@' + bot.YON_KANAL['mobile'][1] in matn, '@' + bot.BOT_USERNAME in matn), (True, True, True),
         "kontaktlar sozlamadan (kanal — e'lon yo'nalishining kanali, YON_KANAL)")
    teng('Kraken_Mobile' in matn, False, "qo'lda yozilgan eski username yo'q")
    teng('zapchast' in bot.build_olx_text(_RICH_ELON, _RICH_MODELS)[1].lower(), False, "OLX shabloni — «ehtiyot qismlar»")
    h = bot.build_rich_html(_RICH_ELON, _RICH_MODELS, premium=False)
    teng('@%s' % bot.ADMIN_USERNAME in h, True, 'admin sozlamadan (3189 A60: tugma emas — matn oxirida)')


sinov("A26: suv belgisi — joy formati, belgili manzil, tr= yordamchilari buzilmaydi, kanal posti", _a26_belgi)
sinov("A26: OLX bo'limi — matn + oddiy belgili albom, 1 rasm, jim, xato adminga", _a26_olx)
sinov("A26: kanalga chiqdi → OLX albomi; tahrirda belgi o'zgarsa — qayta, jim; narxda — yo'q", _a26_kanal)


def _olx_nom_izoh():
    """3218: OLX matni boshida — e'lon nomi (sarlavhaga nusxa); izoh (nuqson) — holatdan keyin, narxdan oldin."""
    e = dict(_RICH_ELON, num=2, izoh="Orqa qopqog'i singan", izohRu='Задняя крышка разбита')
    nom, matn = bot.build_olx_text(e, _RICH_MODELS)
    q = matn.splitlines()
    teng(nom, 'Google Pixel 10 Pro (512GB)', 'sarlavha — kanal posti bilan bir xil')
    teng(q[:3], ['Google Pixel 10 Pro (512GB)', '', 'ELON RAQAMI: #2'], '1-qator — nom, keyin raqam')
    i = q.index("Orqa qopqog'i singan")
    teng(q[i + 1], 'Задняя крышка разбита', 'izoh ru — uz tagida')
    teng(q.index('• Состояние: Новое Опенбокс! (5 цикл)') < i < [k for k, x in enumerate(q) if x.startswith('Цена/Narxi:')][0],
         True, 'izoh — holatdan keyin, narxdan oldin')
    teng(any(x.startswith('📝') for x in q), False, "izoh oddiy matn, emoji yo'q")
    # ru bo'sh — uz bir marta (takrorlanmaydi)
    q2 = bot.build_olx_text(dict(e, izohRu=''), _RICH_MODELS)[1].splitlines()
    teng(q2.count("Orqa qopqog'i singan"), 1, "ru bo'sh — uz bir marta")
    # izohsiz — ortiqcha qator yo'q: holatdan keyin bitta bo'sh qator, so'ng narx
    q3 = bot.build_olx_text(dict(_RICH_ELON, izoh='', izohRu=''), _RICH_MODELS)[1].splitlines()
    j = q3.index('• Состояние: Новое Опенбокс! (5 цикл)')
    teng(q3[j + 1:j + 3], ['', 'Цена/Narxi: ~~1400$~~ 1350$'], "izohsiz — holat, bo'sh qator, narx")
    # o'z nomi bo'sh — model nomi (kanal posti kabi); qavs bo'sh — qavs yo'q
    teng(bot.build_olx_text(dict(_RICH_ELON, nameUz='', name='', storage=''), _RICH_MODELS)[1].splitlines()[0],
         'Google Pixel 10 Pro', "nom bo'sh — model nomi, qavssiz")


sinov("3218: OLX matni — 1-qator e'lon nomi; izoh (nuqson) narxdan oldin, bo'sh bo'lsa qator yo'q", _olx_nom_izoh)
sinov("B38: hub — tech kanalga 3 yo'nalish tugmasi, faqat o'ziga; boshqa kanal — eski xush kelibsiz", _b38_hub)
sinov("Rebrending: «Ehtiyot qismlar», kontaktlar sozlamadan", _rebrend)


def _bot_manzil():
    # R1.4 (2026-10-07): bot manzili bitta sozlamada — env BOT_USERNAME → token egasi (getMe) → zaxira nom (BUGUN137: yangi bot)
    asl_env, asl_tok, asl_req = os.environ.get('BOT_USERNAME'), bot.BOT_TOKEN, bot.req
    try:
        os.environ['BOT_USERNAME'] = '@nuqta_tech_store_bot'
        teng(bot._bot_manzili(), 'nuqta_tech_store_bot', 'env BOT_USERNAME (@ bilan yozilsa ham)')
        os.environ.pop('BOT_USERNAME')
        bot.BOT_TOKEN = 'x'
        class _J:
            def __init__(s, j): s.j = j
            def json(s): return s.j
        bot.req = type('R', (), {'get': staticmethod(lambda *a, **k: _J({'ok': True, 'result': {'username': 'nuqta_tech_store_bot'}}))})
        teng(bot._bot_manzili(), 'nuqta_tech_store_bot', 'env yo\'q — yangi token egasi (getMe)')
        bot.req = type('R', (), {'get': staticmethod(lambda *a, **k: (_ for _ in ()).throw(OSError('tarmoq yo\'q')))})
        teng(bot._bot_manzili(), 'nuqta_tech_store_bot', 'getMe yiqilsa — zaxira nom (bot baribir ishga tushadi)')
        bot.BOT_TOKEN = ''
        teng(bot._bot_manzili(), 'nuqta_tech_store_bot', "token yo'q — zaxira nom")
    finally:
        bot.BOT_TOKEN, bot.req = asl_tok, asl_req
        if asl_env is None: os.environ.pop('BOT_USERNAME', None)
        else: os.environ['BOT_USERNAME'] = asl_env


sinov("R1.4: bot manzili — bitta sozlama (env BOT_USERNAME → getMe → zaxira nom — yangi bot)", _bot_manzil)


def _ms31():
    # MS3.1 (BUGUN56): «mobile, pc» e'lon — har yo'nalish o'z kanaliga (env POST_KANALLAR); env yo'q — avvalgidek
    nomlar = ('POST_KANALLAR', 'send_rich', 'edit_rich', 'delete_msg', 'kanal_id_yoz', 'olx_albom', 'elon_cache_get',
              'toplam_postmi', 'send_msg', 'elon_yonalishlar', '_sheets_update')
    asl = {n: getattr(bot, n) for n in nomlar}
    yub, tah, och, yozildi, sheets = [], [], [], [], []
    e = dict(_RICH_ELON, channel_message_id='')
    xato_kanal = set()

    def _send(chat, html, disable_notification=False, **k):
        if chat in xato_kanal:
            return None, 'chat not found'
        yub.append((chat, html))
        return 100 + len(yub), ''

    def _yoz(num, mid):
        yozildi.append(mid)
        e['channel_message_id'] = mid or ''
        return True
    bot.elon_cache_get = lambda n: (e, _RICH_MODELS)
    bot.elon_yonalishlar = lambda elon, models: ['mobile', 'pc']
    bot.send_rich = _send
    bot.edit_rich = lambda chat, mid, html, **k: (tah.append((chat, mid, html)) or (True, ''))
    bot.delete_msg = lambda chat, mid: (och.append((chat, mid)) or (True, ''))
    bot.kanal_id_yoz = _yoz
    bot.olx_albom = lambda num, jim=False: None
    bot.toplam_postmi = lambda elon, models: False
    bot.send_msg = lambda *a, **k: None
    try:
        bot.POST_KANALLAR = {}
        teng(bot.kanal_post(248), (101, ''))
        teng([c for c, _ in yub], [bot.POST_CHANNEL], "env yo'q — bitta post, POST_CHANNEL (avvalgidek)")
        teng(yozildi[-1], 101, "id — eski ko'rinish (son)")
        teng(bot.kanal_postlar(e), [(None, bot.POST_CHANNEL, 101)])
        yub.clear(); e['channel_message_id'] = ''
        bot.POST_KANALLAR = {'mobile': '@m', 'pc': '@p'}
        teng(bot.kanal_post(248, 'pc'), (101, ''))
        teng([c for c, _ in yub], ['@p', '@m'], 'ikkala kanalga — saytda tanlangani (pc) birinchi')
        teng(('t.me/' + bot.YON_KANAL['pc'][1] in yub[0][1], 't.me/' + bot.YON_KANAL['mobile'][1] in yub[1][1]), (True, True),
             "har postda o'z kanali havolasi")
        teng(e['channel_message_id'], 'pc:101 mobile:102', 'id — har kanalniki')
        teng(bot.kanal_msg_id(e), 101, 'asosiy post — birinchisi')
        teng(bot.kanal_tahrir(248), (True, ''))
        teng([(c, m) for c, m, _ in tah], [('@p', 101), ('@m', 102)], 'tahrir — ikkala post')
        teng(bot.kanal_yana_keldi(248), (103, ''))
        teng(och, [('@p', 101), ('@m', 102)], "«yana keldi» — ikkala eski post o'chadi")
        teng(e['channel_message_id'], 'pc:103 mobile:104', "yo'nalish saqlanadi (pc asosiy)")
        och.clear()
        teng(bot.kanal_ochir(248), (True, ''))
        teng((och, e['channel_message_id']), ([('@p', 103), ('@m', 104)], ''), "o'chirish — ikkala post, id tozalanadi")
        yub.clear(); xato_kanal.add('@m')
        teng(bot.kanal_post(248, 'mobile'), (101, ''), 'bir kanal yiqilsa — ikkinchisi baribir')
        teng(e['channel_message_id'], 'pc:101', 'faqat chiqqani yoziladi')
        xato_kanal.clear(); yub.clear(); e['channel_message_id'] = ''
        bot.POST_KANALLAR = {'mobile': '@m', 'pc': '@m'}
        bot.kanal_post(248)
        teng(len(yub), 1, "ikki yo'nalish bitta kanalda — bitta post")
        bot.POST_KANALLAR = {}
        teng(bot.kanal_postlar({'channel_message_id': '55.0'}), [(None, bot.POST_CHANNEL, 55)], 'eski id (Sheets son)')
        teng(bot.kanal_postlar({'channel_message_id': 'pc:7 xx mobile:'}), [('pc', bot.POST_CHANNEL, 7)], 'buzuq qism tashlanadi')
        teng(bot.kanal_id_matn([('pc', 7)]), 7, "env yo'q, bitta post — son")
        bot.kanal_id_yoz = asl['kanal_id_yoz']
        bot._sheets_update = lambda p: (sheets.append(p) or True)
        bot.kanal_id_yoz(248, 'mobile:5 pc:6')
        bot.kanal_id_yoz(248, 9)
        teng([p['channel_message_id'] for p in sheets], ['mobile:5 pc:6', 9], "Sheets'ga matn / son")
    finally:
        for n, v in asl.items():
            setattr(bot, n, v)


sinov("MS3.1: «mobile, pc» e'lon — ikkala kanalga post, tahrir / yana keldi / o'chirish hammasiga; env yo'q — avvalgidek", _ms31)


def _ms32():
    # MS3.2 (BUGUN56): rasm yuklash — guruhda har bo'limga o'z mavzusi («📱/💻/📷 Rasm · …»)
    import asyncio as _a
    import json as _json
    import urllib.parse as _up
    qator = '-1001234567890 post=12 olx=13 stat=14 mijoz=15 kollaj=16 rasm_mobile=21 rasm_pc=22 rasm_camera=23'
    g = bot.guruh_oqi(qator)
    teng((g.get('rasm_pc'), bot.guruh_qator(g)), (22, qator), "env qatori — rasm mavzulari ham")
    nomlar = ('GURUH', 'send_msg', 'req', 'create_bot_elon', 'upload_to_imagekit', 'SHEET_URL', 'guruh_sheet_yoz')
    asl = {n: getattr(bot, n) for n in nomlar}
    asl_holat = dict(bot._guruh_holat)
    xab, ochildi, yaratildi, sorov, saqlandi = [], [], [], [], []
    try:
        bot.GURUH = g
        teng(bot.rasm_yonalish(bot.Joy(g['id'], 22)), 'pc', "«💻 Rasm · PC» mavzusi — pc")
        teng(bot.rasm_yonalish(bot.Joy(g['id'], 23)), 'camera')
        teng(bot.rasm_yonalish(bot.Joy(g['id'], 12)), None, "boshqa mavzu — avvalgidek")
        teng(bot.rasm_yonalish(bot.ADMIN_ID), None, 'lichka — avvalgidek')
        teng(bot.rasm_yonalish(bot.Joy(-1009, 22)), None, 'begona guruh')
        bot.send_msg = lambda chat, text, keyboard=None: xab.append((int(chat), getattr(chat, 'thread', None), text, keyboard))
        bot._elon_tayyor_xabar(bot.Joy(g['id'], 22), {'ok': True, 'num': 301}, 2, 'pc')
        teng(('№301' in xab[-1][2], 'PC' in xab[-1][2], xab[-1][3]['inline_keyboard'][0][0]['web_app']['url']),
             (True, True, bot.SAYT_URL + '?p=y_pc'), "javob — bo'lim nomi, sayt o'sha bo'limda ochiladi")
        bot._elon_tayyor_xabar(bot.ADMIN_ID, {'ok': True, 'num': 302}, 1)
        teng(xab[-1][3]['inline_keyboard'][0][0]['web_app']['url'], bot.SAYT_URL, 'lichka — avvalgidek')

        # /guruh: eski 5 mavzuli guruh — faqat 3 ta yangi mavzu ochiladi (eskilari takrorlanmaydi)
        class _J:
            def __init__(s, j): s.j = j
            def json(s): return s.j

        ochgan = set()       # 3213.1: Telegram'da o'chirilgan mavzular (reopenForumTopic — TOPIC_ID_INVALID)
        tg, nomer = [], []

        class _Req:
            @staticmethod
            def post(url, json=None, **k):
                usul = url.rsplit('/', 1)[-1]
                tg.append((usul, json.get('message_thread_id')))
                if usul == 'reopenForumTopic':
                    return _J({'ok': False, 'error_code': 400, 'description': 'Bad Request: ' + (
                        'TOPIC_ID_INVALID' if json['message_thread_id'] in ochgan else 'TOPIC_NOT_MODIFIED')})
                if usul != 'createForumTopic':
                    return _J({'ok': True, 'result': {'message_id': 99}})
                ochildi.append(json['name'])
                nomer.append(1)     # id takrorlanmasin (ochildi tozalanadi — Telegram id'ni qayta bermaydi)
                return _J({'ok': True, 'result': {'message_thread_id': 30 + len(nomer)}})

            @staticmethod
            def get(url, **k):
                sorov.append(url)
                return _J({'ok': True, 'num': 303, 'images': 1})
        bot.req = _Req
        bot._guruh_holat.update(yuklandi=True, saqlanmagan=False)   # 3110: jadval o'qilgan deb (tarmoqsiz)
        bot.guruh_sheet_yoz = lambda q: saqlandi.append(q) or True
        bot.GURUH = bot.guruh_oqi('-1001234567890 post=12 olx=13 stat=14 mijoz=15 kollaj=16')
        bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
        # jonli kod: BUGUN244 «🤖 AI yordamchi» va BUGUN252 «🖼 Rasmlar» mavzulari ham qo'shilgan (oldin faqat 3 ta rasm mavzusi)
        _mn = dict(bot.GURUH_MAVZULAR)   # 3433: nom jonli bot.py dan (deploydan oldin — emoji bilan, keyin — emojisiz)
        teng(ochildi, [_mn[k] for k in ('rasm_mobile', 'rasm_pc', 'rasm_camera', 'ai', 'rasmlar')],
             "faqat yo'q mavzular ochildi")
        teng((bot.GURUH['post'], bot.GURUH['rasm_pc']), (12, 32), 'eskilari joyida, yangisi qo\'shildi')
        # 3110 (PR #74): env qatori o'rniga — jadvalga saqlanadi, javobda ishlatilayotgan mavzular ro'yxati
        teng(saqlandi, [bot.guruh_qator(bot.GURUH)], 'qator jadvalga saqlandi')
        teng('rasm_camera=33' in saqlandi[-1], True, 'yangi mavzu ham saqlandi')
        teng(('/1234567890/33">' + _mn['rasm_camera'] in xab[-1][2], 'Doimiy saqlandi' in xab[-1][2]), (True, True),
             "javob — mavzular havolasi, «doimiy saqlandi»")
        ochildi.clear()
        bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
        teng((ochildi, 'allaqachon bor' in xab[-1][2]), ([], True), "qayta /guruh — yangi mavzu ochilmaydi")
        teng('ortiqcha' in xab[-1][2], True, "javob — ro'yxatdan boshqa mavzu ortiqcha ekani aytiladi")
        teng([t for t in tg if t[0] == 'sendMessage'], [], "3213.1: tekshiruv xabarsiz (reopenForumTopic)")

        # 3213.1: Owner guruhdagi mavzularni o'chirdi — saqlangan id'lar o'lik; /guruh ularni yangidan ochadi
        ochildi.clear()
        ochgan.update({12, 33})            # «📢 Postlar» va «📷 Rasm · Camera» o'chirilgan
        bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
        teng(ochildi, [_mn['post'], _mn['rasm_camera']], "o'chirilgan mavzular yangidan ochildi")
        teng((bot.GURUH['post'] not in ochgan, bot.GURUH['rasm_camera'] not in ochgan, bot.GURUH['olx']),
             (True, True, 13), "yangi id'lar, boriga tegilmadi")
        teng(saqlandi[-1], bot.guruh_qator(bot.GURUH), "jadvalga yangi id'lar yozildi")
        teng(('2 ta yangi mavzu ochildi' in xab[-1][2], "2 tasi o'chirilgan edi" in xab[-1][2]), (True, True),
             "javob — «2 ta yangi ochildi, o'chirilgan edi»")
        # hammasi o'chirilgan (Owner holati) — hammasi yangidan
        ochildi.clear()
        ochgan.update(v for k, v in bot.GURUH.items() if k != 'id')
        bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
        teng(len(ochildi), len(bot.GURUH_MAVZULAR), "hamma mavzu o'chirilgan — hammasi yangidan ochildi")
        teng(any(v in ochgan for k, v in bot.GURUH.items() if k != 'id'), False, "eski id qolmadi")
        # reopen noaniq (huquq yo'q) — sinov xabari: o'tdi → bor (o'chiriladi); «thread not found» → yo'q
        class _Noaniq(_Req):
            @staticmethod
            def post(url, json=None, **k):
                usul = url.rsplit('/', 1)[-1]
                tg.append((usul, json.get('message_thread_id')))
                if usul == 'reopenForumTopic':
                    return _J({'ok': False, 'description': 'Bad Request: not enough rights to manage topics'})
                if usul == 'sendMessage':
                    return _J({'ok': False, 'description': 'Bad Request: message thread not found'}
                              if json['message_thread_id'] in ochgan else {'ok': True, 'result': {'message_id': 7}})
                return _J({'ok': True, 'result': {'message_id': 1}})
        bot.req = _Noaniq
        tg.clear()
        teng((bot.mavzu_bormi(-1001234567890, 5), bot.mavzu_bormi(-1001234567890, 12)), (True, False),
             "noaniq — sinov xabari bilan aniqlanadi")
        teng([t[0] for t in tg].count('deleteMessage'), 1, "sinov xabari o'chirildi")
        bot.req = type('R', (), {'post': staticmethod(lambda url, json=None, **k: _J({'ok': False, 'description': 'Forbidden'}))})
        teng(bot.mavzu_bormi(-1001234567890, 5), None, "bilib bo'lmadi — None (eskisi qoladi)")
        # /guruh yangi — eskilarni unutib, hammasi noldan
        bot.req = _Req
        ochgan.clear()
        ochildi.clear()
        eski = dict(bot.GURUH)
        bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1), True)
        teng(len(ochildi), len(bot.GURUH_MAVZULAR), "/guruh yangi — hammasi noldan ochildi")
        teng(any(bot.GURUH[k] == eski[k] for k in eski if k != 'id'), False, "/guruh yangi — eski id yo'q")
        teng('noldan' in xab[-1][2], True, "javob — «noldan»")
        # 3433: jonli main'ga chiqmaguncha (deploydan oldin) — ⭐ qator; chiqsa o'zi ishlaydi
        if hasattr(bot, 'mavzu_belgilari'):
            teng('Belgi qo\'yilmadi' in xab[-1][2], True, "3433: belgilar ro'yxati kelmadi — javobda aytiladi")

            # 3433: mavzu belgisi — getForumTopicIconStickers ro'yxatidan; nomda emoji yo'q; bor mavzuga editForumTopic
            teng(any(ord(c) > 0x2600 for _, n in bot.GURUH_MAVZULAR for c in n), False, "3433: mavzu nomlarida emoji yo'q")
            _st = [{'emoji': e, 'custom_emoji_id': f'id{i}'} for i, e in
                   enumerate(['📰', '🛒', '📈', '💬', '🎨', '📱', '💻', '📷', '🤖', '📁', '❤️'])]
            yuborilgan = []

            class _Belgi(_Req):
                @staticmethod
                def post(url, json=None, **k):
                    usul = url.rsplit('/', 1)[-1]
                    yuborilgan.append((usul, dict(json or {})))
                    if usul == 'getForumTopicIconStickers':
                        return _J({'ok': True, 'result': _st})
                    if usul == 'editForumTopic':
                        return _J({'ok': False, 'description': 'Bad Request: TOPIC_NOT_MODIFIED'})
                    return _Req.post(url, json, **k)
            bot.req = _Belgi
            b = bot.mavzu_belgilari()
            teng((b['post'], b['rasmlar'], b['kollaj'], len(set(b.values())), len(b)), ('id0', 'id9', 'id4', 10, 10),
                 "3433: har mavzuga o'z belgisi (istak tartibida, takrorsiz)")
            bot.GURUH = {}
            ochildi.clear()
            yuborilgan.clear()
            bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
            cr = [j for u, j in yuborilgan if u == 'createForumTopic']
            teng(([j.get('icon_custom_emoji_id') for j in cr][:3], len(cr)), (['id0', 'id1', 'id2'], 10),
                 "3433: yangi mavzu belgi bilan ochiladi")
            teng('Belgi qo\'yilmadi' in xab[-1][2], False, "3433: hammasiga belgi qo'yildi — ogohlantirish yo'q")
            yuborilgan.clear()
            bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
            ed = [j for u, j in yuborilgan if u == 'editForumTopic']
            teng((len(ed), ed[0]['name'], ed[0]['icon_custom_emoji_id'], 'Belgi qo\'yilmadi' in xab[-1][2]),
                 (10, 'Postlar', 'id0', False), "3433: bor mavzu — nom + belgi tahrirlanadi, NOT_MODIFIED xato emas")

            class _Huquqsiz(_Belgi):
                @staticmethod
                def post(url, json=None, **k):
                    if url.endswith('/editForumTopic'):
                        return _J({'ok': False, 'description': 'Bad Request: not enough rights to manage topics'})
                    return _Belgi.post(url, json, **k)
            bot.req = _Huquqsiz
            bot.guruh_sozla(-1001234567890, True, bot.Joy(-1001234567890, 1))
            teng(('Belgi qo\'yilmadi' in xab[-1][2], 'huquqi yo\'q' in xab[-1][2]), (True, True),
                 "3433: huquq yo'q — sababi oddiy so'z bilan aytiladi")
        else:
            print("  ⭐ 3433: o'tkazildi — bu bot.py da mavzu belgisi yo'q; lokal: python tests/bot-sof.py Kraken_bot")
        bot.req = _Req

        # 3213: ikki /guruh BIR VAQTDA (bo'sh guruh) — har mavzu bir martadan ochiladi
        import threading as _th
        import time as _t
        bot.GURUH = {}
        ochildi.clear()

        class _SekinReq(_Req):
            @staticmethod
            def post(url, json=None, **k):
                _t.sleep(0.01)
                return _Req.post(url, json=json, **k)
        bot.req = _SekinReq
        ipl = [_th.Thread(target=bot.guruh_sozla, args=(-1001234567890, True, bot.Joy(-1001234567890, 1))) for _ in range(2)]
        [t.start() for t in ipl]
        [t.join() for t in ipl]
        teng((len(ochildi), len(set(ochildi))), (len(bot.GURUH_MAVZULAR), len(bot.GURUH_MAVZULAR)),
             "ikki /guruh bir vaqtda — har mavzu bir martadan")
        bot.req = _Req
        bot.GURUH = bot.guruh_oqi('-1001234567890 post=12 olx=13 stat=14 mijoz=15 kollaj=16')

        # create_bot_elon: yo'nalish Apps Script'ga ham boradi (lichkadan — maydon yo'q)
        bot.SHEET_URL, bot.upload_to_imagekit = 'https://x', (lambda fid, *a: 'https://ik/' + fid)   # jonli: (file_id, papka, kengaytma)
        bot.create_bot_elon(['a'], 'pc')
        bot.create_bot_elon(['b'])
        dl = [_json.loads(_up.unquote(u.split('data=', 1)[1])) for u in sorov]
        teng(dl, [{'images': ['https://ik/a'], 'yonalish': 'pc'}, {'images': ['https://ik/b']}], 'botCreateElon payload')

        # Marshrut: guruhning PC mavzusiga rasm → e'lon pc bilan yaratiladi
        bot.GURUH = g
        bot.create_bot_elon = lambda fids, yonalish=None, har_rasm=None: (yaratildi.append((fids, yonalish)) or {'ok': True, 'num': 304})   # jonli: + har_rasm
        m = {'chat': {'id': g['id'], 'type': 'supergroup', 'is_forum': True}, 'from': {'id': bot.ADMIN_ID},
             'message_id': 5, 'message_thread_id': 22, 'photo': [{'file_id': 'kichik'}, {'file_id': 'katta'}]}

        async def _yur():
            await bot.handle_update({'message': m})
            await _a.sleep(0.3)
        _a.run(_yur())
        teng(yaratildi, [(['katta'], 'pc')], "PC mavzusidagi rasm — pc e'lon")
        teng((xab[-1][0], xab[-1][1]), (g['id'], 22), 'javob — o\'sha mavzuga')
    finally:
        for n, v in asl.items():
            setattr(bot, n, v)
        bot._guruh_holat.update(asl_holat)


sinov("MS3.2: rasm yuklash — guruhda bo'lim mavzulari, /guruh faqat yo'qlarini ochadi, e'lon o'sha bo'limga", _ms32)


# ═══ BUGUN60 Q5: e'lonning o'z yo'nalishi (jadvalda `yonalish`) — modelnikidan ustun (sayt elonYonalishlar bilan bir xil) ═══
def _q5_elon_yonalish():
    m = {'1': {'yonalish': 'mobile'}, '2': {'yonalish': 'mobile, pc'}}
    teng(bot.elon_yonalishlar({'specId': '', 'yonalish': 'camera'}, {}), ['camera'], 'chala, kamera mavzusidan:')
    teng(bot.elon_yonalishlar({'specId': '1', 'yonalish': 'PC'}, m), ['pc'], "o'zi — modeldan ustun:")
    teng(bot.elon_yonalishlar({'specId': '2', 'yonalish': ''}, m), ['mobile', 'pc'], "bo'sh — modelniki:")
    teng(bot.elon_yonalishlar({'specId': '2', 'yonalish': 'kino'}, m), ['mobile', 'pc'], 'buzuq — modelniki:')
    teng(bot.elon_yonalishlar({'specId': ''}, {}), ['mobile'], 'maydonsiz — sukut:')
    if 'olx' in bot.elon_yonalishlar({'yonalish': 'olx'}, {}):   # jonli bot.py da 3228 bo'lsa
        teng(bot.elon_yonalishlar({'specId': '1', 'yonalish': 'olx'}, m), ['olx'], "3228 OLX — o'zi:")


sinov("BUGUN60 Q5: e'lonning o'z yo'nalishi — kanal tanlashda modelnikidan ustun", _q5_elon_yonalish)


# ═══ BUGUN145 (2026-10-12): eski bot — o'z yo'li /webhook-eski, javob ESKI token bilan, yangi bot havolasi ═══
# Nega: eski bot webhook'i ham /webhook da edi → javob yangi token bilan ketib, yangi botga hali kirmaganlarga
# yetmasdi (403) — /start bosgan mijoz javobsiz qolardi (foydalanuvchi, 2026-10-12). Tarmoqsiz: req — soxta.
def _bugun145_eski_bot():
    import asyncio as _a
    import inspect as _ins
    import re

    class _Javob:
        status_code = 200

        def json(self):
            return {'ok': True, 'result': {}}

    class _Req:
        def __init__(self):
            self.sorov = []

        def post(self, url, json=None, timeout=None):
            self.sorov.append((url, json))
            return _Javob()

    class _Sorov:
        def __init__(self, data):
            self._d = data

        async def json(self):
            if isinstance(self._d, Exception):
                raise self._d
            return self._d

    nomlar = ('req', 'ESKI_BOT_TOKEN', 'BOT_USERNAME')
    asl = {n: getattr(bot, n) for n in nomlar}
    eski_url = 'https://api.telegram.org/botESKI:soxta/'
    try:
        bot.ESKI_BOT_TOKEN = 'ESKI:soxta'
        bot.BOT_USERNAME = 'yangi_sinov_bot'

        def yur(upd):
            bot.req = _Req()
            bot._eski_bot_javob(upd)
            return bot.req.sorov

        def tugma(payload):
            return payload['reply_markup']['inline_keyboard'][0][0]['url']

        shaxsiy = {'id': 777, 'type': 'private'}
        # a) /start — eski token bilan, yangi bot havolasi
        s = yur({'update_id': 1, 'message': {'chat': shaxsiy, 'text': '/start'}})
        teng(len(s), 1, '/start — bitta so\'rov:')
        teng(s[0][0], eski_url + 'sendMessage', 'ESKI token bilan:')
        teng((s[0][1]['chat_id'], tugma(s[0][1])), (777, 'https://t.me/yangi_sinov_bot'), 'havola:')
        teng('@yangi_sinov_bot' in s[0][1]['text'], True, 'matnda yangi bot:')
        # b) /start <param> — yangi botda o'sha joy ochiladi
        s = yur({'update_id': 2, 'message': {'chat': shaxsiy, 'text': '/start elon_248'}})
        teng(tugma(s[0][1]), 'https://t.me/yangi_sinov_bot?start=elon_248', '?start= saqlanadi:')
        s = yur({'update_id': 3, 'message': {'chat': shaxsiy, 'text': '/start a"><b>'}})
        teng(tugma(s[0][1]), 'https://t.me/yangi_sinov_bot', 'buzuq param — havolaga qo\'shilmaydi:')
        # c) oddiy matn ham javobsiz qolmaydi
        s = yur({'update_id': 4, 'message': {'chat': shaxsiy, 'text': 'narxi qancha?'}})
        teng((len(s), tugma(s[0][1])), (1, 'https://t.me/yangi_sinov_bot'), 'oddiy matn:')
        # d) guruh / kanal — javob YO'Q (eski bot guruhda ham bo'lishi mumkin — spam bo'lmasin)
        teng(yur({'update_id': 5, 'message': {'chat': {'id': -100123, 'type': 'supergroup'}, 'text': '/start'}}), [],
             'guruh:')
        teng(yur({'update_id': 6, 'channel_post': {'chat': {'id': -100777, 'type': 'channel'}, 'text': 'x'}}), [],
             'kanal posti:')
        # e) tugma (callback) — avval answerCallbackQuery (soat aylanib qolmasin), keyin xabar; ikkalasi eski token
        s = yur({'update_id': 7, 'callback_query': {'id': 'cq1', 'message': {'chat': shaxsiy}}})
        teng([u for u, _ in s], [eski_url + 'answerCallbackQuery', eski_url + 'sendMessage'], 'callback:')
        teng(s[0][1], {'callback_query_id': 'cq1'}, 'callback id:')
        s = yur({'update_id': 8, 'callback_query': {'id': 'cq2', 'message': {'chat': {'id': -1001, 'type': 'group'}}}})
        teng(s, [], 'guruhdagi callback — jim:')

        # f) eski_webhook — darhol 200, bir update — bir javob, token yo'q — jim, buzuq JSON — 200
        async def webhook(data, kut=0.3):
            r = await bot.eski_webhook(_Sorov(data))
            await _a.sleep(kut)
            return r.status

        bot.req = _Req()
        bot._ESKI_UPD.clear()
        upd = {'update_id': 901, 'message': {'chat': shaxsiy, 'text': '/start'}}
        teng(_a.run(webhook(upd)), 200, 'webhook 200:')
        teng(_a.run(webhook(upd)), 200, 'takror 200:')
        teng(len(bot.req.sorov), 1, 'Telegram qayta yuborsa — bir marta javob:')
        teng(_a.run(webhook(ValueError('json emas'))), 200, 'buzuq JSON — 200:')
        bot.ESKI_BOT_TOKEN = ''
        teng(_a.run(webhook({'update_id': 902, 'message': {'chat': shaxsiy, 'text': '/start'}})), 200, 'tokensiz 200:')
        teng(len(bot.req.sorov), 1, 'ESKI_BOT_TOKEN yo\'q — hech narsa yuborilmaydi:')

        # g) bitta yo'lga ikki bot ulanmaydi: yangi — /webhook, eski — /webhook-eski (main() manbasidan)
        m = _ins.getsource(bot.main)
        teng("add_post('/webhook-eski', eski_webhook)" in m, True, 'yo\'l ro\'yxatda:')
        mm = open(bot.__file__, encoding='utf-8').read()   # setWebhook — main() dan alohida funksiyaga ko'chgan (epaqa)
        teng(bool(re.search(r"bot\{ESKI_BOT_TOKEN\}/setWebhook.{0,200}/webhook-eski'", mm, re.S)), True,
             'eski bot setWebhook → /webhook-eski:')
        teng(bool(re.search(r"ESKI_BOT_TOKEN != BOT_TOKEN", mm)), True, 'bir xil token — eski webhook o\'rnatilmaydi:')
    finally:
        for n, v in asl.items():
            setattr(bot, n, v)
        bot._ESKI_UPD.clear()


sinov("BUGUN145: eski bot — /webhook-eski, ESKI token, yangi bot havolasi (?start= saqlanadi), guruh / kanalga jim, "
      "callback'ga javob, bir update — bir javob", _bugun145_eski_bot)


# ═══ BUGUN137: rebrending xabari — eski bot nomidan; /forwardxabari — faqat admin lichkasiga; /rebrending sinov | hammaga ═══
# Matn — foydalanuvchiniki, harfma-harf (BOSHQARUV/BER-2026-10-12-javoblar.md «Ilova»): bir harf o'zgarsa — test qizaradi.
_ILOVA_MATN = (
    "👀Kraken Mobile endi — Nuqta tech!\n\n"
    "📱Smartfonlarni ko’rish uchun yangi botimizga o’ting.\n"
    "🎁 Shuningdek, saytimizda konkurs boshlandi! Ishtirok eting va sovg’alarni yutib oling.\n\n"
    "🇷🇺 Kraken Mobile теперь — Nuqta Tech.\n\n"
    "📱 Чтобы посмотреть смартфоны, переходите в наш новый бот \n"
    "🎁 А ещё на нашем сайте стартовал конкурс! Участвуйте и выигрывайте призы."
)


def _bugun137_matn():
    teng(bot.REBREND_MATN, _ILOVA_MATN, 'matn (sinovdagi nusxa):')
    ber = os.path.join(os.path.dirname(ILDIZ), 'BOSHQARUV', 'BER-2026-10-12-javoblar.md')
    if os.path.exists(ber):   # boshqa kompyuterda fayl bo'lmasa — faqat nusxa bilan
        q = open(ber, encoding='utf-8').read().split('\n')
        i = next(n for n, s in enumerate(q) if s.startswith('## Ilova'))
        a = next(n for n in range(i, len(q)) if q[n] == '```')
        b = next(n for n in range(a + 1, len(q)) if q[n] == '```')
        teng(bot.REBREND_MATN, '\n'.join(q[a + 1:b]), 'matn (BER «Ilova»):')
    # foydalanuvchi bergan joylar: premium 👀 — 0/2, qalin — 2/32 va 184/34 (UTF-16)
    teng([(e['type'], e['offset'], e['length']) for e in bot.REBREND_ENT],
         [('custom_emoji', 0, 2), ('bold', 2, 32), ('bold', 184, 34)], 'entities:')
    teng(bot.REBREND_ENT[0]['custom_emoji_id'], '5210956306952758910', 'premium emoji id:')
    teng(bot.REBREND_KB['inline_keyboard'][0][0], {'text': "📱 Yangi botga o'tish",
                                                   'url': 'https://t.me/' + bot.BOT_USERNAME}, 'tugma:')
    teng(os.path.exists(bot.REBREND_RASM), True, 'rasm (rebrending.png):')


sinov("BUGUN137: rebrending matni «Ilova» bilan harfma-harf, premium 👀 va qalin joylari, tugma, rasm", _bugun137_matn)


def _bugun137_buyruqlar():
    import asyncio as _a
    import json as _json

    class _Javob:
        def __init__(self, kod, j):
            self.status_code, self._j = kod, j

        def json(self):
            return self._j

    class _Req:
        def __init__(self, kod=200):
            self.sorov, self.kod = [], kod

        def post(self, url, json=None, data=None, files=None, timeout=None):
            self.sorov.append((url, json if json is not None else data, files))
            if self.kod == 403:
                return _Javob(403, {'ok': False, 'description': 'Forbidden: bot was blocked by the user'})
            return _Javob(200, {'ok': True, 'result': {'message_id': 1, 'photo': [{'file_id': 'kichik'},
                                                                                     {'file_id': 'FID'}]}})

    nomlar = ('req', 'ESKI_BOT_TOKEN', 'send_msg', '_kk_tarqat', 'start_konkurs_flow', 'send_start')
    asl = {n: getattr(bot, n) for n in nomlar}
    asl_rebrend = dict(bot._rebrend, fid=dict(bot._rebrend['fid']))
    xab, tarqat = [], []
    eski = 'https://api.telegram.org/botESKI:soxta/'

    async def _tarqat(kampaniya, ids, joy, yubor):
        tarqat.append((kampaniya, ids, int(joy)))
        return 'tugadi'

    async def _jim(*a, **k):
        return None

    def yoz(uid, text, kod=200):
        bot.req = _Req(kod)
        m = {'chat': {'id': uid, 'type': 'private'}, 'from': {'id': uid}, 'text': text, 'message_id': 1}

        async def _yur():
            await bot.handle_update({'message': m})
            await _a.sleep(0.2)
        _a.run(_yur())
        return bot.req.sorov
    try:
        bot.ESKI_BOT_TOKEN = 'ESKI:soxta'
        bot.send_msg = lambda chat, text, keyboard=None, **k: xab.append((int(chat), text))
        bot._kk_tarqat = _tarqat
        bot.start_konkurs_flow = _jim
        bot.send_start = lambda *a, **k: None
        bot._rebrend['fid'] = {}

        # a) begona odam — hech narsa: Telegram'ga so'rov yo'q, tarqatma yo'q
        for t in ('/forwardxabari', '/rebrending sinov', '/rebrending hammaga'):
            teng(yoz(42, t), [], f'begona {t} — Telegram so\'rovi:')
        teng(tarqat, [], 'begona — tarqatma boshlanmadi:')

        # b) admin /forwardxabari — ESKI token bilan, faqat ADMIN_ID ga; rasm fayl bilan, keyingisi file_id bilan
        s = yoz(bot.ADMIN_ID, '/forwardxabari')
        teng([u for u, _, _ in s], [eski + 'sendPhoto'], 'eski bot sendPhoto:')
        d = s[0][1]
        teng((str(d['chat_id']), d['caption'], 'parse_mode' in d), (str(bot.ADMIN_ID), _ILOVA_MATN, False),
             'admin lichkasi, matn aynan, HTML emas:')
        teng(_json.loads(d['caption_entities'])[0]['type'], 'custom_emoji', 'premium emoji jo\'natildi:')
        teng(s[0][2]['photo'][0], 'rebrending.png', 'rasm fayl bilan:')
        teng('lichkangizga keldi' in xab[-1][1], True, 'adminga «keldi»:')
        s = yoz(bot.ADMIN_ID, '/forwardxabari@nuqta_tech_store_bot')
        teng((s[0][1]['photo'], s[0][2]), ('FID', None), 'ikkinchisi — file_id bilan (qayta yuklanmaydi):')

        # c) eski botga /start bosilmagan (403) — tushunarli javob
        bot._rebrend['fid'] = {}
        yoz(bot.ADMIN_ID, '/forwardxabari', kod=403)
        teng(xab[-1], (bot.ADMIN_ID, 'Avval @kraken_mobile_shop_bot ga /start bosing'), '403 javobi:')

        # d) /rebrending sinov — faqat admin id; hammaga — Mijozlar (ids=None), alohida kampaniya; argumentsiz — yordam
        yoz(bot.ADMIN_ID, '/rebrending sinov')
        k, ids, joy = tarqat[-1]
        teng((k.startswith('rebrending-sinov'), ids, joy), (True, [str(bot.ADMIN_ID)], bot.ADMIN_ID), 'sinov:')
        yoz(bot.ADMIN_ID, '/rebrending hammaga')
        teng(tarqat[-1], ('rebrending-hammaga', None, bot.ADMIN_ID), 'hammaga:')
        n = len(tarqat)
        for t in ('/rebrending', '/rebrending 12345', '/rebrending Hammaga'):
            yoz(bot.ADMIN_ID, t)
        teng(len(tarqat), n, 'noto\'g\'ri argument — tarqatma yo\'q:')
        teng('/rebrending hammaga' in xab[-1][1], True, 'yordam matni:')

        # e) ESKI_BOT_TOKEN yo'q — hech narsa ketmaydi
        bot.ESKI_BOT_TOKEN = ''
        teng(yoz(bot.ADMIN_ID, '/forwardxabari'), [], 'tokensiz — so\'rov yo\'q:')
        teng('ESKI_BOT_TOKEN' in xab[-1][1], True, 'tokensiz — adminga sabab:')
    finally:
        for n, v in asl.items():
            setattr(bot, n, v)
        bot._rebrend.clear()
        bot._rebrend.update(asl_rebrend)


sinov("BUGUN137: /forwardxabari — faqat admin, eski bot nomidan faqat admin lichkasiga (403 — «Avval … /start»); "
      "/rebrending sinov (faqat admin) va hammaga (Mijozlar) ajratilgan, begonaga — hech narsa", _bugun137_buyruqlar)


# ═══ BUGUN147: g'olib obunasi — tarmoq xatosi «obuna emas» EMAS; yashirin oyna sukut bo'yicha ═══
def _bugun147_obuna_va_yashirin():
    class J:
        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d

    class R:
        def __init__(self, javob):
            self.javob = javob

        def get(self, url, params=None, timeout=None):
            if isinstance(self.javob, Exception):
                raise self.javob
            return J(self.javob)

    asl_req, asl_time = bot.req, bot.time

    class T:
        def sleep(self, s):
            pass
    bot.time = T()
    try:
        for javob, kutilgan in ((ConnectionError('uzildi'), None), ({'ok': False, 'description': '502'}, None),
                                ({'ok': True, 'result': {'status': 'left'}}, False),
                                ({'ok': True, 'result': {'status': 'kicked'}}, False),
                                ({'ok': True, 'result': {'status': 'member'}}, True),
                                ({'ok': True, 'result': {'status': 'restricted', 'is_member': True}}, True)):
            bot.req = R(javob)
            teng(bot._kk_obunami('1', '@k'), kutilgan, '%r:' % (javob,))
    finally:
        bot.req, bot.time = asl_req, asl_time
    teng(bot._kk_yashirinmi({'status': 'active'}), True, 'maydon yo\'q (eski Apps Script) — yashirin:')
    teng(bot._kk_yashirinmi({'yashirin': False}), False, 'ochiq:')
    teng(bot._kk_kanal({'prize': 'TEST iPhone'}), bot.TEST_CHANNEL, 'sinov konkursi kanali:')
    teng(bot._kk_kanal({'prize': 'iPhone'}), bot.CHANNEL, 'asosiy kanal:')


sinov("BUGUN147: obuna tekshiruvi — tarmoq / 502 xatosi None (qayta tanlanmaydi), faqat left / kicked — False; "
      "yashirin maydoni yo'q — yashirin; sinov konkursi — TEST kanal", _bugun147_obuna_va_yashirin)


def _bugun194_gif():
    class _J:
        status_code = 200

        def json(self):
            return {'ok': True}

    class _R:
        def __init__(self):
            self.sorov = []

        def post(self, url, json=None, **k):
            self.sorov.append((url, json))
            return _J()
    asl = (bot.req, bot.send_msg, bot.START_RASM, dict(bot._start_rasm), bot.START_CAPTION)
    xab = []

    class _F(_R):   # photo qaytaradigan Telegram (file_id bilan)
        def post(self, url, json=None, **k):
            self.sorov.append((url, json, k.get('data'), bool(k.get('files'))))
            return _FJ()

    class _FJ(_J):
        def json(self):
            return {'ok': True, 'result': {'photo': [{'file_id': 'KICHIK'}, {'file_id': 'KATTA'}]}}

    class _X(_R):   # Telegram rad etadi
        def post(self, url, json=None, **k):
            self.sorov.append((url, json, k.get('data'), bool(k.get('files'))))
            return _XJ()

    class _XJ(_J):
        status_code = 400
        text = 'xato'

        def json(self):
            return {'ok': False}
    try:
        bot.send_msg = lambda chat, text, keyboard=None, **k: xab.append((int(chat), text, keyboard))
        rasm_yoli = bot.START_RASM
        teng(os.path.isfile(rasm_yoli), True, 'start_sayt.jpg fayli bor:')
        # a) birinchi /start — rasm FAYL sifatida yuklanadi (caption + tugma bilan), matn alohida ketmaydi
        bot._start_rasm['file_id'] = ''
        bot.req = _F()
        bot.send_start(7)
        teng([(u.rsplit('/', 1)[-1], f) for u, _j, _d, f in bot.req.sorov], [('sendPhoto', True)], 'birinchi /start — sendPhoto (fayl):')
        teng(bot.req.sorov[0][2]['caption'], bot.START_CAPTION, 'caption — START_CAPTION:')
        teng(xab, [], 'rasm ketdi — alohida matn yo\'q:')
        teng(bot._start_rasm['file_id'], 'KATTA', 'eng katta rasm file_id saqlandi:')
        # b) ikkinchi /start — saqlangan file_id bilan (fayl qayta yuklanmaydi)
        bot.req = _F()
        bot.send_start(8)
        teng([(u.rsplit('/', 1)[-1], d['photo'], f) for u, d, _x, f in bot.req.sorov], [('sendPhoto', 'KATTA', False)],
             'ikkinchi /start — file_id bilan:')
        teng(bot.req.sorov[0][1]['reply_markup'], bot.START_KB, 'tugma (Saytga kirish) rasmda:')
        # c) caption 1024 dan oshsa — rasm captionsiz, keyin matn + tugma
        bot.START_CAPTION = 'x' * 1100
        xab.clear()
        bot.req = _F()
        bot.send_start(9)
        teng('caption' in (bot.req.sorov[0][1] or {}), False, 'uzun matn — rasmda caption yo\'q:')
        teng(xab, [(9, 'x' * 1100, bot.START_KB)], 'uzun matn — alohida xabar + tugma:')
        bot.START_CAPTION = asl[4]
        # d) Telegram rasmni rad etsa — oddiy matn + tugma, file_id tozalanadi
        xab.clear()
        bot.req = _X()
        bot.send_start(7)
        teng(xab, [(7, bot.START_CAPTION, bot.START_KB)], 'rasm xatosi — matn + tugma:')
        teng(bot._start_rasm['file_id'], '', 'xatodan keyin file_id tozalandi:')
        # e) rasm fayli yo'q — matn + tugma
        xab.clear()
        bot.START_RASM = rasm_yoli + '.yoq'
        bot.req = _F()
        bot.send_start(7)
        teng(xab, [(7, bot.START_CAPTION, bot.START_KB)], 'fayl yo\'q — matn + tugma:')
    finally:
        bot.req, bot.send_msg, bot.START_RASM, bot._start_rasm, bot.START_CAPTION = asl[0], asl[1], asl[2], asl[3], asl[4]
    # f) eski (Kraken) GIF id va GIF yuborish yo'li bot kodida qolmagan
    kod = open(os.path.join(BOT_PAPKA, 'bot.py'), encoding='utf-8').read()
    teng('CgACAgIAAxkBAAMvaf3qQRiu8Kk4qBQZdISLTSIIDJYAAsGZAAJG3OhLX3fB57eReYE7BA' in kod, False, 'eski GIF id kodda:')
    teng('START_ANIM' in kod, False, 'GIF (START_ANIM) kodda:')


# BUGUN3081 ⭐: jonli bot.py da BUGUN198 YO'Q — /start hamon GIF (START_ANIM) yuboradi, START_RASM / _start_rasm yo'q. Test yumshatilmadi:
# jonli kodda funksiya paydo bo'lsa o'zi ishga tushadi; yo'q ekan — jim «o'tdi» emas, ochiq ⭐ qator (savol — ish fayli YAKUN).
if hasattr(bot, 'START_RASM'):
    sinov("BUGUN198: /start — GIF o'rniga rasm (start_sayt.jpg): fayl, keyin file_id; uzun matn; xato / fayl yo'q — matn + tugma; "
          "eski Kraken GIF hech qachon", _bugun194_gif)
else:
    print("  ⭐ BUGUN198: o'tkazildi — jonli bot.py da yo'q (/start hamon GIF yuboradi, START_RASM yo'q); funksiya kodga qaytarilsa test o'zi ishlaydi")


def _bugun204_azo_emas():
    # «a'zo emas» xabarlari: ikki kanal, tartib — 1) Nuqta tech (asosiy), 2) Nuqta tech · Mobile
    asl = (bot.TECH_KANAL, bot.send_msg, bot.CHANNEL_LINK)
    try:
        bot.CHANNEL_LINK = 'https://t.me/nuqta_tech_mobile'
        bot.TECH_KANAL = ''
        teng([(q[0]['text'], q[0]['url']) for q in bot.azo_kanal_tugmalari()],
             [('📢 Nuqta tech', 'https://t.me/nuqta_tech'), ('📢 Nuqta tech · Mobile', 'https://t.me/nuqta_tech_mobile')],
             "env bo'sh — asosiy kanal @nuqta_tech")
        bot.TECH_KANAL = '-1001234567890'
        teng(bot.azo_kanal_tugmalari()[0][0]['url'], 'https://t.me/nuqta_tech', "env -100… — havola @nuqta_tech")
        bot.TECH_KANAL = '@sinov_kanal'
        teng(bot.azo_kanal_tugmalari()[0][0]['url'], 'https://t.me/sinov_kanal', "env @username — o'sha kanal")
        yuborilgan = []
        bot.send_msg = lambda chat, matn, keyboard=None, *a, **k: yuborilgan.append((chat, matn, keyboard))
        bot.not_member_msg(7)
        chat, matn, kb = yuborilgan[0]
        teng(matn.index('1) Nuqta tech') < matn.index('2) Nuqta tech · Mobile'), True, 'matn: avval Nuqta tech, keyin Mobile')
        teng('Для участия' in matn, True, 'matn: ruscha ham')
        teng(len(kb['inline_keyboard']), 3, "2 kanal tugmasi + «A'zo bo'ldim»")
        teng(kb['inline_keyboard'][-1][0]['callback_data'], 'check_member', "oxirgi tugma — tekshiruv")
        # faqat a'zo BO'LMAGAN kanal ko'rsatiladi
        yuborilgan.clear()
        bot.not_member_msg(7, ['mobile'])
        _, matn, kb = yuborilgan[0]
        teng(('Nuqta tech · Mobile' in matn, '1) Nuqta tech\n' in matn, len(kb['inline_keyboard'])), (True, False, 2),
             "faqat Mobile yetishmasa — faqat u (matn va tugma)")
        yuborilgan.clear()
        bot.not_member_msg(7, ['tech'])
        _, matn, kb = yuborilgan[0]
        teng((kb['inline_keyboard'][0][0]['url'], 'Mobile' in matn), ('https://t.me/sinov_kanal', False),
             "faqat asosiy yetishmasa — faqat u")
        # a'zolik: ikkala kanal tekshiriladi; asosiy kanalni tekshirib bo'lmasa — to'smaydi
        holat = {}
        tekshirilgan = []

        class _R:
            @staticmethod
            def get(url, params=None, timeout=None):
                tekshirilgan.append(params['chat_id'])
                h = holat[params['chat_id']]
                return _Javob({'ok': False, 'description': 'Bad Request: member list is inaccessible'} if h is None
                              else {'ok': True, 'result': {'status': h}})
        asl_req = bot.req
        try:
            bot.req = _R
            bot.TECH_KANAL = ''
            for tech_h, mob_h, kutilgan in (('member', 'member', []), ('left', 'member', ['tech']),
                                            ('member', 'left', ['mobile']), ('left', 'left', ['tech', 'mobile']),
                                            ('kicked', 'creator', ['tech']), (None, 'member', []), (None, 'left', ['mobile'])):
                holat = {'@nuqta_tech': tech_h, bot.CHANNEL: mob_h}
                tekshirilgan.clear()
                teng(bot.yetishmagan_kanallar(5), kutilgan, f'asosiy={tech_h}, Mobile={mob_h}')
                teng(tekshirilgan, ['@nuqta_tech', bot.CHANNEL], 'ikkala kanal tekshirildi (avval asosiy)')
        finally:
            bot.req = asl_req
    finally:
        bot.TECH_KANAL, bot.send_msg, bot.CHANNEL_LINK = asl


# BUGUN3081 ⭐: jonli bot.py da BUGUN204 YO'Q — not_member_msg bitta kanal (CHANNEL_LINK) tugmasi, azo_kanal_tugmalari / yetishmagan_kanallar yo'q.
if hasattr(bot, 'azo_kanal_tugmalari'):
    sinov("BUGUN204: konkurs «a'zo emas» xabari — ikki kanal (Nuqta tech, keyin Mobile), uz + ru; asosiy kanal manzili", _bugun204_azo_emas)
else:
    print("  ⭐ BUGUN204: o'tkazildi — jonli bot.py da yo'q (konkurs «a'zo emas» — bitta kanal, azo_kanal_tugmalari yo'q); funksiya qaytarilsa test o'zi ishlaydi")



# ═══ BUGUN208: yashirin bron ═══
def _bugun208_bron():
    import asyncio, tempfile

    class _Rq:
        def __init__(self, d): self._d = d
        async def json(self): return self._d

    class _J:
        status_code = 200   # jonli kod (_kk_tg) javob kodini o'qiydi
        def __init__(self, d): self._d = d
        def json(self): return self._d

    yuborilgan = []

    class _R:
        @staticmethod
        def post(url, json=None, timeout=None, **kw):
            yuborilgan.append(json)
            return _J({'ok': True})

    foydalanuvchi = {'A': {'id': 111, 'ism': 'Ali Valiyev', 'username': 'ali_v'},
                     'B': {'id': 222, 'ism': 'Bobur', 'username': ''}}
    asl = (bot.req, bot.check_init_data, bot._init_data_user, bot.elon_cache_get, bot.BRON_FAYL, bot.BRON_MUDDAT_S, bot.blok,
           bot._mijoz_buyurtma_yoz, bot._chek_mijozga_xabar, bot._buyurtma_xabar_belgila)
    elon = {'num': '55', 'price': 500, 'specId': 'm1', 'status': 'active'}

    async def fonli(c):   # 6513: adminga xabar javobdan keyin (fon vazifa)
        r = await c
        while getattr(bot, '_BUYURTMA_FON', None):
            await asyncio.gather(*list(bot._BUYURTMA_FON))
        return r

    def run(c):
        return asyncio.new_event_loop().run_until_complete(fonli(c))

    async def blok_(fn, *a, **k):
        return fn(*a, **k)
    try:
        bot.req = _R
        bot.blok = blok_
        # jonli kod (BUGUN225/296/295): buyurtma profilga yoziladi, mijozga xabar ketadi, yozuvga «yuborildi» belgilanadi — tarmoq / fayl kerak emas
        bot._mijoz_buyurtma_yoz = lambda *a, **k: None
        bot._chek_mijozga_xabar = lambda *a, **k: None
        bot._buyurtma_xabar_belgila = lambda *a, **k: None
        bot.BRON_FAYL = os.path.join(tempfile.mkdtemp(), 'bron.json')
        bot.BRON_MUDDAT_S = 0
        bot.check_init_data = lambda x, max_age=86400: (foydalanuvchi[x]['id'] if x in foydalanuvchi else None)
        bot._init_data_user = lambda x: foydalanuvchi.get(x)
        bot.elon_cache_get = lambda n: (elon, {'m1': {'name': 'iPhone 15'}})
        bot._BRON.clear(); bot._BRON_OGOH.clear(); bot._BUYURTMA_KORILGAN.clear(); bot._BUYURTMA_SONI.clear()
        # asyncio tasks/executorlar o'rniga: ogohlantirish sinxron
        asl_loop_ex = asyncio.base_events.BaseEventLoop.run_in_executor
        def _sinxron(self, ex, fn, *a):
            f = self.create_future()
            f.set_result(fn(*a))
            return f
        asyncio.base_events.BaseEventLoop.run_in_executor = _sinxron

        def buyurtma(kim, order):
            return run(bot.buyurtma_endpoint(_Rq({'initData': kim, 'num': '55', 'order': order, 'name': 'Ali', 'phone': '+998901234567',
                                                  'tur': 'yandex', 'lat': 41.3, 'lon': 69.2, 'kurs': 12500}))).body
        def tekshir(kim):
            return run(bot.bron_tekshir_endpoint(_Rq({'initData': kim, 'num': '55'}))).body

        # 1) bron yo'q — false, admin xabari yo'q
        teng(json_(tekshir('B')), {'bron': False}, "bron yo'q")
        teng(yuborilgan, [], "bron yo'q — xabar yo'q")
        # 2) A buyurtma berdi — bron A ga, admin xabarida «Bronni bekor qilish» tugmasi
        buyurtma('A', 'AAAA1')
        teng(bot._BRON['55']['uid'], 111, 'bron A ga yozildi')
        teng(any('bkb:s:111:AAAA1' in str(m) for m in yuborilgan), True, 'bekor qilish tugmasi (4868)')
        yuborilgan.clear()
        # 3) A o'zi tekshirsa — bron emas; B tekshirsa — faqat {bron: True}, admin 2-mijoz ma'lumotini oladi
        teng(json_(tekshir('A')), {'bron': False}, "o'zi uchun bron emas")
        teng(yuborilgan, [], "o'zi — xabar yo'q")
        j = json_(tekshir('B'))
        teng(j, {'bron': True}, 'saytga faqat bron:true (kim — yo\'q)')
        teng(len(yuborilgan), 1, 'adminga bitta xabar')
        matn = yuborilgan[0]['text']
        teng('Bobur' in matn and 'AAAA1' in matn and 'tg://user?id=222' in matn, True, '2-mijoz ismi, 1-buyurtma, profil havolasi')
        # 4) takror bosish 10 daqiqada ikkinchi xabar bermaydi
        tekshir('B')
        teng(len(yuborilgan), 1, 'takror xabar yo\'q')
        # 5) poyga: B ham buyurtma berdi — bron A da qoladi, admin ogohlantirish oladi (yangi buyurtma xabari + ogohlantirish)
        bot._BRON_OGOH.clear(); yuborilgan.clear()
        buyurtma('B', 'BBBB2')
        teng(bot._BRON['55']['uid'], 111, 'bron 1-mijozda qoldi')
        teng(any('2-mijoz' in str(m.get('text', '')) and 'BBBB2' in str(m.get('text', '')) for m in yuborilgan), True, '2-buyurtma ogohlantirishi')
        # 6) admin bekor qiladi — eski buyurtma raqami bilan (boshqasiga tegmaydi), keyin to'g'risi bilan
        sent = []
        asl_send = bot.send_msg
        bot.send_msg = lambda c, t, k=None: sent.append(t)
        try:
            run(bot.bron_bekor_tugma(bot.ADMIN_ID, 'bron_och:55:ZZZZ9'))
            teng('55' in bot._BRON, True, "boshqa buyurtma raqami bilan bekor qilinmaydi")
            run(bot.bron_bekor_tugma(bot.ADMIN_ID, 'bron_och:55:AAAA1'))
        finally:
            bot.send_msg = asl_send
        teng('55' in bot._BRON, False, 'bron bekor qilindi')
        teng(json_(tekshir('B')), {'bron': False}, 'bekordan keyin ochiq')
        # 7) fayldan qayta yuklanadi
        bot._bron_qoy('55', 111, 'AAAA1'); bot._BRON.clear(); bot._bron_yuklash()
        teng(bot._BRON.get('55', {}).get('order'), 'AAAA1', 'fayldan tiklandi')
        # 8) muddat: BRON_MUDDAT_S o'tsa bron o'zi tugaydi
        bot.BRON_MUDDAT_S = 60
        bot._BRON['55']['ts'] -= 120
        teng(bot._bron_olish('55'), None, 'muddat tugadi')
        # 9) imzosiz — 401
        teng(run(bot.bron_tekshir_endpoint(_Rq({'initData': 'x', 'num': '55'}))).status, 401, 'imzosiz')
    finally:
        asyncio.base_events.BaseEventLoop.run_in_executor = asl_loop_ex
        (bot.req, bot.check_init_data, bot._init_data_user, bot.elon_cache_get, bot.BRON_FAYL, bot.BRON_MUDDAT_S, bot.blok,
         bot._mijoz_buyurtma_yoz, bot._chek_mijozga_xabar, bot._buyurtma_xabar_belgila) = asl
        bot._BRON.clear(); bot._BRON_OGOH.clear()


def json_(b):
    import json
    return json.loads(b)


sinov("BUGUN208: yashirin bron — yo'q / bor / 2-buyurtma (poyga) / bekor qilish / muddat; saytga faqat bron:true", _bugun208_bron)

def _bugun207_filial():
    """EMU / BTS — oddiy matn: adminga «📍 EMU: <matn>»; /buyurtma faqat 1..150 belgili filial matnini qabul qiladi."""
    import asyncio
    teng(bot._buyurtma_joy_matn({'tur': 'emu', 'manzil': "Samarqand, Qo'shko'pir filiali"}), "EMU: <code>Samarqand, Qo'shko'pir filiali</code>", 'EMU (3633: <code> — bosilsa nusxa)')
    teng(bot._buyurtma_joy_matn({'tur': 'bts', 'manzil': '<b>x</b>'}), 'BTS: <code>&lt;b&gt;x&lt;/b&gt;</code>', 'BTS — HTML qochiriladi')
    teng(bot._buyurtma_joy_matn({'tur': 'yandex', 'lat': 41.3, 'lon': 69.2}).startswith('🚕 Yandex Go — <a href="https://yandex.uz/maps/'), True, 'Yandex Go o\'zgarmadi')
    yuborilgan = []
    asl = (bot.check_init_data, bot._buyurtma_yubor, bot._buyurtma_tayyorla, bot._mijoz_buyurtma_yoz, bot._chek_mijozga_xabar)
    bot.check_init_data = lambda d, max_age=86400: 111
    # jonli kod (BUGUN295/225/296): endpoint avval _buyurtma_tayyorla + _mijoz_buyurtma_yoz, keyin _buyurtma_yubor(…, tayyor=) chaqiradi
    bot._buyurtma_tayyorla = lambda *a, **k: {'matn': 'x'}
    bot._mijoz_buyurtma_yoz = lambda *a, **k: None
    bot._chek_mijozga_xabar = lambda *a, **k: None
    bot._buyurtma_yubor = lambda uid, num, order, ism, tel, joy, kurs, *a, **k: (yuborilgan.append(joy) or (True, ''))

    class _So:
        def __init__(self, d): self.d = d
        async def json(self): return self.d
    try:
        def sorov(**kw):
            d = {'initData': 'x', 'num': '9001', 'order': 'S%s' % (len(yuborilgan) + 7000 + sorov.n), 'name': 'Sinov', 'phone': '+998 11 111 11 11', 'tur': 'emu', 'kurs': 12000}
            sorov.n += 1
            d.update(kw)
            async def fonli():   # 6513: adminga xabar javobdan keyin (fon vazifa)
                r = await bot.buyurtma_endpoint(_So(d))
                while getattr(bot, '_BUYURTMA_FON', None):
                    await asyncio.gather(*list(bot._BUYURTMA_FON))
                return r
            return asyncio.run(fonli()).status
        sorov.n = 0
        teng(sorov(manzil="Samarqand, Qo'shko'pir filiali"), 200, 'to\'g\'ri filial')
        # jonli kod (BUGUN296): joy ichiga 'kurs' ham qo'shiladi («💳 To'lash» summasi); tur / manzil o'sha
        teng(yuborilgan[-1], {'tur': 'emu', 'manzil': "Samarqand, Qo'shko'pir filiali", 'kurs': 12000}, 'botga ketgan joy')
        teng(sorov(tur='bts', manzil='  Toshkent \n  Chilonzor  '), 200, 'BTS, ortiqcha bo\'shliq')
        teng(yuborilgan[-1]['manzil'], 'Toshkent Chilonzor', 'bo\'shliqlar yig\'ildi')
        n = len(yuborilgan)
        teng(sorov(manzil=''), 400, "bo'sh filial")
        teng(sorov(manzil='   '), 400, "faqat bo'sh joylar")
        teng(sorov(), 400, 'manzil umuman yo\'q')
        teng(sorov(manzil='x' * 151), 400, '151 belgi')
        teng(sorov(manzil='https://yandex.uz/maps/org/1/'), 200, 'matn — nima yozsa shu (havola ham oddiy matn)')
        teng(len(yuborilgan), n + 1, 'xato so\'rovlar adminga bormadi')
    finally:
        bot.check_init_data, bot._buyurtma_yubor, bot._buyurtma_tayyorla, bot._mijoz_buyurtma_yoz, bot._chek_mijozga_xabar = asl
        bot._BUYURTMA_KORILGAN.clear(); bot._BUYURTMA_SONI.clear()


sinov("BUGUN207: /buyurtma — EMU / BTS oddiy matn «Qaysi filial?» (📍 EMU: …), Yandex havolasi tekshiruvi yo'q; Yandex Go o'zgarmadi", _bugun207_filial)


def _bugun271_raqam():
    """BUGUN271: /mijoz_holat — egasiga o'z raqami to'liq; /mijoz_tel — yetkazish raqamini o'zgartirish. Imzo shart, uid faqat
    imzodan (so'rovdagi user_id hisobga olinmaydi), noto'g'ri format — 400. Soxta raqamlar (11 11 …), fayl — vaqtinchalik."""
    import asyncio, tempfile, json as _json
    teng(bot._tel_uz('+998901234567'), '+998 90 123 45 67', '+998… — bitta qator')
    teng(bot._tel_uz('998 90 123-45-67'), '+998 90 123 45 67', 'bo\'shliq / chiziqcha')
    teng(bot._tel_uz('90 123 45 67'), '+998 90 123 45 67', '9 raqam — +998 qo\'shiladi')
    for yomon in ('', '+998 90 123 45', '+7 901 234 56 78', '+998 00 123 45 67', '+998 90 123 45 678', 'abc'):
        teng(bot._tel_uz(yomon), '', 'rad: %r' % yomon)
    asl = (bot.check_init_data, bot.MIJOZ_FAYL, bot._mijoz_sync_yoqilgan, dict(bot._MIJOZ))
    imzo = {'A': 111, 'B': 222}
    bot.check_init_data = lambda s, max_age=86400: imzo.get(s)
    bot.MIJOZ_FAYL = os.path.join(tempfile.mkdtemp(), 'mijoz.json')
    bot._mijoz_sync_yoqilgan = lambda: False

    class _So:
        def __init__(self, d): self.d = d
        async def json(self): return self.d
    ish = lambda fn, d: asyncio.run(fn(_So(d)))
    jsn = lambda r: _json.loads(r.text)
    try:
        bot._MIJOZ.clear()
        bot._MIJOZ['111'] = {'tels': {'akkaunt': '+998 11 111 11 11'}, 'buyurtma': []}
        bot._MIJOZ['222'] = {'tels': {'akkaunt': '+998 22 222 22 22', 'dostavka': '+998 33 333 33 33'}, 'buyurtma': []}
        # imzosiz / noto'g'ri imzo — rad, raqam yo'q
        for d in ({}, {'initData': ''}, {'initData': 'soxta', 'user_id': 222}):
            r = ish(bot.mijoz_holat_endpoint, d)
            teng((r.status, '22 222' in r.text), (401, False), "/mijoz_holat imzosiz rad: %r" % d)
            r = ish(bot.mijoz_tel_endpoint, dict(d, tel='+998 44 444 44 44'))
            teng(r.status, 401, "/mijoz_tel imzosiz rad: %r" % d)
        teng(bot._MIJOZ['222']['tels']['dostavka'], '+998 33 333 33 33', "rad etilgan so'rov hech narsani o'zgartirmadi")
        # egasi — o'z raqami to'liq; boshqa odamniki kelmaydi (so'rovdagi user_id e'tiborsiz)
        r = ish(bot.mijoz_holat_endpoint, {'initData': 'A', 'user_id': 222})
        teng(r.status, 200, 'egasi — 200')
        teng(jsn(r)['tels'], [{'id': 'akkaunt', 'tel': '+998 11 111 11 11', 'niqob': '+998 ** *** 11 11'}], "to'liq raqam + niqob (moslik)")
        teng(any(x in r.text for x in ('22 222', '33 333')), False, "boshqa odamning raqami kelmadi")
        # noto'g'ri format — 400, o'zgarmaydi
        for yomon in ('', '12345', '+7 901 234 56 78', '+998 00 123 45 67'):
            r = ish(bot.mijoz_tel_endpoint, {'initData': 'A', 'tel': yomon})
            teng((r.status, jsn(r).get('error')), (400, 'format'), "format rad: %r" % yomon)
        teng('dostavka' in bot._MIJOZ['111']['tels'], False, "rad etilgan format yozilmadi")
        # to'g'ri — faqat o'zining yetkazish raqami; akkaunt o'zgarmaydi; boshqa odamniki o'zgarmaydi
        r = ish(bot.mijoz_tel_endpoint, {'initData': 'A', 'tel': '44 444-44-44', 'user_id': 222})
        teng(r.status, 200, "to'g'ri raqam — 200")
        teng(jsn(r)['tels'][1], {'id': 'dostavka', 'tel': '+998 44 444 44 44', 'niqob': '+998 ** *** 44 44'}, 'javobda yangi raqam')
        teng(bot._MIJOZ['111']['tels'], {'akkaunt': '+998 11 111 11 11', 'dostavka': '+998 44 444 44 44'}, 'saqlandi, akkaunt o\'sha')
        teng(bot._MIJOZ['222']['tels']['dostavka'], '+998 33 333 33 33', "boshqa odamniki o'zgarmadi")
        with open(bot.MIJOZ_FAYL, encoding='utf-8') as f:
            teng(_json.load(f)['111']['tels']['dostavka'], '+998 44 444 44 44', 'faylga yozildi')
        # akkaunt raqamining o'zi — alohida yetkazish raqami olib tashlanadi
        r = ish(bot.mijoz_tel_endpoint, {'initData': 'A', 'tel': '+998111111111'})
        teng((r.status, [x['id'] for x in jsn(r)['tels']]), (200, ['akkaunt']), "akkaunt bilan bir xil — faqat akkaunt qoladi")
    finally:
        bot.check_init_data, bot.MIJOZ_FAYL, bot._mijoz_sync_yoqilgan = asl[:3]
        bot._MIJOZ.clear(); bot._MIJOZ.update(asl[3])


# Jonli bot (BOT_PAPKA) da /mijoz_tel bor; eski nusxada (BOT_PAPKA bermasdan lokal Kraken_bot/) — o'tkazib yuboriladi (xato emas).
if hasattr(bot, 'mijoz_tel_endpoint'):
    sinov("BUGUN271: /mijoz_holat to'liq raqam faqat egasiga; /mijoz_tel — imzosiz rad, boshqa odamniki yo'q, noto'g'ri format rad", _bugun271_raqam)
else:
    print("  · BUGUN271: o'tkazildi — bu bot.py da /mijoz_tel yo'q (GitHub Kraken bot bilan sinaladi)")


def _b3232_tugma():
    """3232: Telegram «Mijozga yozish» (tg://user) tugmasini 400 BUTTON_USER_INVALID bilan rad etsa — xabar shu tugmasiz
    qayta yuboriladi (№S3CZVC buyurtmasi 2026-10-22 dan 6 kun adminga yetmagan). Soxta Telegram — tarmoqqa hech narsa ketmaydi."""
    import json as _json

    class J:
        def __init__(self, kod, d):
            self.status_code, self._d, self.text = kod, d, _json.dumps(d)

        def json(self):
            return self._d

    yuborilgan = []

    class Tg:
        def post(self, url, **kw):
            p = kw.get('json') or {}
            bor = any(str(t.get('url') or '').startswith('tg://user')
                      for q in (p.get('reply_markup') or {}).get('inline_keyboard') or [] for t in q)
            yuborilgan.append((p, 400 if bor else 200))
            if bor:
                return J(400, {'ok': False, 'description': 'Bad Request: BUTTON_USER_INVALID'})
            return J(200, {'ok': True, 'result': {'message_id': 1}})

    klava = bot._buyurtma_klava(7, 'X1', 'kutilmoqda', [])
    asl, ustki = bot.req._asl, bot.req.__dict__.pop('post', None)   # oldingi sinovlar req.post ni almashtirgan bo'lishi mumkin
    bot.req._asl = Tg()
    try:
        h, _ = bot._kk_tg('sendMessage', {'chat_id': 1, 'text': 'x', 'reply_markup': klava})
    finally:
        bot.req._asl = asl
        if ustki is not None:
            bot.req.post = ustki
    teng(h, 'yuborildi', 'tugma rad etilsa ham xabar yetdi')
    teng([k for _, k in yuborilgan], [400, 200], '400 → tugmasiz qayta')
    qoldi = yuborilgan[-1][0]['reply_markup']['inline_keyboard']
    teng(any('url' in t for q in qoldi for t in q), False, "tg://user tugmasi olindi")
    teng(sum(len(q) for q in qoldi), sum(len(q) for q in klava['inline_keyboard']) - 1, 'holat tugmalari qoldi')


if hasattr(bot, '_tg_user_tugmasiz'):
    sinov('3232: «Mijozga yozish» tugmasi rad etilsa (button_user_invalid) — xabar tugmasiz yetadi', _b3232_tugma)
else:
    print("  · 3232: o'tkazildi — bu bot.py da tugmasiz qayta yuborish yo'q (eski nusxa)")


# ═══ 3262: sharh / baho ═══
def _b3262_muhit(**b):
    """Soxta mijoz + Telegram: tarmoqqa chiqmaydi. Qaytaradi — (buyurtma, yuborilganlar, tiklash)."""
    asl = (dict(bot._MIJOZ), bot._kk_tg, bot._mijoz_saqlash, bot._sharh_tovar, getattr(bot, 'SHARH_MATN', None))
    yub = []
    bot._kk_tg = lambda usul, p, **k: (yub.append((usul, p)), (_b3262_muhit.natija, {}))[1]
    _b3262_muhit.natija = 'yuborildi'
    bot._mijoz_saqlash = lambda: None
    bot._sharh_tovar = lambda x: {'num': '101', 'spec': 'p9', 'model': 'Pixel 9'}
    buy = dict({'order': 'A1B2', 'holat': 'yetkazildi', 'holat_ts': bot.SHARH_BOSHI + 10, 'til': 'uz', 'ism': 'Ali Valiyev',
                'tovar': [{'num': '101', 'narx': 100}]}, **b)
    bot._MIJOZ.clear()
    bot._MIJOZ['7'] = {'tels': {}, 'buyurtma': [buy]}

    def tikla():
        bot._MIJOZ.clear()
        bot._MIJOZ.update(asl[0])
        bot._kk_tg, bot._mijoz_saqlash, bot._sharh_tovar = asl[1:4]
        if asl[4] is not None:
            bot.SHARH_MATN = asl[4]
    return buy, yub, tikla


def _b3262_matn_yoqil():
    """3262.1: matn yoqilgan holat sinovlari — sozlama True ga (eski bot.py da sozlama yo'q, u doim matn so'raydi)."""
    if hasattr(bot, 'SHARH_MATN'):
        bot.SHARH_MATN = True


_B3262_KUN = bot.SHARH_BOSHI + 4 * 86400 if hasattr(bot, 'SHARH_BOSHI') else 0   # 18:00 Toshkent — kunduz
_b3262_soat = lambda t, s: t - (t + 5 * 3600) % 86400 + s * 3600   # shu kunning Toshkent soati (qat'iy sana yo'q)


def _b3262_sorash():
    buy, yub, tikla = _b3262_muhit()
    try:
        kun = _b3262_soat(_B3262_KUN, 12)
        teng(bot._sharh_ish(_b3262_soat(_B3262_KUN, 3)), (0, 0), 'tunda:')
        teng(bot._sharh_ish(_b3262_soat(_B3262_KUN, 21)), (0, 0), 'kechqurun:')
        teng(bot._sharh_ish(_b3262_soat(buy['holat_ts'], 12) + 86400), (0, 0), '3 kun bo\'lmagan:')
        teng(yub, [], 'hali xabar yo\'q:')
        teng(bot._sharh_ish(kun), (0, 1))
        teng([t['callback_data'] for t in yub[0][1]['reply_markup']['inline_keyboard'][0]], [f'bb:{n}:A1B2' for n in range(1, 6)])
        teng(bot._sharh_ish(kun + 700), (0, 0), 'ikkinchi marta so\'ramaydi:')
        teng(buy['yetkaz']['baho_sor'], kun)
    finally:
        tikla()


def _b3262_filtr():
    for b, izoh in (({'holat_ts': bot.SHARH_BOSHI - 10}, 'eski buyurtma'), ({'holat': 'yopildi'}, 'yopilgan'), ({'holat': 'bekor'}, 'bekor'),
                    ({'yetkaz': {'sharh': {'baho': 5}}}, 'baholangan'), ({'yetkaz': {'baho_sor': 'blok'}}, 'bloklagan')):
        _, yub, tikla = _b3262_muhit(**b)
        try:
            teng(bot._sharh_ish(_b3262_soat(_B3262_KUN, 12)), (0, 0), izoh + ':')
            teng(yub, [], izoh + ':')
        finally:
            tikla()


def _b3262_bloklagan():
    buy, _, tikla = _b3262_muhit()
    try:
        _b3262_muhit.natija = 'bloklagan'
        teng(bot._sharh_ish(_b3262_soat(_B3262_KUN, 12)), (0, 0))
        teng(buy['yetkaz']['baho_sor'], 'blok')
    finally:
        tikla()


def _b3262_oqim():
    buy, yub, tikla = _b3262_muhit()
    try:
        _b3262_matn_yoqil()
        bot._sharh_tugma_ish(7, 7, 55, 'bb:2:A1B2')
        s = buy['yetkaz']['sharh']
        teng((s['baho'], s['hol'], s['bot'], s['spec'], s['ism']), (2, 'yoz', 1, 'p9', 'Ali V.'))
        teng(buy['holat'], 'yopildi', 'baho — buyurtma yopiladi:')
        teng(yub[-1][0], 'editMessageText')
        teng(bot._sharh_kutyapti(7), 'A1B2')
        teng(bot._sharh_kutyapti(7, s['ts'] + bot.SHARH_MATN_KUT_S + 1), '', '30 daqiqadan keyin:')
        bot._sharh_tugma_ish(7, 7, 55, 'bb:5:A1B2')
        teng(buy['yetkaz']['sharh']['baho'], 2, 'ikkinchi bosish baho o\'zgarmaydi:')
        bot._sharh_matn_qabul(7, 'A1B2', '  yomon   ahmoq  ')
        teng(buy['yetkaz']['sharh']['matn'], 'yomon ahmoq')
        teng(buy['yetkaz']['sharh']['hol'], 'mod')
        adm = [p for u, p in yub if u == 'sendMessage' and p['chat_id'] == bot.ADMIN_ID]
        teng(len(adm), 1, 'adminga bitta:')
        teng(('Past baho' in adm[0]['text'], "Yomon so'z" in adm[0]['text']), (True, True))
        teng('Ali Valiyev' in adm[0]['text'], False, "to'liq ism yo'q:")
        bot._sharh_matn_qabul(7, 'A1B2', 'ikkinchi')
        teng(buy['yetkaz']['sharh']['matn'], 'yomon ahmoq', 'modda matn o\'zgarmaydi:')
        teng(bot._sharh_sheet_dict('7', buy)['holat'], 'kutilmoqda')
        bot._sharh_mod_ish(1, 2, 'shm:ok:7:A1B2')
        teng(bot._sharh_sheet_dict('7', buy)['holat'], 'chiqdi')
        teng(yub[-1][1]['reply_markup']['inline_keyboard'][0][0]['text'], '🙈 Yashirish')
        bot._sharh_mod_ish(1, 2, 'shm:rad:7:A1B2')
        teng(bot._sharh_sheet_dict('7', buy)['holat'], 'rad', 'yashirish:')
        teng(len([1 for u, p in yub if p.get('chat_id') == bot.ADMIN_ID]), 1, 'qaror yangi xabar yubormaydi:')
    finally:
        tikla()


def _b3262_kechikkan():
    """Yulduz bosib yozmay ketdi — 30 daqiqadan keyin sikl adminga bitta yuboradi; aniq xato bo'lsa qayta uriniladi."""
    buy, yub, tikla = _b3262_muhit()
    try:
        _b3262_matn_yoqil()
        bot._sharh_tugma_ish(7, 7, 55, 'bb:5:A1B2')
        ts = buy['yetkaz']['sharh']['ts']
        kun = _b3262_soat(ts, 12) + 86400   # ertasi 12:00 Toshkent
        _b3262_muhit.natija = 'xato'
        teng(bot._sharh_ish(kun), (0, 0))
        teng(buy['yetkaz']['sharh']['hol'], 'yoz', 'aniq ketmadi:')
        _b3262_muhit.natija = 'yuborildi'
        teng(bot._sharh_ish(kun), (1, 0))
        teng(bot._sharh_ish(kun), (0, 0))
        teng(buy['yetkaz']['sharh']['hol'], 'mod')
    finally:
        tikla()


def _b32621_matnsiz():
    """3262.1: SHARH_MATN=False (odatiy) — yulduz → «Rahmat! ★★★★☆», matnga taklif ham «Yozmayman» ham yo'q; adminga darhol bitta;
    mijoz yozgani sharhga tushmaydi."""
    import re
    buy, yub, tikla = _b3262_muhit()
    try:
        teng(bot.SHARH_MATN, False, 'odatiy sozlama:')
        bot._sharh_tugma_ish(7, 7, 55, 'bb:4:A1B2')
        s = buy['yetkaz']['sharh']
        teng((s['baho'], s['hol'], s['matn']), (4, 'mod', ''))
        tah = [p for u, p in yub if u == 'editMessageText']
        teng(len(tah), 1)
        teng('★★★★☆' in tah[0]['text'], True, 'yulduz:')
        teng(bool(re.search(r'yozing|напишите|Yozmayman|Пропустить|fikr', tah[0]['text'], re.I)) or 'reply_markup' in tah[0], False,
             "matnga taklif yo'q:")
        teng(len([1 for u, p in yub if u == 'sendMessage' and p['chat_id'] == bot.ADMIN_ID]), 1, 'adminga darhol bitta:')
        teng(bot._sharh_kutyapti(7), '', 'matn kutilmaydi:')
        teng(bot._sharh_ish(s['ts'] + 7200), (0, 0), "sikl qayta yubormaydi:")
        teng('fikr' in bot._sharh_rahmat(buy), False)
    finally:
        tikla()


def _b3262_sayt_eski():
    teng(bot._sharh_sheet_dict('7', {'yetkaz': {'sharh': {'baho': 5, 'ts': 1}}}), None, "3262 dan oldingi sharh varaqqa tushmaydi:")
    teng((bot._sharh_ism('Abdurahmon Sobirov 998901234567'), bot._sharh_ism('12345'), bot._sharh_ism('')), ('Abdurahmon S.', '', ''))
    teng(max(len(t['callback_data'].encode()) for q in bot._sharh_admin_klava('12345678901', 'ABCDEFGHIJKL', 'mod')['inline_keyboard'] for t in q if 'callback_data' in t) <= 64, True)


if hasattr(bot, '_sharh_ish'):
    sinov("3262: 3 kundan keyin, kunduzi, bir marta so'raydi; tunda / erta — yo'q", _b3262_sorash)
    sinov("3262: eski, yopilgan, bekor, baholangan, bloklagan — so'ralmaydi", _b3262_filtr)
    sinov("3262: botni to'xtatgan mijoz — 'blok', qayta so'ralmaydi", _b3262_bloklagan)
    sinov('3262: yulduz → matn → adminga bitta xabar → Chiqarish → Yashirish', _b3262_oqim)
    sinov("3262: matnsiz qolgan baho — 30 daqiqadan keyin adminga bitta, xato bo'lsa qayta", _b3262_kechikkan)
    sinov('3262: eski sharh varaqqa tushmaydi; ism qisqaradi; tugma 64 baytga sig\'adi', _b3262_sayt_eski)
    if hasattr(bot, 'SHARH_MATN'):
        sinov("3262.1: matn o'chiq — faqat yulduz, matnga taklif yo'q, adminga darhol", _b32621_matnsiz)
    else:
        print("  · 3262.1: o'tkazildi — bu bot.py da SHARH_MATN yo'q (eski nusxa)")
else:
    print("  · 3262: o'tkazildi — bu bot.py da sharh oqimi yo'q (eski nusxa)")


def _4841_veb_kirish():
    import asyncio
    kod = 'a' * 31 + 'b'
    u = {'id': 42, 'first_name': 'Ali', 'last_name': 'Vali', 'username': 'ali'}
    teng(bot.veb_kirish_bogla('kirish', u), False, "noto'g'ri kod:")
    teng(bot.veb_kirish_bogla(kod, {}), False, "user yo'q:")
    teng(bot.veb_kirish_ol(kod), None, "bog'lanmagan:")
    teng(bot.veb_kirish_bogla(kod.upper(), u), True, "bog'landi:")
    teng(bot.veb_kirish_ol(kod), {'id': '42', 'ism': 'Ali Vali', 'username': 'ali'}, 'olindi:')
    teng(bot.veb_kirish_ol(kod), None, "ikkinchi marta — yo'q:")
    bot.veb_kirish_bogla(kod, u)
    bot._veb_kirish[kod]['vaqt'] -= bot.VEB_KIRISH_S + 1
    teng(bot.veb_kirish_ol(kod), None, 'eskirgan:')

    class So:
        def __init__(s, d): s.d = d
        async def json(s): return s.d
    bot.veb_kirish_bogla(kod, u)
    j = asyncio.run(bot.veb_kirish_endpoint(So({'kod': kod})))
    teng(j.status == 200 and b'"id": "42"' in j.body, True, 'endpoint — user:')
    j = asyncio.run(bot.veb_kirish_endpoint(So({'kod': kod})))
    teng(j.body, b'{"ok": false}', 'endpoint — bir marta:')


if hasattr(bot, 'veb_kirish_bogla'):   # 4841: lokal Kraken_bot/bot.py GitHub main dan orqada bo'lsa — klonda sinaladi
    sinov("4841: brauzerda Telegram orqali kirish — kod faqat 32 hex, bir marta beriladi, 10 daqiqada eskiradi", _4841_veb_kirish)
else:
    print("  · 4841: lokal bot.py eski — veb_kirish GitHub main da (klonda sinang)")


def _4897_imzo(tok, d):
    import hmac as h, hashlib, urllib.parse as up
    sir = h.new(b'WebAppData', tok.encode(), hashlib.sha256).digest()
    m = '\n'.join(f'{k}={v}' for k, v in sorted(d.items()))
    return up.urlencode({**d, 'hash': h.new(sir, m.encode(), hashlib.sha256).hexdigest()})


def _4897_kontakt():
    import json, time
    tok, eski = bot.BOT_TOKEN, bot.ESKI_BOT_TOKEN
    bot.BOT_TOKEN, bot.ESKI_BOT_TOKEN = '111:sinov', ''
    try:
        k = json.dumps({'user_id': 42, 'phone_number': '998901234567', 'first_name': 'Ali'})
        d = {'contact': k, 'auth_date': str(int(time.time()))}
        yaxshi = _4897_imzo('111:sinov', d)
        teng(bot.kontakt_tekshir(yaxshi, 42), '+998 90 123 45 67', "to'g'ri:")
        teng(bot.kontakt_tekshir(yaxshi, 43), '', 'begona uid:')
        teng(bot.kontakt_tekshir(yaxshi[:-1] + ('0' if yaxshi[-1] != '0' else '1'), 42), '', "imzo noto'g'ri:")
        teng(bot.kontakt_tekshir(yaxshi.replace('4567', '4568'), 42), '', 'raqam almashtirilgan:')
        teng(bot.kontakt_tekshir(_4897_imzo('222:boshqa', d), 42), '', 'boshqa bot:')
        teng(bot.kontakt_tekshir(_4897_imzo('111:sinov', {**d, 'auth_date': str(int(time.time()) - 7200)}), 42), '', 'eskirgan:')
        teng([bot.kontakt_tekshir(x, 42) for x in (None, '', 'axlat', 5)], [''] * 4, 'axlat:')
        teng([bot._tel_tg(x) for x in ('79161234567', '+998 90 123 45 67', '12', None)],
             ['+79161234567', '+998 90 123 45 67', '', ''], 'raqam shakli:')
        bot.sayt_kontakt_kut(42)
        teng([bool(bot.sayt_kontakt_ol(42)), bot.sayt_kontakt_ol(42)], [True, None], 'belgi — bir marta:')
        bot.sayt_kontakt_kut(42)
        bot._sayt_kontakt['42']['vaqt'] -= bot.SAYT_KONTAKT_S + 1
        teng(bot.sayt_kontakt_ol(42), None, 'belgi eskirdi:')
    finally:
        bot.BOT_TOKEN, bot.ESKI_BOT_TOKEN = tok, eski


def _4897_oidc():
    import base64, hashlib, json, random, time
    r = random.Random(4897)

    def tub():
        while True:
            x = r.getrandbits(1024) | (3 << 1022) | 1
            if x % 65537 != 1 and all(x % q for q in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)) and all(pow(a, x - 1, x) == 1 for a in (2, 3)):
                return x
    p, q = tub(), tub()
    n, e = p * q, 65537
    dd = pow(e, -1, (p - 1) * (q - 1))
    u = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()

    def yasa(d, alg='RS256', kid='sinov', buz=False):
        m = u(json.dumps({'alg': alg, 'kid': kid}).encode()) + '.' + u(json.dumps(d).encode())
        t = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(m.encode()).digest()
        em = b'\x00\x01' + b'\xff' * (256 - len(t) - 3) + b'\x00' + t
        im = pow(int.from_bytes(em, 'big'), dd, n).to_bytes(256, 'big')
        return m + '.' + u(im[:-1] + bytes([im[-1] ^ 1]) if buz else im)
    tok, jw = bot.BOT_TOKEN, dict(bot._OIDC_JWKS)
    bot.BOT_TOKEN = '111:sinov'
    bot._OIDC_JWKS.update(vaqt=time.time(), kalit={'sinov': (n, e)})
    try:
        h = int(time.time())
        d = lambda **k: {'iss': 'https://oauth.telegram.org', 'aud': '111', 'iat': h, 'exp': h + 600, 'sub': 'x', 'id': 42, 'name': 'Ali Vali',
                         'preferred_username': 'ali', 'phone_number': '998901234567', 'nonce': bot.oidc_nonce_yasa(), **k}
        kut = {'id': '42', 'ism': 'Ali Vali', 'username': 'ali', 'tel': '+998 90 123 45 67'}
        bir = yasa(d())
        teng(bot.check_id_token(bir), kut, "to'g'ri:")
        teng(bot.check_id_token(bir), None, 'nonce ikkinchi marta:')
        teng(bot.check_id_token(yasa(d(aud=['111', '5'], phone_number=None))), {**kut, 'tel': ''}, 'raqam bermadi:')
        teng(bot.check_id_token(yasa(d(phone_number_verified=False)))['tel'], '', 'tasdiqlanmagan raqam:')
        for nom, t in (('imzo', yasa(d(), buz=True)), ('boshqa bot', yasa(d(aud='222'))), ('eskirgan', yasa(d(exp=h - 1))),
                       ('iss', yasa(d(iss='https://x.org'))), ('nonce', yasa(d(nonce='abc'))), ('alg none', yasa(d(), alg='none')),
                       ('HS256', yasa(d(), alg='HS256')), ('kid', yasa(d(), kid='yoq')), ('axlat', 'a.b.c'), ("bo'sh", None)):
            teng(bot.check_id_token(t), None, nom + ':')
        eski = f'{h - 90000}.' + 'a' * 24
        teng(bot.oidc_nonce_ol(eski + '.' + 'b' * 32), False, 'soxta nonce:')
    finally:
        bot.BOT_TOKEN = tok
        bot._OIDC_JWKS.clear()
        bot._OIDC_JWKS.update(jw)


if hasattr(bot, 'kontakt_tekshir'):
    sinov("4897: requestContact — faqat to'g'ri imzo, yangi, shu bot va o'zining raqami", _4897_kontakt)
    sinov("4897: OpenID id_token — RS256, iss, aud, exp, bir martalik nonce", _4897_oidc)
else:
    print("  · 4897: lokal bot.py eski (klonda sinang)")

def _6510_rasm():
    asl, log = bot.imagekit_yubor, []
    bot.imagekit_yubor = lambda b, nom, papka='/kraken': (log.append((len(b), nom.split('_')[-1])), 'https://ik/x.jpg')[1]
    kod = lambda b: bot.base64.b64encode(b).decode()
    try:
        teng(bot.sardor_amal({'amal': 'rasm', 'fayl': kod(b'\xff\xd8\xff' + b'a' * 9)}), {'ok': True, 'url': 'https://ik/x.jpg'}, 'jpeg:')
        teng(bot.sardor_amal({'amal': 'rasm', 'fayl': kod(b'\x89PNG\r\n\x1a\n')})['ok'], True, 'png:')
        for nom, f in (('html', kod(b'<html>')), ("bo'sh", ''), ('axlat', '%%%'), ('katta', kod(b'\xff\xd8\xff' + b'a' * bot.SARDOR_RASM_MAX))):
            teng(bot.sardor_amal({'amal': 'rasm', 'fayl': f})['ok'], False, nom + ':')
        teng(log, [(12, 'guruh.jpg'), (8, 'guruh.png')], 'yuklangani:')
        bot.imagekit_yubor = lambda *a: ''
        teng(bot.sardor_amal({'amal': 'rasm', 'fayl': kod(b'\xff\xd8\xff')})['ok'], False, 'ImageKit xato:')
    finally:
        bot.imagekit_yubor = asl


if hasattr(bot, 'sardor_rasm'):
    sinov("6510: Sardor kollaji — faqat JPEG / PNG, ≤ 4 MB, ImageKit havolasi qaytadi", _6510_rasm)

def _4723_guruh():
    nomlar = ['tashco_yukla', 'kartalar_yukla', 'elon_cache_get', '_sardor_karta_yop', '_sardor_karta_och', 'kanal_karta_royxat']
    asl, r0, h0 = {n: getattr(bot, n) for n in nomlar}, bot._KARTALAR['tc']['r'], bot._TC_JOY['h']
    log, yiq = [], []
    K = lambda num, **k: {'num': num, 'post': '', 'kategoriya': 'Foto/Video', **k}
    bot.tashco_yukla = bot.kartalar_yukla = lambda *a, **k: True
    bot.elon_cache_get = lambda n: ({'num': n, 'status': 'sold' if str(n) == '9' else 'active', 'specId': ''}, {})
    bot._sardor_karta_yop = lambda j, n: (log.append(('yop', n)), True)[1]
    bot._sardor_karta_och = lambda j, n, b=None: (log.append(('och', n, (b or {}).get(n[0][0]))), 'xato' if n in yiq else '')[1]
    bot._KARTALAR['tc']['r'] = [K([1]), K([2]), K([3, 4]), K([5], post='a7'), K([6]), K([9]), K([7])]
    bot._TC_JOY['h'] = {'tn': [{'n': [6]}], 'kn': [], 'reja': {'7': {}}, 'ish': None}
    try:
        teng(bot.sardor_amal({'amal': 'guruh', 'joy': 'tc', 'guruhlar': [[1, 2]]}), {'ok': True, 'xato': ''}, 'birlashtirish:')
        teng(log, [('yop', [1, 2]), ('och', [[1, 2]], 'Foto/Video')], 'qadamlar:')
        log.clear()
        teng(bot.sardor_guruh('tc', [[3], [4]])['ok'], True, 'ajratish:')
        log.clear()
        for nom, g in (('chala', [[1, 3]]), ('chiqqan', [[1, 5]]), ('navbatda', [[1, 6]]), ('rejada', [[1, 7]]), ('sotilgan', [[9]]),
                       ('kartasi yoq', [[1, 88]]), ('takror', [[1, 1]]), ('bosh', [])):
            teng(bot.sardor_guruh('tc', g)['ok'], False, nom + ':')
        teng(log, [], 'rad etilganda varaqqa tegilmaydi:')
        teng(bot.sardor_guruh('tc', [[1, 9]])['ok'], True, 'sotilgani bilan:')
        teng([x[1] for x in log if x[0] == 'och'], [[[1]]], '6310: sotilgani kartadan chiqadi:')
        log.clear()
        yiq.append([[1, 2]])
        teng(bot.sardor_guruh('tc', [[1, 2]])['ok'], False, 'ochilmadi:')
        teng([x[1] for x in log if x[0] == 'och'], [[[1, 2]], [[1], [2]]], 'eski kartalar qaytdi:')
        teng(bot.umumiy_nom(['Google Pixel 7 Pro uchun batareya', 'Google Pixel 7 uchun batareya', 'Google Pixel 7a uchun batareya']),
             'Google Pixel 7 Pro / 7 / 7a uchun batareya', 'sarlavha:')
        teng(bot.umumiy_nom(['Anker kabel — Qora', 'Anker kabel — Oq']), 'Anker kabel', 'rangli sarlavha:')
        teng(bot.umumiy_nom(['Pixel 6 Pro uchun', 'Pixel 6 uchun']), 'Pixel 6 Pro / 6 uchun', 'qisqa nom:')
        teng([bot._sn_yaroqli([{'status': a} for a in x]) for x in (['active'], ['active', 'sold'], ['sold'], [])], [True, False, False, False], 'yaroqli:')
        teng(bot.umumiy_nom(['A x', 'B x']), '', 'umumiysiz:')
        teng(bot._sn_tc_kalit(1), 'foto', "kartadagi bo'lim:")
        import time as _t
        h = {'log': {'12': 1}, 'reja': {}}
        e = lambda b: {'status': 'active', 'tashco': b}
        n = bot.tashco_navbat(h, {'10': e('telefon'), '11': e('aksessuar'), '12': e('aksessuar')})
        teng([[x[2] for x in n[k]] for k in ('telefon', 'aksessuar')], [['10'], ['12']], "yangi aksessuar o'zi chiqmaydi:")
    finally:
        for k, v in asl.items():
            setattr(bot, k, v)
        bot._KARTALAR['tc']['r'], bot._TC_JOY['h'] = r0, h0


if hasattr(bot, 'sardor_guruh'):
    sinov("4723: TashComp / kanal kartalarini birlashtirish — chiqqan, navbatdagi, chala rad; yiqilsa eskisi qaytadi", _4723_guruh)

print('  — bot sof funksiyalari: %s' % ('%d XATO' % xato if xato else "hammasi to'g'ri"))
sys.exit(1 if xato else 0)
