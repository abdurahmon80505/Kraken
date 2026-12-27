import os
import re
import logging
import traceback
import asyncio
import base64
import functools
import hashlib
import hmac
import json
import html as _html
import urllib.parse
import time
import threading
import concurrent.futures
from aiohttp import web
import requests as req

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get('BOT_TOKEN', '')
PORT = int(os.environ.get('PORT', 8080))
TG_API = f'https://api.telegram.org/bot{BOT_TOKEN}'
# Kanal ID — Render'dan CHANNEL_ID env orqali o'zgartiriladi.
# Test paytida:  CHANNEL_ID=@Kraken_mobile_test  (Render dashboard'ga qo'shasan)
# Testdan keyin: env'ni o'chirasan yoki @nuqta_tech_mobile qilasan → asosiy kanalga qaytadi.
# 2026-10-08 (BUGUN56): Mobile kanal manzili @Kraken_mobile → @nuqta_tech_mobile (foydalanuvchi o'zgartirdi; eskisi endi bo'sh).
CHANNEL = os.environ.get('CHANNEL_ID', '@nuqta_tech_mobile')
# G11.0: SINOV kanali — /richtest faqat shu yerga va admin lichkasiga yuboradi.
# ASOSIY KANALGA (CHANNEL) sinov xabari HECH QACHON KETMAYDI (foydalanuvchi:
# «hozir rasvo qiladi-ku… faqat lichkamga… test kanaliga yuborsin»).
TEST_CHANNEL = os.environ.get('TEST_CHANNEL_ID', '@Kraken_mobile_test')
# CHANNEL'dan username va link (a'zolik tugmalari uchun — test kanalga ham mos)
CHANNEL_USERNAME = CHANNEL.lstrip('@')
CHANNEL_LINK = f'https://t.me/{CHANNEL_USERNAME}'
SAYT_URL = 'https://nuqtatech.uz/'
# Bot manzili (@username) — BITTA joy, kodda boshqa joyda yozilmaydi (2026-10-07, R1.4 b: yangi bot «Nuqta tech Store»
# @nuqta_tech_store_bot). Tartib: Render env BOT_USERNAME (qo'lda) → bo'lmasa — BOT_TOKEN egasi (Telegram getMe, ishga
# tushganda bir marta) → bo'lmasa — yangi bot nomi (BUGUN137: eski bot faqat yangisiga yo'naltiradi, zaxira nom ham yangisi).
# Ya'ni chiqarish kuni Render'da faqat BOT_TOKEN almashadi, manzil o'zi to'g'rilanadi.
def _bot_manzili():
    env = os.environ.get('BOT_USERNAME', '').strip().lstrip('@')
    if env:
        return env
    if BOT_TOKEN:
        try:
            j = req.get(f'{TG_API}/getMe', timeout=8).json()
            if j.get('ok') and (j.get('result') or {}).get('username'):
                return j['result']['username']
            logger.error(f'getMe: {j}')
        except Exception as e:
            logger.error(f'getMe: {e}')
    return 'nuqta_tech_store_bot'
BOT_USERNAME = _bot_manzili()
SHEET_URL = os.environ.get('SHEET_URL', '')
# ADMIN_USERNAME — pastda, «ALOQA» blokida (2026-10-07)

# Apps Script maxfiy kaliti. Mijoz telefon raqamlari (getParticipants) endi faqat
# shu kalit bilan beriladi — brauzerdan (saytdan) so'ralsa bo'sh qaytadi.
# Qiymat Render env'da va Apps Script Script Properties'da BIR XIL bo'lishi shart.
API_KEY = os.environ.get('API_KEY', '')
# 6209 (Owner 2026-12-13): OLX'ga Sardor o'zi chiqaradi — guruhdagi «🛒 OLX» mavzusiga matn + albom yuborilmaydi.
# Qayta yoqish — Render'da OLX_ALBOM=1 (mavzuning o'zi o'chirilmaydi).
OLX_ALBOM = os.environ.get('OLX_ALBOM', '0') == '1'
# 4881 (Owner #3648, 2026-12-18): tovar endi faqat Ombordan chiqadi — admin botga rasm / albom yuborsa yangi e'lon ochilmaydi.
# Qayta yoqish — Render'da RASM_ELON=1. Boshqa rasm oqimlari (konkurs sovrini, «🖼 Rasmlar» mavzusi, chek) — o'z yo'lida.
RASM_ELON = os.environ.get('RASM_ELON', '0') == '1'
_RASM_ELON_YOPIQ_ALBOM = {}   # media_group_id → vaqt: albomga bitta javob

# ── ImageKit (saytdagi bilan bir xil — barqaror rasm hosting) ──
IK_PRIVATE_KEY = os.environ.get('IK_PRIVATE_KEY', '')
IK_UPLOAD_URL = 'https://upload.imagekit.io/api/v1/files/upload'

# ── REBRENDING (A5, 2026-10-06): brend nomi — mijozga ko'rinadigan bot matnlari shundan oladi ──
# Kanal / bot username'lari — yuqoridagi CHANNEL (env CHANNEL_ID), BOT_USERNAME; admin, raqam — pastdagi ALOQA.
BREND = 'Nuqta tech'

# ── ALOQA (2026-10-07, foydalanuvchi): kanal postidagi raqam, admin va yo'nalish kanallari — BITTA joy ──
# «Yangi raqam — yangi postlarning rich text'ida; admin — @nuqta_tech_admin; postdagi kanal havolasi — e'lon qaysi
# bo'limdan yuborilgan bo'lsa, o'sha kanal nomi va havolasi». Qiymatlar sayt `01-sozlama.js` KONTAKT bilan bir xil.
# Kod o'zgarmasdan env bilan almashadi: ADMIN_USERNAME, ALOQA_TEL, KANAL_MOBILE / KANAL_PC / KANAL_CAMERA (@ siz ham bo'ladi).
# ✅ 2026-10-08: @nuqta_tech_admin, @nuqta_tech_PC, @nuqta_tech_camera — Telegram'da bor (G2, G3; MS2 — «PC» katta harf bilan).
# Guruhlar (…_chat) bot matnlariga qo'yilmaydi — G1: hozir faqat izoh uchun, a'zo 100 dan oshgach.
ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'nuqta_tech_admin').strip().lstrip('@')
ALOQA_TEL = os.environ.get('ALOQA_TEL', '+998 99 500 00 96').strip()
YON_KANAL = {   # yo'nalish kaliti (jadval «Yo'nalishlar») → (kanal nomi K5, username K10)
    'mobile': (f'{BREND} · Mobile', os.environ.get('KANAL_MOBILE', 'nuqta_tech_mobile').strip().lstrip('@')),
    'pc': (f'{BREND} · PC', os.environ.get('KANAL_PC', 'nuqta_tech_PC').strip().lstrip('@')),
    'camera': (f'{BREND} · Camera', os.environ.get('KANAL_CAMERA', 'nuqta_tech_camera').strip().lstrip('@')),
}

# ── A26 / B36: SUV BELGISI — kanal posti va OLX albomi rasmlariga logo (ImageKit overlay, rasm qayta ishlanmaydi) ──
# Logo ImageKit'da bir marta yuklangan: kraken/nuqta-tech_avatar-yashil.png (2026-10-06). Doira (r-max), 50% shaffof,
# o'lchami — rasm ENIning 13.8% (3184.6, Owner 2026-10-25: «logo biroz katta, 5–10% kichik» — 15% dan ~8% kam; sayt
# SUV_BELGI.olcham hali 0.15 — admin oynasidagi ko'rinish), sukut joyi — chap o'rta (markaz: eni 10.9%, bo'yi 50%).
# Joy har rasmga alohida — sayt admin tahrir oynasida tanlaydi va rasm manzili OXIRIGA yozadi: «…jpg#nb=X,Y» (markaz, %
# — eni va bo'yidan) yoki «#nb=0» (belgisiz). Belgisiz manzil — sukut joy. «#» — fragment: eski kod uni kesmasa ham brauzer
# rasmni baribir oladi. Bot manzilni ishlatishdan OLDIN belgi qismini kesadi (images_of, _ik_olcham — `belgi_ajrat`).
# SUV_BELGI=0 (env) — belgi o'chadi (rasmlar avvalgidek).
SUV_BELGI = os.environ.get('SUV_BELGI', '1') != '0'
SUV_BELGI_RASM = 'kraken/nuqta-tech_avatar-yashil.png'
SUV_BELGI_OLCHAM = 0.138
SUV_BELGI_CHET = 0.04
SUV_BELGI_SHAFFOF = 50
SUV_BELGI_TR = 'w-1600,q-85'   # kanal / OLX rasmi o'lchami (inline rasm yuklash bilan bir xil)
# Kanal posti (Owner #4089, 2026-12-24: «kanaldagi rasmlar sifati tushgan») — asl o'lcham, 2560 gacha, kattalashtirilmaydi.
# Android ilovasi rich postda baribir 1280 lik nusxani ochadi (ArticleViewer getPhotoSize) — foyda kompyuter / iPhone'da.
KANAL_RASM_TR = 'w-2560,h-2560,c-at_max,q-95'
# BUGUN148 §2: 2+ rasmli e'londa 1-rasmda «o'ngga suring» belgisi (ImageKit matn layer'i, logo kabi usul — resize'dan keyin
# `:` bilan). Foydalanuvchi: «postda odamlar 1-rasmni ko'rib, qolganini ko'rmasligi mumkin». 3184.8 gacha — o'ng yuqorida «›››».
# 3184.8 (Owner 2026-10-25: «tepaga emas, pastga; qop-qora «›››» xunuk — logo rangida, 5–10% kattaroq, boshqacharoq»):
# PASTKI o'ngda, logo rangida (fon #134E4A — logo foni, 90%; belgi oq — logo yozuvi), Montserrat qalin. Joyi — markaz bo'yicha
# (lxc/lyc — belgi o'lchamiga bog'liq emas): bo'yi 88% — Telegram 4:5 ramkasi 3:4 rasmning pastidan ~3%, 0.70 nisbatlida ~6%
# kesadi, belgi to'liq ichkarida; o'ng chetda — o'rtadagi slayd nuqtalariga tegmaydi. O'lchami — eski belgidan ~8% katta
# (eski 118×80 px w-1600 da).
# 3184.9 (Owner 2026-10-25: «dumaloq yoqdi, strelka chaprog'ida + juda qirrali — rounded, o'rtaga, transparent, logodek»):
# faqat doira qoldi (kapsula «Suring ›» olib tashlandi). Shrift «›» emas — chizilgan: doira 112 px (ik_canvas, r-max), logo
# kabi o-50; strelka — ikkita oq kapsula (43×12, r-max — uchlari va burilishi yumaloq), ±45° burilgan, markazlari doira
# markazidan ±11 px — strelka qutisi doira markazida (chap / o'ng bo'sh joy 40 / 39 px). Strelka shaffof emas: ikki kapsula
# burilishda ustma-ust tushadi, shaffof bo'lsa o'sha joy dog' bo'lib ko'rinadi.
KEYINGI_BELGI = os.environ.get('KEYINGI_BELGI', '1') != '0'
# 3421 (Owner 2026-11-08: «kanalda rasmga «sotildi» pechati tushmadi»): donalik tovar sotilganda kanal postining HAMMA rasmiga
# «SOTILDI» muhri — ImageKit matn layer'i (logo / «suring» kabi, resize'dan keyin `:` bilan): qizil yumaloq to'rtburchak,
# oq qalin yozuv, −15° qiya, markazda. O'lcham — w-1600 rasm uchun (fs-200 ≈ rasm eni 12%; ifoda — `fs-bw_mul_…` — 400 beradi,
# sinaldi). Ko'p donali tovar tugasa — muhr YO'Q (yana keladi, «QOLMADI»). SOTILDI_MUHR=0 (env) — o'chadi.
SOTILDI_MUHR = os.environ.get('SOTILDI_MUHR', '1') != '0'
SOTILDI_MUHR_LAYER = 'l-text,i-SOTILDI,fs-200,tg-b,co-FFFFFF,bg-DC2626E6,pa-40_100,r-30,rt-345,lfo-center,l-end'
# O'lchamlar rasm eniga nisbatan (112 / 43 / 12 / 11 px — w-1600 da) — asl o'lchamli rasmda ham bir xil ko'rinadi.
KEYINGI_BELGI_LAYER = ('l-image,i-ik_canvas,bg-134E4A,w-bw_mul_0.07,h-bw_mul_0.07,r-max,o-50,lxc-bw_mul_0.89,lyc-bh_mul_0.88,l-end'
                       ':l-image,i-ik_canvas,bg-FFFFFF,w-bw_mul_0.0269,h-bw_mul_0.0075,r-max,rt-45,lxc-bw_mul_0.89,lyc-bh_mul_0.8748,l-end'
                       ':l-image,i-ik_canvas,bg-FFFFFF,w-bw_mul_0.0269,h-bw_mul_0.0075,r-max,rt-315,lxc-bw_mul_0.89,lyc-bh_mul_0.8852,l-end')

_konkurs_cache = {'data': None, 'time': 0}
user_states = {}

# Admin rasm yuborganda albom (media group)ni yig'ish uchun bufer
# {media_group_id: {'file_ids': [...], 'task': asyncio_handle}}
_photo_groups = {}
# (_single_photo_lock olib tashlandi — E7: hech qayerda o'qilmasdi)
# BUGUN222 (2026-10-15: ketma-ket rasmlardan 37 e'lon — 6 tasiga takror raqam, 2 rasm yo'qoldi, №253 da aralash):
#  · admin rasmlaridan e'lon ochish — BITTA navbatda (1 ish ipi): albom = bitta e'lon, e'lonlar ketma-ket ochiladi.
#    Ilgari har albom / rasm o'z ipida bir vaqtda botCreateElon ni chaqirardi.
#  · _photo_qulf — _photo_groups ga (event loop ipi qo'shadi, navbat ipi oladi) bir vaqtda tegilmasin.
#  · getFile / yuklab olish / ImageKit — vaqt tugasa yoki server xatosi bo'lsa 3 marta qayta (1, 2, 4 s).
# BUGUN252 §1 (2026-10-18): albom kutish — har bo'lak kelganda qayta boshlanadi (ALBOM_KUTISH), lekin 1-bo'lakdan
#  ALBOM_MAKS dan oshmaydi: bitta albom ikki e'lon bo'lmasin. Navbatga 1-bo'lak kelgan payt qo'yiladi — albomlar va bitta
#  rasmlar kelgan tartibda, bittasi tugab keyingisi. §2: javob — bitta progress xabar («⏳ 12/20», JARAYON_ORALIQ da tahrir).
ALBOM_KUTISH = 3.0
ALBOM_MAKS = 10.0
JARAYON_ORALIQ = 5.0
RASM_QAYTA_KUTISH = (1, 2, 4)
_photo_qulf = threading.Lock()
_elon_navbat = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix='elon-navbat')

# ── ELON YUBORISH ─────────────────────────────────────────
ADMIN_ID = int(os.environ.get('ADMIN_ID', '1058186533'))
# Owner 2026-12-23 (#4078): do'konning admin akkaunti (@nuqta_tech_admin) xaridi ham — sinov. Faqat «yozilmasin» uchun: admin huquqi BERMAYDI
ADMIN_SINOV_IDS = frozenset({str(ADMIN_ID), '5635893914'})


def _admin_mi(uid):
    """3490: Owner (ADMIN_ID — yagona sozlama) buyurtmasi HECH QAYERGA yozilmaydi: «Buyurtmalarim», Sheets, bron, Store / Ombor,
    mijoz xabari — yo'q; faqat adminga «🧪 SINOV» xabari. Har yozish nuqtasi shu tekshiruvdan o'tadi."""
    return str(uid or '').strip() in ADMIN_SINOV_IDS

# ── B33 (BUGUN42): admin xabarlari — alohida yopiq guruhda, mavzular (Topics) bo'yicha ──
# Render env ADMIN_GURUH = "-1001234567890 post=12 olx=13 stat=14 mijoz=15 kollaj=16" — guruhda /guruh buyrug'i
# mavzularni o'zi ochadi va shu qatorni yozib beradi. Env bo'sh — hammasi eskicha admin lichkasiga (ADMIN_ID).
# Guruhdan faqat ADMIN_ID odamning xabari qabul qilinadi. Mijoz bilan yozishma o'zgarmaydi.
# 3433 (2026-11-10): mavzu NOMIDA emoji yo'q — belgi Telegram'ning o'z mavzu belgisi (icon_custom_emoji_id, MAVZU_BELGI).
GURUH_MAVZULAR = [('post', 'Postlar'), ('olx', 'OLX'), ('stat', 'Statistika'),
                  ('mijoz', 'Mijozlar'), ('kollaj', 'Kollajlar'),
                  # MS3.2 (BUGUN56, 2026-10-08): rasm yuklash — har bo'limga o'z mavzusi. Shu mavzuga tashlangan rasm(lar)dan
                  # chala e'lon yaratiladi va javobdagi tugma saytni o'sha bo'limda ochadi. Lichkadan — avvalgidek (Mobile).
                  ('rasm_mobile', 'Rasm · Mobile'), ('rasm_pc', 'Rasm · PC'), ('rasm_camera', 'Rasm · Camera'),
                  # BUGUN244 (2026-10-17): saytdagi AI yordamchi — har 5 soatda hisobot (ai_hisobot_loop). Claude / qul ishlari — bu yerga EMAS.
                  ('ai', 'AI yordamchi'),
                  # BUGUN252 §4 (2026-10-18): rasm ombori — e'lon OCHILMAYDI: rasm ImageKit /rasmlar ga, Store «Rasmlar»
                  # varag'iga; izohda e'lon raqami («213») — o'sha e'longa qo'shiladi. Saytda «🖼 Rasmlardan tanlash».
                  ('rasmlar', 'Rasmlar')]
# 3433: har mavzuga belgi — getForumTopicIconStickers ro'yxatidan, istak tartibida birinchi topilgani (bir belgi — bir mavzu).
# Telegram faqat o'z ro'yxatidagi belgini qo'yadi (ixtiyoriy emoji emas); ro'yxatda yo'q bo'lsa — keyingisi.
MAVZU_BELGI = {'post': ('📣', '📰', '📝'), 'olx': ('🛒', '🛍', '💰'), 'stat': ('📈', '📊', '📉'), 'mijoz': ('🗣', '💬', '👀'),
               'kollaj': ('🎨', '🖼', '🎬'), 'rasm_mobile': ('📱',), 'rasm_pc': ('💻', '🖥', '🖨'),
               'rasm_camera': ('📷', '📸', '🎬', '🔭'), 'ai': ('🤖', '💡', '🧪'), 'rasmlar': ('🖼', '📁', '📚', '🗂')}


def rasm_yonalish(joy):
    """Admin rasmi qaysi bo'limga: guruhning «Rasm · …» mavzusidan — o'sha yo'nalish; boshqa joydan — None (avvalgidek)."""
    thread = getattr(joy, 'thread', None)
    if not thread or not GURUH.get('id') or int(joy) != GURUH['id']:
        return None
    return next((k[5:] for k, _ in GURUH_MAVZULAR if k.startswith('rasm_') and GURUH.get(k) == thread), None)


def guruh_oqi(qator):
    """"-100… post=12 …" → {'id': -100…, 'post': 12, …} yoki {} (buzuq / bo'sh)."""
    q = (qator or '').split()
    if not q or not re.fullmatch(r'-100\d{5,15}', q[0]):
        return {}
    g = {'id': int(q[0])}
    for bolak in q[1:]:
        k, _, v = bolak.partition('=')
        if k in dict(GURUH_MAVZULAR) and v.isdigit():
            g[k] = int(v)
    return g


def guruh_qator(g):
    return ' '.join([str(g['id'])] + [f'{k}={g[k]}' for k, _ in GURUH_MAVZULAR if g.get(k)])


GURUH = guruh_oqi(os.environ.get('ADMIN_GURUH', ''))


class Joy(int):
    """chat_id + mavzu (message_thread_id). int kabi ishlaydi (== , dict kaliti, JSON) — mavzu `req.post` da qo'shiladi."""
    def __new__(cls, chat, thread=None):
        o = super().__new__(cls, chat)
        o.thread = thread
        return o


def admin_joy(bolim):
    """Adminga xabar qayerga: guruh sozlangan bo'lsa — guruhning o'sha mavzusi, aks holda lichka (eskicha)."""
    if GURUH.get('id'):
        return Joy(GURUH['id'], GURUH.get(bolim))
    return ADMIN_ID


def admin_mi(chat_id):
    """Admin buyruq/tugma joyi: lichka yoki sozlangan guruh (guruhda odam ADMIN_ID ekani handle_update da tekshiriladi)."""
    return chat_id == ADMIN_ID or bool(GURUH.get('id')) and chat_id == GURUH['id']


def _tg_user_tugmasiz(markup):
    """3232: inline klaviaturadan «tg://user?id=…» havolali tugmalar olib tashlanadi (bo'sh qator ham).
    (yangi markup, nechta olindi). Boshqa tugmalar (callback, web_app, https) — joyida."""
    if not isinstance(markup, dict) or not isinstance(markup.get('inline_keyboard'), list):
        return markup, 0
    olindi, qatorlar = 0, []
    for q in markup['inline_keyboard']:
        if not isinstance(q, list):
            qatorlar.append(q)
            continue
        qoldi = [t for t in q if not (isinstance(t, dict) and str(t.get('url') or '').startswith('tg://user'))]
        olindi += len(q) - len(qoldi)
        if qoldi:
            qatorlar.append(qoldi)
    return (dict(markup, inline_keyboard=qatorlar) if qatorlar else None), olindi


class _TgReq:
    """`requests` o'rniga: send…/copy…/forward… so'rovida chat_id Joy (mavzuli) bo'lsa — message_thread_id qo'shiladi.
    Mavzu o'chirilgan bo'lsa (400 «thread») — mavzusiz qayta yuboriladi (xabar yo'qolmasin).
    3232: Telegram «Mijozga yozish» (tg://user?id=…) tugmasini rad etsa (400 BUTTON_USER_INVALID — mijoz profili botga
    ochiq emas) — xabar shu tugmasiz qayta yuboriladi. Ilgari butun xabar ketmasdi (№S3CZVC buyurtmasi 6 kun adminga
    yetmadi, fon sikli har 2 daqiqada urinardi).
    3749: mijoz maxfiylik sozlamasi tugmani taqiqlasa — 400 BUTTON_USER_PRIVACY_RESTRICTED (2026-11-18 sovg'a buyurtmasi
    adminga yetmadi: faqat BUTTON_USER_INVALID tanilardi). Endi har «BUTTON_USER_…» xatosi — tugmasiz qayta (matnda telefon qoladi)."""
    def __init__(self, asl):
        self._asl = asl  # asl `requests` moduli (req = _TgReq(req) dan keyin global req — shu obyekt)

    def __getattr__(self, nom):
        return getattr(self._asl, nom)

    def post(self, url, **kw):
        j = kw.get('json')
        usul = url.rsplit('/', 1)[-1]
        if (isinstance(j, dict) and getattr(j.get('chat_id'), 'thread', None)
                and usul.startswith(('send', 'copy', 'forward')) and 'message_thread_id' not in j):
            kw2 = dict(kw, json=dict(j, message_thread_id=j['chat_id'].thread))
            r = self._asl.post(url, **kw2)
            if r.status_code == 400 and 'thread' in (r.text or '').lower():
                logger.warning(f'mavzu {j["chat_id"].thread} topilmadi — mavzusiz yuborildi')
                kw2 = kw
                r = self._asl.post(url, **kw)
            return self._tugmasiz(url, kw2, r)
        return self._tugmasiz(url, kw, self._asl.post(url, **kw))

    def _tugmasiz(self, url, kw, r):
        xato = str(getattr(r, 'text', '') or '').lower()
        if getattr(r, 'status_code', 0) != 400 or 'button_user_' not in xato:   # 3749: _invalid · _privacy_restricted
            return r
        kalit = 'json' if isinstance(kw.get('json'), dict) else 'data' if isinstance(kw.get('data'), dict) else None
        if not kalit or 'reply_markup' not in kw[kalit]:
            return r
        m = kw[kalit]['reply_markup']
        try:
            m = json.loads(m) if isinstance(m, str) else m   # multipart (files=) — markup JSON matn
        except ValueError:
            return r
        yangi, olindi = _tg_user_tugmasiz(m)
        if not olindi:
            return r
        p = {k: v for k, v in kw[kalit].items() if k != 'reply_markup'}
        if yangi:
            p['reply_markup'] = yangi if kalit == 'json' else json.dumps(yangi, ensure_ascii=False)
        kod = re.search(r'button_user_\w+', xato)
        logger.info(f"{url.rsplit('/', 1)[-1]}: tg://user tugmasi rad etildi ({kod.group(0) if kod else 'button_user'}) — "
                    f"{olindi} tugmasiz qayta yuborildi")
        return self._asl.post(url, **dict(kw, **{kalit: p}))


_TARMOQ_XATO = (req.Timeout, req.ConnectionError)   # BUGUN232: _sheet_oqi qayta urinadigan xatolar (asl modul)
req = _TgReq(req)


# 3110 (Owner, 2026-10-21): /guruh ochgan mavzular GURUH da faqat xotirada edi — bot qayta ishga tushganda yo'qolar, /guruh
# esa yangilarini ochar edi (25 ta mavzu to'plandi). Endi qator Apps Script «Script Properties» ga (ADMIN_GURUH, action
# guruhHolat) yoziladi va ishga tushganda o'qiladi. Jadvaldagi qator env ADMIN_GURUH dan USTUN; jadval bo'sh bo'lsa env
# (bo'lsa) jadvalga ko'chiriladi. Jadval o'qilmaguncha /guruh mavzu OCHMAYDI (takror bo'lmasin).
_guruh_holat = {'yuklandi': False, 'saqlanmagan': False}


def guruh_sheet_oqi():
    """Jadvaldagi ADMIN_GURUH qatori ('' — hali yo'q) yoki None (tarmoq / eski Apps Script)."""
    j = _kk_sheet('guruhHolat', timeout=20)
    return str(j.get('qator') or '') if j and j.get('ok') else None


def guruh_sheet_yoz(qator):
    j = _kk_sheet('guruhHolat', timeout=20, yoz=1, qator=qator)
    return bool(j and j.get('ok') and j.get('qator') == qator)


def guruh_yuklash():
    """Jadvaldagi GURUH ni xotiraga oladi. True — tayyor (yoki jadval umuman ulanmagan: eskicha, faqat env)."""
    global GURUH
    if _guruh_holat['yuklandi']:
        return True
    if not SHEET_URL or not API_KEY:
        _guruh_holat['yuklandi'] = True
        return True
    qator = None
    for urinish in range(3):
        qator = guruh_sheet_oqi()
        if qator is not None:
            break
        time.sleep(3)
    if qator is None:
        logger.error("guruh: jadvaldan o'qib bo'lmadi (tarmoq yoki Apps Script eski)")
        return False
    g = guruh_oqi(qator)
    if g:
        GURUH = g
        logger.info(f"guruh: jadvaldan yuklandi ({len(g) - 1} mavzu)")
    elif GURUH.get('id'):
        _guruh_holat['saqlanmagan'] = not guruh_sheet_yoz(guruh_qator(GURUH))   # env dagi qator — jadvalga ko'chadi
    _guruh_holat['yuklandi'] = True
    return True


async def guruh_tiklash():
    """Ishga tushganda (fonda): webhook kutmaydi."""
    try:
        await blok(guruh_yuklash)
    except Exception as e:
        logger.error(f'guruh_tiklash: {type(e).__name__}')


# 3213: ikki /guruh bir vaqtda (qayta bosish, ikki qurilma) ikkalasi ham «yo'q» mavzuni ko'rib, ikki martadan ochardi (rasmdagi
# «Rasm · Camera / Mobile / PC» takrori). Endi /guruh navbat bilan: ikkinchisi birinchisi saqlagan GURUH ni ko'radi.
_guruh_qulf = threading.Lock()


# 3213.1 (Owner 2026-10-27): guruhdagi mavzularning hammasi o'chirildi — /guruh «allaqachon bor» deb o'chgan mavzular havolasini
# berdi (saqlangan id'ni Telegram'da tekshirmasdi). Endi har saqlangan mavzu tekshiriladi: avval reopenForumTopic (xabarsiz;
# ochiq mavzu — «TOPIC_NOT_MODIFIED», yopig'i ochiladi), javob noaniq bo'lsa — ovozsiz sinov xabari (darhol o'chiriladi).
_MAVZU_YOQ = ('TOPIC_ID_INVALID', 'TOPIC_DELETED', 'THREAD NOT FOUND', 'THREAD_INVALID', 'TOPIC NOT FOUND')


def _tg_j(usul, j):
    try:
        return req.post(f'{TG_API}/{usul}', json=j, timeout=10).json()
    except Exception as e:
        return {'ok': False, 'description': f'tarmoq: {type(e).__name__}'}


def mavzu_bormi(chat, thread):
    """Mavzu Telegram'da bormi: True — bor, False — o'chirilgan, None — bilib bo'lmadi (tarmoq / huquq — eskisi qoladi)."""
    j = _tg_j('reopenForumTopic', {'chat_id': chat, 'message_thread_id': thread})
    d = str(j.get('description', '')).upper()
    if j.get('ok') or 'NOT_MODIFIED' in d:
        return True
    if any(s in d for s in _MAVZU_YOQ):
        return False
    # chat_id — oddiy int (Joy emas): _TgReq «thread» xatosida mavzusiz qayta yubormasin
    j = _tg_j('sendMessage', {'chat_id': int(chat), 'message_thread_id': thread, 'text': '🔎',
                              'disable_notification': True})
    if j.get('ok'):
        _tg_j('deleteMessage', {'chat_id': int(chat), 'message_id': j['result']['message_id']})
        return True
    d = str(j.get('description', '')).upper()
    return False if any(s in d for s in _MAVZU_YOQ) else None


def _emoji_toza(e):
    return str(e or '').replace('\ufe0f', '').replace('\ufe0e', '')


def mavzu_belgilari():
    """{kalit: custom_emoji_id} — Telegram mavzu belgilari ro'yxatidan (MAVZU_BELGI istagi bo'yicha); ro'yxat kelmasa — {}."""
    j = _tg_j('getForumTopicIconStickers', {})
    st = j.get('result') if j.get('ok') else None
    if not isinstance(st, list):
        return {}
    band, natija = set(), {}
    for k, _ in GURUH_MAVZULAR:
        for e in MAVZU_BELGI.get(k, ()):
            s = next((x for x in st if isinstance(x, dict) and x.get('custom_emoji_id')
                      and _emoji_toza(x.get('emoji')) == _emoji_toza(e) and x['custom_emoji_id'] not in band), None)
            if s:
                band.add(s['custom_emoji_id'])
                natija[k] = s['custom_emoji_id']
                break
    return natija


def _belgi_sabab(d):
    """editForumTopic / createForumTopic xatosi → oddiy so'z bilan sabab (Owner o'qiydi)."""
    d = str(d or '').upper()
    if 'RIGHT' in d or 'ADMIN' in d or 'FORBIDDEN' in d:
        return "botda «Mavzularni boshqarish» huquqi yo'q"
    if 'ICON' in d or 'EMOJI' in d or 'DOCUMENT_INVALID' in d:
        return "Telegram bu belgini qabul qilmadi"
    return "Telegram rad etdi"


def guruh_sozla(chat, forum, xabar_chat, yangi=False):
    with _guruh_qulf:
        _guruh_sozla(chat, forum, xabar_chat, yangi)


def _guruh_sozla(chat, forum, xabar_chat, noldan=False):
    """/guruh (guruhda, admin): YO'Q mavzularni ochadi (borlari takrorlanmaydi), GURUH ni xotirada yoqadi va jadvalga
    saqlaydi — bot qayta ishga tushsa ham shu to'plam. Oxirida ishlatilayotgan mavzular ro'yxati chiqadi.
    Saqlangan mavzu Telegram'da o'chirilgan bo'lsa — yangidan ochiladi. «/guruh yangi» — eskilarini unutib, hammasi noldan."""
    global GURUH
    if not forum:
        send_msg(xabar_chat, "⚠️ Bu guruhda «Topics» (Mavzular) yoqilmagan: guruh sozlamalari → Topics → yoqing, "
                             "keyin /guruh ni qayta yuboring.")
        return
    if not guruh_yuklash():
        send_msg(xabar_chat, "⚠️ Saqlangan mavzular jadvaldan o'qilmadi — takror mavzu ochilmasin deb to'xtadim. "
                             "1 daqiqadan keyin /guruh ni qayta yuboring.")
        return
    g = dict(GURUH) if GURUH.get('id') == chat and not noldan else {'id': chat}
    belgi = mavzu_belgilari()          # 3433: {kalit: custom_emoji_id}; bo'sh — Telegram ro'yxat bermadi
    belgisiz = []                      # 3433: belgi qo'yilmagan mavzular — (nom, sabab)
    ochirilgan, nomalum = [], []
    for k, nom in GURUH_MAVZULAR:
        if g.get(k):
            bor = mavzu_bormi(chat, g[k])
            if bor is False:
                del g[k]
                ochirilgan.append(k)
            elif bor is None:
                nomalum.append(nom)
            else:
                # 3433: bor mavzu — nomdagi eski emoji olinadi, belgi qo'yiladi (o'zgarmagan bo'lsa — TOPIC_NOT_MODIFIED, xato emas)
                e = {'chat_id': chat, 'message_thread_id': g[k], 'name': nom}
                if belgi.get(k):
                    e['icon_custom_emoji_id'] = belgi[k]
                j = _tg_j('editForumTopic', e)
                if not j.get('ok') and 'NOT_MODIFIED' not in str(j.get('description', '')).upper():
                    belgisiz.append((nom, _belgi_sabab(j.get('description'))))
                elif not belgi.get(k):
                    belgisiz.append((nom, "Telegram belgilar ro'yxatini bermadi"))
    yangi = [(k, nom) for k, nom in GURUH_MAVZULAR if not g.get(k)]
    ochildi, xato = [], None
    for k, nom in yangi:
        so = {'chat_id': chat, 'name': nom}
        if belgi.get(k):
            so['icon_custom_emoji_id'] = belgi[k]
        try:
            j = req.post(f'{TG_API}/createForumTopic', json=so, timeout=10).json()
        except Exception as e:
            j = {'description': str(e)}
        if not j.get('ok') and belgi.get(k) and 'ICON' in str(j.get('description', '')).upper():
            # 3433: belgi rad etildi — mavzu belgisiz ochiladi (mavzusiz qolgandan yaxshi)
            belgisiz.append((nom, _belgi_sabab(j.get('description'))))
            try:
                j = req.post(f'{TG_API}/createForumTopic', json={'chat_id': chat, 'name': nom}, timeout=10).json()
            except Exception as e:
                j = {'description': str(e)}
        elif j.get('ok') and not belgi.get(k):
            belgisiz.append((nom, "Telegram belgilar ro'yxatini bermadi"))
        if not j.get('ok'):
            xato = (nom, str(j.get('description', '')))
            break
        g[k] = j['result']['message_thread_id']
        ochildi.append((k, nom))
    if ochildi or ochirilgan:   # chala bo'lsa ham saqlanadi: ochilgan mavzu yo'qolmasin, o'chgan id qolmasin
        GURUH = g
        _guruh_holat['saqlanmagan'] = True
    if _guruh_holat['saqlanmagan']:
        _guruh_holat['saqlanmagan'] = not guruh_sheet_yoz(guruh_qator(GURUH))
    for k, nom in ochildi:
        send_msg(Joy(chat, g[k]), f"{nom} — shu mavzuga rasm tashlang: chala e'lon shu bo'limga yaratiladi."
                 if k.startswith('rasm_') else
                 f"{nom} — shu mavzuga rasm tashlang: e'lon ochilmaydi, rasm «Rasmlar» omboriga tushadi (saytda "
                 "«🖼 Rasmlardan tanlash»). Izohga e'lon raqamini (masalan 213) yozsangiz — rasm o'sha e'longa qo'shiladi."
                 if k == 'rasmlar' else
                 f"{nom} — saytdagi AI yordamchi hisoboti shu yerga keladi (Toshkent: 05, 10, 15, 20, 01)."
                 if k == 'ai' else f"{nom} — shu mavzuga shu turdagi xabarlar keladi.")
    if xato:
        send_msg(xabar_chat, f"⚠️ «{xato[0]}» mavzusi ochilmadi: <code>{html_escape(xato[1])}</code>\n"
                             "Botni guruhga admin qiling va «Mavzularni boshqarish» huquqini bering, keyin /guruh.")
        if not ochildi:
            return
    if GURUH.get('id') != chat:
        return
    royxat = '\n'.join(f'• <a href="https://t.me/c/{str(chat)[4:]}/{GURUH[k]}">{nom}</a>'
                       for k, nom in GURUH_MAVZULAR if GURUH.get(k))
    bosh = (f"✅ Guruh tayyor — {len(ochildi)} ta yangi mavzu ochildi" if ochildi else
            "ℹ️ Mavzular allaqachon bor (Telegram'da tekshirildi) — yangi mavzu ochilmadi")
    bosh += (" (/guruh yangi — hammasi noldan)." if noldan else
             f" ({len(ochirilgan)} tasi o'chirilgan edi — yangidan ochildi)." if ochirilgan else ".")
    if nomalum:
        bosh += f"\n⚠️ Tekshirib bo'lmadi, eskisi qoldi: {', '.join(nomalum)}. Hammasini noldan: /guruh yangi"
    if belgisiz:
        sab = sorted({s for _, s in belgisiz})
        bosh += (f"\n⚠️ Belgi qo'yilmadi: {', '.join(n for n, _ in belgisiz)} — {'; '.join(sab)}. "
                 "Belgini qo'lda ham qo'ysa bo'ladi: mavzu → Tahrirlash → belgi.")
    oxir = ("Doimiy saqlandi: bot qayta ishga tushsa ham <b>shu mavzular</b> ishlaydi (oxirgi /guruh)."
            if not _guruh_holat['saqlanmagan'] else
            "⚠️ Doimiy saqlab bo'lmadi — bot qayta ishga tushsa yo'qoladi. Birozdan keyin /guruh ni qayta yuboring.")
    send_msg(xabar_chat, f"{bosh}\nBot hozir shu mavzularni ishlatyapti:\n{royxat}\n"
                         f"Guruhdagi boshqa mavzularning hammasi ortiqcha — o'chirsangiz bo'ladi.\n{oxir}")


# 3214.1 (Owner 2026-10-27): «/guruh namuna» — har saqlangan mavzuga bot o'sha yerga HAQIQATDA yuboradigan xabar turidan bittadan
# namuna (ovozsiz, «🧪 NAMUNA —» bilan). Ma'lumot — mavjud e'lon yoki soxta «Test Mijoz»; tugmalar ishlamaydi (callback «namuna»).
# Faqat shu buyruq bilan — kanal, mijoz, boshqa chatga hech narsa ketmaydi; mavzu ochilmaydi / o'chirilmaydi.
_NAMUNA_TUGMA = {"inline_keyboard": [[{"text": "🖼 Kollajga o'tkazish", "callback_data": "namuna"}]]}   # 3273: o'chirishsiz
_NAMUNA_KOLLAJ = {"inline_keyboard": [[{"text": "✅ Kanalda shunga o'tkazish", "callback_data": "namuna"}]]}


def _namuna_elon():
    """(num, olx_matn) — eng katta raqamli faol e'lon; xotira bo'sh — (None, None)."""
    try:
        by_num, models = elon_cache_hammasi()
        faol = [n for n, e in by_num.items() if str(n).isdigit() and elon_status(e) == 'active']
        if not faol:
            return None, None
        num = max(faol, key=int)
        return num, build_olx_text(by_num[num], models)[1]
    except Exception as e:
        logger.error(f'namuna e\'lon: {type(e).__name__}')
        return None, None


def guruh_namunalar(hozir=None):
    """[(kalit, qachon, matn, tugma)] — har mavzu uchun: qaysi hodisada keladi va o'sha xabar matni (yoki None — bot yubormaydi)."""
    hozir = int(hozir or time.time())
    num, olx = _namuna_elon()
    n = num or '0'
    mijoz = _kirgan_nom({'id': ADMIN_ID, 'first_name': 'Test Mijoz'})
    ai = ai_hisobot_matn({'savol': 3, 'mijoz': 2, 'ai': 2, 'skript': 1, 'adminga': 0,
                          'top': [{'matn': 'iPhone 13 narxi'}, {'matn': 'yetkazib berish'}]}, hozir, hozir - 5 * 3600)
    rasm = {k: _elon_tayyor_matn({'ok': True, 'num': '0'}, 3, k[5:]) for k, _ in GURUH_MAVZULAR if k.startswith('rasm_')}
    return [
        ('post', "e'lon kanalga chiqqanda (saytdan / /post / 💧 tomchi); chiqmasa — ⚠️ xato",
         f"📣 №{n} kanalga chiqdi (id 0) — {kanal_tanla('elon')}", _NAMUNA_TUGMA if KOLLAJ_YOQIQ else None),
        ('olx', "saytda «Menga yuborish» bosilganda: OLX matni, keyin kanal e'loni va rasmlar albomi",
         html_escape(olx) if olx else "ELON RAQAMI: #0\n(e'lonlar hali yuklanmagan — haqiqiysida OLX matni shu yerda)", None),
        ('stat', "bot o'zi yubormaydi — shu mavzuda /stat yozsangiz, javob shu yerga", None, None),
        ('mijoz', "kimdir tech yoki Mobile kanalga kirganda; 1 daqiqadan keyin ikkinchi kanal a'zoligi (ikkalasiga kirsa — bitta xabar)",
         f"✅ {mijoz} tech kanalga kirdi\n📱 {mijoz} Mobile'da bor\n🔴 <b>{mijoz} Mobile'ga kirmadi</b>\n"
         f"✅ {mijoz} Mobile kanalga kirdi\n💡 {mijoz} tech kanalda bor\n🔴 <b>{mijoz} tech kanalga o'tmadi</b>\n"
         f"✅ {mijoz} ikkala kanalga kirdi", None),
        ('kollaj', "e'lon kanalga chiqqanda — postning kollaj ko'rinishi (kanalda oddiy qoladi); tugma bosilsa kanaldagi post shunga almashadi",
         f"🖼 №{n} kollaj ko'rinishi — haqiqiysida rasmlar kollaji + e'lon matni", _NAMUNA_KOLLAJ) if KOLLAJ_YOQIQ else
        ('kollaj', "hozircha o'chiq (3244) — bot yubormaydi", None, None),
        *[(k, "shu mavzuga rasm tashlanganda (chala e'lon ochiladi)", *rasm[k]) for k in rasm],
        ('ai', "har 5 soatda (Toshkent: 05, 10, 15, 20, 01)", ai, None),
        ('rasmlar', "shu mavzuga rasm tashlanganda (e'lon ochilmaydi, Rasmlar omboriga)",
         "📥 3 rasm Rasmlar omboriga saqlandi · izoh: test", None),
    ]


def _namuna_yubor(chat, thread, matn, tugma=None):
    """Mavzuga ovozsiz. (ok, izoh). chat_id — oddiy int: mavzu yo'q bo'lsa General'ga ketib qolmasin (_TgReq)."""
    j = {'chat_id': int(chat), 'message_thread_id': thread, 'text': matn[:4000], 'parse_mode': 'HTML',
         'disable_notification': True, 'link_preview_options': {'is_disabled': True}}
    r = _tg_j('sendMessage', dict(j, reply_markup=tugma) if tugma else j)
    if r.get('ok'):
        return True, ''
    xato = str(r.get('description', ''))[:120]
    if tugma and _tg_j('sendMessage', j).get('ok'):   # tugmani guruh qabul qilmadi — matn baribir ko'rinsin
        return True, f'tugmasiz yuborildi — tugma rad etildi: {xato}'
    return False, xato


def guruh_namuna(chat, xabar_chat, kut=0.3):
    if not guruh_yuklash():
        send_msg(xabar_chat, "⚠️ Saqlangan mavzular jadvaldan o'qilmadi — 1 daqiqadan keyin /guruh namuna ni qayta yuboring.")
        return
    if GURUH.get('id') != chat:
        send_msg(xabar_chat, "⚠️ Bu guruhda bot mavzulari saqlanmagan — avval /guruh yuboring.")
        return
    nomi = dict(GURUH_MAVZULAR)
    qator, yetdi = [], 0
    for k, qachon, matn, tugma in guruh_namunalar():
        if not GURUH.get(k):
            qator.append(f"• {nomi[k]} — mavzu yo'q (/guruh)")
            continue
        bosh = f"🧪 NAMUNA — {nomi[k]}\n<i>Qachon: {qachon}</i>"
        ok, izoh = _namuna_yubor(chat, GURUH[k], f"{bosh}\n\n{matn}" if matn else
                                 f"🧪 NAMUNA — bu mavzuga bot hozircha hech narsa yubormaydi\n<i>{qachon}</i>", tugma)
        yetdi += ok
        qator.append(f"• {nomi[k]} — {'✅' if ok else '❌'}" + (f" <code>{html_escape(izoh)}</code>" if izoh else ''))
        time.sleep(kut)
    send_msg(xabar_chat, f"🧪 Namuna: {yetdi}/{len(GURUH_MAVZULAR)} mavzuga yuborildi (ovozsiz)\n" + '\n'.join(qator))


# Premium emoji ID'lari (base emoji -> custom_emoji_id)
PREMIUM = {
    'google': ('📱', '5330169502279690330'),   # G logo (sarlavha)
    'k':      ('💡', '5330189963503887513'),   # K logo (kanal/bot)
    'money':  ('💰', '5375296873982604963'),   # pul qopcha (narx)
}

# Bot oxirgi yuborgan elon raqami (RAM'da; restartda Sheets'dan tiklanadi)
_last_sent = {'num': 0}

# ── G10.3 (2026-09-14): E'LON XOTIRASI — ulashish tez bo'lsin ──
# Muammo: har «Ulashish»da bot Sheets'dan e'lonni so'rardi. Apps Script 3–5 s,
# ba'zan 30–90 s (o'lchandi) → mijoz kutar, bot 15 s da taslim bo'lib eski
# havolali usulga tushardi.
# Yechim: bot ishga tushganda butun ro'yxatni BIR MARTA oladi; sayt (admin)
# har saqlashda o'zgargan e'lonni /elon_changed ga yuboradi; kuniga bir marta
# ehtiyot uchun qayta yuklanadi. Xotirada yo'q e'lon (yangi, hali kelmagan) —
# eski yo'l bilan Sheets'dan olinib xotiraga qo'shiladi.
# Foydalanuvchi: «har 10 daqiqada yangilash kerak emas, saqlash bosganda botga
# so'rov boraqolsin» — shunday qilindi.
_ELON_CACHE = {'by_num': {}, 'models': {}, 'series': [], 'turkumlar': [], 'time': 0.0, 'last_try': 0.0}
ELON_CACHE_MAX_AGE = 24 * 3600
_elon_cache_lock = threading.Lock()

async def blok(fn, *args, **kwargs):
    """Bloklaydigan (sinxron `requests`) funksiyani ALOHIDA IPDA bajaradi (E1).

    🔴 Nega kerak: bu funksiyalar async `webhook` ichidan to'g'ridan-to'g'ri
    chaqirilardi. Har `requests` so'rovi (a'zolik tekshiruvi, Sheets, Telegram)
    butun event loop'ni to'xtatardi — bir vaqtda 20 mijoz raqam bersa navbat
    hosil bo'lardi, Telegram javobni kutmay xabarni QAYTA yuborardi va ish ikki
    marta bajarilardi (QOIDALAR T1).
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, functools.partial(fn, *args, **kwargs))


def elon_status(item):
    """E'lon holati — sayt bilan AYNAN bir xil qoida (sayt: 02-yordamchi.js elonStatus).

    'status' ustuni: waited | active | sold | deleted.
    Ustun bo'sh bo'lsa (eski e'lonlar) — orqaga moslik:
      narx aniq 0  -> sold
      specId yo'q  -> waited (bot yaratgan chala e'lon)
      aks holda    -> active
    Ilgari bot faqat "narx=0" ni bilardi: sayt e'lonni 'sold' deb belgilasa ham
    kanalga narxi bilan chiqib ketardi (REJA B5).
    """
    if not item:
        return 'active'
    s = str(item.get('status', '') or '').strip().lower()
    if s:
        return s
    try:
        p = float(str(item.get('price', '')).strip())
    except (ValueError, TypeError):
        p = None
    if p == 0:
        return 'sold'
    if not str(item.get('specId', '') or '').strip():
        return 'waited'
    return 'active'


def is_sold(item):
    return elon_status(item) == 'sold'


def clean_color(color):
    """'Obsidian Black (Qora)' -> 'Obsidian Black' (qavsni olib tashlaydi)."""
    if not color:
        return ''
    return re.sub(r'\s*\([^)]*\)', '', str(color)).strip()


# ═══ BUGUN260-7: rang va xususiyat lug'ati — sayt sayt/js/02-yordamchi.js (RANG_ROYXAT, XUSUSIYAT_LUGAT) bilan bir xil ═══
# NEGA: g'ilof «MagSafe / Stand» endi `xususiyat` ustunida (JSON ["magsafe","stand"]), `storage` — faqat xotira. Ilgari
# sarlavha `name (storage)` edi: migratsiyadan keyin g'ilof postidan «(MagSafe)» yo'qolardi, xotira bo'sh bo'lsa «()» chiqardi.
# Orqaga moslik: ustun bo'sh bo'lsa — eski `storage` dagi «MagSafe» o'qiladi (migratsiyagacha ham sarlavha o'zgarmaydi).
RANG_ROYXAT = [
    ('Qora', 'Чёрный'), ('Oq', 'Белый'), ("Ko'k", 'Синий'), ('Havorang', 'Голубой'), ('Qizil', 'Красный'),
    ('Yashil', 'Зелёный'), ('Sariq', 'Жёлтый'), ("To'q sariq", 'Оранжевый'), ('Kulrang', 'Серый'), ('Pushti', 'Розовый'),
    ('Binafsha', 'Фиолетовый'), ('Jigarrang', 'Коричневый'), ('Kumush', 'Серебристый'), ('Oltin', 'Золотой'),
    ("To'q ko'k", 'Тёмно-синий'), ('Shaffof', 'Прозрачный'), ('Qora shaffof', 'Чёрный прозрачный'),
    ('Obsidian Black (Qora)', 'Obsidian Black (Черный)'), ('Porcelain (Oq)', 'Porcelain (Белый)'),
    ('Snow White (Oq)', 'Snow White (Белый)'), ('Moonstone', 'Moonstone'), ('Hazel', 'Hazel'), ('Lemongrass', 'Lemongrass'),
    ('Jade', 'Jade'), ("Bay (Ko'k)", 'Bay (Синий)'), ('Rose Quartz', 'Rose Quartz'),
]
XUSUSIYAT_LUGAT = [
    ('magsafe', 'MagSafe', 'MagSafe', re.compile(r'mag\s*safe', re.I)),
    ('magfit', 'MagFit', 'MagFit', re.compile(r'mag\s*fit', re.I)),
    ('stand', 'Stand', 'Подставка', re.compile(r'stand|подставк|tayanch', re.I)),
    ('kamera', 'Kamera himoyasi', 'Защита камеры', re.compile(r'kamera\s*himoya|защит\w*\s*камер|camera\s*(guard|protect)', re.I)),
]


def rang_kalit(s):
    """AppScript.gs / sayt rangKalit bilan bir xil: katta-kichik harf, «ko'k / ko‘k / koʻk / kok» farqsiz."""
    return re.sub(r'\s+', ' ', re.sub(r"['‘’ʻʼ`´]", '', str(s or '').lower())).strip()


def rang_ru(item):
    """E'lon rangining ruschasi: `colorRu` → lug'at → admin qo'lda yozgani (getAll `rangLugat`) → o'zbekchasi."""
    ru = str((item or {}).get('colorRu') or '').strip()
    uz = str((item or {}).get('color') or '').strip()
    if ru or not uz:
        return ru
    k = rang_kalit(uz)
    for a, b in RANG_ROYXAT:
        if rang_kalit(a) == k:
            return b
    qolda = _ELON_CACHE.get('rangLugat') or {}
    yoz = qolda.get(k) if isinstance(qolda, dict) else None
    if isinstance(yoz, dict) and str(yoz.get('ru') or '').strip():
        return str(yoz['ru']).strip()
    return uz


def _xus_lugat():
    """Doimiy lug'at + admin ⚙️ Sozlama'da qo'shgani (getAll `xusLugat`: [{k, uz, ru}])."""
    out = list(XUSUSIYAT_LUGAT)
    bor = {x[0] for x in out}
    for x in (_ELON_CACHE.get('xusLugat') or []):
        if not isinstance(x, dict):
            continue
        k = str(x.get('k') or '').strip().lower()
        uz = str(x.get('uz') or '').strip()
        if k and uz and k not in bor:
            bor.add(k)
            out.append((k, uz, str(x.get('ru') or '').strip() or uz, re.compile(r'\s*'.join(map(re.escape, uz.split())), re.I)))
    return out


def _xus_matndan(s):
    v = str(s or '').strip()
    return [x[0] for x in _xus_lugat() if v and x[3].search(v)]


def storage_xususiyatmi(s):
    """storage qiymati xususiyatmi (xotira emas) — «MagSafe», «Magsafe, stand»; «128GB» — yo'q."""
    v = str(s or '').strip()
    return bool(v) and not re.search(r'\d\s*(gb|tb)', v, re.I) and bool(_xus_matndan(v))


def elon_xususiyat(item):
    """E'lon xususiyat kalitlari: `xususiyat` ustuni (JSON yoki vergul) — bo'sh bo'lsa eski `storage` («MagSafe»)."""
    item = item or {}
    v = item.get('xususiyat')
    if v not in (None, ''):
        a = v
        if isinstance(v, str):
            try:
                a = json.loads(v)
            except Exception:
                a = v.split(',')
        if not isinstance(a, list):
            a = [a]
        lug = _xus_lugat()
        out = []
        for x in a:
            k = str('' if x is None else x).strip().lower()
            kk = k if any(t[0] == k for t in lug) else (_xus_matndan(k) or [''])[0]
            if kk and kk not in out:
                out.append(kk)
        if out:
            return out
    st = item.get('storage')
    return _xus_matndan(st) if storage_xususiyatmi(st) else []


def xususiyat_matn(item, lang='uz'):
    """«MagSafe, Stand» (ru — «MagSafe, Подставка»)."""
    nom = {x[0]: (x[2] if lang == 'ru' else x[1]) for x in _xus_lugat()}
    return ', '.join(nom.get(k, k) for k in elon_xususiyat(item))


def elon_xotira(item):
    """Haqiqiy xotira: storage — faqat xususiyat bo'lmasa («MagSafe» → '')."""
    s = str((item or {}).get('storage') or '').strip()
    return '' if storage_xususiyatmi(s) else s


def elon_qavs(item, lang='uz'):
    """Nom yonidagi qavs ichi — xotira va xususiyat («256GB» · «MagSafe, Stand»); ikkalasi ham bo'sh — ''."""
    return ', '.join(x for x in (elon_xotira(item), xususiyat_matn(item, lang)) if x)


def holati_matni(cond, cycle):
    """condition + cycle bo'yicha (uz_qator, ru_qator, emoji) qaytaradi."""
    sikl_uz = f" ({cycle} tsikl)" if cycle else ""   # 3184.5: «98 tsikl» (ilgari «98tsikl»)
    sikl_ru = f" ({cycle} цикл)" if cycle else ""
    if cond == 'new':
        return ("Yangi ochilmagan!", "Новое запечатанное!", "📦")
    if cond == 'openbox':
        return (f"Yangi Openbox!{sikl_uz}", f"Новое Опенбокс!{sikl_ru}", "📦")   # epaqa: «Yengi» → «Yangi» (imlo)
    # used
    return (f"Ishlatilgan{sikl_uz}", f"Б.у{sikl_ru}", "🔸")

def send_msg(chat_id, text, keyboard=None, id_qaytar=False):
    """Oddiy xabar. parse_mode = HTML (E5).

    Ilgari Markdown edi: sovg'a nomida yoki username'da `_` yoki `*` bo'lsa
    Telegram butun xabarni RAD ETARDI va mijozga hech narsa kelmasdi.
    HTML'da faqat `<`, `>`, `&` xavfli — ular html_escape bilan yopiladi.
    3598: id_qaytar=True — bool o'rniga yuborilgan xabarning message_id si (xato — None).
    """
    payload = {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'}
    if keyboard:
        payload['reply_markup'] = keyboard
    try:
        r = req.post(f'{TG_API}/sendMessage', json=payload, timeout=8)
    except Exception as e:
        logger.error(f'sendMessage: {type(e).__name__}: {_maxfiy(e)[:200]}')
        return None if id_qaytar else False
    try:
        j = r.json()
        if not j.get('ok'):   # 4816: Telegram rad etsa sababi logda (ilgari jim)
            logger.warning(f"sendMessage {chat_id}: {str(j.get('description') or r.status_code)[:200]}")
        if id_qaytar:
            return (j.get('result') or {}).get('message_id') if j.get('ok') else None
        return bool(j.get('ok'))   # BUGUN233: /konkurs/boshla — xabar mijozga yetdimi (botni boshlamagan — 403)
    except Exception:
        logger.warning(f'sendMessage {chat_id}: javob JSON emas (HTTP {r.status_code})')
        return None if id_qaytar else False


# /start javobi. E7: animatsiya file_id kodga qotirilgan — u o'chib ketsa
# (yoki boshqa botga ko'chirilsa) mijoz HECH NARSA olmasdi. Endi xato bo'lsa
# oddiy matn + tugma ketadi: mijoz baribir saytga kira oladi.
START_CAPTION = (
    "🇺🇿 <b>Barcha aktual smartfonlarimiz saytimizga joylandi</b>\n"
    "🇷🇺 <b>Все актуальные смартфоны уже на нашем сайте</b>\n\n"
    "Kirish uchun bosing / Нажмите, чтобы перейти 👇"
)
START_KB = {"inline_keyboard": [[{
    "text": "🛍 Saytga kirish / Перейти на сайт",
    "web_app": {"url": SAYT_URL}
}]]}


START_RASM = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kanal_xush_kelibsiz.png')
_start_rasm = {'file_id': ''}


def send_start(chat_id):
    """/start: rasm + caption (matn) + tugma. Caption 1024 belgidan oshsa — rasm alohida, keyin matn + tugma.
    Rasm yuborilmasa (fayl yo'q, Telegram xatosi) — oddiy matn + tugma: mijoz baribir saytga kira oladi."""
    sig = len(START_CAPTION) <= 1024
    maydon = {'chat_id': chat_id}
    if sig:
        maydon.update(caption=START_CAPTION, parse_mode='HTML', reply_markup=START_KB)
    try:
        if _start_rasm['file_id']:
            r = req.post(f'{TG_API}/sendPhoto', json=dict(maydon, photo=_start_rasm['file_id']), timeout=15)
        else:
            forma = {k: (v if isinstance(v, (str, int)) else json.dumps(v, ensure_ascii=False)) for k, v in maydon.items()}
            with open(START_RASM, 'rb') as f:
                r = req.post(f'{TG_API}/sendPhoto', data=forma, files={'photo': ('kanal_xush_kelibsiz.png', f, 'image/png')}, timeout=30)
        j = r.json() if r.status_code == 200 else {}
        if j.get('ok'):
            fotolar = (j.get('result') or {}).get('photo') or []
            if fotolar and fotolar[-1].get('file_id'):
                _start_rasm['file_id'] = fotolar[-1]['file_id']
            if not sig:
                send_msg(chat_id, START_CAPTION, START_KB)
            return
        _start_rasm['file_id'] = ''
        logger.error(f'/start sendPhoto: {r.text[:200]}')
    except Exception as e:
        logger.error(f'/start sendPhoto: {e}')
    send_msg(chat_id, START_CAPTION, START_KB)   # zaxira: rasmsiz


# ══════════════════════════════════════════════════════════════════════════
#  BUGUN6 §2 (2026-09-23): KANAL «XUSH KELIBSIZ» — ephemeral xabar (Bot API 10.2 / 10.3)
#  Odam kanalga qo'shilganda (`chat_member` yangilanishi) bot unga KANAL ICHIDA faqat o'ziga
#  ko'rinadigan xabar yuboradi («Only visible to you»): rasm tepada, ostida 2 tilda matn, «Saytga kirish».
#  Foydalanuvchi: «manabuni ishlatish kerak — kanalga kirishi bilan sayt chiqadi».
#  · Faqat XUSH_KANALLAR — hozir faqat TEST kanal. Asosiy kanalga — foydalanuvchi aytganda (ro'yxatga CHANNEL).
#  · Rasm — shu papkadagi `kanal_xush_kelibsiz.png` (foydalanuvchi skrinshoti, faqat TEST uchun). Almashtirish:
#    faylni SHU NOM bilan almashtirib GitHub'ga → Render «Manual Deploy». Birinchi yuborishda yuklanadi, keyin
#    Telegram'dagi file_id qayta ishlatiladi. Eski skeleton GIF — YO'Q (foydalanuvchi).
#  · Tugma — `url` (t.me/<bot>?startapp): `web_app` tugma FAQAT bot bilan shaxsiy chatda ishlaydi (Bot API).
#    «Kerakli telefon kelsa xabar bering» tugmasi — YO'Q (foydalanuvchi: «endi kirgan mijoz uchun g'alati»).
#  · 10.3: parametr `ephemeral_message_parameters.receiver_user_id` (10.2 dagi eski ko'rinish almashtirilgan).
#    Kanalda botga «welcome messages» ruxsati kerak bo'lishi mumkin (10.3 `can_send_welcome_messages`).
#  · Natija adminga: xato — Telegram javobi bilan (bir xil xato 10 daqiqada 1 marta); ishga tushgandan keyingi
#    birinchi muvaffaqiyat — bir marta. 🔴 Telegram ephemeral'ni qabul qilmay ODDIY post qilsa (hammaga
#    ko'rinsa) — post darhol o'chiriladi va xush kelibsiz to'xtaydi (keyingi deploy'gacha).
# ══════════════════════════════════════════════════════════════════════════
# Sayt xush kelibsizi ketadigan kanallar: env XUSH_KANALLAR («@nuqta_tech_mobile @…», bo'sh joy bilan) — qo'yilmasa TEST kanal.
XUSH_KANALLAR = tuple(os.environ.get('XUSH_KANALLAR', '').split()) or (TEST_CHANNEL,)
# ── B38 (K9 = ha, K10 = a, K12 = b — «Do'kon» tugmasi YO'Q): HUB — tech kanal ──
# Mijozga faqat «Nuqta tech» aytiladi → tech kanalga kiradi → bot FAQAT unga ko'rinadigan xabar: 3 yo'nalish tugmasi.
# env TECH_KANAL_ID (@nuqta_tech yoki -100…) — bo'sh bo'lsa hub o'chiq. Yo'nalish kanallari manzili — yuqoridagi YON_KANAL
# (env KANAL_MOBILE / KANAL_CAMERA / KANAL_PC); sukut — K10 manzillari. Sinov: TECH_KANAL_ID = TEST kanal.
TECH_KANAL = os.environ.get('TECH_KANAL_ID', '').strip()
TECH_SUKUT = '@nuqta_tech'   # 3110: env bo'sh bo'lsa ham tech kanalga kirish kuzatiladi (hub xush kelibsizi — faqat env bilan)
HUB_YONALISHLAR = (   # BUGUN213: tartib PC · Kamera · Smartfon (foydalanuvchi)
    ('💻 PC', YON_KANAL['pc'][1]),
    ('📷 Kamera', YON_KANAL['camera'][1]),
    ('📱 Smartfon', YON_KANAL['mobile'][1]),
)
HUB_MATN = (
    f"🇺🇿 <b>{BREND}'ga xush kelibsiz!</b> Qaysi yo'nalish kerak — tanlang 👇\n\n"
    f"🇷🇺 <b>Добро пожаловать в {BREND}!</b> Выберите направление 👇"
)
HUB_KB = {"inline_keyboard": [[{"text": t, "url": f"https://t.me/{u}"} for t, u in HUB_YONALISHLAR]]}
# BUGUN213: @nuqta_tech KANALIGA qo'shilganda (ephemeral) — foydalanuvchining o'z namunasi (aynan). Botdagi oddiy /start esa
# HUB_MATN + callback tugmalar (BOT_HUB_KB) — ikkala joy alohida.
KANAL_HUB_MATN = (
    '<tg-emoji emoji-id="5344058361363082545">⚡️</tg-emoji> <b>Nuqta tech kanaliga xush kelibsiz!</b>\n'
    "Yangiliklar, video obzorlar va yangi kelgan mahsulotlar — shu yerda.\n\n"
    "<b>Добро пожаловать в Nuqta tech!</b>\n"
    "Новости, видеообзоры и новинки — здесь.\n\n"
    "Sizni nima qiziqtiradi? / Что вам интересно? 👇"
)
# ── BUGUN213: ODDIY /start (payload yo'q, lichka) → HUB_MATN + 3 tugma (callback, sayt ochmaydi) → tanlangan yo'nalish posti ──
# Foydalanuvchi (2026-10-15): «botga linksiz to'g'ridan-to'g'ri start bosgan odamga kelsin va 3 tasidan bittasini tanlasa
# o'sha yo'nalishning postini yuborsin». Maxsus havolali /start (?start=<payload>) — eskicha (3 yo'nalish chiqmaydi, kasha bo'lmasin).
# Tartib: PC · Kamera · Smartfon. Post matni — tanlangan yo'nalish; tugma — saytni o'sha yo'nalishda ochadi (?p=y_<yo'nalish>).
BOT_HUB_TARTIB = (('pc', '💻 PC'), ('camera', '📷 Kamera'), ('mobile', '📱 Smartfon'))
# BUGUN224 (foydalanuvchi, 2026-10-16): «oradagi smartfonlarni shu yerga joyladik qismi shart emas, bo'limni bosganda darhol
# sayt ochilaversin» — tugma endi web_app (sayt o'sha yo'nalishda), oraliq post yo'q. Eski xabarlardagi `yon:` tugmasi
# (callback) — eskicha ishlayveradi (yonalish_post). «Smartfonlarni saytga joyladik» matni — faqat kanal welcome'ida (XUSH_MATN).
BOT_HUB_KB = {"inline_keyboard": [[{"text": t, "web_app": {"url": SAYT_URL + f'?p=y_{k}'}} for k, t in BOT_HUB_TARTIB]]}
# Yo'nalish havolasi (?start=mobile | y_mobile …) — hub emas, o'sha yo'nalishni ochadigan bitta tugma
YON_PAYLOAD = {p: k for k, _ in BOT_HUB_TARTIB for p in (k, f'y_{k}')}
YON_TUGMA = {'mobile': '📱 Smartfonlar / Смартфоны', 'camera': '📷 Kameralar / Камеры', 'pc': '💻 Kompyuterlar / Компьютеры'}


def send_yon_tugma(chat_id, yon):
    """?start=<yo'nalish> — o'sha yo'nalishda saytni ochadigan bitta web_app tugma (oraliq matnsiz)."""
    send_msg(chat_id, "👇", {"inline_keyboard": [[{
        "text": YON_TUGMA[yon], "web_app": {"url": SAYT_URL + f'?p=y_{yon}'}}]]})
YON_POST_MATN = {
    'mobile': (
        "🇺🇿 <b>Xush kelibsiz! Biz barcha smartfonlarimizni ushbu saytga joyladik. "
        "Kanaldan ko'ra qulayroq, albatta kirib ko'ring.</b>\n\n"
        "🇷🇺 <b>Добро пожаловать! Мы разместили все наши смартфоны на этом сайте. "
        "Это удобнее, чем канал — обязательно загляните.</b>"),
    'camera': (
        "🇺🇿 <b>Xush kelibsiz! Biz barcha kameralarimizni ushbu saytga joyladik. "
        "Kanaldan ko'ra qulayroq, albatta kirib ko'ring.</b>\n\n"
        "🇷🇺 <b>Добро пожаловать! Мы разместили все наши камеры на этом сайте. "
        "Это удобнее, чем канал — обязательно загляните.</b>"),
    'pc': (
        "🇺🇿 <b>Xush kelibsiz! Biz barcha kompyuterlarimizni ushbu saytga joyladik. "
        "Kanaldan ko'ra qulayroq, albatta kirib ko'ring.</b>\n\n"
        "🇷🇺 <b>Добро пожаловать! Мы разместили все наши компьютеры на этом сайте. "
        "Это удобнее, чем канал — обязательно загляните.</b>"),
}


# ── BUGUN213 §6b: BETA TESTER — env SINOVCHI_IDS («1367350290», bo'sh joy / vergul bilan) ──
# Faqat KONKURS: sinovchi yashirin konkursni ko'radi va qatnasha oladi (admin kabi). Kanal xush kelibsizi — HAMMA uchun
# (foydalanuvchi 17:35: «hamma uchun yoqaver unda welcome textlarni») — sinovchiga bog'liq emas.
SINOVCHI_IDS = frozenset(int(x) for x in os.environ.get('SINOVCHI_IDS', '').replace(',', ' ').split() if x.strip().isdigit())


def yon_kanal_kaliti(chat):
    """Update'dagi chat YON_KANAL dagi qaysi yo'nalish kanali ('mobile' | 'pc' | 'camera') yoki ''."""
    for kalit, (_, manzil) in YON_KANAL.items():
        if _kanal_mos(chat, '@' + manzil):
            return kalit
    return ''


# ── BUGUN226 (foydalanuvchi, 2026-10-16): /start ni qayta bosmagan ESKI mijozda eski reply-klaviatura (pastdagi matnli tugmalar)
# qolgan. Eski tugma bosilsa (u botga shu tugma matnini yuboradi) — eski klaviatura olib tashlanadi va yangi 3 tugmali /start
# xabari chiqadi. Nega: eski tugmalar yangi botda hech narsa qilmasdi («Tushunmadim»). Menyu tugmasi («Do'kon») — tegilmaydi.
_ESKI_TUGMA_SOZ = ('saytga kirish', 'saytga qaytish', 'saytni ochish', "do'kon", 'perejti na sayt', 'перейти на сайт',
                   'вернуться на сайт', 'открыть сайт', 'магазин', "kanalga a'zo bo'lish", 'kanal / канал', 'raqamni ulashish',
                   'поделиться номером', 'konkursda qatnashish', 'konkurs', 'розыгрыш')


def _eski_tugmami(text):
    """Matn — eski reply-klaviatura tugmasimi (emoji / bo'sh joy / registr hisobga olinmaydi)."""
    t = re.sub(r"[^\w\s'/]", '', str(text or '').lower().replace('’', "'"), flags=re.UNICODE)
    t = re.sub(r'\s+', ' ', t).strip()
    return bool(t) and not t.startswith('/') and len(t) <= 60 and any(t == x or t.startswith(x + ' ') for x in _ESKI_TUGMA_SOZ)


def eski_klaviatura_olib_tashla(chat_id, jim=False):
    """Eski reply-klaviatura (pastdagi tugmalar) ni yopadi: remove_keyboard faqat xabar bilan ketadi — qisqa xabar yuborilib,
    darhol o'chiriladi (chatda iz qolmaydi). Xato bo'lsa jim — asosiy javobga xalaqit bermaydi.
    4266: jim=True — bildirishnomasiz (bot ishga tushganda Owner chatida qolib ketgan raqam tugmasini olish uchun)."""
    try:
        r = req.post(f'{TG_API}/sendMessage', json={'chat_id': chat_id, 'text': '👇', 'reply_markup': {'remove_keyboard': True},
                                                    **({'disable_notification': True} if jim else {})}, timeout=8)
        mid = (r.json().get('result') or {}).get('message_id') if r.status_code == 200 else None
        if mid:
            req.post(f'{TG_API}/deleteMessage', json={'chat_id': chat_id, 'message_id': mid}, timeout=8)
    except Exception as e:
        logger.error(f'eski klaviatura: {type(e).__name__}')


def eski_mijoz_javob(chat_id):
    """Eski tugma / noma'lum matn (lichka): eski klaviatura olib tashlanadi + yangi 3 tugmali /start xabari."""
    eski_klaviatura_olib_tashla(chat_id)
    send_bot_hub(chat_id)


def send_bot_hub(chat_id):
    """Oddiy /start — «Nuqta tech'ga xush kelibsiz, qaysi yo'nalish» + 3 tugma. Qayta /start — yana chiqadi."""
    try:
        r = req.post(f'{TG_API}/sendMessage', json={
            'chat_id': chat_id, 'text': HUB_MATN, 'parse_mode': 'HTML', 'reply_markup': BOT_HUB_KB,
        }, timeout=10)
        if r.status_code == 200 and r.json().get('ok'):
            return
        logger.error(f'bot hub: {r.text[:200]}')
    except Exception as e:
        logger.error(f'bot hub: {e}')
    send_start(chat_id)   # zaxira: eski /start — mijoz baribir saytga kira oladi


def yonalish_post(chat_id, yon):
    """3 yo'nalishdan biri bosildi — o'sha yo'nalishning xush kelibsiz posti + saytni shu yo'nalishda ochadigan tugma."""
    if yon not in YON_POST_MATN:
        return
    kb = {"inline_keyboard": [[{
        "text": START_KB["inline_keyboard"][0][0]["text"],
        "web_app": {"url": SAYT_URL + f'?p=y_{yon}'},
    }]]}
    send_msg(chat_id, YON_POST_MATN[yon], kb)


XUSH_RASM = START_RASM   # 4816: bir fayl (kanal_xush_kelibsiz.png) — bir yo'l
XUSH_MATN = (
    "🇺🇿 <b>Xush kelibsiz! Biz barcha smartfonlarimizni ushbu saytga joyladik. "
    "Kanaldan ko'ra qulayroq, albatta kirib ko'ring.</b>\n\n"
    "🇷🇺 <b>Добро пожаловать! Мы разместили все наши смартфоны на этом сайте. "
    "Это удобнее, чем канал — обязательно загляните.</b>"
)
XUSH_KB = {"inline_keyboard": [[{
    "text": START_KB["inline_keyboard"][0][0]["text"],   # /start dagi tugma bilan bir xil matn
    # kanal postlaridagi «Saytni ochish» bilan bir xil yo'l. B38: hozircha hamma kanalda — mobile (home); har kanal saytni o'z
    # yo'nalishida ochishi — A27 (yo'nalish g'ildiragi) bilan, sayt `startapp=<yo'nalish>` ni tushungach
    "url": f"https://t.me/{BOT_USERNAME}?startapp=home",
}]]}
# `chat_member` sukut bo'yicha KELMAYDI — setWebhook'da aniq aytilishi shart. Qolganlari — ilgari sukut bo'yicha
# kelayotgan asosiy turlar (bot hozir faqat message, callback_query va chat_member'ni o'qiydi).
ALLOWED_UPDATES = ['message', 'edited_message', 'channel_post', 'edited_channel_post', 'callback_query',
                   'inline_query', 'chosen_inline_result', 'my_chat_member', 'chat_member', 'chat_join_request']
_xush = {'file_id': '', 'yuborilgan': {}, 'xato_vaqt': {}, 'ishladi': False, 'toxtatildi': False}
_xush_lock = threading.Lock()


def _kanal_mos(chat, kanal):
    """Update'dagi chat shu kanalmi — '@username' (katta-kichik harf farqsiz) yoki raqamli id bo'yicha."""
    k = str(kanal or '').strip()
    if not k or not isinstance(chat, dict):
        return False
    if k.startswith('@'):
        return ('@' + str(chat.get('username') or '')).lower() == k.lower()
    return str(chat.get('id', '')) == k


def _azo(m):
    m = m or {}
    s = m.get('status')
    return s in ('member', 'administrator', 'creator') or (s == 'restricted' and bool(m.get('is_member')))


def xush_kimga(cm):
    """`chat_member` yangilanishi → xush kelibsiz kimga (user id) yoki None.

    Faqat XUSH_KANALLAR; faqat YANGI qo'shilgan (a'zo emas → oddiy a'zo); bot emas. Chiqib ketish, admin qilib
    tayinlash, huquq o'zgarishi — xush kelibsiz emas."""
    if not isinstance(cm, dict):
        return None
    yangi = cm.get('new_chat_member') or {}
    user = yangi.get('user') or {}
    if not any(_kanal_mos(cm.get('chat'), k) for k in XUSH_KANALLAR + (TECH_KANAL or TECH_SUKUT,)) and not yon_kanal_kaliti(cm.get('chat')):
        return None   # BUGUN213: uchala yo'nalish kanali (YON_KANAL) — HAR KIMGA o'z xush kelibsizi
    if user.get('is_bot') or not user.get('id'):
        return None
    if _azo(cm.get('old_chat_member')) or yangi.get('status') not in ('member', 'restricted') or not _azo(yangi):
        return None
    return user['id']


def xush_yubor(chat_id, uid, hub=False, yon=''):
    """Kanal ichida faqat `uid` ga ko'rinadigan rasm + matn + tugma. (True, '') yoki (False, xato matni).
    hub=True (B38) — tech kanal: rasmsiz matn + 3 yo'nalish tugmasi (HUB_KB)."""
    maydon = {
        'chat_id': chat_id,
        'caption': XUSH_MATN,
        'parse_mode': 'HTML',
        'reply_markup': XUSH_KB,
        'ephemeral_message_parameters': {'receiver_user_id': uid},
    }
    if hub:
        maydon = dict(maydon, reply_markup=HUB_KB)
        maydon['text'] = KANAL_HUB_MATN
        del maydon['caption']
    elif yon:   # BUGUN213 §6b: sinovchi, haqiqiy yo'nalish kanali — o'sha yo'nalishning posti, rasmsiz
        maydon = dict(maydon, text=YON_POST_MATN[yon], reply_markup={"inline_keyboard": [[{
            "text": START_KB["inline_keyboard"][0][0]["text"],
            "url": f"https://t.me/{BOT_USERNAME}?startapp=y_{yon}"}]]})
        del maydon['caption']
    try:
        if hub or yon:
            j = req.post(f'{TG_API}/sendMessage', json=maydon, timeout=30).json()
        elif _xush['file_id']:
            j = req.post(f'{TG_API}/sendPhoto', json=dict(maydon, photo=_xush['file_id']), timeout=30).json()
        else:
            forma = {k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for k, v in maydon.items()}
            with open(XUSH_RASM, 'rb') as f:
                j = req.post(f'{TG_API}/sendPhoto', data=forma,
                             files={'photo': ('kanal_xush_kelibsiz.png', f, 'image/png')}, timeout=60).json()
    except Exception as ex:
        return False, f'tarmoq: {ex}'
    if not j.get('ok'):
        if not hub and not yon:
            _xush['file_id'] = ''   # file_id eskirgan bo'lishi mumkin — keyingi safar rasm qayta yuklanadi
        return False, str(j.get('description') or j)
    res = j.get('result') or {}
    if res.get('message_id') and not res.get('receiver_user'):
        # 🔴 Ephemeral bo'lmay chiqdi — kanalda HAMMAGA ko'rinadi. Darhol o'chiriladi, keyingilari to'xtaydi.
        delete_msg(chat_id, res['message_id'])
        _xush['toxtatildi'] = True
        return False, ("Telegram xabarni «faqat o'ziga» emas, ODDIY post qilib yubordi — post darhol o'chirildi, "
                       "xush kelibsiz to'xtatildi (keyingi deploy'gacha)")
    rasmlar = res.get('photo') or []
    if rasmlar and rasmlar[-1].get('file_id'):
        _xush['file_id'] = rasmlar[-1]['file_id']
    return True, ''


# 3110 (Owner, 2026-10-21): tech kanalga kirgan odam — adminga darhol «✅ … tech kanalga kirdi»; 1 daqiqadan keyin Mobile
# kanal a'zoligi tekshiriladi: a'zo — «📱 … Mobile'da bor», a'zo emas — «🔴 … Mobile'ga kirmadi» (Owner mijozga Mobile
# havolasini o'zi yuboradi — ism bosilsa lichka ochiladi). Mijozga avtomatik xabar YO'Q. Taymer xotirada: 1 daqiqa ichida
# bot qayta ishga tushsa — shu odamning tekshiruvi tushib qoladi. Mobile kanalda bot admin bo'lishi shart (getChatMember).
# Mobile kanalga kirgan odam — darhol «✅ … Mobile kanalga kirdi»; 1 daqiqadan keyin tech a'zoligi: «💡 … tech kanalda bor» yoki
# «🔴 … tech kanalga o'tmadi». Ikki kanal bir xil kuzatiladi, Mobile'ga birinchi kirganlar ham ko'rinadi.
MOBILE_KUTISH_S = 60


def _kirgan_nom(user):
    """Admin xabarida ism-havola: username bo'lsa t.me, bo'lmasa tg://user?id (lichka ochiladi)."""
    ism = ' '.join(x for x in (user.get('first_name'), user.get('last_name')) if x) or user.get('username') or str(user.get('id'))
    un = str(user.get('username') or '')
    havola = f'https://t.me/{un}' if re.fullmatch(r'\w{5,32}', un) else f"tg://user?id={user.get('id')}"
    return f'<a href="{havola}">{html_escape(ism)}</a>'


# 3598 (Owner, 2026-11-15): odam IKKALA kanalga kirsa (bir vaqtda yoki ketma-ket) — o'zaro «… da bor» tekshiruvi va xabari
# yo'q. Birinchi kirishdagi «✅ … tech/Mobile kanalga kirdi» xabari «✅ … ikkala kanalga kirdi» ga TAHRIRLANADI (Owner'da bitta
# xabar), 1 daqiqalik tekshiruv bekor qilinadi. Tekshiruv allaqachon ketgan bo'lsa (1 daqiqadan keyin kirdi) yoki tahrir o'tmasa —
# yangi «✅ … ikkala kanalga kirdi» yuboriladi, tekshiruvsiz. Yozuv xotirada, IKKI_KANAL_S (1 sutka) saqlanadi.
# Faqat bitta kanalga kirgan odam — avvalgidek (3110).
IKKI_KANAL_S = 24 * 3600
_kirish = {'yozuv': {}}   # uid → {'kanal': 'tech'|'mobile', 'vaqt', 'timer', 'msg_id', 'chat', 'ikkala': bool}
_kirish_lock = threading.Lock()


def _admin_tahrir(chat, msg_id, text):
    try:
        r = req.post(f'{TG_API}/editMessageText', json={'chat_id': int(chat), 'message_id': msg_id, 'text': text,
                                                         'parse_mode': 'HTML'}, timeout=8)
        return bool(r.json().get('ok'))
    except Exception as e:
        logger.error(f'editMessageText (kanal kirish): {e}')
        return False


def _ikkinchi_kanal_mi(user, kanal):
    """Bu odam yaqinda BOSHQA kanalga kirganmi. Ha — yozuv «ikkala» deb belgilanadi, taymeri bekor qilinadi, yozuv qaytadi."""
    hozir = time.time()
    with _kirish_lock:
        yoz = _kirish['yozuv']
        if len(yoz) > 5000:
            _kirish['yozuv'] = yoz = {k: v for k, v in yoz.items() if hozir - v['vaqt'] < IKKI_KANAL_S}
        old = yoz.get(user.get('id'))
        if not old or old['kanal'] == kanal or old.get('ikkala') or hozir - old['vaqt'] >= IKKI_KANAL_S:
            return None
        old['ikkala'] = True
        t = old.get('timer')
    if t is not None and hasattr(t, 'cancel'):
        t.cancel()
    return old


def _kanal_kirdi(user, kanal, nomi, rejalash):
    nom = _kirgan_nom(user)
    old = _ikkinchi_kanal_mi(user, kanal)
    if old is not None:
        matn = f"✅ {nom} ikkala kanalga kirdi"
        if not (not old.get('tekshirildi') and old.get('msg_id') and _admin_tahrir(old['chat'], old['msg_id'], matn)):
            send_msg(admin_joy('mijoz'), matn)
        return
    chat = admin_joy('mijoz')
    msg_id = send_msg(chat, f"✅ {nom} {nomi} kanalga kirdi", id_qaytar=True)
    msg_id = msg_id if isinstance(msg_id, int) and not isinstance(msg_id, bool) else None   # sinov soxtasi boshqa narsa qaytarsa
    yozuv = {'kanal': kanal, 'vaqt': time.time(), 'timer': None, 'msg_id': msg_id, 'chat': chat}
    with _kirish_lock:
        _kirish['yozuv'][user.get('id')] = yozuv
    yozuv['timer'] = rejalash(user)


def _tekshiruv_kerakmi(user):
    """3598: taymer vaqti keldi — odam ikkinchi kanalga ham kirgan bo'lsa, tekshiruv yo'q. Ha bo'lsa — «tekshirildi» belgisi."""
    with _kirish_lock:
        yoz = _kirish['yozuv'].get(user.get('id'))
        if yoz and yoz.get('ikkala'):
            return False
        if yoz:
            yoz['tekshirildi'] = True
    return True


def _mobile_tekshir(user):
    if not _tekshiruv_kerakmi(user):
        return
    azo = _kanal_azomi('@' + YON_KANAL['mobile'][1], user['id'], 'Mobile kanal')
    nom = _kirgan_nom(user)
    if azo is None:
        msg = f"⚠️ {nom} — Mobile a'zoligini tekshirib bo'lmadi (bot Mobile kanalda admin bo'lishi kerak)"
    else:
        msg = f"📱 {nom} Mobile'da bor" if azo else f"🔴 <b>{nom} Mobile'ga kirmadi</b>"
    send_msg(admin_joy('mijoz'), msg)


def _mobile_rejalash(user):
    t = threading.Timer(MOBILE_KUTISH_S, _mobile_tekshir, args=(user,))
    t.daemon = True
    t.start()
    return t


def tech_kirdi(user):
    _kanal_kirdi(user, 'tech', 'tech', _mobile_rejalash)


def _tech_tekshir(user):
    if not _tekshiruv_kerakmi(user):
        return
    azo = _kanal_azomi(TECH_KANAL or TECH_SUKUT, user['id'], 'tech kanal')
    nom = _kirgan_nom(user)
    if azo is None:
        msg = f"⚠️ {nom} — tech kanal a'zoligini tekshirib bo'lmadi (bot tech kanalda admin bo'lishi kerak)"
    else:
        msg = f"💡 {nom} tech kanalda bor" if azo else f"🔴 <b>{nom} tech kanalga o'tmadi</b>"
    send_msg(admin_joy('mijoz'), msg)


def _tech_rejalash(user):
    t = threading.Timer(MOBILE_KUTISH_S, _tech_tekshir, args=(user,))
    t.daemon = True
    t.start()
    return t


def mobile_kirdi(user):
    _kanal_kirdi(user, 'mobile', 'Mobile', _tech_rejalash)


def kanal_xush_kelibsiz(cm):
    """`chat_member` → yangi a'zoga xush kelibsiz (fonda, `blok` bilan). Natija: 'yuborildi' | 'xato' | ''."""
    uid = xush_kimga(cm)
    if not uid or _xush['toxtatildi']:
        return ''
    chat = cm.get('chat') or {}
    hozir = time.time()
    with _xush_lock:
        # bir odam chiqib-kirib tursa — soatiga bir marta
        if hozir - _xush['yuborilgan'].get((chat.get('id'), uid), 0) < 3600:
            return ''
        _xush['yuborilgan'][(chat.get('id'), uid)] = hozir
        if len(_xush['yuborilgan']) > 5000:
            _xush['yuborilgan'] = {k: t for k, t in _xush['yuborilgan'].items() if hozir - t < 3600}
    tech = _kanal_mos(chat, TECH_KANAL or TECH_SUKUT)
    if tech:
        tech_kirdi((cm.get('new_chat_member') or {}).get('user') or {'id': uid})   # 3110: «ishladi» xabari o'rniga
        if not TECH_KANAL:
            return ''   # hub o'chiq (env bo'sh) — xush kelibsiz yuborilmaydi, faqat kuzatuv
    mobile = not tech and yon_kanal_kaliti(chat) == 'mobile'
    if mobile:
        mobile_kirdi((cm.get('new_chat_member') or {}).get('user') or {'id': uid})
    yon = '' if _kanal_mos(chat, TECH_KANAL) else yon_kanal_kaliti(chat)   # BUGUN213: yo'nalish kanali — o'z yo'nalishi posti
    ok, xato = xush_yubor(chat.get('id'), uid, hub=_kanal_mos(chat, TECH_KANAL), yon=yon)   # B38: tech kanal — hub
    kanal = html_escape('@' + chat['username'] if chat.get('username') else str(chat.get('id', '')))
    if ok:
        logger.info(f'xush kelibsiz: {uid} -> {kanal}')
        if not _xush['ishladi'] and not tech and not mobile:
            _xush['ishladi'] = True
            ism = html_escape(((cm.get('new_chat_member') or {}).get('user') or {}).get('first_name', '') or str(uid))
            send_msg(admin_joy('mijoz'), f"✅ Kanal xush kelibsiz ishladi: <b>{ism}</b> {kanal} ga qo'shildi — unga "
                               f"«faqat o'ziga ko'rinadigan» xabar ketdi.")
        return 'yuborildi'
    logger.error(f'xush kelibsiz: {xato}')
    if hozir - _xush['xato_vaqt'].get(xato, 0) >= 600:
        _xush['xato_vaqt'][xato] = hozir
        send_msg(admin_joy('mijoz'), f"⚠️ Kanal xush kelibsiz yuborilmadi ({kanal}):\n<code>{html_escape(xato)}</code>")
    return 'xato'


# BUGUN232 (2026-10-17): Apps Script odatda 4–6 s da javob beradi, lekin ba'zan 10–15 s dan oshadi — Render logida
# ReadTimeout: 10-15 19:20 (get_products 15 s, botStart 15 s), 10-16 22:05 (get_konkurs 10 s, ketma-ket 2 ta). O'qish —
# uzunroq kutish + bir marta qayta urinish (QOIDALAR_CHUQUR T8). Yozish (botStart) — navbatga, fonda qayta (pastda).
SHEET_OQISH_URINISH = 2
SHEET_OQISH_ORALIQ_S = 2


def _sheet_oqi(nom, url, timeout=25, urinish=SHEET_OQISH_URINISH):
    """Apps Script'dan O'QISH (GET). Tarmoq uzilsa / javob kechiksa — yana urinadi; oxirgisi ham o'xshamasa — xato
    yuqoriga. 🔴 Logda faqat xato turi (URL'da kalit bo'lishi mumkin)."""
    for n in range(urinish):
        try:
            return req.get(url, timeout=timeout)
        except _TARMOQ_XATO as e:
            logger.warning(f'{nom}: {type(e).__name__} ({n + 1}/{urinish})')
            if n + 1 >= urinish:
                raise
            time.sleep(SHEET_OQISH_ORALIQ_S)


def get_products(urinish=SHEET_OQISH_URINISH):
    """Sheets'dan barcha elon va modellarni oladi (action'siz so'rov)."""
    if not SHEET_URL:
        return None, None
    try:
        # BUGUN148: fid=1 — rasm_file_id ham (sayt olmaydi). BUGUN232: 15 → 30 s + qayta urinish (ro'yxat katta — 5 s+)
        r = _sheet_oqi('get_products', f"{SHEET_URL}?callback=d&fid=1", timeout=30, urinish=urinish)
        text = r.text.strip()
        data = json.loads(text[2:-1]) if text.startswith('d(') else r.json()
        # G12: seriyalar ham keshda — `mos` kodlarini (p9s, phone) nomga aylantirish uchun
        if isinstance(data.get('series'), list):
            _ELON_CACHE['series'] = data['series']
        if isinstance(data.get('turkumlar'), list):      # G12 daraxt: turkum → bo'lim
            _ELON_CACHE['turkumlar'] = data['turkumlar']
        if isinstance(data.get('xusLugat'), list):       # BUGUN260-7: admin qo'shgan xususiyatlar (⚙️ Sozlama)
            _ELON_CACHE['xusLugat'] = data['xusLugat']
        if isinstance(data.get('rangLugat'), dict):      # BUGUN260-7: qo'lda yozilgan rang ruschalari
            _ELON_CACHE['rangLugat'] = data['rangLugat']
        if isinstance(data.get('guruhlar'), list):       # BUGUN251: ranglar guruhi (kanal posti) — {id: guruh}
            _ELON_CACHE['guruhlar'] = {str(g.get('id', '')).strip(): g for g in data['guruhlar']
                                       if isinstance(g, dict) and str(g.get('id', '')).strip()}
        if isinstance(data.get('shablon'), dict):        # 4893: post shablon qatorlari almashtirishi (Proverka → «Hammasi»)
            _ELON_CACHE['shablon'] = data['shablon']
        return data.get('listings', []), data.get('models', [])
    except Exception as e:
        logger.error(f'get_products: {type(e).__name__}')
        return None, None


def elon_cache_load():
    """Sheets'dan butun ro'yxatni olib xotiraga yozadi. True — muvaffaqiyat."""
    _ELON_CACHE['last_try'] = time.time()
    listings, models = get_products()
    if listings is None:
        return False
    by_num = {}
    for it in listings:
        try:
            by_num[str(int(float(it.get('num', 0) or 0)))] = it
        except Exception:
            pass
    md = {}
    for m in (models or []):
        if isinstance(m, dict) and m.get('id'):
            md[str(m['id'])] = m
    with _elon_cache_lock:
        _ELON_CACHE['by_num'] = by_num
        _ELON_CACHE['models'] = md
        _ELON_CACHE['time'] = time.time()
    logger.info(f'elon_cache: {len(by_num)} elon, {len(md)} model')
    return True


def elon_cache_get(num):
    """(elon, models_by_id) — avval xotiradan; yo'q bo'lsa Sheets'dan olib xotiraga qo'shadi."""
    c = _ELON_CACHE
    # Hali umuman yuklanmagan (ishga tushganda Sheets javob bermagan) — bir urinish,
    # lekin ketma-ket emas: 60 s da bir marta
    if not c['time'] and time.time() - c['last_try'] > 60:
        elon_cache_load()
    with _elon_cache_lock:
        e = c['by_num'].get(str(num))
        models = c['models']
    if e is not None and models:
        return e, models
    elon, md = fetch_elon_by_num(num)          # sekin yo'l — faqat xotirada yo'q bo'lsa
    if elon:
        with _elon_cache_lock:
            c['by_num'][str(num)] = elon
            if md and not c['models']:
                c['models'] = dict(md)
    return elon, (models or md or {})


def elon_cache_put(elon):
    """Sayt (admin) saqlagan e'lon — xotiradagi nusxa almashtiriladi.
    BUGUN148: sayt `rasm_file_id` ni olmaydi (Apps Script faqat botga beradi) — eskisi saqlanadi (bekorga qayta yozmaslik)."""
    with _elon_cache_lock:
        eski = _ELON_CACHE['by_num'].get(str(elon['num']))
        if eski and eski.get('rasm_file_id') and not elon.get('rasm_file_id'):
            elon['rasm_file_id'] = eski['rasm_file_id']
        if eski:                                          # BUGUN251: sayt xabarida guruh / sotilgan yo'q — eskisidan
            for k in ('guruh', 'sotilgan'):
                if k not in elon and eski.get(k) not in (None, ''):
                    elon[k] = eski[k]
        _ELON_CACHE['by_num'][str(elon['num'])] = elon


async def elon_cache_loop():
    """Kuniga bir marta ehtiyot uchun qayta yuklash (sayt xabari yetib kelmagan bo'lsa)."""
    while True:
        await asyncio.sleep(ELON_CACHE_MAX_AGE)
        try:
            await blok(elon_cache_load)
        except Exception as e:
            logger.error(f'elon_cache_loop: {e}')



# ── BUGUN244 (2026-10-17): «🤖 AI yordamchi» — saytdagi AI yordamchi hisoboti, guruhning o'z mavzusiga ──
# Toshkent vaqti bilan 05, 10, 15, 20, 01 da: «🤖 So'nggi 5 soat (10:00–15:00): 7 savol · 4 mijoz · AI 6 · skript 1 · adminga 1 · …».
# Sonlarni sayt hisoblaydi (netlify/functions/yordamchi.js, GET ?hisobot=) — botga faqat sonlar keladi (ism, username, tgId, telefon YO'Q).
# NEGA qat'iy soatlar («ishga tushgandan 5 soat» emas): bot qayta ishga tushganda hisob soati surilmaydi, odam qachon kelishini biladi.
# Takrorsiz: har oynaning belgisi (2026-10-17T15) saytda saqlanadi — bot qayta ishga tushsa ham shu oyna ikkinchi marta yuborilmaydi.
# Bot uxlab, bir necha oynani o'tkazib yuborsa — uyg'onganda faqat OXIRGI oyna bir marta yuboriladi.
# Env (Render): YORDAMCHI_JURNAL_KALIT — Netlify'dagi bilan bir xil · YORDAMCHI_URL (ixtiyoriy). Kalit yoki mavzu yo'q — jim (bitta log).
YORDAMCHI_URL = os.environ.get('YORDAMCHI_URL', '') or SAYT_URL.rstrip('/') + '/.netlify/functions/yordamchi'
YORDAMCHI_JURNAL_KALIT = os.environ.get('YORDAMCHI_JURNAL_KALIT', '')
AI_HISOBOT_SOATLAR = (1, 5, 10, 15, 20)   # Toshkent
AI_HISOBOT_QAYTA = 600                    # sayt / Telegram javob bermasa — 10 daqiqadan keyin yana
AI_HISOBOT_KUTISH_MAX = 1800              # uzoq uxlamaydi: soat surilsa ham 30 daqiqada o'zini tutadi
_AI_HISOBOT = {'oxirgi': None, 'matn': None, 'matn_belgi': None, 'urinish': 0, 'jim': None}


def ai_hisobot_oyna(hozir):
    """hozir (epoch s) → (oyna oxiri, oyna boshi, belgi, keyingi oyna oxiri) — epoch s; belgi Toshkent soati bilan: 2026-10-17T15."""
    from datetime import datetime, timezone, timedelta
    tz = timezone(timedelta(hours=5))
    kun = datetime.fromtimestamp(hozir, tz).replace(hour=0, minute=0, second=0, microsecond=0)
    nuqtalar = [(kun + timedelta(days=d, hours=h)) for d in (-1, 0, 1) for h in AI_HISOBOT_SOATLAR]
    i = max(n for n, t in enumerate(nuqtalar) if t.timestamp() <= hozir)
    oxiri, boshi, keyingi = nuqtalar[i], nuqtalar[i - 1], nuqtalar[i + 1]
    return int(oxiri.timestamp()), int(boshi.timestamp()), oxiri.strftime('%Y-%m-%dT%H'), int(keyingi.timestamp())


def ai_hisobot_ol(oxiri, boshi, belgi):
    """Saytdan hisobot: dict · {'rad': True} (403 — kalit mos emas) · None (tarmoq / sayt xatosi — keyinroq yana).
    Logda kalit YO'Q (u faqat sarlavhada; xato matni o'rniga — xato turi)."""
    try:
        r = req.get(YORDAMCHI_URL, params={'hisobot': (oxiri - boshi) // 3600, 'gacha': oxiri * 1000, 'belgi': belgi},
                    headers={'x-jurnal-kalit': YORDAMCHI_JURNAL_KALIT}, timeout=20)
    except Exception as e:
        logger.error(f'ai_hisobot: sayt javob bermadi ({type(e).__name__})')
        return None
    if r.status_code == 403:
        logger.error("ai_hisobot: sayt 403 — Render va Netlify'dagi YORDAMCHI_JURNAL_KALIT bir xil emas")
        return {'rad': True}
    try:
        d = r.json() if r.status_code == 200 else None
    except Exception:
        d = None
    if not isinstance(d, dict) or not d.get('ok'):
        logger.error(f"ai_hisobot: sayt javobi noto'g'ri (HTTP {r.status_code})")
        return None
    return d


def ai_hisobot_matn(d, oxiri, boshi):
    """Sayt sonlaridan bitta qator. 0 savol — «0 savol» (hisobot baribir keladi: bot ishlayotgani ko'rinsin)."""
    from datetime import datetime, timezone, timedelta
    tz = timezone(timedelta(hours=5))
    vaqt = f"{datetime.fromtimestamp(boshi, tz):%H:%M}–{datetime.fromtimestamp(oxiri, tz):%H:%M}"

    def son(k):
        try:
            return int(d.get(k) or 0)
        except (TypeError, ValueError):
            return 0
    qism = [f"{son('savol')} savol"]
    if son('savol'):
        qism += [f"{son('mijoz')} mijoz", f"AI {son('ai')}", f"skript {son('skript')}", f"adminga {son('adminga')}"]
        top = [html_escape(str(t.get('matn', ''))[:30]) for t in (d.get('top') or [])[:5] if isinstance(t, dict) and t.get('matn')]
        if top:
            qism.append("ko'p so'ralgan: " + ', '.join(top))
    matn = f"🤖 So'nggi {(oxiri - boshi) // 3600} soat ({vaqt}): " + ' · '.join(qism)
    sabab = d.get('xatoSabab')
    if son('xato') and isinstance(sabab, dict) and sabab:
        matn += f"\n⚠️ AI ishlamadi — {son('xato')} (" + ', '.join(
            f"{html_escape(str(k)[:20])} {int(v) if str(v).isdigit() else 0}" for k, v in list(sabab.items())[:5]) + ')'
    return matn


def ai_hisobot_qadam(hozir):
    """Bitta qadam (ai_hisobot_loop chaqiradi, sinov ham): kerak bo'lsa hisobotni oladi va mavzuga yuboradi.
    Qaytaradi — keyingi qadamgacha necha soniya kutish."""
    s = _AI_HISOBOT
    oxiri, boshi, belgi, keyingi = ai_hisobot_oyna(hozir)
    kut = max(1, min(keyingi - hozir, AI_HISOBOT_KUTISH_MAX))
    if s['oxirgi'] == belgi:
        return kut
    if not (GURUH.get('id') and GURUH.get('ai')) or not YORDAMCHI_JURNAL_KALIT:
        if s['jim'] != belgi:   # har oynada bitta qator; oyna «bajarildi» deb belgilanmaydi — /guruh dan keyin shu oyna ham keladi
            s['jim'] = belgi
            logger.info('ai_hisobot: jim — ' + ("«🤖 AI yordamchi» mavzusi yo'q (/guruh)" if not GURUH.get('ai')
                                                else "YORDAMCHI_JURNAL_KALIT yo'q"))
        return kut
    if s['matn_belgi'] != belgi:
        d = ai_hisobot_ol(oxiri, boshi, belgi)
        if d is None:
            return min(kut, AI_HISOBOT_QAYTA)
        if d.get('rad') or d.get('takror'):   # kalit mos emas (log yozildi) · shu oyna allaqachon yuborilgan
            s['oxirgi'] = belgi
            return kut
        s['matn'], s['matn_belgi'], s['urinish'] = ai_hisobot_matn(d, oxiri, boshi), belgi, 0
    if send_msg(Joy(GURUH['id'], GURUH['ai']), s['matn']):
        s['oxirgi'], s['matn'], s['matn_belgi'] = belgi, None, None
        return kut
    s['urinish'] += 1
    if s['urinish'] >= 3:
        logger.error(f'ai_hisobot: Telegram 3 marta qabul qilmadi — {belgi} oynasi tashlab ketildi')
        s['oxirgi'], s['matn'], s['matn_belgi'] = belgi, None, None
        return kut
    return min(kut, AI_HISOBOT_QAYTA)


async def ai_hisobot_loop():
    """Fonda: ai_hisobot_qadam — alohida ipda (sayt / Telegram so'rovi webhook'ni to'xtatmaydi). Xato — bot yiqilmaydi."""
    await asyncio.sleep(60)   # ishga tushish yuki (webhook, e'lon xotirasi) o'tsin
    while True:
        try:
            kut = await blok(ai_hisobot_qadam, time.time())
        except Exception as e:
            logger.error(f'ai_hisobot: {type(e).__name__}')
            kut = AI_HISOBOT_QAYTA
        await asyncio.sleep(kut)


def get_stat(days=1):
    """F1: Apps Script'dan do'kon hisobotini oladi.

    Hisob SHEETS TOMONIDA qilinadi (AppScript.gs: getStat) — Korishlar varag'ida
    minglab qator bo'lishi mumkin, ularni Render'ga tashish bekorga.
    Savdo ma'lumoti bo'lgani uchun so'rov API_KEY bilan yuboriladi.
    """
    if not SHEET_URL:
        return None
    if not API_KEY:
        return {'ok': False, 'msg': 'key_yoq'}
    try:
        url = f"{SHEET_URL}?action=stat&days={int(days)}&key={urllib.parse.quote(API_KEY)}"
        r = req.get(url, timeout=25)
        return r.json()
    except Exception as e:
        logger.error(f'get_stat: {e}')
        return None


def get_haftalik():
    """BUGUN139: haftalik hisobot matni — Apps Script quradi (AppScript.gs: getHaftalikMatn); trigger ham aynan shuni yuboradi."""
    if not SHEET_URL:
        return None
    if not API_KEY:
        return {'ok': False, 'msg': 'key_yoq'}
    try:
        r = req.get(f"{SHEET_URL}?action=haftalik&key={urllib.parse.quote(API_KEY)}", timeout=40)
        return r.json()
    except Exception as e:
        logger.error(f'get_haftalik: {e}')
        return None


def build_stat_text(s):
    """Hisobotni admin o'qiydigan xabarga aylantiradi (HTML)."""
    kun = s.get('days', 1)
    davr = 'Oxirgi 24 soat' if kun == 1 else f'Oxirgi {kun} kun'
    q = []
    q.append(f"📊 <b>{davr}</b>")
    q.append('')
    q.append(f"👥 Yangi mijoz: <b>{s.get('yangiMijoz', 0)}</b>")
    q.append(f"🚪 Saytga kirish: <b>{s.get('kirish', 0)}</b>  (turli odam: {s.get('unikalMijoz', 0)})")
    q.append(f"👁 E'lon ochilgan: <b>{s.get('korish', 0)}</b>")
    q.append(f"🛒 Savatga qo'shilgan: <b>{s.get('savat', 0)}</b>")
    q.append(f"💬 Aloqa bosilgan: <b>{s.get('aloqa', 0)}</b>")
    q.append(f"🔗 Ulashilgan: <b>{s.get('ulashish', 0)}</b>")

    top = s.get('topElon') or []
    if top:
        q.append('')
        q.append('🔥 <b>Eng ko\'p ochilgan</b>')
        for it in top:
            q.append(f"   {html_escape(it.get('nom', ''))} — {it.get('soni', 0)}")

    qid = s.get('topQidiruv') or []
    if qid:
        q.append('')
        q.append('🔍 <b>Eng ko\'p qidirilgan</b>')
        for it in qid:
            q.append(f"   {html_escape(it.get('nom', ''))} — {it.get('soni', 0)}")

    q.append('')
    q.append('📦 <b>Hozirgi holat</b>')
    q.append(f"   Sotuvda: <b>{s.get('faolElon', 0)}</b>   ·   Sotilgan: {s.get('sotilgan', 0)}")
    if s.get('chala', 0):
        q.append(f"   To'ldirilmagan (chala): <b>{s.get('chala', 0)}</b>")
    q.append(f"   Davrda qo'shilgan: {s.get('yangiElon', 0)}")
    q.append(f"   Jami mijoz: {s.get('jamiMijoz', 0)}")
    return '\n'.join(q)


async def handle_stat(chat_id, text):
    """/stat  yoki  /stat 7 — do'kon hisoboti (faqat admin).

    🔴 Fonda bajariladi (QOIDALAR T1): Sheets hisobi bir necha soniya olishi
    mumkin, webhook esa Telegram'ga DARROV 200 qaytarishi shart. Aks holda
    Telegram buyruqni qayta yuboradi va hisobot ikki marta keladi.
    """
    parts = text.split()
    if len(parts) > 1 and parts[1].lower() in ('hafta', 'haftalik'):   # BUGUN139: /stat hafta — dushanbadagi hisobotning o'zi
        h = await blok(get_haftalik)
        if h and h.get('ok') and h.get('matn'):
            await blok(send_msg, chat_id, html_escape(h['matn']))
        else:
            await blok(send_msg, chat_id, "❌ Haftalik hisobotni olib bo'lmadi (Apps Script yangilanganmi? API_KEY bir xilmi?).")
        return
    try:
        days = int(parts[1]) if len(parts) > 1 else 1
    except ValueError:
        days = 1
    if days < 1:
        days = 1

    s = await blok(get_stat, days)
    if not s:
        await blok(send_msg, chat_id, "❌ Sheets'dan hisobot olib bo'lmadi. SHEET_URL'ni tekshiring.")
        return
    if not s.get('ok'):
        if s.get('msg') == 'key_yoq':
            await blok(send_msg, chat_id,
                       "❌ API_KEY qo'yilmagan. Render → Environment → API_KEY, "
                       "va Apps Script → Project Settings → Script Properties → API_KEY. "
                       "Ikkalasi BIR XIL bo'lishi kerak.")
        else:
            await blok(send_msg, chat_id,
                       "❌ Apps Script kalitni qabul qilmadi. Render'dagi API_KEY bilan "
                       "Script Properties'dagi API_KEY bir xilmi?")
        return
    await blok(send_msg, chat_id, build_stat_text(s))


# ══════════════════════════════════════════════════════════════════════
#  G12 — BREND va MOS QURILMA (sayt: 02-yordamchi.js bilan bir xil qoida)
#  Modellar varag'ida `brand` va `mos` ustunlari. `mos` — vergul bilan kodlar:
#  p10 (model) · p10s (seriya) · phone (bo'lim, kelajakdagilar ham). Sayt va bot
#  bir xil o'qishi shart — aks holda saytda «mos», postda «mos emas» chiqadi.
# ══════════════════════════════════════════════════════════════════════
MOS_TYPES = ('phone', 'accessory', 'case', 'part', 'camera')


def _type_norm(t):
    t = str(t or '').strip().lower()
    if t in ('smartfon', 'phone', 'telefon'):
        return 'phone'
    if t in ('camera', 'kamera'):
        return 'camera'
    if t in ('aksessuar', 'accessory', 'charger', 'anker', 'google'):
        return 'accessory'
    if t in ('gilof', "g'ilof", 'case', 'chexol', 'чехол'):
        return 'case'
    if t in ('zapchast', 'part', 'batareyka', 'battery', 'запчасть'):
        return 'part'
    return ''


def ser_type(ser):
    """Seriya turi — G12 daraxt: avval `turkum` (Turkumlar varag'i → type), bo'lmasa Sheets `type`
    ustuni (sayt serType ning qisqasi)."""
    tk = str((ser or {}).get('turkum', '') or '').strip().lower()
    if tk:
        for t in _ELON_CACHE.get('turkumlar') or []:
            if str(t.get('key', '')).strip().lower() == tk:
                tt = _type_norm(t.get('type'))
                if tt:
                    return tt
                break
    t = str((ser or {}).get('type', '') or '').strip().lower()
    if t in ('smartfon', 'phone', 'telefon'):
        return 'phone'
    if t in ('aksessuar', 'accessory', 'charger', 'anker', 'google'):
        return 'accessory'
    if t in ('gilof', "g'ilof", 'case', 'chexol', 'чехол'):
        return 'case'
    if t in ('zapchast', 'part', 'batareyka', 'battery', 'запчасть'):
        return 'part'
    if t in ('camera', 'kamera'):
        return 'camera'
    return 'phone'


def parse_mos(v):
    """`mos` katagi → kodlar ro'yxati (vergul/nuqtali vergul yoki JSON)."""
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    s = str(v if v is not None else '').strip()
    if not s:
        return []
    if s.startswith('['):
        try:
            a = json.loads(s)
            if isinstance(a, list):
                return [str(x).strip() for x in a if str(x).strip()]
        except Exception:
            pass
    return [x.strip() for x in re.split(r'[,;]+', s) if x.strip()]


def _mos_kind(k, models_by_id, series):
    if k.lower() in MOS_TYPES:
        return 'type'
    if any(str(x.get('key')) == k for x in series):
        return 'series'
    if k in models_by_id:
        return 'model'
    return '?'


def mos_expand(keys, models_by_id, series=None):
    """Kodlar → mos model id'lari to'plami (sayt mosExpand bilan bir xil)."""
    series = _ELON_CACHE['series'] if series is None else series
    out = set()
    for k in parse_mos(keys):
        kind = _mos_kind(k, models_by_id, series)
        if kind == 'type':
            for mid, m in models_by_id.items():
                ser = next((x for x in series if str(x.get('key')) == str(m.get('series'))), None)
                if ser and ser_type(ser) == k.lower():
                    out.add(str(mid))
        elif kind == 'series':
            for mid, m in models_by_id.items():
                if str(m.get('series')) == k:
                    out.add(str(mid))
        elif kind == 'model':
            out.add(k)
    return out


def _mos_short_names(names):
    """«Google Pixel 10», «Google Pixel 10 Pro» → «Pixel 10 / 10 Pro» (sayt _mosShortNames)."""
    words = [str(n or '').split() for n in names]
    words = [w for w in words if w]
    if not words:
        return ''
    if len(words) == 1:
        w = words[0]
        return ' '.join(w[1:] if len(w) > 2 else w)
    common = 0
    while all(len(w) > common + 1 and w[common].lower() == words[0][common].lower() for w in words):
        common += 1
    first = ' '.join(words[0][1:] if common > 1 else words[0])
    rest = [' '.join(w[common:]) for w in words[1:]]
    return ' / '.join([first] + [r for r in rest if r])


def mos_label(keys, models_by_id, series=None, lang='uz'):
    """Odam o'qiydigan matn: «Barcha telefonlar», «Pixel 9 Seriyasi», «Pixel 10 / 10 Pro»."""
    series = _ELON_CACHE['series'] if series is None else series
    TYPE_LBL = {
        'phone': ('Barcha telefonlar', 'Все телефоны'),
        'camera': ('Barcha kameralar', 'Все камеры'),
        'accessory': ('Barcha aksessuarlar', 'Все аксессуары'),
        'case': ("Barcha g'iloflar", 'Все чехлы'),
        'part': ('Barcha ehtiyot qismlar', 'Все запчасти'),   # S100: «Zapchastlar» → «Ehtiyot qismlar»
    }
    parts, model_names, ser_labels = [], [], []
    for k in parse_mos(keys):
        kind = _mos_kind(k, models_by_id, series)
        if kind == 'type':
            parts.append(TYPE_LBL[k.lower()][0 if lang == 'uz' else 1])
        elif kind == 'series':
            ser = next(x for x in series if str(x.get('key')) == k)
            ser_labels.append(str((ser.get('labelUz') if lang == 'uz' else (ser.get('labelRu') or ser.get('labelUz'))) or k))
        elif kind == 'model':
            m = models_by_id[k]
            model_names.append(str((m.get('nameUz') if lang == 'uz' else (m.get('nameRu') or m.get('nameUz'))) or k))
    if ser_labels:
        parts.append(_mos_series_range(ser_labels, lang))
    if model_names:
        parts.append(_mos_short_names(model_names))
    return ', '.join(parts)


def _mos_series_range(labels, lang='uz'):
    """«Pixel 6 Seriyasi … Pixel 9 Seriyasi» → «Pixel 6–9 seriyalari» (ketma-ket), aks holda
    «Pixel 6, 7, 9 seriyalari». Raqam yoki umumiy nom topilmasa — oddiy ro'yxat. Sayt _mosSeriesRange bilan bir xil."""
    if len(labels) == 1:
        return labels[0]
    parsed = []
    for lbl in labels:
        m = re.match(r'^\s*(?:seriya|серия|series)?\s*(.*?)\s*(\d+)\s*(?:seriyasi|seriya|серия|series)?\s*$', str(lbl), re.I)
        parsed.append((m.group(1).strip(), int(m.group(2))) if m else None)
    if any(p is None for p in parsed) or len({p[0].lower() for p in parsed}) != 1:
        return ', '.join(labels)
    nums = sorted({p[1] for p in parsed})
    consecutive = all(i == 0 or n == nums[i - 1] + 1 for i, n in enumerate(nums))
    raqam = f'{nums[0]}–{nums[-1]}' if (consecutive and len(nums) > 2) else ', '.join(str(n) for n in nums)
    pre = parsed[0][0]
    return f'{pre} {raqam} seriyalari' if lang == 'uz' else f'{pre} {raqam} серии'


def brendsizmi(b):
    """«NoName» brendi nomga qo'shilmaydi (sayt brendsizmi)."""
    return str(b or '').strip().lower() in ('noname', 'no name', 'no-name', 'brendsiz', 'без бренда', '-')


def model_brand(model):
    """G12 daraxt: brend modelda bo'lmasa — lineykasidan (Seriyalar `brand`)."""
    b = str((model or {}).get('brand') or '').strip()
    if b or not model:
        return b
    for s in _ELON_CACHE.get('series') or []:
        if str(s.get('key', '')) == str(model.get('series', '')):
            return str(s.get('brand') or '').strip()
    return ''


def model_display_name(model, lang='uz'):
    """Model nomi — Sheets'da qanday yozilgan bo'lsa SHUNDAY (BUGUN17 §1, A24=c; sayt modelDisplayName).
    NEGA: brend o'zi qo'shilganda «Аккумулятор для Google Pixel 8a» kabi nomlar buzilardi —
    endi to'liq nom qo'lda yoziladi. Brend (model_brand) faqat filtr/qidiruv uchun."""
    if not model:
        return ''
    return str((model.get('nameUz') if lang == 'uz' else (model.get('nameRu') or model.get('nameUz'))) or model.get('name') or '').strip()


def elon_nomi(elon, model, lang='uz'):
    """G12 (2026-09-15): e'lonning O'Z nomi (Elonlar nameUz/nameRu) bo'lsa shu — admin
    «Pixel 8 (GrapheneOS)» deb o'zgartira oladi; bo'sh bo'lsa model nomi. Brend QO'SHILMAYDI
    (BUGUN17 §1) — nom qanday yozilsa shunday. Sayt: elonNomi."""
    e = elon or {}
    own = str((e.get('nameUz') if lang == 'uz' else (e.get('nameRu') or e.get('nameUz'))) or e.get('name') or '').strip()
    return own or model_display_name(model, lang)


def toliq_nommi(elon):
    """4805: e'lon nomi to'liqmi (Elonlar `toliqNom` = 1) — sayt bir marta yasab saqlagan (shablon + xotira + rang), Owner
    o'zgartirgan bo'lishi mumkin; bo'lsa sarlavhaga xotira / rang qo'shilmaydi. Sayt: toliqNommi."""
    e = elon or {}
    return str(e.get('toliqNom', '') or '').strip() in ('1', '1.0') and bool(str(e.get('nameUz') or e.get('name') or '').strip())


def _model_shakllar(nom):
    """«Google Pixel 7» → ['google pixel 7', 'pixel 7']: nom e'londa brend bilan ham, brendsiz ham yozilishi mumkin."""
    w = str(nom or '').lower().split()
    return [' '.join(x) for x in ([w, w[1:]] if len(w) > 2 else [w]) if x]


def _nom_qismlari(nom):
    """«Pixel 10 / 10 Pro uchun» → ['pixel 10', 'pixel 10 pro uchun']: «/» yoki verguldan keyingi qisqa yozuvga nom boshi qo'shiladi."""
    qismlar = []
    for q in re.split(r'[/,]', ' '.join(str(nom or '').lower().split())):
        q = q.strip()
        bosh = re.findall(r'([^\W\d]+) \d', qismlar[-1]) if qismlar and q[:1].isdigit() else []
        qismlar.append(f'{bosh[-1]} {q}' if bosh else q)
    return qismlar


def _soz_re(s):
    return r'(?<!\w)' + re.escape(s) + r'(?!\w)'


def mos_nomda(nom, keys, models_by_id, lang='uz'):
    """3297 (Owner): hamma mos model e'lon nomida bormi — bor bo'lsa «Mos:» qatori ortiqcha.
    Faqat aniq model: seriya / tur nomda deb hisoblanmaydi. «Pixel 7» nomi «Pixel 7 Pro» ni o'z ichiga olmaydi —
    shu turdagi uzunroq model nomi avval olib tashlanadi. Sayt mosNomda bilan bir xil."""
    series = _ELON_CACHE['series']
    kodlar = parse_mos(keys)
    if not kodlar or any(_mos_kind(k, models_by_id, series) != 'model' for k in kodlar):
        return False

    def tur(m):
        return ser_type(next((x for x in series if str(x.get('key')) == str(m.get('series'))), None))

    for k in kodlar:
        shakl = _model_shakllar(model_display_name(models_by_id[k], lang))
        uzun = {u for m in models_by_id.values() if tur(m) == tur(models_by_id[k])
                for u in _model_shakllar(model_display_name(m, lang)) if any(u.startswith(s + ' ') for s in shakl)}
        uzun = sorted(uzun, key=len, reverse=True)
        for qism in _nom_qismlari(nom):
            for u in uzun:
                qism = re.sub(_soz_re(u), ' ', qism)
            if any(re.search(_soz_re(s), qism) for s in shakl):
                break
        else:
            return False
    return True


def mos_line(model, models_by_id, lang='uz', nom=''):
    """«Mos: …» qatori — faqat modelda `mos` bo'lsa (aksessuar/g'ilof/zapchast). nom — e'londa ko'rinadigan nom:
    hamma mos model unda bor bo'lsa — bo'sh (3297)."""
    if not model or not parse_mos(model.get('mos')) or mos_nomda(nom, model.get('mos'), models_by_id, lang):
        return ''
    return ('Mos: ' if lang == 'uz' else 'Подходит: ') + mos_label(model.get('mos'), models_by_id, None, lang)


def izoh_matni(item, lang='uz'):
    """G12 K2: e'lon izohi («ekran singan», «MagSafe, stand») — ru bo'sh bo'lsa uz (sayt elonIzoh bilan bir xil)."""
    uz = str((item or {}).get('izoh') or '').strip()
    ru = str((item or {}).get('izohRu') or '').strip()
    return ru if (lang == 'ru' and ru) else uz


def build_elon(item, models_by_id):
    """Bitta elon uchun (matn, entities) qaytaradi. entities premium emoji uchun."""
    num = int(float(item.get('num', 0) or 0))
    name_uz = item.get('nameUz', '') or item.get('name', '')
    price = str(item.get('price', '')).replace('.0', '')
    old = str(item.get('oldPrice', '')).replace('.0', '')
    cond = item.get('condition', 'new')
    cycle = str(item.get('cycle', '') or '').replace('.0', '')
    color_uz = item.get('color', '')
    spec_id = item.get('specId', '')

    model = models_by_id.get(spec_id, {})
    spec_uz = model.get('specUz', '') or ''
    spec_ru = model.get('specRu', '') or ''
    # BUGUN17 §1: nom yozilganidek — brend oldiga QO'SHILMAYDI (e'lonning o'z nomi, bo'sh bo'lsa model nomi)
    name_uz = elon_nomi(item, model, 'uz')
    mos_txt = mos_line(model, models_by_id, 'uz', name_uz)
    izoh_txt = izoh_matni(item, 'uz')   # G12 K2

    cond_uz, cond_ru, cond_emoji = holati_matni(cond, cycle)

    # (g_base/k_base/m_base o'zgaruvchilari olib tashlandi — add_prem() emoji'ni
    #  PREMIUM dan o'zi oladi, ular hech qayerda ishlatilmasdi)

    # Matnni qism-qism yig'amiz, premium pozitsiyalarini belgilaymiz
    parts = []
    prem = []  # (custom_emoji_id, char_offset, base_emoji)
    quote = None  # (start_offset, length) - texnik xar. uchun blockquote
    fmt = []  # (type, start_offset, length) - bold/strikethrough

    def add(s):
        parts.append(s)

    def add_prem(key):
        base, eid = PREMIUM[key]
        prem.append((eid, _utf16len(''.join(parts)), base))
        parts.append(base)

    def add_fmt(s, ftype):
        start = _utf16len(''.join(parts))
        parts.append(s)
        fmt.append((ftype, start, _utf16len(s)))

    color_clean = clean_color(color_uz)

    # ── Sarlavha: G logo + BOLD nom (xotira, xususiyat) + rang ──
    # BUGUN260-7: qavs ichi bo'sh bo'lsa — qavs yo'q (ilgari «Nom ()» chiqardi)
    # 3422: telefon — G logo; boshqasi — o'z turi emojisi (⌨️, 🎧, 🔌 …)
    tur, tur_emoji, tur_teg = tur_belgisi(item, models_by_id)
    if tur == 'phone':
        add_prem('google')
    else:
        add(tur_emoji)
    add(" ")
    qavs = elon_qavs(item)
    # 4805: to'liq nom (toliqNom = 1) — saytdagi bilan bir xil, xotira / rang qo'shilmaydi
    tn = toliq_nommi(item)
    title = name_uz if tn else name_uz + (f" ({qavs})" if qavs else '')
    add_fmt(title, 'bold')
    if color_clean and not tn:
        add(f" {color_clean}")
    add("\n")
    add(f"#{tur_teg} #{num}\n")   # 3184.5: tur bo'yicha (ilgari hammasi #phone); 3422: aksessuar — o'z turi
    if mos_txt:
        add(f"🔗 {mos_txt}\n")
    add("\n")

    # ── Texnik xarakteristika (collapsed blockquote) ──
    q_start = _utf16len(''.join(parts))
    add("Texnik xarakteristika/Технические характеристики:\n")
    if spec_uz:
        add(spec_uz + "\n\n")
    if spec_ru:
        add(spec_ru)
    q_end = _utf16len(''.join(parts))
    quote = (q_start, q_end - q_start)
    add("\n\n")

    # 3422: izoh — xarakteristika ostida, alohida yig'ilgan blok (nom tagida emas, xarakteristikaga aralashmaydi)
    izoh_q = None
    if izoh_txt:
        izoh_ru = izoh_matni(item, 'ru')
        i_start = _utf16len(''.join(parts))
        add("📝 Izoh / Примечание:\n" + izoh_txt + (f"\n\n{izoh_ru}" if izoh_ru and izoh_ru != izoh_txt else ''))
        izoh_q = (i_start, _utf16len(''.join(parts)) - i_start)
        add("\n\n")

    # ── Holati ──
    add(f"{cond_emoji} • Holati: {cond_uz}\n")
    add(f"{cond_emoji} • Состояние: {cond_ru}\n\n")

    # ── Narx: eski (strikethrough) + yangi (bold), yoki SOTILDI ──
    # B5: sotilganini `status` ustuni aytadi. Sayt endi narxni 0 QILMAYDI —
    # sotilgan e'londa ham asl narx turadi, shuning uchun uni chizib ko'rsatamiz.
    sold = is_sold(item)
    tugadi = tugadi_matni(item)   # 3421: active + soni 0 — ham «QOLMADI»

    add_prem('money'); add(" Цена/Narxi: ")
    if tugadi:
        # ~~400$~~ ❗️SOTILDI❗️
        narx = price if price and price != '0' else old
        if narx:
            add_fmt(f"{narx}$", 'strikethrough')
            add(" ")
        add_fmt(f"❗️{tugadi}❗️", 'bold')   # 3421: ko'p donali tugasa — QOLMADI, donalik — SOTILDI   # B13: ko'p donali tugasa
        add("\n\n")
    elif old and old != price:
        add_fmt(f"{old}$", 'strikethrough')
        add(" ")
        add_fmt(f"{price}$", 'bold')
        add("\n\n")
    else:
        add_fmt(f"{price}$", 'bold')
        add("\n\n")

    # ── Kontaktlar (ALOQA, 2026-10-07: raqam, admin; kanal — e'lonning yo'nalishidan) ──
    add(f"📩 @{ADMIN_USERNAME}\n")
    add(f"📞 {ALOQA_TEL}\n\n")
    add_prem('k'); add(f" @{YON_KANAL[post_yonalish(item, models_by_id)][1]} (Kanal/Канал)\n")
    add_prem('k'); add(f" @{BOT_USERNAME}")

    text = ''.join(parts)
    entities = [{
        'type': 'custom_emoji',
        'offset': off,
        'length': _utf16len(base),
        'custom_emoji_id': eid,
    } for (eid, off, base) in prem]
    # Bold / strikethrough
    for ftype, off, length in fmt:
        entities.append({'type': ftype, 'offset': off, 'length': length})
    # Collapsed blockquote (yopilgan quote)
    for q in (quote, izoh_q):   # 3422: izoh ham — o'z yig'ilgan bloki
        if q and q[1] > 0:
            entities.append({
                'type': 'expandable_blockquote',
                'offset': q[0],
                'length': q[1],
            })
    return num, text, entities


def _utf16len(s):
    """Telegram entities UTF-16 birlikda hisoblaydi."""
    return len(s.encode('utf-16-le')) // 2


# ══════════════════════════════════════════════════════════════════════════
#  G11.0 — RICH MESSAGE SINOVI (/richtest <num>, faqat admin)
#
#  Bot API 10.1 (2026-iyun) — sendRichMessage: BITTA xabarda sarlavha, rasmlar
#  (<tg-collage> = to'r, hammasi ko'rinadi; <tg-slideshow> = varaqlanadigan),
#  yopiladigan <details> blok, <tg-emoji> (premium emoji), <tg-button> tugma.
#  Keyin editMessageText(rich_message=...) bilan TAHRIRLANADI — narx o'zgarsa
#  post o'zgaradi, sotilsa «Sotildi» bo'ladi (KANAL_REJA.md G11.2).
#
#  Asosiy savol: KANALDA premium emoji chiqadimi? Oddiy xabarda faqat Fragment
#  username bilan chiqadi (Bot API «Formatting options»). Rich bo'limida bu
#  cheklov YOZILMAGAN — faqat jonli sinov aytadi. Shu sabab bu buyruq e'lonni
#  2 ko'rinishda (collage, slideshow) admin lichkasiga VA test kanaliga yuboradi.
# ══════════════════════════════════════════════════════════════════════════

def _images_xom(elon):
    """E'lon rasmlari xom holda (belgi qismi bilan) — Sheets'da JSON matn, xotirada ro'yxat bo'lishi mumkin."""
    images = (elon or {}).get('images')
    if isinstance(images, str):
        try:
            images = json.loads(images)
        except Exception:
            images = [images] if images else []
    if not isinstance(images, list):
        images = []
    return [str(u).strip() for u in images if str(u or '').strip()]


_BELGI_RE = re.compile(r'#nb=([^#]*)$')


def belgi_ajrat(url):
    """«…jpg#nb=12.5,50» → ('…jpg', (0.125, 0.5)); «#nb=0» → ('…jpg', 'yoq'); belgisiz / buzuq → ('…jpg', None).
    Joy — logo MARKAZI, rasm eni / bo'yiga nisbatan 0–1 (sayt 09-admin.js belgiQosh bilan bir xil)."""
    url = str(url or '').strip()
    m = _BELGI_RE.search(url)
    if not m:
        return url, None
    toza, v = url[:m.start()], m.group(1).strip()
    if v == '0':
        return toza, 'yoq'
    try:
        x, y = (float(s) for s in v.split(','))
    except Exception:
        return toza, None
    if not (0 <= x <= 100 and 0 <= y <= 100):
        return toza, None
    return toza, (x / 100, y / 100)


def images_of(elon):
    """E'lon rasmlari — TOZA manzillar (suv belgisi joyi kesilgan). Hamma joy shuni ishlatadi."""
    return [belgi_ajrat(u)[0] for u in _images_xom(elon)]


def rasm_joylari(elon):
    """[(toza manzil, joy)] — joy: None (sukut, chap o'rta) / 'yoq' (belgisiz) / (x, y)."""
    return [belgi_ajrat(u) for u in _images_xom(elon)]


def belgili(url, joy=None, tr=SUV_BELGI_TR):
    """Rasm manzili + suv belgisi (ImageKit layer). ImageKit bo'lmagan, allaqachon `tr=` li yoki belgisiz rasm — faqat
    o'lcham (tr). Layer resize'dan KEYIN zanjir (`:`) bilan — vergul bilan qo'shilsa ImageKit 400 qaytaradi (sinaldi);
    `t-false` — logo chetlari kesilmasin (sukutda ImageKit bir xil rangli chetni kesib, doirani «zoom» qilib yuboradi)."""
    url = belgi_ajrat(url)[0]
    if not SUV_BELGI or joy == 'yoq' or 'ik.imagekit.io' not in url or 'tr=' in url:
        return _ik_olcham(url, tr) if tr else url
    x, y = joy if isinstance(joy, tuple) else (SUV_BELGI_CHET + SUV_BELGI_OLCHAM / 2, 0.5)
    layer = (f"l-image,i-{SUV_BELGI_RASM.replace('/', '@@')},t-false,w-bw_mul_{SUV_BELGI_OLCHAM:g},r-max,"
             f"o-{SUV_BELGI_SHAFFOF},lxc-bw_mul_{x:.3f},lyc-bh_mul_{y:.3f},l-end")
    return url + ('&' if '?' in url else '?') + 'tr=' + (f'{tr}:' if tr else '') + layer


def _rich_emoji(key):
    base, eid = PREMIUM[key]
    return f'<tg-emoji emoji-id="{eid}">{base}</tg-emoji>'


def _rich_table(*spec_texts):
    """'• Ekran: 6.3 dyum…\n• Protsessor: …' matnlar(i) → BITTA <table bordered compact> (nom | qiymat).
    v7 (2026-09-14): uz va ru qatorlari bitta jadvalda — ustun kengligi bir marta hisoblanadi,
    ajratuvchi chiziq hamma qatorda bir xil joyda (ikki jadvalda ruscha nomlar uzunroq bo'lib
    chiziq o'ngroqqa surilardi). Oradagi <hr/> ham olib tashlandi (foydalanuvchi: «kerakmas»)."""
    rows = []
    for spec_text in spec_texts:
        guruh = []
        for line in str(spec_text or '').split('\n'):
            line = line.strip().lstrip('•').strip()
            if not line:
                continue
            k, sep, v = line.partition(':')
            if sep and v.strip():
                guruh.append(f'<tr><td><b>{html_escape(k.strip())}</b></td><td>{html_escape(v.strip())}</td></tr>')
            else:
                guruh.append(f'<tr><td colspan="2">{html_escape(line)}</td></tr>')
        if guruh and rows:
            # v8: uz va ru orasida BO'SH QATOR (chiziq emas) — bitta jadvalda ustunlar
            #     bir xil qoladi, lekin tillar aralashib ketmaydi (foydalanuvchi: «aralashib ketdi»)
            rows.append('<tr><td colspan="2">\u00a0</td></tr>')
        rows.extend(guruh)
    return f'<table bordered compact>{"".join(rows)}</table>' if rows else ''


def rich_media(rasmlar, kollaj=False, rasm_src=None):
    """Post tepasidagi rasm bloki. Sukut — slideshow (10 tagacha).
    kollaj=True (B28, BUGUN31) — admin «🖼 Kollajga o'tkazish» bosganda: birinchi 4 rasm kollaj,
    ko'p bo'lsa izoh «📷 N ta rasm — hammasi saytda» (v2 dagi kollaj ko'rinishi)."""
    src = lambda u: html_escape((rasm_src or {}).get(u, u))
    if not rasmlar:
        return ''
    if kollaj:
        imgs = ''.join(f'<img src="{src(u)}"/>' for u in rasmlar[:4])
        izoh = f'<figcaption>📷 {len(rasmlar)} ta rasm — hammasi saytda</figcaption>' if len(rasmlar) > 4 else ''
        return f'<tg-collage>{imgs}{izoh}</tg-collage>'
    imgs = ''.join(f'<img src="{src(u)}"/>' for u in rasmlar[:10])
    return f'<tg-slideshow>{imgs}</tg-slideshow>'


def keyingi_belgi(url):
    """Tayyor ImageKit manzilga (`…?tr=…`) «suring» belgisi layer'larini qo'shadi. ImageKit bo'lmagan / `tr=` siz — o'zgarmaydi."""
    if not KEYINGI_BELGI or 'ik.imagekit.io' not in url or '?tr=' not in url and '&tr=' not in url:
        return url
    return url + ':' + KEYINGI_BELGI_LAYER


def belgi_src(elon):
    """{toza rasm manzili: belgili manzil} — kanal postining rich rasmlari uchun (rich_media rasm_src).
    BUGUN148: 2+ rasm bo'lsa 1-rasmga «suring» belgisi ham (keyingi_belgi)."""
    joylar = rasm_joylari(elon)
    muhr = muhr_kerak(elon)
    tr = SUV_BELGI_TR if muhr else KANAL_RASM_TR   # muhr yozuvi (fs-200) w-1600 uchun o'lchangan
    # Owner #4107 (2026-12-24): logo va «suring» faqat 1-rasmda; qolganlari toza asl rasm — mijoz yaqinlashtirib ko'rsin
    src = {t: belgili(t, j if i == 0 else 'yoq', tr) for i, (t, j) in enumerate(joylar)}
    if len(joylar) >= 2:
        src[joylar[0][0]] = keyingi_belgi(src[joylar[0][0]])
    if muhr:   # 3421: sotilgan (donalik) — hamma rasmda «SOTILDI» muhri; manzil o'zgaradi → eski file_id ishlatilmaydi
        src = {t: sotildi_muhr(u) for t, u in src.items()}
    return src


# 3189 (A60, Owner 2026-10-25): post OXIRI — e'lon va rang guruhi postida bir xil. Matn oxirida 📞 admin (telefon + @),
#   kanallar; tugmalar — «🛒 Sotib olish» (shu e'lon Mini App'da) va «🛍 Boshqa e'lonlar» (sayt bosh sahifasi). «Admin» /
#   «Kanal» tugmalari olib tashlandi. 3191 (Owner 2026-10-26): ikkala kanal — tugmada (2-qatorda, danger); tugmalar har biri
#   o'z qatorida (🛒 Sotib olish / 🛍 Boshqa e'lonlar). Ranglar Owner namunasidan: primary / success / danger.
#   4816: tanlanmagan muqobil variantlar (POST_SHABLON 1/3, POST_TUGMA 2, POST_NARX 1–5) olib tashlandi — git tarixida.
#   4863 (Owner #3033 / #3054, 2026-12-12): «🛍 Boshqa e'lonlar» → «🌐 Saytimiz», «Sotib olish» kabi to'liq rangli (primary);
#   Store emas — bosh sahifa (landing): startapp=bosh (sayt 13-boshlash.js → 30-landing.js). Faqat yangi postlarda (rich HTML).
YON_EMOJI = {'mobile': '📱', 'pc': '💻', 'camera': '📷'}


def post_oxiri(sahifa, yonalish):
    """(aloqa <p>…</p>, tugma qatorlari) — sahifa: startapp qiymati («elon_307»), yonalish — YON_KANAL kaliti.
    3191: aloqa — 📞 raqam va 📩 admin YOPISHIQ (bitta paragraf, <br/>), alohida qatorda."""
    kanal_nomi, kanal = YON_KANAL[yonalish if yonalish in YON_KANAL else 'mobile']
    yon = (f"{YON_EMOJI.get(yonalish, '📱')} {kanal_nomi.replace(' · ', ' ')}", kanal)   # «📱 Nuqta tech Mobile»
    yangi = (f'💡 {BREND} • Yangiliklar', TECH_SUKUT.lstrip('@'))
    tel_href = re.sub(r'[^\d+]', '', ALOQA_TEL)
    aloqa = (f'<p>📞 <a href="tel:{tel_href}">{html_escape(ALOQA_TEL)}</a><br/>📩 @{ADMIN_USERNAME}'
             + '</p>')
    sotib = f'<tg-button type="url" style="success" url="https://t.me/{BOT_USERNAME}?startapp={sahifa}">🛒 Sotib olish</tg-button>'
    boshqa = f'<tg-button type="url" style="primary" url="https://t.me/{BOT_USERNAME}?startapp=bosh">🌐 Saytimiz</tg-button>'
    qator = lambda *t: '<tg-button-row>' + ''.join(t) + '</tg-button-row>'
    tugmalar = qator(sotib) + qator(boshqa) + qator(
        *(f'<tg-button type="url" style="danger" url="https://t.me/{u}">{html_escape(n)}</tg-button>' for n, u in (yon, yangi)))
    return aloqa, tugmalar


# 4893: postdagi shablon qatorlari (hamma postda bir xil) — Proverka'da o'zgartiriladi: shu e'lonniki — `kanal_shablon` /
#   `tc_shablon` ustuni, hammasiniki — SHABLON xossasi (ikkalasi {eski: yangi}). O'zgarish yo'q bo'lsa post avvalgidek.
POST_SHABLON = (
    ('📋 Texnik xarakteristika / Характеристики', '<summary>', '</summary>'),
    ('Holati:', ' ', ' <b>'),
    ('Состояние:', ' ', ' <b>'),
    ('Narxi / Цена:', ' ', ' '),
    ('🛒 Sotib olish', '>', '</tg-button>'),
    ('🌐 Saytimiz', '>', '</tg-button>'),
)


def _shablon_juft(v):
    """{eski: yangi} — JSON matn yoki dict; noto'g'risi — bo'sh."""
    if isinstance(v, str):
        try:
            v = json.loads(v) if v.strip() else {}
        except ValueError:
            v = {}
    return {str(k): x.strip() for k, x in v.items() if isinstance(x, str) and x.strip()} if isinstance(v, dict) else {}


def post_shablon_ol(azolar, joy='kanal'):
    """Shu post(lar) uchun kuchdagi almashtirish: umumiysi, ustidan e'lonning o'ziniki."""
    out = _shablon_juft((_ELON_CACHE.get('shablon') or {}).get(joy))
    for e in azolar:
        out.update(_shablon_juft(e.get(joy + '_shablon')))
    return out


def post_shablon(html, azolar, joy='kanal', almash=None):
    """Post HTML'idagi shablon qatorlarini almashtiradi (almash=None — jadvaldagisi)."""
    almash = post_shablon_ol(azolar, joy) if almash is None else _shablon_juft(almash)
    for eski, bosh, oxir in POST_SHABLON:
        if eski in almash:
            html = html.replace(bosh + eski + oxir, bosh + html_escape(almash[eski]) + oxir)
    return html


def build_rich_html(elon, models_by_id, premium=True, rasm_src=None, kollaj=False, belgi=False, yonalish=None, joy='kanal',
                    almash=None):
    """E'lon uchun Rich HTML (slideshow). premium=False — <tg-emoji>siz.
    v6 (2026-09-14): collage bekor (foydalanuvchi: «collage atmen»), faqat slideshow.
    v9 (BUGUN31, B28): kollaj=True — admin tugma bilan kollajga o'tkazgan post (sukut — slideshow).
    rasm_src — {rasm URL: src} (BUGUN16 inline: `tg://photo?id=…` — inline'da URL ishlamaydi); qolgani o'zgarmaydi.
    belgi=True (A26) — kanal posti: rasmlarda suv belgisi (rasm_src berilmagan bo'lsa).
    yonalish (2026-10-07, ALOQA) — postdagi kanal shu yo'nalishniki; None — e'lonning asosiy yo'nalishi (post_yonalish)."""
    if belgi and rasm_src is None:
        rasm_src = belgi_src(elon)
    num = int(float(elon.get('num', 0) or 0))
    model = models_by_id.get(str(elon.get('specId', '') or ''), {}) if isinstance(models_by_id, dict) else {}
    name = html_escape(elon_nomi(elon, model, 'uz'))   # G12: e'lonning o'z nomi (bo'lmasa model), yozilganidek (BUGUN17)
    mos_txt = html_escape(mos_line(model, models_by_id, 'uz', elon_nomi(elon, model, 'uz')))
    storage = html_escape(elon_qavs(elon))   # BUGUN260-7: xotira + xususiyat («MagSafe, Stand»)
    color = html_escape(clean_color(elon.get('color') or ''))
    price = str(elon.get('price', '') or '').replace('.0', '')
    old = str(elon.get('oldPrice', '') or '').replace('.0', '')
    cycle = str(elon.get('cycle', '') or '').replace('.0', '')
    cond_uz, cond_ru, cond_emoji = holati_matni(elon.get('condition', 'used') or 'used', cycle)
    e = (lambda k: _rich_emoji(k)) if premium else (lambda k: PREMIUM[k][0])
    # 3184.5: sarlavha emojisi va tegi — e'lon turidan (ilgari hammasi 📱 #phone: g'ilof ham, zaryadlovchi ham).
    #     Telefon (premium) — G logo, avvalgidek
    #     3422: aksessuar — o'z turi (⌨️ #keyboard, 🎧 #headset, 🔌 #cable …), hammasi 🔌 #accessory emas
    tur, tur_emoji, tur_teg = tur_belgisi(elon, models_by_id)
    if tur == 'phone':
        tur_emoji = e("google")

    # v6: slideshow — hammasi. v8 (2026-09-18, foydalanuvchi): «N ta rasm — suring» izohi OLIB TASHLANDI
    media = rich_media(images_of(elon), kollaj, rasm_src)

    title = name if toliq_nommi(elon) else name + (f' ({storage})' if storage else '') + (f' {color}' if color else '')   # 4805
    tugadi = tugadi_matni(elon)
    if tugadi:
        # B13 soni / 3421: ko'p donali tovar tugasa «QOLMADI» (e'lon o'chmaydi — yana kelsa post tahrirlanadi), donalik — «SOTILDI»
        narx = (f'<s>{html_escape(price or old)}$</s> ' if (price or old) else '') + f'❗️{tugadi}❗️'
    elif old and old != price:
        narx = f'<s>{html_escape(old)}$</s> {html_escape(price)}$'
    else:
        narx = f'{html_escape(price)}$'
    # 3200 / 3247 (Owner): narx — bullet, butun qatori qalin; qoldiq («📦 N dona bor») — tagida oddiy paragraf
    narx = f'{e("money")} Narxi / Цена: {narx}'
    soni = soni_qatori(elon)
    narx_blok = f'<ul><li><b>{narx}</b></li></ul>' + (f'<p>{soni}</p>' if soni else '')

    # v4: uz va ru jadvallari orasida chiziq (<hr/>) va sarlavha — foydalanuvchi:
    #     «o'zbekcha tugashi bilan ruscha boshlangan, 6-bo'limdek bo'lib ketgan»
    spec = ''
    jadval = _rich_table(model.get('specUz'), model.get('specRu'))   # v7: bitta jadval, chiziqsiz
    if jadval:
        spec = '<details><summary>📋 Texnik xarakteristika / Характеристики</summary>' + jadval + '</details>'

    # v2: <h3> emas — oddiy qalin qator (katta sarlavha «maqola»dek ko'rinardi);
    #     tugmalar align'siz — butun eniga (align="center" kichik qilib qo'ygan edi)
    # v4: RASM TEPADA, matn pastda — kanaldagi eski postga yaqin (foydalanuvchi so'radi);
    #     holati ikki tilda IKKI qator (bitta qatorga qo'shilgani «xunuk» edi)
    # ALOQA (2026-10-07): kanal — e'lon yuborilgan yo'nalishniki (Mobile → «Nuqta tech · Mobile» @nuqta_tech_mobile, …)
    aloqa, tugmalar = post_oxiri(f'elon_{num}', yonalish if yonalish in YON_KANAL else post_yonalish(elon, models_by_id))
    # v5: bloklar orasida BO'SH JOY (Telegram rich'da paragraflar orasiga margin qo'ymaydi —
    #     bo'sh paragraf \u00a0 bilan). Holati + narx BITTA blok. Foydalanuvchi ko'rsatdi:
    #     xarakteristika / bo'sh / holati·holati·narx / bo'sh / tugma
    # v6: spec TEPASIDA ham bo'sh joy (details'ga Telegram faqat pastdan chiziq chizadi —
    #     sarlavhaga yopishib ketardi); holati va narx ALOHIDA paragraflar (bo'sh qatorsiz,
    #     lekin <br/> bilan yopishgan emas)
    # v7: bo'sh joy rasm izohi («suring») bilan sarlavha ORASIDA (yopishib qolgan edi);
    #     spec tepasidagi bo'sh joy olib tashlandi («juda katta bo'lib ketdi»)
    # v9 (BUGUN31, B21): rasm TAGIDAGI bo'sh joy olib tashlandi \u2014 \u00absuring\u00bb izohi (v8) ketgach u ortiqcha qolgan edi;
    #     foydalanuvchi: \u00abrasm tagida biroz bo'shliq bor \u2014 yo'qotish kerak shuni\u00bb
    # 3191.1 (Owner, namuna 2026-10-26): bo'sh paragraf (BOSH) yo'q — bloklar orasida faqat Telegram'ning o'z paragraf
    #     oralig'i («yarim qatorcha»); BOSH u bilan qo'shilib 2 baravar katta bo'shliq berardi
    return post_shablon((
        media
        + f'<p><b>{tur_emoji} {title}</b><br/>#{tur_teg} #{num}' + (f'<br/>🔗 {mos_txt}' if mos_txt else '') + '</p>'
        + spec
        + izoh_html(elon)   # 3422: izoh nom tagida emas — xarakteristika ostida, yig'ilgan blok
        + f'<p>{html_escape(cond_emoji)} Holati: <b>{html_escape(cond_uz)}</b><br/>'
          f'{html_escape(cond_emoji)} Состояние: <b>{html_escape(cond_ru)}</b></p>'
        + narx_blok
        + aloqa   # ALOQA (2026-10-07): raqam (bosilsa qo'ng'iroq), admin, kanal(lar) — 3189: post_oxiri
        + tugmalar   # 3189 (A60): «🛒 Sotib olish» (shu e'lon) + «🛍 Boshqa e'lonlar»; v3 dagi «Saytni ochish» va Admin / Kanal tugmalari o'rnida
    ), [elon], joy, almash)


def send_rich(chat_id, html, disable_notification=False, media=None, javob=None, tugma=None):
    """sendRichMessage. (message_id, '') yoki (None, xato matni).
    media — rich_message.media (BUGUN148: rasm file_id bilan, `tg://photo?id=rN`); javob (dict) — Telegram natijasi shunga.
    tugma — reply_markup (3238: Kollajlar mavzusidagi nusxa; rich xabar inline tugmani qabul qiladi — test kanalda sinalgan)."""
    rich = {'html': html}
    if media:
        rich['media'] = media
    j = {'chat_id': chat_id, 'rich_message': rich, 'disable_notification': disable_notification}
    if tugma:
        j['reply_markup'] = tugma
    try:
        r = req.post(f'{TG_API}/sendRichMessage', json=j, timeout=30).json()
    except Exception as ex:
        return None, f'tarmoq: {ex}'
    if not r.get('ok'):
        return None, str(r.get('description') or r)
    if javob is not None and isinstance(r.get('result'), dict):
        javob.update(r['result'])
    return (r.get('result') or {}).get('message_id'), ''


def richtest(admin_chat, num):
    """/richtest <num>: 2 ko'rinish × 2 manzil (lichka, TEST kanal). Natijani adminga yozadi."""
    elon, models = elon_cache_get(num)
    if not elon:
        send_msg(admin_chat, f"❌ №{num} e'lon topilmadi.")
        return
    test_kanal = kanal_tanla('richtest')
    hisobot = [f"🧪 <b>Rich sinov №{num}</b> — test kanali: {test_kanal}"]
    # v6: premium emoji kanalda chiqmasligi tasdiqlangan (2026-09-14 sinovi) — to'g'ridan-to'g'ri emoji'siz
    html = build_rich_html(elon, models, premium=False)
    for nom, chat in (('lichka', admin_chat), ('test kanal', test_kanal)):
        mid, xato = send_rich(chat, html)
        if mid:
            hisobot.append(f"✅ {nom}: yuborildi (id {mid})")
        else:
            hisobot.append(f"❌ {nom}: <code>{html_escape(xato)}</code>")
    hisobot.append("\nSinov postlarini keyin o'chiramiz.")
    send_msg(admin_chat, '\n'.join(hisobot))


# ══════════════════════════════════════════════════════════════════════════
#  G11.2 / B15 (2026-09-18): KANAL MEXANIKASI — hozircha TEST kanalda sinaladi.
#  Rebrandingdan keyin FAQAT `POST_CHANNEL_ID` env almashadi (Render) — kod o'zgarmaydi.
#  3227: ikki kanal doim — test (POST_CHANNEL_ID) va asosiy (MAIN_CHANNEL_ID); qaysi post qayerga — KANAL_YOLI.
#
#  · kanal_post(num)        rich post → kanal; `channel_message_id` Sheets'ga + xotiraga
#  · kanal_tahrir(num)      narx / sotildi / qolmadi / soni o'zgarsa POST TAHRIRLANADI
#                           (editMessageText + rich_message). Sukut shu (A14 qarori).
#  · kanal_ochir(num)       e'lon o'chirilsa post o'chadi (deleteMessage), id tozalanadi
#  · kanal_yana_keldi(num)  «Yana keldi»: eski post O'CHIB, YANGISI yuboriladi (yangi id) —
#                           keyingi tahrirlar shunga. Forward EMAS (nusxa tahrirni olmaydi).
#  · /toplam                case / part / accessory — alohida post EMAS: postlanmaganlarni
#                           BITTA to'plam postiga (tugmalar startapp=<tab>), adminga avval
#                           ko'rsatadi, tasdiqlasa kanalga. Ichidagi e'lon o'zgarsa —
#                           to'plam posti qayta yasalib tahrirlanadi.
#  · /katalog               qadaladigan «Katalog» posti (bo'lim tugmalari), tasdiq bilan
#  · AVTO-POST faqat phone/camera — sayt saqlaganda (yangi yoki waited→active).
#    Boshqa turlar faqat /toplam orqali (foydalanuvchi 2026-09-18: «10 ta batareyka,
#    20 ta chexol tashlasam g'alati bo'ladi»).
#  🔴 Eski 93 e'lon (id yo'q) hech qachon o'z-o'zidan postlanmaydi — faqat G11.4 (/hammasini_yubor).
# ══════════════════════════════════════════════════════════════════════════
POST_CHANNEL = os.environ.get('POST_CHANNEL_ID', TEST_CHANNEL)
# MS3.1 (BUGUN56, 2026-10-08): yo'nalish → o'z kanali. «mobile, pc» e'lon IKKALA kanalga bir xil post bo'ladi.
# env POST_KANALLAR = "mobile=@nuqta_tech_mobile pc=@nuqta_tech_PC camera=@nuqta_tech_camera" (yoki -100… raqam).
# Env yo'q — hamma yo'nalish POST_CHANNEL'ga, bitta post (avvalgidek). Yozilmagan yo'nalish — POST_CHANNEL.
# channel_message_id: «123» — eski (POST_CHANNEL'dagi bitta post) yoki «mobile:123 pc:45» — har kanaldagi post.
# 3403: to'plam posti ham o'z yo'nalishi kanaliga (kanal_toplam); katalog — umumiy kanalda.
POST_KANALLAR = {k.strip().lower(): v.strip() for k, _, v in
                 (x.partition('=') for x in re.split(r'[\s,;]+', os.environ.get('POST_KANALLAR', '')) if '=' in x)
                 if k.strip() and v.strip()}


# 3227 (Owner 2026-10-28): IKKI KANAL doim ulangan — test (POST_CHANNEL_ID, sukut TEST_CHANNEL) va asosiy (MAIN_CHANNEL_ID).
# «test kanalga ketadigan narsani testga, asosiyni asosiyga». env MAIN_CHANNEL_ID = "@nuqta_tech_mobile" (hamma yo'nalish)
# yoki "mobile=@… pc=@…" (yozilmagan yo'nalish — mobile'niki / birinchisi). Bo'sh — hammasi avvalgidek (POST_CHANNEL).
# Asosiy kanal posti id'si Sheets'ga «a» bilan yoziladi: «a123» / «mobile:a123». «a»siz eski id — test kanaldagi post:
# asosiy kanal yoqilgach bot uni «kanalga chiqmagan» deb biladi (tahrirlamaydi, o'chirmaydi) — Owner o'zi yuboradi
# (sayt «Kanalga» / /post / /ommaviy). Shunda ikki kanalning bir xil raqamli postlari aralashmaydi.
def _main_kanallar(v):
    v = str(v or '').strip()
    if '=' not in v:
        return {'*': v} if v else {}
    return {k.strip().lower(): x.strip() for k, _, x in (q.partition('=') for q in re.split(r'[\s,;]+', v) if '=' in q)
            if k.strip() and x.strip()}


MAIN_KANALLAR = _main_kanallar(os.environ.get('MAIN_CHANNEL_ID', ''))


def eski_post_kanal(yon):
    """Test (eski) rejimdagi yo'nalish kanali: POST_KANALLAR → POST_CHANNEL (3227 gacha post_kanal shu edi)."""
    return POST_KANALLAR.get(str(yon or '').strip().lower()) or POST_CHANNEL


def _asosiy_kanal(yon=None):
    m = MAIN_KANALLAR
    return m.get(str(yon or '').strip().lower()) or m.get('*') or m.get('mobile') or next(iter(m.values()))


def post_kanal(yon):
    """Yo'nalish posti qaysi kanalga: asosiy kanal ulangan bo'lsa — o'sha, aks holda eski yo'l (POST_KANALLAR → POST_CHANNEL)."""
    return _asosiy_kanal(yon) if MAIN_KANALLAR else eski_post_kanal(yon)


def umumiy_kanal():
    """Yo'nalishsiz post (to'plam, katalog) kanali."""
    return _asosiy_kanal() if MAIN_KANALLAR else POST_CHANNEL


# 3227: QAYSI POST QAYSI KANALGA — yagona joy. 'asosiy' — MAIN_CHANNEL_ID (bo'sh bo'lsa — test, avvalgidek);
# 'test' — TEST_CHANNEL; 'konkurs' — CHANNEL (CHANNEL_ID, sukut @nuqta_tech_mobile); 'guruh' — GURUH_KANAL_ID.
# Kanalga post yuboradigan har joy kanalni shu yerdan oladi (kanal_tanla). Xush kelibsiz — XUSH_KANALLAR, hub — TECH_KANAL
# (ular kanalga post emas, a'zoga xabar).
KANAL_YOLI = {
    'elon': 'asosiy',          # e'lon posti: avto (faollashganda), sayt «📣 Kanalga» / «Yana keldi», /post, /yana, ommaviy, tomchi
    'toplam': 'asosiy',        # to'plam posti (/toplam, saytda belgilab) — yo'nalish kanaliga (kanal_toplam)
    'katalog': 'asosiy',       # /katalog (qadaladi)
    'guruh': 'guruh',          # rang guruhi posti: GURUH_KANAL_ID bo'sh / test → TEST; «asl» → asosiy; boshqa — o'sha chat
    'konkurs': 'konkurs',      # konkurs natijasi / g'oliblar (konkursni Owner boshlaydi)
    'konkurs_sinov': 'test',   # sinov konkursi (sovrin «TEST…» / 🧪)
    'richtest': 'test',        # /testpost N (/richtest N) — admin qo'lda bitta postni testga (id yozilmaydi)
    'rasm_yuklash': 'test',    # rasm file_id olish uchun vaqtincha yuklash (darhol o'chadi)
    'sinov': 'test',           # 3346: saytdagi «🧪 Test kanal» yoqiq — «Kanalga» / belgilab «Yuborish» / guruh (id yozilmaydi)
}


def kanal_tanla(tur, yon=None):
    """KANAL_YOLI bo'yicha chat. yon — e'lon yo'nalishi (asosiy / guruh «asl» uchun)."""
    yol = KANAL_YOLI[tur]
    if yol == 'test':
        return TEST_CHANNEL
    if yol == 'konkurs':
        return CHANNEL
    if yol == 'guruh':
        g = GURUH_KANAL.lower()
        if g in ('', 'test'):
            return TEST_CHANNEL
        if g != 'asl':
            return GURUH_KANAL
    return post_kanal(yon) if yon else umumiy_kanal()


def _tok(y, m):
    """Bitta post id'si Sheets uchun: asosiy kanalda «a123» / «mobile:a123», test rejimida «123» / «mobile:123»."""
    t = ('a' if MAIN_KANALLAR else '') + str(int(m))
    return f'{y}:{t}' if y else t
AVTO_POST_TURLAR = ('phone', 'camera')
TOPLAM_TURLAR = ('accessory', 'case', 'part')
TUR_NOMI = {'phone': ('📱', 'Smartfonlar', 'Смартфоны'), 'camera': ('📷', 'Kameralar', 'Камеры'),
            'accessory': ('🔌', 'Aksessuarlar', 'Аксессуары'), 'case': ('🛡', "G'iloflar", 'Чехлы'),
            'part': ('🛠', 'Ehtiyot qismlar', 'Запчасти')}   # S100


def elon_turi(elon, models_by_id):
    """E'lon bo'limi (phone/camera/accessory/case/part) — model → lineyka → tur (sayt listingType bilan bir xil)."""
    model = models_by_id.get(str((elon or {}).get('specId', '') or ''), {}) if isinstance(models_by_id, dict) else {}
    sk = str((model or {}).get('series', '') or '')
    ser = next((s for s in (_ELON_CACHE.get('series') or []) if str(s.get('key', '')) == sk), None)
    return ser_type(ser) if ser else 'phone'


# 3422 (Owner 2026-11-08): aksessuar postida hammasiga bir xil «🔌 #accessory» edi — endi tovar turidan:
#     avval e'lon turkumi (Turkumlar varag'i kaliti), bo'lmasa nomdagi so'z (turkumsiz tovar — eng yaqin tur).
#     Telefon / kamera / g'ilof / ehtiyot qism — avvalgidek (TUR_NOMI).
AKS_BELGI = {   # kalit → (emoji, heshteg)
    'keyboard': ('⌨️', 'keyboard'), 'headphones': ('🎧', 'headset'), 'mouse': ('🖱', 'mouse'),
    'mousepad': ('🖱', 'mousepad'), 'cable': ('🔌', 'cable'), 'charger': ('🔌', 'charger'),
    'powerbank': ('🔋', 'powerbank'), 'hub': ('🔀', 'hub'), 'camera-acc': ('🎥', 'camera_gear'),
    'flash': ('💾', 'memorycard'), 'laptop': ('💻', 'laptop'), 'storage': ('💽', 'storage'),
    'watch': ('⌚', 'watch'), 'strap': ('⌚', 'strap'), 'holder': ('📲', 'holder'), 'scooter': ('🛴', 'scooter'),
    'helmet': ('🪖', 'helmet'), 'lamp': ('💡', 'lamp'), 'model': ('🏎', 'model'),
}
AKS_BELGI_SUKUT = ('🧩', 'accessory')
AKS_SOZLAR = (   # (nomdagi so'zlar, kalit) — tartib muhim: aniqrog'i oldin (gilamcha → sichqonchadan oldin)
    (('tungi chiroq', 'lamp', 'светильник', 'ночник'), 'lamp'),   # «tungi chiroq — quloqchin» — chiroq, quloqchin emas
    (('noutbuk', 'laptop', 'ноутбук', 'macbook', 'surface book', 'notebook'), 'laptop'),   # «… 128GB SSD» — noutbuk, disk emas
    (('gilamcha', 'mousepad', 'mouse pad', 'коврик', 'qck'), 'mousepad'),
    (('klaviatura', 'keyboard', 'клавиатур'), 'keyboard'),
    (('quloqchin', 'naushnik', 'headset', 'headphone', 'наушник', 'гарнитур', 'arctis', 'airpods', 'earbuds'), 'headphones'),
    (('sichqoncha', 'mouse', 'мышь', 'мышка'), 'mouse'),
    (('powerbank', 'power bank', 'павербанк'), 'powerbank'),
    (('zaryadlovchi', 'charger', 'зарядн', 'adapter', 'адаптер'), 'charger'),
    (('kabel', 'cable', 'кабель', 'шнур'), 'cable'),
    (('hub', 'хаб', 'dock'), 'hub'),
    (('xotira karta', 'microsd', 'sd karta', 'карта памяти'), 'flash'),
    (('hdd', 'ssd', 'qattiq disk', 'жёсткий диск', 'жесткий диск'), 'storage'),
    (('bilaguzuk', 'tasma', 'strap', 'ремеш', 'браслет'), 'strap'),
    (('soat', 'watch', 'mi band', 'fitbit', 'часы'), 'watch'),
    (('tutqich', 'holder', 'держател'), 'holder'),
    (('samokat', 'scooter', 'самокат', 'ninebot'), 'scooter'),
    (('shlem', 'helmet', 'шлем'), 'helmet'),
    (('maket', 'tamiya', 'model kit'), 'model'),
    (('kamera', 'gopro', 'action cam', 'камер'), 'camera-acc'),
)


def _elon_turkum(elon, models_by_id):
    """E'lon turkumi kaliti (model → lineyka → `turkum`), yo'q bo'lsa ''."""
    model = models_by_id.get(str((elon or {}).get('specId', '') or ''), {}) if isinstance(models_by_id, dict) else {}
    sk = str((model or {}).get('series', '') or '')
    ser = next((s for s in (_ELON_CACHE.get('series') or []) if str(s.get('key', '')) == sk), None) or {}
    return str(ser.get('turkum', '') or '').strip().lower()


def aks_kalit(elon, models_by_id):
    """3422: aksessuar turi kaliti (AKS_BELGI dagi) — turkum, bo'lmasa nom / turkum nomidagi so'z; topilmasa ''."""
    tk = _elon_turkum(elon, models_by_id)
    if tk in AKS_BELGI:
        return tk
    model = models_by_id.get(str((elon or {}).get('specId', '') or ''), {}) if isinstance(models_by_id, dict) else {}
    t = next((x for x in (_ELON_CACHE.get('turkumlar') or []) if str(x.get('key', '')).strip().lower() == tk), None) if tk else None
    matn = ' '.join(str(v or '') for v in (
        (elon or {}).get('nameUz'), (elon or {}).get('nameRu'), (elon or {}).get('name'),
        (model or {}).get('name'), (model or {}).get('nameUz'), (t or {}).get('labelUz'), (t or {}).get('labelRu'))).lower()
    for sozlar, kalit in AKS_SOZLAR:
        if any(s in matn for s in sozlar):
            return kalit
    return ''


def tur_belgisi(elon, models_by_id):
    """3422: post sarlavhasi uchun (tur, emoji, heshteg) — aksessuar o'z turi bilan, qolgani TUR_NOMI dan."""
    tur = elon_turi(elon, models_by_id)
    if tur == 'accessory':
        emoji, teg = AKS_BELGI.get(aks_kalit(elon, models_by_id), AKS_BELGI_SUKUT)
        return tur, emoji, teg
    return tur, TUR_NOMI.get(tur, TUR_NOMI['phone'])[0], tur


def izoh_html(elon):
    """3422: izoh — xarakteristika tagida yig'ilgan blok (nom tagida emas). uz va ru (ru farq qilsa)."""
    uz = izoh_matni(elon, 'uz')
    ru = izoh_matni(elon, 'ru')
    if not uz:
        return ''
    # 3421 (Owner 2026-11-12): uz va ru orasida BITTA bo'sh qator. `<br/><br/>` (matnda «\n\n») Telegram rich'da paragraf
    #     bo'linishi + bo'sh qator bo'lib ikki qatordek ko'rinardi; \u00a0 li qator — paragraf bo'linmaydi, bitta qator joy
    matn = html_escape(uz) + (f'<br/>\u00a0<br/>{html_escape(ru)}' if ru and ru != uz else '')
    # 4899 (Owner #4028): izoh ham xarakteristika kabi yopiq — faqat sarlavhasi ko'rinadi, bosilsa ochiladi
    return f'<details><summary>📝 Izoh / Примечание</summary><p>{matn}</p></details>'

def elon_yonalishlar(elon, models_by_id):
    """E'lon yo'nalishlari (mobile / pc / camera) — e'lonning o'z `yonalish`i → model `yonalish` → seriya `yonalish` → mobile
    (sayt `modelYonalishlar` bilan bir xil; ustunlar jadvalga «🚀 Chiqarish kuni» 6-qadamda qo'shiladi, unga qadar — mobile)."""
    # BUGUN60 Q5: e'lonning O'Z yo'nalishi (jadvalda `yonalish` ustuni — guruh mavzusidan yaratilgan yoki tahrirda tanlangan) — birinchi
    e_yon = str((elon or {}).get('yonalish', '') or '').strip().lower()
    if e_yon in ('mobile', 'pc', 'camera', 'olx'):   # 3228: olx — yashirin bo'lim (kanalga chiqmaydi, YON_KANAL da yo'q)
        return [e_yon]
    model = models_by_id.get(str((elon or {}).get('specId', '') or ''), {}) if isinstance(models_by_id, dict) else {}
    own = [y.lower() for y in parse_mos((model or {}).get('yonalish'))]
    if own:
        return own
    sk = str((model or {}).get('series', '') or '')
    ser = next((s for s in (_ELON_CACHE.get('series') or []) if str(s.get('key', '')) == sk), None)
    return [y.lower() for y in parse_mos((ser or {}).get('yonalish'))] or ['mobile']


# ALOQA (2026-10-07): kanal posti id → saytda e'lon yuborilgan yo'nalish (tahrirda ham o'sha kanal turishi uchun).
# Xotirada: bot qayta ishga tushsa — e'lonning asosiy (birinchi) yo'nalishi; farq faqat ko'p yo'nalishli tovarda (zaryad: mobile, pc).
_POST_YON = {}


def post_yonalish(elon, models_by_id, tanlangan=None, mid=None):
    """Postdagi kanal qaysi yo'nalishniki: saytda tanlangani (e'lon o'sha yo'nalishda bo'lsa) → shu post avval qaysi
    yo'nalishdan yuborilgan bo'lsa → e'lonning asosiy yo'nalishi → mobile."""
    bor = [y for y in elon_yonalishlar(elon, models_by_id) if y in YON_KANAL] or ['mobile']
    for y in (str(tanlangan or '').strip().lower(), _POST_YON.get(int(mid)) if mid else None):
        if y in bor:
            return y
    return bor[0]


def kanal_msg_id(elon):
    """channel_message_id (Sheets'da matn/son) → int yoki None. «mobile:123 pc:45» — birinchisi (asosiy post)."""
    p = kanal_postlar(elon)
    return p[0][2] if p else None


def kanal_postlar(elon, hammasi=False):
    """channel_message_id → [(yo'nalish yoki None, kanal, mid)]. «123» → [(None, POST_CHANNEL, 123)];
    «mobile:123 pc:45» → [('mobile', kanal, 123), ('pc', kanal, 45)] (MS3.1).
    3227: faqat HOZIRGI rejim postlari — asosiy kanal ulangan bo'lsa «a»li id'lar, aks holda «a»siz.
    hammasi=True — ikkalasi (kanali ma'lum bo'lsa)."""
    v = str((elon or {}).get('channel_message_id', '') or '').strip()
    if not v:
        return []
    out = []
    for qism in re.split(r'[\s,;]+', v):
        y, ikki_nuqta, m = qism.rpartition(':')
        t = re.fullmatch(r'(a?)(\d{1,12})(?:\.0*)?k?', m.strip())   # 3238: «k» — kollaj belgisi (_id_kollaj)
        y = y.strip().lower() or None
        if not t or (ikki_nuqta and not y):
            continue
        asosiy = bool(t.group(1))
        if (asosiy != bool(MAIN_KANALLAR) and not hammasi) or (asosiy and not MAIN_KANALLAR):
            continue   # boshqa rejim posti (yoki asosiy kanal o'chirilgan — chat noma'lum)
        if y == 'aks':   # 6209: aksessuar guruhi posti
            g = aks_guruh()
            if g:
                out.append((y, g, int(t.group(2))))
            continue
        out.append((y, _asosiy_kanal(y) if asosiy else eski_post_kanal(y), int(t.group(2))))
    return out


# 3452 (Owner 2026-11-12): kanalga HECH NARSA o'zidan ketmaydi. Owner kanaldan o'chirgan post QAYTA CHIQMAYDI:
# tahrir «post kanalda yo'q» desa — channel_message_id ga shu belgi yoziladi (kanal_postlar uni o'tkazib yuboradi → post
# yo'q), yangi post yuborilmaydi. Avto-taklif / ommaviy / tomchi navbati belgili e'lonni chetlab o'tadi. Owner o'zi
# «📣 Kanalga» / «Yana keldi» / /post bossa — yangi id yoziladi, belgi o'zi ketadi (qo'lda — mumkin).
KANALDAN_OCHIRILGAN = 'ochirildi'


def kanaldan_ochirilganmi(elon):
    """E'lon «kanaldan o'chirilgan» deb belgilanganmi (3452)."""
    v = str((elon or {}).get('channel_message_id', '') or '').strip().lower()
    return KANALDAN_OCHIRILGAN in re.split(r'[\s,;]+', v)


def kanal_id_matn(postlar):
    """[(yo'nalish, mid)] → Sheets qiymati: bitta post umumiy kanalda — 123 / a123 (eski ko'rinish), aks holda «mobile:123 pc:45»."""
    if len(postlar) == 1 and post_kanal(postlar[0][0]) == umumiy_kanal():
        return _tok(None, postlar[0][1]) if MAIN_KANALLAR else int(postlar[0][1])
    return ' '.join(_tok(y, m) for y, m in postlar)


def elon_kanali(num):
    """E'lon posti turgan kanal (adminga xabar uchun); post yo'q — e'lon kanali."""
    elon, _ = elon_cache_get(num)
    p = kanal_postlar(elon)
    return p[0][1] if p else kanal_tanla('elon')


KANAL_QISQA = {'mobile': 'Mobile', 'pc': 'PC', 'camera': 'Camera'}


def kanal_nomi(chat):
    """Kanal → admin o'qiydigan qisqa nom: «Camera»; yo'nalish kanali bo'lmasa — manzilning o'zi (3403)."""
    for y, nom in KANAL_QISQA.items():
        if chat == MAIN_KANALLAR.get(y) or str(chat).lstrip('@').lower() == YON_KANAL[y][1].lower():
            return nom
    return str(chat)


def elon_kanallari(nums):
    """Shu e'lonlarning postlari turgan kanallar (takrorsiz, chiqish tartibida) — javob va adminga xabar uchun (3403)."""
    out = []
    for n in nums:
        for _, chat, _ in kanal_postlar(elon_cache_get(n)[0]):
            if chat not in out:
                out.append(chat)
    return out


def kop_donali(elon):
    """B13 soni: `soni` bo'sh emas — ko'p donali tovar (sayt koPDonali bilan bir xil)."""
    return str((elon or {}).get('soni', '') if (elon or {}).get('soni') is not None else '').strip() != ''


def soni_val(elon):
    if not kop_donali(elon):
        return None
    try:
        return max(0, int(float(str(elon.get('soni')).strip())))
    except Exception:
        return 0


def oxirgi_mi(elon):
    """Soni 1 va avval sotilgan bor — ko'p donadan oxirgisi qolgan."""
    try:
        return soni_val(elon) == 1 and int(float(str(elon.get('sotilgan') or 0).strip())) > 0
    except Exception:
        return False


def _sotilgan_n(elon):
    try:
        return int(float(str((elon or {}).get('sotilgan') or 0).strip()))
    except Exception:
        return 0


def tugadi_matni(elon):
    """3421 (3351 qoidasi): post narx o'rnidagi yozuv — None (sotuvda), 'SOTILDI' (donalik sotildi), 'QOLMADI' (ko'p donali tugadi).
    Store endi ko'p donali tovarning oxirgi donasida 'sold' QO'YMAYDI — status active, soni 0 («Hozircha qolmadi», sayt isQolmagan).
    'sold' + soni ustuni to'la: jami 1 ta sotilgan (`sotilgan` = 1) — aslida 1 talik tovar (admin formasi soni=1 qo'yadi) → SOTILDI
    (ilgari «QOLMADI» chiqardi); qolgani — ko'p donali edi → QOLMADI (eski xulq)."""
    if elon_status(elon) == 'sold':
        return 'QOLMADI' if kop_donali(elon) and _sotilgan_n(elon) != 1 else 'SOTILDI'
    if elon_status(elon) == 'active' and soni_val(elon) == 0:
        # 6510 (Owner #4584): hali postga chiqmagan va birortasi ham sotilmagan — soni to'ldirilmagan, sotuvda
        if not kanal_msg_id(elon) and _sotilgan_n(elon) == 0:
            return None
        return 'QOLMADI'
    return None


def muhr_kerak(elon):
    """3421: kanal rasmlariga «SOTILDI» muhri — faqat donalik sotilganda."""
    return SOTILDI_MUHR and tugadi_matni(elon) == 'SOTILDI'


def sotildi_muhr(url):
    """Tayyor ImageKit manzilga (`…?tr=…`) «SOTILDI» muhri layer'i. ImageKit bo'lmagan / `tr=` siz — o'zgarmaydi."""
    if 'ik.imagekit.io' not in url or ('?tr=' not in url and '&tr=' not in url):
        return url
    return url + ':' + SOTILDI_MUHR_LAYER


def soni_qatori(elon):
    """Postdagi qoldiq qatori: «📦 5 dona bor» / «📦 Oxirgi 1 ta»; bitta tovar yoki 0 — bo'sh.
    3297 (Owner): «Oxirgi» — faqat ko'p dona bo'lib 1 ta qolganda; belgi — `sotilgan` > 0 (qoldiq 1 + sotilgan ≥ 1 ⇒ boshida ≥ 2).
    1 talik tovarda soni=1 turadi (admin formasi sukuti) — u qoldiq emas. Sayt oxirgiMi bilan bir xil."""
    n = soni_val(elon)
    if n is None or n == 0:
        return ''
    if n == 1:
        return '📦 Oxirgi 1 ta / Последний' if oxirgi_mi(elon) else ''
    return f'📦 {n} dona bor / {n} шт.'


def _sheets_update(payload):
    """Elonlar qatorini yangilash (faqat kelgan maydonlar — Apps Script updateElon B9). True — ok."""
    if not SHEET_URL:
        return False
    try:
        r = req.get(f'{SHEET_URL}?action=update&key={urllib.parse.quote(API_KEY)}&data={urllib.parse.quote(json.dumps(payload))}', timeout=20)
        text = r.text.strip()
        d = json.loads(text[2:-1]) if text.startswith('d(') else r.json()
        return bool(d.get('ok'))
    except Exception as e:
        logger.error(f'_sheets_update: {e}')
        return False


def _kollaj_meros(eski, yangi):
    """3242: «k» (kollaj) belgili e'lon boshqa postga ko'chdi yoki id'si tozalandi — eski postda qolgan e'lonlarda belgi bo'lmasa,
    ularga qo'yiladi: Owner «↩ Qaytarish» bosmaguncha post kollaj bo'lib qoladi. Shu post id'si yangi qiymatda ham bo'lsa
    (belgini «↩ Qaytarish» olgan, rejim almashgan) — tegilmaydi."""
    try:
        eski_mid = kanal_msg_id({'channel_message_id': eski})
        if not eski_mid or not _id_kollaj(eski, eski_mid)[0]:
            return
        if eski_mid in [m for _, _, m in kanal_postlar({'channel_message_id': yangi})]:
            return
        if _mid_elonlar(eski_mid, hammasi=True)[0] and not _kollaj_belgi(eski_mid):
            kollaj_belgila(eski_mid, True)
    except Exception as ex:
        logger.error(f'kollaj meros: {ex}')


def kanal_id_yoz(num, mid):
    """Post id'sini Sheets'ga (channel_message_id) va xotiraga yozadi. mid=None — tozalash.
    mid — son yoki «mobile:123 pc:45» matni (MS3.1)."""
    if not mid:
        qiymat = ''
    elif isinstance(mid, str) and not re.fullmatch(r'\d+', mid.strip()):
        qiymat = mid.strip()   # «mobile:123», «a123» — tayyor (_tok / kanal_id_matn)
    else:
        qiymat = _tok(None, mid) if MAIN_KANALLAR else int(mid)
    ok = _sheets_update({'num': int(num), 'channel_message_id': qiymat})
    with _elon_cache_lock:
        e = _ELON_CACHE['by_num'].get(str(num))
        eski = e.get('channel_message_id') if e is not None else None
        if e is not None:
            e['channel_message_id'] = qiymat
    if not ok:
        logger.error(f'kanal_id_yoz: №{num} id {mid} Sheets ga yozilmadi')
    _kollaj_meros(eski, qiymat)
    gid = guruh_idsi(e)
    if gid:
        guruh_yangila_keyin(gid)   # BUGUN251: rang posti paydo bo'ldi / o'chdi — guruh postidagi havola ham
    return ok


def edit_rich(chat_id, message_id, html, media=None, javob=None):
    """editMessageText + rich_message. (True, '') / (False, xato). «not modified» — ok. media / javob — send_rich kabi."""
    rich = {'html': html}
    if media:
        rich['media'] = media
    try:
        r = req.post(f'{TG_API}/editMessageText', json={
            'chat_id': chat_id, 'message_id': int(message_id), 'rich_message': rich,
        }, timeout=30).json()
    except Exception as ex:
        return False, f'tarmoq: {ex}'
    if r.get('ok'):
        if javob is not None and isinstance(r.get('result'), dict):
            javob.update(r['result'])
        return True, ''
    desc = str(r.get('description') or r)
    if 'not modified' in desc:
        return True, ''
    return False, desc


def delete_msg(chat_id, message_id):
    try:
        r = req.post(f'{TG_API}/deleteMessage', json={'chat_id': chat_id, 'message_id': int(message_id)}, timeout=15).json()
    except Exception as ex:
        return False, f'tarmoq: {ex}'
    if r.get('ok'):
        return True, ''
    desc = str(r.get('description') or r)
    if 'not found' in desc or 'MESSAGE_ID_INVALID' in desc:
        return True, ''   # allaqachon yo'q — maqsad bajarilgan
    return False, desc


# ══════════════════════════════════════════════════════════════════════════
#  BUGUN10 §3b (2026-09-24): ISTAKKA JAVOB MIJOZGA BOT ORQALI
#  Mijoz saytda istak yozadi («Topa olmadingizmi?» / Profil → Istaklar) → Kraken Apps Script adminga shu bot nomidan
#  «🔔 Yangi istak» xabarini yuboradi (apps-script/IstakXabar.gs). Admin o'sha xabarga Telegram'da «Reply» qilib yozsa —
#  bot javobni MIJOZGA yuboradi. Foydalanuvchi: «"Topa olmadingizmi"dan kelgan xabarga men javob bera olamanmi va mening
#  javobim mijozga botdan keladigan qilamizmi?»
#  · Faqat ADMIN_ID lichkasidan va faqat botning o'z «🔔 Yangi istak» xabariga javob bo'lsa (boshqa reply — eski yo'l).
#  · Mijoz — xabardagi «🆔 <id>» qatoridan. Apps Script bu qatorni FAQAT Telegram imzosi (initData) tasdiqlangan mijozga
#    yozadi; brauzerdan yozgan / imzosiz istakda qator yo'q → javob yo'q, adminga sababi aytiladi.
#  · Matn → bitta xabar (sarlavha + javob). Rasm / video / fayl → o'sha narsa nusxasi (copyMessage), sarlavha izohida.
#    Boshqasi (ovozli, stiker…) → avval sarlavha, keyin nusxa. Sarlavha mijoz tilida (xabardagi «🌐 uz/ru»).
#  · Natija adminga, javobiga reply bo'lib: «✅ Mijozga yuborildi» yoki sababi (bot bloklangan / mijoz botga yozmagan).
# ══════════════════════════════════════════════════════════════════════════
ISTAK_BELGI = '🔔 Yangi istak'   # 🔴 apps-script/IstakXabar.gs ISTAK_XABAR_BELGI bilan BIR XIL
ISTAK_IZOHLI = ('photo', 'video', 'animation', 'document', 'audio')   # copyMessage izoh (caption) oladigan turlar


def istak_javob_manzil(reply):
    """Admin reply qilgan xabar botning «🔔 Yangi istak» xabarimi. Bo'lsa {'id', 'til', 'matn'} — aks holda None.
    🆔 qatori yo'q bo'lsa (brauzer / imzosiz) — {'id': None} (adminga sababi aytiladi)."""
    r = reply or {}
    kim = r.get('from') or {}
    if not kim.get('is_bot') or str(kim.get('username') or '').lower() != BOT_USERNAME.lower():
        return None
    t = str(r.get('text') or '')
    if not t.startswith(ISTAK_BELGI):
        return None
    m = re.search(r'^🆔 (\d{3,15})\s*$', t, re.M)
    w = re.search(r'^💬 (.+)$', t, re.M)
    return {'id': int(m.group(1)) if m else None,
            'til': 'ru' if re.search(r'^🌐 ru\s*$', t, re.M) else 'uz',
            'matn': (w.group(1).strip() if w else '')[:120]}


def istak_javob_sarlavha(manzil):
    """Mijozga ketadigan sarlavha (HTML) — uning tilida, istagi eslatiladi."""
    so = html_escape(manzil.get('matn') or '')
    if manzil.get('til') == 'ru':
        return f'📩 <b>Ответ {BREND}</b>' + (f'\nНа ваш запрос: «{so}»' if so else '')
    return f'📩 <b>{BREND} javobi</b>' + (f"\nSiz so'ragan: «{so}»" if so else '')


def _istak_xato_sababi(desc):
    d = str(desc or '')
    if 'blocked' in d:
        return "mijoz botni bloklagan"
    if 'chat not found' in d or "can't initiate" in d or 'initiate conversation' in d:
        return "mijoz botga hali yozmagan (bot unga birinchi yoza olmaydi)"
    return d[:150] or "noma'lum xato"


def istak_javob_yubor(admin_chat, message, manzil):
    """Admin javobini mijozga yuboradi, natijani adminga (javobiga reply) aytadi. Natija: 'yuborildi' | 'id yoq' | 'xato'."""
    mid = message.get('message_id')

    def adminga(matn):
        try:
            req.post(f'{TG_API}/sendMessage', json={'chat_id': admin_chat, 'text': matn, 'parse_mode': 'HTML',
                                                    'reply_parameters': {'message_id': mid, 'allow_sending_without_reply': True}},
                     timeout=8)
        except Exception as e:
            logger.error(f'istak javobi (admin): {e}')

    if not manzil.get('id'):
        adminga("⚠️ Bu istak brauzerdan yoki Telegram imzosisiz yozilgan — mijozning Telegram'i yo'q, bot javob yubora olmaydi.")
        return 'id yoq'
    uid, sarl = manzil['id'], istak_javob_sarlavha(manzil)
    try:
        if message.get('text'):
            j = req.post(f'{TG_API}/sendMessage', json={'chat_id': uid, 'text': sarl + '\n\n' + html_escape(message['text']),
                                                        'parse_mode': 'HTML'}, timeout=10).json()
        elif any(message.get(k) for k in ISTAK_IZOHLI):
            cap = html_escape(message.get('caption') or '')
            j = req.post(f'{TG_API}/copyMessage', json={'chat_id': uid, 'from_chat_id': admin_chat, 'message_id': mid,
                                                        'caption': sarl + ('\n\n' + cap if cap else ''), 'parse_mode': 'HTML'},
                         timeout=15).json()
        else:
            j = req.post(f'{TG_API}/sendMessage', json={'chat_id': uid, 'text': sarl, 'parse_mode': 'HTML'}, timeout=10).json()
            if j.get('ok'):
                j = req.post(f'{TG_API}/copyMessage', json={'chat_id': uid, 'from_chat_id': admin_chat, 'message_id': mid},
                             timeout=15).json()
    except Exception as e:
        j = {'ok': False, 'description': f'tarmoq: {e}'}
    if j.get('ok'):
        adminga('✅ Mijozga yuborildi')
        return 'yuborildi'
    adminga('❌ Yuborilmadi: ' + html_escape(_istak_xato_sababi(j.get('description'))))
    return 'xato'


def kanal_rich(elon, models, kollaj=False, yonalish=None, joy='kanal'):
    """Kanal posti (html, media, manbalar). BUGUN148: hamma rasmning file_id'si ma'lum — `tg://photo?id=rN` + media
    (Telegram rasmni qayta yuklamaydi); aks holda belgili manzillar (media=None)."""
    _fid_jadvaldan(elon)
    rasmlar = images_of(elon)[:10]
    manbalar = kanal_manbalari(elon)
    if kollaj:
        rasmlar, manbalar = rasmlar[:4], manbalar[:4]
    if rasmlar and len(set(rasmlar)) == len(rasmlar) and all(m in _URL_FID for m in manbalar):
        src = {u: f'tg://photo?id=r{i}' for i, u in enumerate(rasmlar)}
        media = [{'id': f'r{i}', 'media': {'type': 'photo', 'media': _URL_FID[m]}} for i, m in enumerate(manbalar)]
        return (build_rich_html(elon, models, premium=False, rasm_src=src, kollaj=kollaj, yonalish=yonalish, joy=joy),
                media, manbalar)
    return build_rich_html(elon, models, premium=False, kollaj=kollaj, belgi=True, yonalish=yonalish, joy=joy), None, manbalar


def rich_fidlar(natija):
    """Rich xabar natijasidagi rasmlar file_id'si (tartib bilan, eng katta o'lcham)."""
    fidlar = []

    def yur(x):
        if isinstance(x, dict):
            if x.get('type') == 'photo' and isinstance(x.get('photo'), list) and x['photo']:
                fidlar.append((x['photo'][-1] or {}).get('file_id'))
                return
            for v in x.values():
                yur(v)
        elif isinstance(x, list):
            for v in x:
                yur(v)
    yur((natija or {}).get('rich_message') or {})
    return fidlar


def kanal_rich_yubor(num, elon, models, chat, message_id=None, kollaj=False, yonalish=None, tugma=None, ovozsiz=False):
    """Kanal posti — yangi (message_id=None: send_rich → (mid, xato)) yoki tahrir (edit_rich → (ok, xato)).
    file_id rad etilsa — manzillar bilan qayta. Manzillar bilan ketsa — natijadagi file_id'lar olinadi, jadvalga yoziladi.
    tugma, ovozsiz — yangi xabar uchun (3238: Kollajlar mavzusidagi nusxa)."""
    elon, models = _karta_ustiga(elon, models, 'kanal')   # 4909: Sardorda qo'lda o'zgargani
    html, media, manbalar = kanal_rich(elon, models, kollaj=kollaj, yonalish=yonalish)

    def yubor(h, md, jv):
        if message_id is None:
            return send_rich(chat, h, disable_notification=ovozsiz, media=md, javob=jv, tugma=tugma)
        return edit_rich(chat, message_id, h, media=md, javob=jv)
    javob = {}
    natija = yubor(html, media, javob)
    if not natija[0] and media:
        logger.warning(f'kanal №{num} → {chat}: file_id rad etildi ({natija[1]}) — manzillar bilan')
        html = build_rich_html(elon, models, premium=False, kollaj=kollaj, belgi=True, yonalish=yonalish)
        media = None
        natija = yubor(html, None, javob)
    if natija[0] and not media and fid_olindi(num, manbalar, rich_fidlar(javob)):
        fid_saqla_fonda(num)
    return natija


# 6209 (Owner 2026-12-13): «NuqtaTech Mobile accessories» guruhi — mobil aksessuar / g'ilof / qism e'loni mobil kanal
#     o'rniga shu guruhning o'z turkumi mavzusiga chiqadi (kanalga chiqdi hisoblanadi). PC / Camera — eskicha kanalda.
#     Guruhda admin «/aksessuar» yozadi — bot mavzularni (belgisi bilan) ochadi; yangi turkum chiqsa — mavzusini o'zi ochadi.
#     Holat — tashco holati ichida (`aks`: {id, m: {mavzu_kaliti: thread}}). Post id'si — «aks:a123».
AKS_MAVZULAR = (   # (kalit, nom, turkumlar, belgi istagi)
    ('case', "G'iloflar", ('case',), ('📱', '💼', '🛍')),
    ('glass', 'Himoya oynalari', ('glass',), ('💎', '🔬', '🔎')),
    ('zaryad', 'Zaryad va kabellar', ('charger', 'cable'), ('⚡', '🔌', '💡')),
    ('powerbank', 'Powerbanklar', ('powerbank',), ('🔋', '⚡', '💰')),
    ('headphones', 'Naushniklar', ('headphones',), ('🎧', '🎵', '🎶', '🎤')),
    ('part', 'Ehtiyot qismlar', ('battery', 'part'), ('🔧', '🛠', '🧰', '🧮')),
)
AKS_BOSHQA = ('boshqa', 'Boshqa aksessuarlar', (), ('🛒', '🛍', '📦', '📁'))


def aks_guruh():
    """Aksessuar guruhi id'si (sozlanmagan — 0)."""
    if not tashco_yukla():
        return 0
    try:
        return int(((_TC_JOY['h'] or {}).get('aks') or {}).get('id') or 0)
    except (TypeError, ValueError):
        return 0


def aks_mavzu_kalit(elon, models):
    """E'lon → (mavzu kaliti, nom, belgi istagi). Ma'lum turkum — o'z mavzusi; yangi turkum — o'z nomi bilan yangi mavzu."""
    tk = _elon_turkum(elon, models)
    if not tk and elon_turi(elon, models) == 'part':
        tk = 'part'
    if not tk:
        tk = aks_kalit(elon, models)
    for k, nom, turlar, b in AKS_MAVZULAR:
        if tk in turlar:
            return k, nom, b
    if tk:
        t = next((x for x in (_ELON_CACHE.get('turkumlar') or []) if str(x.get('key', '')).strip().lower() == tk), None)
        nom = str((t or {}).get('labelUz') or '').strip()
        if nom:
            return 't_' + re.sub(r'[^a-z0-9_-]', '', tk)[:30], nom[:120], AKS_BELGI.get(tk, AKS_BELGI_SUKUT)[:1] + AKS_BOSHQA[3]
    return AKS_BOSHQA[0], AKS_BOSHQA[1], AKS_BOSHQA[3]


def _aks_belgi(istak, band):
    """Mavzu belgisi (custom_emoji_id) — Telegram ruxsat bergan belgilardan, istak tartibida; yo'q — None."""
    j = _tg_j('getForumTopicIconStickers', {})
    st = j.get('result') if j.get('ok') else None
    for e in istak if isinstance(st, list) else ():
        s = next((x for x in st if isinstance(x, dict) and x.get('custom_emoji_id')
                  and _emoji_toza(x.get('emoji')) == _emoji_toza(e) and x['custom_emoji_id'] not in band), None)
        if s:
            return s['custom_emoji_id']
    return None


def _aks_mavzu_och(chat, nom, istak, band=()):
    """Mavzu ochadi (belgi bilan; belgi rad etilsa — belgisiz). (thread, '') / (None, xato)."""
    so = {'chat_id': chat, 'name': nom}
    b = _aks_belgi(istak, set(band))
    if b:
        so['icon_custom_emoji_id'] = b
    j = _tg_j('createForumTopic', so)
    if not j.get('ok') and b:
        so.pop('icon_custom_emoji_id', None)
        j = _tg_j('createForumTopic', so)
    if j.get('ok'):
        return j['result']['message_thread_id'], ''
    return None, _belgi_sabab(j.get('description')) + f" ({str(j.get('description', ''))[:100]})"


def aks_mavzu(elon, models):
    """E'lon chiqadigan Joy (guruh + mavzu). Mavzu yo'q — ochiladi (yangi turkum). Guruh yo'q / ochilmadi — None."""
    chat = aks_guruh()
    if not chat:
        return None
    k, nom, istak = aks_mavzu_kalit(elon, models)
    with _tc_qulf:
        a = _TC_JOY['h'].setdefault('aks', {'id': chat, 'm': {}})
        m = a.setdefault('m', {})
        if not m.get(k):
            t, x = _aks_mavzu_och(chat, nom, istak)
            if not t:
                logger.error(f'aks_mavzu {k}: {x}')
                send_msg(admin_joy('post'), f"⚠️ Aksessuar guruhida «{html_escape(nom)}» mavzusi ochilmadi: {html_escape(x)}")
                return None
            m[k] = t
            saqla = True
        else:
            saqla = False
        thread = m[k]
    if saqla:
        tashco_saqla()
    return Joy(chat, thread)


def aks_sozla(chat, forum, xabar_joy):
    """/aksessuar (guruhda, admin): shu guruh aksessuar guruhi bo'ladi, asosiy mavzular ochiladi (borlari takrorlanmaydi)."""
    if not forum:
        send_msg(xabar_joy, "⚠️ Bu guruhda «Topics» (Mavzular) yoqilmagan: sozlamalar → Topics → yoqing, keyin /aksessuar.")
        return
    if not tashco_yukla():
        send_msg(xabar_joy, "⚠️ Sozlama jadvaldan o'qilmadi — 1 daqiqadan keyin /aksessuar ni qayta yuboring.")
        return
    with _tc_qulf:
        h = _TC_JOY['h']
        if int((h.get('aks') or {}).get('id') or 0) != chat:
            h['aks'] = {'id': chat, 'm': {}}
        m = h['aks'].setdefault('m', {})
    ochildi, xatolar = [], []
    for k, nom, _, istak in AKS_MAVZULAR:
        if m.get(k) and mavzu_bormi(chat, m[k]) is not False:
            continue
        t, x = _aks_mavzu_och(chat, nom, istak)
        if t:
            m[k] = t
            ochildi.append(nom)
        else:
            m.pop(k, None)
            xatolar.append(f'{nom}: {x}')
    tashco_saqla()
    if xatolar:
        send_msg(xabar_joy, "⚠️ Ba'zi mavzular ochilmadi:\n" + html_escape('\n'.join(xatolar)) +
                 "\nBotga «Mavzularni boshqarish» huquqi bering va /aksessuar ni qayta yuboring.")
    send_msg(xabar_joy, f"✅ Aksessuar guruhi ulandi ({len(m)} mavzu). Endi mobil aksessuar, g'ilof va ehtiyot qism "
                        "e'lonlari mobil kanal o'rniga shu guruhning o'z mavzusiga chiqadi. Yangi turkum chiqsa — "
                        "mavzusini bot o'zi ochadi.")


def kanal_post(num, yonalish=None, olx=True):
    """E'lonni kanalga rich post qiladi, id yozadi. (mid, '') / (None, xato).
    yonalish — saytda e'lon yuborilgan bo'lim (postdagi kanal shuniki; ALOQA 2026-10-07).
    olx=False (3184.5, ommaviy / tomchi) — OLX albomi yuborilmaydi (90 ta albom OLX mavzusini to'ldirmasin)."""
    elon, models = elon_cache_get(num)
    if not elon:
        return None, "e'lon topilmadi"
    if elon_status(elon) in ('deleted', 'waited'):
        return None, "chala yoki o'chirilgan e'lon postlanmaydi"
    if 'olx' in elon_yonalishlar(elon, models):   # 3228: OLX bo'limi yashirin — faqat ulashilgan havola bilan, kanalga yo'q
        return None, "OLX e'loni kanalga chiqmaydi"
    yon = post_yonalish(elon, models, tanlangan=yonalish)
    # MS3.1: e'lonning har yo'nalishi o'z kanaliga (saytda tanlangani birinchi — asosiy post). Kanal bir xil — bitta post
    yonlar = [yon] + [y for y in elon_yonalishlar(elon, models) if y in YON_KANAL and y != yon]
    postlar, xatolar, kanallar = [], [], set()
    aks = elon_turi(elon, models) in TOPLAM_TURLAR   # 6209: mobil aksessuar — aksessuar guruhi mavzusiga
    for y in yonlar:
        joy = aks_mavzu(elon, models) if aks and y == 'mobile' else None
        chat = joy or kanal_tanla('elon', y)
        if chat in kanallar:
            continue
        kanallar.add(chat)
        m, x = kanal_rich_yubor(num, elon, models, chat, yonalish=y)
        if m:
            postlar.append(('aks' if joy else y, int(m)))
            _POST_YON[int(m)] = y
        else:
            xatolar.append(f'{chat}: {x}')
            logger.error(f'kanal_post №{num} → {chat}: {x}')
    if not postlar:
        return None, '; '.join(xatolar)
    mid = postlar[0][1]
    # 3184.5: aksessuar / g'ilof / qismning ALOHIDA posti — id doim «mobile:123» ko'rinishida (to'plam id'si — oddiy son):
    #     shunda toplam_postmi uni to'plam deb, tahrirda to'plam ko'rinishiga aylantirib yubormaydi
    alohida_tur = elon_turi(elon, models) in TOPLAM_TURLAR
    kanal_id_yoz(num, ' '.join(_tok(y, m) for y, m in postlar) if alohida_tur else kanal_id_matn(postlar))
    if xatolar:
        send_msg(admin_joy('post'), f"⚠️ №{num} ba'zi kanalga chiqmadi: <code>{html_escape('; '.join(xatolar))}</code>")
    # A26: e'lon kanalga chiqdi — OLX bo'limiga matn + belgili albom (fonda: sayt / buyruq javobi kutib qolmasin)
    if olx:
        threading.Thread(target=olx_albom, args=(num,), daemon=True).start()
    return mid, ''


def kanal_tahrir(num):
    """Kanaldagi postni e'lonning hozirgi holatiga moslaydi. (True, '') / (False, sabab).
    5548: bitta e'lon — navbat bilan (qulf); kesh qulf ichida o'qiladi — keyingi tahrir eng yangi holatni ko'radi."""
    with _kanal_tahrir_qulf(num):
        return _kanal_tahrir_ich(num)


def _kanal_tahrir_ich(num):
    elon, models = elon_cache_get(num)
    if not elon:
        return False, "e'lon topilmadi"
    mid = kanal_msg_id(elon)
    if not mid:
        return False, "post yo'q"
    # A26: tahrirda ham suv belgisi (joyi o'zgargan bo'lsa — yangi joyda). editMessageText — bildirishnomasiz
    # MS3.1: har kanaldagi posti (yo'nalishi o'ziniki); kollaj — asosiy post bo'yicha
    # 3403: ikki yo'nalishli e'lon bir kanalda to'plamda, boshqasida alohida bo'lishi mumkin — har post o'z ko'rinishida
    # 5548 (Owner 2026-12-07, №313): bir postni bir vaqtda bir necha oqim tahrirlardi (3 ta holat tugmasi → 3 ta fon) —
    # «canceled by new edit message request» ×2, «Too Many Requests: retry after 6». Endi: bitta e'lon — navbat bilan (qulf),
    # 429 — N soniya kutib qayta (_429_bilan).
    natija = (True, '')
    for y, chat, m in kanal_postlar(elon):
        if post_toplammi(elon, models, y, chat, m):
            ok, xato = _429_bilan(toplam_tahrir, m, chat)
        else:
            ok, xato = _429_bilan(lambda c, mm, yy: kanal_rich_yubor(num, elon, models, c, mm, kollaj=kollajmi(mid),
                                  yonalish=yy or post_yonalish(elon, models, mid=mm)), chat, m, y)
        if not ok and natija[0]:
            natija = (False, xato)
    return natija


_KANAL_QULFLAR = {}
_KANAL_QULFLAR_L = threading.Lock()


def _kanal_tahrir_qulf(num):
    """5548: e'lon raqami bo'yicha qulf — bitta postga tahrirlar ketma-ket boradi."""
    k = str(num).strip()
    with _KANAL_QULFLAR_L:
        q = _KANAL_QULFLAR.get(k)
        if q is None:
            q = _KANAL_QULFLAR[k] = threading.Lock()
        return q


def olx_albom(num, jim=False):
    """A26: OLX bo'limiga (guruh «🛒 OLX» mavzusi; guruh yo'q — admin lichkasi) OLX matni + ODDIY albom (rich emas) —
    rasmlar suv belgisi bilan, OLX'ga bittalab saqlab joylash uchun. jim=True — bildirishnomasiz (tahrirdan keyin qayta).
    (True, '') / (False, xato)."""
    if not OLX_ALBOM:
        return False, "OLX bo'limiga yuborish o'chirilgan"
    try:
        elon, models = elon_cache_get(num)
        if not elon:
            return False, "e'lon topilmadi"
        joy = admin_joy('olx')
        _, olx_text = build_olx_text(elon, models)
        r = req.post(f'{TG_API}/sendMessage', json={
            'chat_id': joy, 'text': olx_text, 'disable_notification': jim}, timeout=10).json()
        if not r.get('ok'):
            logger.error(f"olx_albom №{num} matn: {r.get('description')}")
        rasmlar = albom_manbalari(elon)
        if not rasmlar:
            return bool(r.get('ok')), '' if r.get('ok') else str(r.get('description'))
        # BUGUN148: file_id'i ma'lum rasm — file_id bilan (qayta yuklanmaydi); rad etilsa — manzillar bilan qayta
        _fid_jadvaldan(elon)
        fidli = [_URL_FID.get(u, u) for u in rasmlar]
        xabarlar = []
        for urinish in ([fidli, rasmlar] if fidli != rasmlar else [rasmlar]):
            if len(urinish) == 1:
                r = req.post(f'{TG_API}/sendPhoto', json={
                    'chat_id': joy, 'photo': urinish[0], 'disable_notification': jim}, timeout=30).json()
                xabarlar = [r.get('result')] if r.get('ok') else []
            else:
                r = req.post(f'{TG_API}/sendMediaGroup', json={
                    'chat_id': joy, 'media': [{'type': 'photo', 'media': u} for u in urinish],
                    'disable_notification': jim}, timeout=60).json()
                xabarlar = (r.get('result') or []) if r.get('ok') else []
            if r.get('ok'):
                break
            if urinish is fidli:
                logger.warning(f"olx_albom №{num}: file_id rad etildi ({r.get('description')}) — manzillar bilan")
        if r.get('ok') and len(xabarlar) == len(rasmlar):
            if fid_olindi(num, rasmlar, [_rasm_fid(x) for x in xabarlar]):
                fid_saqla_fonda(num)
        if not r.get('ok'):
            xato = str(r.get('description') or r)
            logger.error(f'olx_albom №{num} albom: {xato}')
            send_msg(joy, f"⚠️ №{num} OLX albomi yuborilmadi: <code>{html_escape(xato)}</code>")
            return False, xato
        return True, ''
    except Exception as e:
        logger.error(f'olx_albom №{num}: {e}')
        return False, str(e)


def kanal_ochir(num):
    """Postni o'chiradi, id'ni tozalaydi. To'plam ichidagi e'lon — to'plam qayta yasaladi."""
    elon, models = elon_cache_get(num)
    if not elon:
        return False, "e'lon topilmadi"
    postlar = kanal_postlar(elon)
    if not postlar:
        return True, ''
    toplamlar = [(c, m) for y, c, m in postlar if post_toplammi(elon, models, y, c, m)]   # 3403: har kanalda alohida
    qoldi, xato = [], ''   # MS3.1: hamma kanaldagi posti; o'chmagani id'da qoladi
    for y, chat, m in postlar:
        if (chat, m) in toplamlar:
            continue
        ok, x = delete_msg(chat, m)
        if not ok:
            qoldi.append((y, m))
            xato = xato or x
    if not qoldi:
        kanal_id_yoz(num, None)
    elif qoldi[0][0] and len(qoldi) < len(postlar):
        kanal_id_yoz(num, ' '.join(_tok(y, m) for y, m in qoldi))
    natija = not qoldi
    for chat, m in toplamlar:   # id yozilgandan keyin: to'plam shu e'lonsiz qayta yasaladi
        ok, x = toplam_tahrir(m, chat)
        if not ok:
            natija, xato = False, xato or x
    return natija, xato


def kanal_yana_keldi(num, yonalish=None):
    """«Yana keldi» / qayta yuborish: yangi post yuboriladi, yangi id yoziladi, KEYIN eskisi o'chadi (A14 qarori 2026-09-18).
    BUGUN251: avval yangisi — yangisi ketmasa eskisi kanalda qoladi. Eski post o'chmasa (48 soatdan eski / boshqa bot
    yuborgan) — bot uni tahrirlamaydi, adminga «eski postni qo'lda o'chiring» + havola (foydalanuvchi javobi 1B, 2026-10-17)."""
    elon, models = elon_cache_get(num)
    if not elon:
        return None, "e'lon topilmadi"
    mid = kanal_msg_id(elon)
    postlar = kanal_postlar(elon)   # MS3.1: hamma kanaldagisi
    toplamlar = [(c, m) for y, c, m in postlar if post_toplammi(elon, models, y, c, m)]
    eskilar = [p for p in postlar if (p[1], p[2]) not in toplamlar]
    yangi, xato = kanal_post(num, yonalish or (_POST_YON.get(int(mid)) if mid else None))
    if yangi:
        for chat, m in toplamlar:
            toplam_tahrir(m, chat)   # BUGUN31: eski to'plamdan chiqdi (id endi yangi post'niki) — to'plam qayta yasaladi
    if yangi and eskilar:
        _eski_ochir(eskilar, f'№{num}')
    return yangi, xato


# ── To'plam (case / part / accessory; BUGUN31: saytda belgilangan har qanday e'lonlar) ──
TUR_TARTIB = ('phone', 'camera', 'accessory', 'case', 'part')
# B28: admin kollajga o'tkazgan postlar. 3238 (Owner 2026-10-29): xotirada emas — e'lonning channel_message_id sida post id
# oxirida «k» («a123k», «mobile:a123k»): bot qayta yonsa ham keyingi tahrirda kollaj qoladi. Sayt id'ni faqat bor-yo'qligiga
# qaraydi; kollajmi postning hamma e'loniga qaraydi. 3242 (Owner): to'plam postida belgi bitta e'londa edi — u e'lon boshqa postga
# ko'chsa («Yana keldi» / id tozalandi) qolganlar posti keyingi tahrirda slaydga qaytardi. Endi belgi HAMMA e'longa qo'yiladi, eski
# (bitta «k» li) post uchun — «k» li e'lon ko'chganda belgi qolganlarga o'tadi (kanal_id_yoz). Olinishi — faqat «↩ Qaytarish» bilan.
# 3244 (Owner 2026-10-29): kollaj HOZIRCHA O'CHIQ — kollajda logo / «keyingisi» tugmasi chetga kirib qoladi, faqat 4 rasm.
# Kod o'chirilmagan: False — Kollajlar mavzusiga nusxa, «🖼 Kollajga o'tkazish» / «✅ Kanalda shunga o'tkazish» tugmasi yo'q,
# eski tugma bosilsa «Kollaj hozircha o'chiq»; kanal posti doim slayd (eski «k» belgisi ham slayd). Qaytarish — True qilish.
KOLLAJ_YOQIQ = False


def _id_kollaj(qiymat, mid, kollaj=None):
    """channel_message_id dagi shu post (mid, hozirgi rejim) tokenining «k» belgisi. → (belgi bormi, qiymat);
    kollaj=True / False — qiymatda belgi qo'yilgan / olingan."""
    bor, out = False, []
    for qism in re.split(r'[\s,;]+', str(qiymat or '').strip()):
        y, ikki_nuqta, m = qism.rpartition(':')
        t = re.fullmatch(r'(a?)(\d{1,12})(?:\.0*)?(k?)', m.strip())
        if t and int(t.group(2)) == int(mid) and bool(t.group(1)) == bool(MAIN_KANALLAR):
            bor = bor or bool(t.group(3))
            if kollaj is not None:
                qism = f"{y}{ikki_nuqta}{t.group(1)}{t.group(2)}{'k' if kollaj else ''}"
        if qism:
            out.append(qism)
    return bor, ' '.join(out)


def _kollaj_belgi(mid):
    """Jadvaldagi «k» belgisi bormi (KOLLAJ_YOQIQ ga qaramaydi)."""
    items, _ = _mid_elonlar(mid, hammasi=True)
    return any(_id_kollaj(e.get('channel_message_id'), mid)[0] for e in items)


def kollajmi(mid):
    """Kanal posti kollaj ko'rinishidami (jadvaldagi belgi bo'yicha). 3244: kollaj o'chiq — doim slayd."""
    return KOLLAJ_YOQIQ and _kollaj_belgi(mid)


def kollaj_belgila(mid, kollaj):
    """Belgini qo'yadi / oladi — postning HAMMA e'lonida (3242). True — jadvalga yozildi (xotiraga — har holda)."""
    items, _ = _mid_elonlar(mid, hammasi=True)
    ok = True
    for e in items:
        bor, yangi = _id_kollaj(e.get('channel_message_id'), mid, kollaj)
        if bor != kollaj and yangi:
            ok = kanal_id_yoz(int(float(e.get('num', 0) or 0)), yangi) and ok
    return ok


def _tur_kalit(e, models):
    t = elon_turi(e, models)
    return (TUR_TARTIB.index(t) if t in TUR_TARTIB else len(TUR_TARTIB), -int(float(e.get('num', 0) or 0)))


def _toplam_items(shart):
    with _elon_cache_lock:
        items = list(_ELON_CACHE['by_num'].values())
        models = dict(_ELON_CACHE['models'])
    out = [e for e in items if elon_status(e) not in ('deleted', 'waited') and elon_turi(e, models) in TOPLAM_TURLAR and shart(e)]
    out.sort(key=lambda e: _tur_kalit(e, models))
    return out, models


def toplam_elonlar():
    """Hali kanalga chiqmagan (id yo'q) faol case/part/accessory e'lonlar."""
    return _toplam_items(lambda e: not kanal_msg_id(e))


def _mid_elonlar(mid, hammasi=False, chat=None):
    """Shu postga (channel_message_id) yozilgan e'lonlar — har qanday tur. hammasi=False — faqat faollari.
    3403: message_id har kanalda o'zicha sanaladi (Mobile'dagi 300 va Camera'dagi 300 — boshqa-boshqa post), shuning uchun
    solishtirish (kanal, id) bo'yicha. chat yo'q — umumiy kanaldagi post (faqat id saqlagan eski tugmalar)."""
    chat = chat or (umumiy_kanal() if MAIN_KANALLAR else None)
    with _elon_cache_lock:
        items = list(_ELON_CACHE['by_num'].values())
        models = dict(_ELON_CACHE['models'])
    out = [e for e in items if any(m == int(mid) and chat in (None, c) for _, c, m in kanal_postlar(e))
           and (hammasi or elon_status(e) not in ('deleted', 'waited'))]
    out.sort(key=lambda e: _tur_kalit(e, models))
    return out, models


def post_toplammi(elon, models, y, chat, mid):
    """Shu kanaldagi post to'plammi: case/part/accessory (/toplam) yoki shu (kanal, id) ga 2+ e'lon yozilgan (B29)."""
    # BUGUN251: rang guruhidagi e'lonning o'z posti (Ranglarni alohida) — oddiy post; to'plam faqat id umumiy bo'lsa
    # 3184.5: id «mobile:123» — o'z alohida posti (kanal_post), to'plam emas
    if not y and not guruh_idsi(elon) and elon_turi(elon, models) in TOPLAM_TURLAR:
        return True
    return len(_mid_elonlar(mid, hammasi=True, chat=chat)[0]) > 1


def toplam_postmi(elon, models):
    """E'lonning biror posti to'plammi (post_toplammi)."""
    postlar = kanal_postlar(elon)
    if not postlar:
        return not guruh_idsi(elon) and elon_turi(elon, models) in TOPLAM_TURLAR
    return any(post_toplammi(elon, models, *p) for p in postlar)


def _narx_son(e):
    try:
        return float(str(e.get('price', '') or '').strip())
    except Exception:
        return None


def toplam_seriya(items, models_by_id):
    """B34 (BUGUN42): to'plamdagi HAMMA e'lon bitta telefon seriyasiga tegishli bo'lsa — o'sha seriya nomi (uz, ru), aks holda None.
    Tovar seriyasi: modelda `mos` bo'lsa — mos modellarning seriyalari (g'ilof «Pixel 10 / 10 Pro» → Pixel 10), yo'q bo'lsa —
    modelning o'z seriyasi (telefon). Umumiy seriya aniq bitta bo'lsa — sarlavhaga (foydalanuvchi: «Pixel 10 seriyasi,
    9 seriyasi, 8 seriyasi qilib ham jo'natish kerak»)."""
    series = _ELON_CACHE.get('series') or []
    umumiy = None
    for e in items:
        model = models_by_id.get(str(e.get('specId', '') or ''), {})
        mids = mos_expand(model.get('mos'), models_by_id, series) if parse_mos(model.get('mos')) else {str(e.get('specId', '') or '')}
        sers = {str((models_by_id.get(m) or {}).get('series', '') or '') for m in mids} - {''}
        umumiy = sers if umumiy is None else umumiy & sers
        if not umumiy:
            return None
    if not umumiy or len(umumiy) != 1:
        return None
    ser = next((s for s in series if str(s.get('key', '')) == next(iter(umumiy))), None)
    if not ser or ser_type(ser) not in ('phone', 'camera'):
        return None
    uz = str(ser.get('labelUz') or '').strip()
    return (uz, str(ser.get('labelRu') or uz).strip()) if uz else None


# ── 4909: Sardor saytida qo'lda o'zgargan karta (nomi, narxi, tavsifi, rasmi) — post o'sha holida chiqadi.
#    Manba — Store varag'i (Kanal / TashComp), `qolda` — qo'lda o'zgargan maydonlar. O'qilmasa — oxirgi nusxa. ──
KARTA_KESH_S = 600
_KARTALAR = {j: {'r': [], 't': 0.0, 'u': 0.0} for j in ('kanal', 'tc')}
_KARTALAR_QULF = threading.Lock()


def kartalar_yukla(joy, eskisi_s=0):
    """Store kartalari → xotira. True — eskisi_s dan yangi nusxa bor."""
    k = _KARTALAR[joy]
    with _KARTALAR_QULF:
        if eskisi_s and time.time() - k['t'] < eskisi_s:
            return True
        k['u'] = time.time()
        d = _kk_sheet('kartalarOl', timeout=60, joy=joy)
        r = ((d or {}).get('kartalar') or {}).get(joy) if d and d.get('ok') else None
        if not isinstance(r, list):
            return False
        k['r'], k['t'] = [x for x in r if isinstance(x, dict)], time.time()
        return True


def _karta_num(k):
    v = k.get('num')
    return {int(n) for n in (v if isinstance(v, list) else re.findall(r'\d+', str(v or ''))) if str(n).isdigit()}


def karta_top(joy, nums, yangila=True):
    """Shu e'lon(lar) kartasi yoki None. Guruhda a'zosi o'zgargan bo'lsa — eng ko'p mos kelgani."""
    k = _KARTALAR[joy]
    if yangila and time.time() - k['t'] > KARTA_KESH_S and time.time() - k['u'] > 60:
        if k['t']:
            _fonda(kartalar_yukla, joy)
        else:
            kartalar_yukla(joy, KARTA_KESH_S)
    t = {int(n) for n in nums if str(n).isdigit()}
    eng, soni = None, 0
    for x in k['r']:
        a = _karta_num(x)
        if a == t:
            return x
        if len(t) > 1 and len(a) > 1 and len(a & t) > soni:
            eng, soni = x, len(a & t)
    return eng if soni * 2 > len(t) else None


def _karta_qolda(k):
    """Qo'lda o'zgargan maydonlar: {nomi, narx (son), spec, rasm: [url]}."""
    if not k:
        return {}
    try:
        q = json.loads(k.get('qolda') or '{}')
    except (TypeError, ValueError):
        return {}
    if not isinstance(q, dict):
        return {}
    out = {}
    for m in ('nomi', 'spec'):
        v = str(k.get(m) or '').strip()
        if m in q and v:
            out[m] = v
    if 'narx' in q:
        sonlar = re.findall(r'\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)?', str(k.get('narx') or ''))
        if len(sonlar) == 1:
            out['narx'] = float(re.sub(r'[ \u00a0]', '', sonlar[0]).replace(',', '.'))
    if 'rasm' in q:
        r = k.get('rasm')
        r = [u.strip() for u in (r if isinstance(r, list) else str(r or '').split('\n')) if str(u).strip()]
        if r:
            out['rasm'] = r
    return out


def _rasm_belgili(rasmlar, azolar):
    """Karta rasmlari toza havola — suv belgisi joyi (#nb=) e'londagi asl rasmdan qaytariladi."""
    asl = {belgi_ajrat(u)[0]: u for e in azolar for u in _images_xom(e)}
    return [asl.get(belgi_ajrat(u)[0], u) for u in rasmlar]


def _narx_qoy(e, narx):
    e['price'], e['oldPrice'] = f'{narx:g}', ''


def _spec_qoy(models, azolar, spec):
    models = dict(models)
    for e in azolar:
        sid = str(e.get('specId', '') or '')
        models[sid] = dict(models.get(sid) or {}, specUz=spec, specRu=spec)
    return models


def _karta_ustiga(elon, models, joy):
    """Bitta e'lon posti: (elon, models) nusxasi — qo'lda o'zgargani bilan. O'zgarmagan bo'lsa — o'zi."""
    q = _karta_qolda(karta_top(joy, [_gnum(elon)]))
    if not q:
        return elon, models
    e = dict(elon)
    if 'nomi' in q:
        e['nameUz'], e['nameRu'], e['toliqNom'] = q['nomi'], q['nomi'], '1'
    if 'narx' in q:
        _narx_qoy(e, q['narx'])
    if 'rasm' in q:
        e['images'] = _rasm_belgili(q['rasm'], [elon])
    return e, _spec_qoy(models, [e], q['spec']) if 'spec' in q else models


def _guruh_ustiga(g, azolar, models, joy):
    """Guruh posti (rang guruhi yoki TashComp guruhi) — qo'lda o'zgargani bilan."""
    if not azolar or (joy != 'tc' and not (g or {}).get('id')):
        return g, azolar, models
    q = _karta_qolda(karta_top(joy, [_gnum(e) for e in azolar]))
    if not q:
        return g, azolar, models
    g = dict(g)
    if 'nomi' in q:
        g['nomUz'] = g['nomRu'] = q['nomi']
    if 'rasm' in q:
        g['rasmlar'] = _rasm_belgili(q['rasm'], azolar)
    if 'narx' in q:
        azolar = [dict(e) for e in azolar]
        for e in azolar:
            _narx_qoy(e, q['narx'])
    return g, azolar, _spec_qoy(models, azolar, q['spec']) if 'spec' in q else models


def _toplam_ustiga(items, models):
    """To'plam posti (guruhsiz bir nechta e'lon): nomlar «A + B», rasmlar — e'lonlar tartibida."""
    if len(items) < 2:
        return items, models
    k = karta_top('kanal', [_gnum(e) for e in items])
    q = _karta_qolda(k)
    if not q or _karta_num(k) != {_gnum(e) for e in items}:
        return items, models
    tart = [int(n) for n in k['num']] if isinstance(k.get('num'), list) else [_gnum(e) for e in items]
    nomlar = [x.strip() for x in q.get('nomi', '').split(' + ')]
    out = []
    for e in items:
        i, e = tart.index(_gnum(e)), dict(e)
        if 'nomi' in q and len(nomlar) in (1, len(items)):
            e['nameUz'] = e['nameRu'] = nomlar[i if len(nomlar) > 1 else 0]
            e['toliqNom'] = '1'
        if 'narx' in q:
            _narx_qoy(e, q['narx'])
        if 'rasm' in q and len(q['rasm']) == len(items):
            e['images'] = _rasm_belgili([q['rasm'][i]], [e])
        out.append(e)
    return out, _spec_qoy(models, out, q['spec']) if 'spec' in q else models


def karta_belgila(joy, royxat):
    """Store kartasiga natija (post) yoki yangi matn. royxat — [{num: [...], ...}]."""
    try:
        r = req.post(SHEET_URL, data=json.dumps({'action': 'kartaMosla', 'joy': joy, 'key': API_KEY, 'royxat': royxat}),
                     headers={'Content-Type': 'text/plain'}, timeout=60)
        return bool((r.json() or {}).get('ok'))
    except Exception as e:
        logger.error(f'karta_belgila {joy}: {type(e).__name__}')   # URL / kalit logga tushmaydi
        return False


def build_toplam_html(items, models_by_id, kollaj=False):
    """To'plam posti — A17 (a) QISQA e'lon (BUGUN31; ilgari 50 ta e'lon nomma-nom — «chuvalchangdek po'ta»):
    rasm (slayd 10 tagacha / kollaj 4), «📦 Yangi keldi», «N ta tovar · min–max$»;
    5 tagacha — har biri bir qator (№, nom, narx), ko'p bo'lsa — tur bo'yicha soni; to'liq ro'yxat saytda.
    Tugmalar — postdagi turlar bo'limi (startapp=<tab>) + «Saytni ochish»."""
    items, models_by_id = _toplam_ustiga(items, models_by_id)   # 4909
    rasmlar, src = [], {}
    for e in items:
        r = rasm_joylari(e)
        if r and r[0][0] not in rasmlar:
            rasmlar.append(r[0][0])
            src[r[0][0]] = belgili(r[0][0], r[0][1] if len(rasmlar) == 1 else 'yoq', KANAL_RASM_TR)   # #4107: logo faqat 1-rasmda
    media = rich_media(rasmlar, kollaj, src)
    BOSH = '<p> </p>'
    guruh = {}
    for e in items:
        guruh.setdefault(elon_turi(e, models_by_id), []).append(e)
    turlar = [t for t in TUR_TARTIB if t in guruh]

    narxlar = [n for n in (_narx_son(e) for e in items if elon_status(e) != 'sold') if n]
    fmt = lambda n: ('%g' % n)
    oraliq = ''
    if narxlar:
        lo, hi = min(narxlar), max(narxlar)
        oraliq = f' · <b>{fmt(lo)}$</b>' if lo == hi else f' · <b>{fmt(lo)}–{fmt(hi)}$</b>'
    jami = f'<p>{len(items)} ta tovar / {len(items)} шт.{oraliq}</p>'

    # 6510: bitta seriya aksessuari («8a + 8 + 8 Pro») — 10 tagacha ham nomma-nom (modellar ro'yxati shu yerda)
    if len(items) <= 5 or (len(items) <= 10 and set(turlar) <= set(TOPLAM_TURLAR) and toplam_seriya(items, models_by_id)):
        qatorlar = []
        for e in items:
            num = int(float(e.get('num', 0) or 0))
            model = models_by_id.get(str(e.get('specId', '') or ''), {})
            nom = html_escape(elon_nomi(e, model, 'uz'))
            price = html_escape(str(e.get('price', '') or '').replace('.0', ''))
            if elon_status(e) == 'sold':
                narx = '<s>' + (price + '$' if price else '') + '</s> ' + ('Qolmadi' if kop_donali(e) else 'Sotildi')
            else:
                narx = f'<b>{price}$</b>' if price else ''
            qold = soni_qatori(e)
            emoji = tur_belgisi(e, models_by_id)[1]   # 3422: aksessuar — o'z turi emojisi
            qatorlar.append(f'{emoji} №{num} {nom} — {narx}' + (f' · {qold.split(" / ")[0]}' if qold else ''))
        royxat = '<p>' + '<br/>'.join(qatorlar) + '</p>'
    else:
        royxat = '<p>' + '<br/>'.join(f'{TUR_NOMI[t][0]} {TUR_NOMI[t][1]} — {len(guruh[t])} ta' for t in turlar) \
                 + '<br/>Hammasi saytda / Все — на сайте</p>'

    tugma = lambda tur: f'<tg-button type="url" url="https://t.me/{BOT_USERNAME}?startapp={tur}">{TUR_NOMI[tur][0]} {TUR_NOMI[tur][1]}</tg-button>'
    qator_tugma = ''.join('<tg-button-row>' + ''.join(tugma(t) for t in turlar[i:i + 2]) + '</tg-button-row>'
                          for i in range(0, len(turlar), 2))
    # B34: bitta seriya — sarlavhada («Pixel 10 Seriyasi» / «Серия Pixel 10» — jadvaldagi labelUz / labelRu)
    seriya = toplam_seriya(items, models_by_id)
    if not seriya:
        sarlavha = '📦 Yangi keldi / Новое поступление'
    else:
        uz, ru = seriya[0].replace('Seriyasi', 'seriyasi'), seriya[1]
        if set(turlar) <= {'phone', 'camera'}:
            sarlavha = f'📱 {uz} / {ru}'
        else:
            ru = 'Для серии ' + ru[len('Серия '):] if ru.startswith('Серия ') else 'Для ' + ru
            sarlavha = f'📦 {uz} uchun / {ru}'
        sarlavha = html_escape(sarlavha)
    return (
        media
        + f'<p><b>{sarlavha}</b><br/>#toplam</p>'
        + jami
        + royxat
        + BOSH
        + qator_tugma
        + '<tg-button-row>'
          f'<tg-button type="url" style="primary" url="https://t.me/{BOT_USERNAME}?startapp=home">🛍 Saytni ochish / Открыть сайт</tg-button>'
          '</tg-button-row>'
    )


def toplam_tahrir(mid, chat=None):
    """Shu to'plam postiga kirgan (id bir xil) e'lonlar bo'yicha post qayta yasalib tahrirlanadi; hech kim qolmasa — o'chadi.
    chat — post turgan kanal (3403); yo'q — umumiy kanal."""
    chat = chat or kanal_tanla('toplam')
    items, models = _mid_elonlar(mid, chat=chat)
    if not items:
        return delete_msg(chat, mid)
    return edit_rich(chat, mid, build_toplam_html(items, models, kollaj=kollajmi(mid)))


def kollaj_tugma(mid, kollaj=False):
    """B28: admin lichkasidagi tugma (kanal postida emas — obunachilar ko'rmasin).
    3273: «🗑 Postni o'chirish» yo'q (tasodifan bosilmasin) — e'lon saytdan o'chirilsa post o'zi o'chadi; eski xabardagi
    `pochir:` tugmasi post_ochir_tugma da ishlayveradi. Kollaj o'chiq — None (tugmasiz, bir qator matn)."""
    if not KOLLAJ_YOQIQ:
        return None
    if kollaj:
        return {"inline_keyboard": [[{"text": "🎞 Slaydga qaytarish", "callback_data": f"slayd:{int(mid)}"}]]}
    return {"inline_keyboard": [[{"text": "🖼 Kollajga o'tkazish", "callback_data": f"kollaj:{int(mid)}"}]]}


def post_ochir(mid):
    """B34 (BUGUN42): kanal postini o'chiradi va unga yozilgan HAMMA e'lonning channel_message_id sini tozalaydi —
    TEST kanaldagi sinov postidan keyin e'lonlar «kanalda posti bor» bo'lib qolmasin (B27 — 93 e'lon asosiy kanalga,
    id bo'shlarini yuboradi). (True, 'N ta e'lon') / (False, sabab)."""
    mid = int(mid)
    items, _ = _mid_elonlar(mid, hammasi=True)
    postlar = kanal_postlar(items[0]) if len(items) == 1 else []
    if postlar:
        for _, chat, m in postlar:   # MS3.1: yo'nalish kanallaridagi hamma posti
            ok, xato = delete_msg(chat, m)
            if not ok:
                return False, xato
    else:
        ok, xato = delete_msg(kanal_tanla('toplam'), mid)
        if not ok:
            return False, xato
    for e in items:
        kanal_id_yoz(int(float(e.get('num', 0) or 0)), None)
    return True, f"{len(items)} ta e'lon"


def post_ochir_tugma(admin_chat, xabar_id, data):
    """«🗑 Postni o'chirish» → «Ha / Yo'q» (tasodifan bosilmasin); «Ha» — post_ochir."""
    amal, _, mid = str(data).partition(':')
    if not re.fullmatch(r'\d{1,10}', mid):
        return
    tugma = lambda kb: req.post(f'{TG_API}/editMessageReplyMarkup', json={
        'chat_id': admin_chat, 'message_id': xabar_id, 'reply_markup': kb}, timeout=10)
    try:
        if amal == 'pochir':
            tugma({"inline_keyboard": [[{"text": "✅ Ha, o'chirilsin", "callback_data": f"pochir_ha:{mid}"},
                                        {"text": "↩️ Yo'q", "callback_data": f"pochir_yoq:{mid}"}]]})
        elif amal == 'pochir_yoq':
            tugma(kollaj_tugma(mid, kollajmi(mid)) or {"inline_keyboard": []})
        elif amal == 'pochir_ha':
            ok, izoh = post_ochir(mid)
            if ok:
                tugma({"inline_keyboard": []})
                send_msg(admin_chat, f"🗑 Post o'chirildi ({kanal_tanla('toplam')}, id {mid}) — {izoh} yana «kanalga chiqmagan» bo'ldi.")
            else:
                send_msg(admin_chat, f"❌ Post o'chmadi: <code>{html_escape(izoh)}</code>")
    except Exception as e:
        logger.error(f'post_ochir_tugma: {e}')


def _toplam_korinish(items, models):
    """Post to'plam ko'rinishida yasaladimi (post_korinish va kollaj_nusxa — bir xil)."""
    return len(items) > 1 or elon_turi(items[0], models) in TOPLAM_TURLAR


def post_korinish(mid, kollaj):
    """B28: kanal postini kollaj ↔ slayd qilib tahrirlaydi (matn o'zgarmaydi). (True, '' yoki ogohlantirish) / (False, sabab)."""
    mid = int(mid)
    items, models = _mid_elonlar(mid)
    if not items:
        return False, "bu postning e'loni topilmadi (o'chirilgan yoki post boshqa)"
    eski = _kollaj_belgi(mid)
    saqlandi = eski == kollaj or kollaj_belgila(mid, kollaj)
    if _toplam_korinish(items, models):
        ok, xato = edit_rich(kanal_tanla('toplam'), mid, build_toplam_html(items, models, kollaj=kollaj))
    else:
        ok, xato = kanal_tahrir(int(float(items[0].get('num', 0) or 0)))   # MS3.1: hamma kanaldagi posti
    if not ok:
        if eski != kollaj:
            kollaj_belgila(mid, eski)
        return ok, xato
    return True, '' if saqlandi else "holat jadvalga yozilmadi — bot qayta ishga tushsa keyingi tahrirda eski ko'rinish"


def kollaj_guruh_tugma(mid, kollaj=False):
    """3238: 🖼 Kollajlar mavzusidagi nusxa tagidagi tugma. Kanal post id — callback'da (Telegram saqlaydi: bot qayta yonsa ham)."""
    if kollaj:
        return {"inline_keyboard": [[{"text": "✅ O'tkazildi · ↩ Qaytarish", "callback_data": f"kgq:{int(mid)}"}]]}
    return {"inline_keyboard": [[{"text": "✅ Kanalda shunga o'tkazish", "callback_data": f"kg:{int(mid)}"}]]}


def kollaj_nusxa(mid):
    """3238 (Owner 2026-10-29): kanalda post oddiy (slayd) qoladi, guruhning 🖼 Kollajlar mavzusiga — uning kollaj ko'rinishi
    (ovozsiz) + «✅ Kanalda shunga o'tkazish». Kollajlar mavzusi yo'q — hech narsa. (id, '') / (None, xato)."""
    if not KOLLAJ_YOQIQ:
        return None, "Kollaj hozircha o'chiq"
    if not (GURUH.get('id') and GURUH.get('kollaj')):
        return None, "Kollajlar mavzusi yo'q"
    mid = int(mid)
    items, models = _mid_elonlar(mid)
    if not items:
        return None, "e'lon topilmadi"
    joy, tugma = admin_joy('kollaj'), kollaj_guruh_tugma(mid, kollajmi(mid))
    if _toplam_korinish(items, models):
        natija = send_rich(joy, build_toplam_html(items, models, kollaj=True), disable_notification=True, tugma=tugma)
    else:
        e = items[0]
        natija = kanal_rich_yubor(int(float(e.get('num', 0) or 0)), e, models, joy, kollaj=True,
                                  yonalish=post_yonalish(e, models, mid=mid), tugma=tugma, ovozsiz=True)
    if not natija[0]:
        logger.error(f'kollaj nusxa (post {mid}): {natija[1]}')
    return natija


def kollaj_nusxa_fonda(mid):
    if KOLLAJ_YOQIQ and mid and GURUH.get('id') and GURUH.get('kollaj'):
        threading.Thread(target=kollaj_nusxa, args=(mid,), daemon=True).start()


def kollaj_almashtir(admin_chat, xabar_id, data):
    """«🖼 Kollajga o'tkazish» / «🎞 Slaydga qaytarish» (📢 Postlar) yoki «✅ Kanalda shunga o'tkazish» / «↩ Qaytarish»
    (🖼 Kollajlar, 3238) bosildi: post tahrirlanadi, tugma teskarisiga almashadi."""
    amal, _, mid = str(data).partition(':')
    if not re.fullmatch(r'\d{1,10}', mid):
        return
    kollaj = amal in ('kollaj', 'kg')
    if kollaj and not KOLLAJ_YOQIQ:   # 3244: eski tugma — javob callback'da (toast), post tegilmaydi
        return
    ok, xato = post_korinish(mid, kollaj)
    if not ok:
        send_msg(admin_chat, f"❌ Post ko'rinishi o'zgarmadi: <code>{html_escape(xato)}</code>")
        return
    if xato:
        send_msg(admin_chat, f"⚠️ Kanal posti o'zgardi, lekin {html_escape(xato)}.")
    tugma = kollaj_guruh_tugma if amal in ('kg', 'kgq') else kollaj_tugma
    try:
        req.post(f'{TG_API}/editMessageReplyMarkup', json={'chat_id': admin_chat, 'message_id': xabar_id,
                                                            'reply_markup': tugma(mid, kollaj) or {"inline_keyboard": []}}, timeout=10)
    except Exception as e:
        logger.error(f'kollaj tugmasi: {e}')


def toplam_guruhlari(items, models):
    """3403: to'plam kanallarga bo'linadi — {kanal: (yo'nalish, [e'lonlar])}. Ikki yo'nalishli e'lon ikkala kanalda
    (kanal_post kabi); ikki yo'nalish bitta kanalga tushsa — bir marta."""
    out = {}
    for e in items:
        bor = set()
        for y in [y for y in elon_yonalishlar(e, models) if y in YON_KANAL] or ['mobile']:
            chat = kanal_tanla('toplam', y)
            if chat not in bor:
                bor.add(chat)
                out.setdefault(chat, (y, []))[1].append(e)
    return out


def kanal_toplam(nums, birga=False):
    """B29 (A18 a): saytda belgilangan e'lonlar → har kanalga BITTA to'plam posti (3403: o'z yo'nalishi kanaliga; turli
    yo'nalish — har kanalga o'zinikilar, kanalga bittasi tushsa — o'sha e'lonning oddiy posti).
    Kanalda posti bor / chala / o'chirilgan / OLX e'lon o'tkazib yuboriladi (ikki marta chiqmasin).
    Bitta qolsa va u telefon/kamera bo'lsa — oddiy post (kanal_post).
    birga (6510): tasdiqlangan guruh kartasi — rang guruhidagi e'lon ham shu postga kiradi (guruhning o'z posti bo'lmasa).
    id: hammasi umumiy kanalda — eskicha «a123»; boshqa kanalga ketsa — «camera:a123» (ikki kanalda — «mobile:a5 pc:a7»).
    Natija: (mid, xato, yuborilgan nomerlar, [{'num', 'sabab'}]); mid — birinchi chiqqan post."""
    tanlangan, otkazildi, models = [], [], {}
    for n in dict.fromkeys(str(x) for x in nums):
        elon, md = elon_cache_get(n)
        models = md or models
        if not elon or elon_status(elon) in ('deleted', 'waited'):
            otkazildi.append({'num': int(n), 'sabab': "topilmadi yoki chala / o'chirilgan"})
        elif kanal_msg_id(elon):
            otkazildi.append({'num': int(n), 'sabab': 'kanalda posti bor'})
        elif 'olx' in elon_yonalishlar(elon, models):   # 3228: yashirin bo'lim — kanal_post kabi
            otkazildi.append({'num': int(n), 'sabab': "OLX e'loni kanalga chiqmaydi"})
        elif guruh_idsi(elon) and not (birga and not _guruh_postlimi(elon)):   # BUGUN251: rang guruhi o'z posti bilan chiqadi
            otkazildi.append({'num': int(n), 'sabab': "rang guruhida — guruh blokidan «Kanalga»"})
        else:
            tanlangan.append(elon)
    if not tanlangan:
        return None, "yuboriladigan e'lon yo'q", [], otkazildi
    tanlangan.sort(key=lambda e: _tur_kalit(e, models))
    yuborildi = [int(float(e.get('num', 0) or 0)) for e in tanlangan]
    if len(tanlangan) == 1 and elon_turi(tanlangan[0], models) not in TOPLAM_TURLAR:
        mid, xato = kanal_post(yuborildi[0])
        return mid, xato, (yuborildi if mid else []), otkazildi
    guruhlar = toplam_guruhlari(tanlangan, models)
    if list(guruhlar) == [kanal_tanla('toplam')]:
        mid, xato = send_rich(kanal_tanla('toplam'), build_toplam_html(tanlangan, models))
        if not mid:
            return None, xato, [], otkazildi
        for n in yuborildi:
            kanal_id_yoz(n, mid)
        return mid, '', yuborildi, otkazildi
    postlar, xatolar = {}, []
    for chat, (y, items) in guruhlar.items():
        if len(items) == 1:
            m, x = kanal_rich_yubor(int(float(items[0].get('num', 0) or 0)), items[0], models, chat, yonalish=y)
        else:
            m, x = send_rich(chat, build_toplam_html(items, models))
        if not m:
            xatolar.append(f'{chat}: {x}')
            logger.error(f'kanal_toplam → {chat}: {x}')
            continue
        for e in items:
            postlar.setdefault(int(float(e.get('num', 0) or 0)), []).append((y, int(m)))
    if not postlar:
        return None, '; '.join(xatolar), [], otkazildi
    for n, p in postlar.items():
        kanal_id_yoz(n, ' '.join(_tok(y, m) for y, m in p))
    otkazildi += [{'num': n, 'sabab': 'kanalga ketmadi'} for n in yuborildi if n not in postlar]
    if xatolar:
        send_msg(admin_joy('post'), f"⚠️ To'plam ba'zi kanalga chiqmadi: <code>{html_escape('; '.join(xatolar))}</code>")
    return next(iter(postlar.values()))[0][1], '', [n for n in yuborildi if n in postlar], otkazildi


def build_katalog_html():
    """Qadaladigan «Katalog» posti — bo'lim tugmalari (startapp=<tab>), sayt tugmasi."""
    tugma = lambda tur: f'<tg-button type="url" url="https://t.me/{BOT_USERNAME}?startapp={tur}">{TUR_NOMI[tur][0]} {TUR_NOMI[tur][1]}</tg-button>'
    return (
        '<p><b>🗂 KATALOG / КАТАЛОГ</b><br/>Bo\'limni tanlang — sayt shu bo\'limda ochiladi<br/>Выберите раздел — сайт откроется на нём</p>'
        + '<tg-button-row>' + tugma('phone') + tugma('camera') + '</tg-button-row>'
        + '<tg-button-row>' + tugma('accessory') + '</tg-button-row>'
        + '<tg-button-row>' + tugma('case') + tugma('part') + '</tg-button-row>'
        + '<tg-button-row>'
          f'<tg-button type="url" style="primary" url="https://t.me/{BOT_USERNAME}?startapp=home">🛍 Saytni ochish / Открыть сайт</tg-button>'
          '</tg-button-row>'
    )


# Admin lichkasidagi tasdiq: kalit → {'tur': 'toplam'|'katalog', 'html': ..., 'nums': [...]}
_KANAL_KUTMOQDA = {}


def kanal_taklif(admin_chat, tur):
    """/toplam yoki /katalog: postni AVVAL adminga ko'rsatadi, «Kanalga yuborish» tugmasi bilan."""
    if tur == 'toplam':
        items, models = toplam_elonlar()
        if not items:
            send_msg(admin_chat, "📭 Kanalga chiqmagan aksessuar / g'ilof / ehtiyot qism yo'q.")
            return
        html, nums = build_toplam_html(items, models), [int(float(e.get('num', 0) or 0)) for e in items]
        izoh = f"🧩 To'plam: {len(items)} ta e'lon (№{', №'.join(str(n) for n in nums)})"
    else:
        html, nums = build_katalog_html(), []
        izoh = "🗂 Katalog posti — kanalga yuborilib QADALADI"
    mid, xato = send_rich(admin_chat, html)
    if not mid:
        send_msg(admin_chat, f"❌ Ko'rsatib bo'lmadi: <code>{html_escape(xato)}</code>")
        return
    key = f'{tur}{int(time.time())}'
    _KANAL_KUTMOQDA[key] = {'tur': tur, 'html': html, 'nums': nums}
    kanal = ', '.join(kanal_nomi(c) for c in toplam_guruhlari(items, models)) if tur == 'toplam' else kanal_tanla(tur)
    send_msg(admin_chat, izoh + f"\nKanal: {kanal}", {"inline_keyboard": [[
        {"text": "✅ Kanalga yuborish", "callback_data": f"kanal_ok:{key}"},
        {"text": "❌ Bekor", "callback_data": f"kanal_no:{key}"}]]})


def kanal_tasdiq(admin_chat, key, ok):
    p = _KANAL_KUTMOQDA.pop(key, None)
    if not p:
        send_msg(admin_chat, "⌛ Bu taklif eskirgan — buyruqni qayta yuboring.")
        return
    if not ok:
        send_msg(admin_chat, "❌ Bekor qilindi.")
        return
    if p['tur'] == 'toplam':   # 3403: o'z yo'nalishi kanaliga — saytdagi to'plam bilan bitta yo'l
        mid, xato, yuborildi, _ = kanal_toplam(p['nums'])
        if not mid:
            send_msg(admin_chat, f"❌ Kanalga ketmadi: <code>{html_escape(xato)}</code>")
            return
        nomlar = ', '.join(kanal_nomi(c) for c in elon_kanallari(yuborildi))
        send_msg(admin_chat, f"✅ To'plam kanalga chiqdi — {nomlar} (id {mid}), {len(yuborildi)} ta e'longa yozildi.", kollaj_tugma(mid))
        kollaj_nusxa_fonda(mid)
    else:
        kanal = kanal_tanla(p['tur'])
        mid, xato = send_rich(kanal, p['html'])
        if not mid:
            send_msg(admin_chat, f"❌ Kanalga ketmadi: <code>{html_escape(xato)}</code>")
            return
        try:
            req.post(f'{TG_API}/pinChatMessage', json={'chat_id': kanal, 'message_id': mid, 'disable_notification': True}, timeout=15)
        except Exception as e:
            logger.error(f'pinChatMessage: {e}')
        send_msg(admin_chat, f"✅ Katalog posti kanalga chiqdi va qadaldi (id {mid}).")


def kanal_sinxron(eski, yangi):
    """Sayt (admin) e'lonni saqlaganda: o'chirilgan → post o'chadi; post bor → tahrir;
    yangi phone/camera (waited→active yoki yangi) → adminga «📣 Kanalga yuborish» TAKLIFI (3452: o'zi yubormaydi).
    3452: tahrir rad etilsa — YANGI POST YO'Q; post kanalda yo'q bo'lsa e'lon «kanaldan o'chirilgan» deb belgilanadi."""
    try:
        num = int(yangi['num'])
        st = elon_status(yangi)
        mid = kanal_msg_id(yangi)
        for g in {guruh_idsi(eski), guruh_idsi(yangi)} - {''}:
            guruh_yangila_keyin(g)   # BUGUN251: rang narxi / holati / nomi o'zgardi — guruh posti ham (kechiktirib, bir marta)
        if st == 'deleted':
            if mid:
                ok, xato = kanal_ochir(num)
                if not ok:
                    send_msg(admin_joy('post'), f"⚠️ №{num} kanal posti o'chmadi: <code>{html_escape(xato)}</code>")
            return 'ochir' if mid else ''
        if mid:
            ok, xato = kanal_tahrir(num)
            sabab = '' if ok else tahrir_sabab(xato)
            if sabab and not toplam_postmi(yangi, elon_cache_get(num)[1]):
                # BUGUN251: post qo'lda o'chirilgan / boshqa bot yuborgan — tahrir bo'lmaydi.
                # 3452: yangi post YUBORILMAYDI (Owner o'chirgan post qayta chiqmasin) — faqat xabar va belgi
                if sabab == 'yoq':
                    kanaldan_ochirildi_belgila(num)
                    send_msg(admin_joy('post'), f"🚫 №{num} kanalda yo'q — qayta yuborilmadi.")
                    return 'ochirildi'
                send_msg(admin_joy('post'), f"⚠️ №{num} kanal posti yangilanmadi — {TAHRIR_SABAB_MATN[sabab]}. "
                                            "Yangi post yuborilmadi.")
                return 'tahrir'
            if not ok:
                send_msg(admin_joy('post'), f"⚠️ №{num} kanal posti yangilanmadi: <code>{html_escape(xato)}</code>")
            elif eski is not None and _images_xom(eski) != _images_xom(yangi) and not toplam_postmi(yangi, elon_cache_get(num)[1]):
                # A26: rasmlar yoki suv belgisi joyi o'zgardi — OLX albomi ham yangisi bilan, JIM (narx o'zgarsa — yo'q)
                olx_albom(num, jim=True)
            return 'tahrir'
        if not _ELON_CACHE['time']:
            return ''   # xotira yuklanmagan — eskisi noma'lum, ehtiyot: avto-post yo'q
        _, models = elon_cache_get(num)
        yangi_elon = eski is None or elon_status(eski) == 'waited'
        if st == 'active' and yangi_elon and elon_turi(yangi, models) in AVTO_POST_TURLAR and not kanaldan_ochirilganmi(yangi):
            # 3452 / 4909: avto-post YO'Q, taklif tugmasi ham — Owner Sardor saytidan o'zi yuboradi
            _fonda(kanal_karta_och, [str(num)])   # 4894: kartasi ham `Kanal` varag'ida (yuborilmaydi)
            return 'taklif'
        return ''
    except Exception as e:
        logger.error(f'kanal_sinxron: {e}')
        return ''


def kanaldan_ochirildi_belgila(num):
    """3452: e'lon posti kanalda yo'q (Owner o'chirgan) — «kanaldan o'chirilgan» belgisi. Ikki kanalli e'londa tahrir
    bo'ladigan (kanalda turgan) postlar id'da qoladi, yo'qlari olib tashlanadi."""
    elon, models = elon_cache_get(num)
    postlar = kanal_postlar(elon)
    qoldi = []
    if len(postlar) > 1:
        for y, chat, m in postlar:
            if post_toplammi(elon, models, y, chat, m):
                qoldi.append((y, m))
                continue
            ok, x = kanal_rich_yubor(num, elon, models, chat, m, yonalish=y or post_yonalish(elon, models, mid=m))
            if ok or tahrir_sabab(x) != 'yoq':
                qoldi.append((y, m))
    return kanal_id_yoz(num, ' '.join([KANALDAN_OCHIRILGAN] + [_tok(y, m) for y, m in qoldi]))


def avto_post_tugma(chat, msg_id, data):
    """4909: eski taklif xabaridagi tugmalar — endi yubormaydi (kanalga faqat Sardor saytidan)."""
    try:
        req.post(f'{TG_API}/editMessageReplyMarkup', json={'chat_id': chat, 'message_id': msg_id,
                                                           'reply_markup': {"inline_keyboard": []}}, timeout=10)
    except Exception as e:
        logger.error(f'avto_post_tugma: {type(e).__name__}')
    if data.startswith('apost:'):
        send_msg(chat, "Kanalga endi Sardor saytidan yuboriladi.")


# ══════════════════════════════════════════════════════════════════════════
#  BUGUN251 (2026-10-17): RANG GURUHI — KANAL POSTI («Ranglar» 4-bosqich)
#  Guruh (sayt «Guruh qilish», Guruhlar varag'i) → kanalga BITTA post: sarlavha, narx («12$ dan» — narxlar har xil),
#  «Ranglari:» (har rang — havola), «Mosligi:» (guruh tavsifi). Rasm — guruhning umumiy rasmlari, bo'lmasa har rangning
#  1-rasmi. Post har safar ma'lumotdan qayta yasaladi (rang qo'shilsa / narx o'zgarsa — tahrir).
#  · «Ranglarni alohida ham yuborilsinmi?» Ha — avval guruh posti (havolalar saytga), keyin har rang o'z posti
#    (orasi ≥3 s, 429 — kutib qayta), oxirida guruh posti tahrir: havolalar rang postlariga. Yo'q — faqat guruh posti.
#  · Qayta yuborish: yangisi yuboriladi, eskisi o'chadi. O'chmasa (48 soatdan eski / boshqa bot) — bot tahrirlamaydi,
#    adminga «eski postni qo'lda o'chiring» + havola (foydalanuvchi javobi 1B, 2026-10-17).
#  · Tahrir rad etilsa (post qo'lda o'chirilgan / boshqa bot yuborgan) — 3452: yangi post YO'Q, adminga sababi.
#  · Kanal: env GURUH_KANAL_ID — bo'sh / «test» → TEST_CHANNEL (sukut: merge'dan keyin ham asl kanalga sinov posti
#    ketmasin); «asl» → e'lonning odatdagi kanali (post_kanal); boshqa qiymat — o'sha chat.
#    Test rejimida rang postlarining id'si Elonlar'ga YOZILMAYDI (asl kanal posti deb o'ylanmasin) — guruh id'si ichida («r»).
#  · Guruhlar.kanal_message_id — JSON {"k": kanal, "m": post id, "t": yuborilgan vaqt (epoch), "r": {num: rang posti id}}.
# ══════════════════════════════════════════════════════════════════════════
GURUH_KANAL = os.environ.get('GURUH_KANAL_ID', 'test').strip()
GURUH_ORALIQ_S = 3          # rang postlari orasi (Telegram kanalga ~20 xabar/daqiqa)
GURUH_429_URINISH = 3       # «Too Many Requests: retry after N» — necha marta kutib qayta
_GURUH_KECH_S = 8           # e'lon tahriridan keyin guruh postini yangilash — kechiktirib, bir marta (ketma-ket saqlashlar)
_GURUH_LOCK = threading.RLock()
_GURUH_FAOL = set()         # hozir yuborilayotgan / tahrirlanayotgan guruhlar
_GURUH_KUTDI = set()        # ish paytida yana o'zgargan — tugagach bir marta tahrir
_GURUH_TAYMER = {}
_uxla = time.sleep          # sinovda almashtiriladi
_taymer = threading.Timer
TAHRIR_SABAB_MATN = {
    'yoq': "post kanalda yo'q (qo'lda o'chirilgan)",
    'begona': "bu post boshqa bot yuborgan (yoki qo'lda yozilgan) — bot uni tahrirlay olmaydi",
}


def _fonda(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


def guruh_idsi(elon):
    """E'lon qaysi rang guruhida (Elonlar.guruh) — '' yo'q."""
    return str((elon or {}).get('guruh', '') or '').strip()


def guruh_test_rejim():
    return GURUH_KANAL.lower() in ('', 'test')


def guruh_kanali(azolar, models):
    """Guruh posti qaysi kanalga (GURUH_KANAL_ID; 3227 — KANAL_YOLI['guruh'])."""
    return kanal_tanla('guruh', post_yonalish(azolar[0], models) if azolar else None)


def guruh_aks_mi(azolar, models):
    """4894: rang guruhi — mobil aksessuar (hamma a'zosi)? Bunday guruh posti kanalga emas, aksessuar guruhi mavzusiga (6209)."""
    return bool(azolar) and not guruh_test_rejim() and all(
        elon_turi(e, models) in TOPLAM_TURLAR and post_yonalish(e, models) == 'mobile' for e in azolar)


def post_havola(chat, mid):
    """Kanal posti havolasi: @kanal → t.me/kanal/123; -100… (yopiq) → t.me/c/…/123; noma'lum — ''."""
    c = str(chat or '').strip()
    if not mid:
        return ''
    if c.startswith('@'):
        return f'https://t.me/{c[1:]}/{int(mid)}'
    if c.startswith('-100') and c[4:].isdigit():
        return f'https://t.me/c/{c[4:]}/{int(mid)}'
    return ''


def guruh_kanal_oqi(g):
    """Guruhlar.kanal_message_id → {'k', 'm', 't', 'r'}; post yo'q — {}. Oddiy son — POST_CHANNEL'dagi post."""
    v = (g or {}).get('kanal_message_id')
    if isinstance(v, str) and v.strip().startswith('{'):
        try:
            v = json.loads(v)
        except Exception:
            v = None
    if isinstance(v, dict):
        try:
            m = int(float(v.get('m')))
        except Exception:
            return {}
        r = {}
        for k, x in (v.get('r') or {}).items() if isinstance(v.get('r'), dict) else []:
            try:
                r[str(int(float(k)))] = int(float(x))
            except Exception:
                pass
        return {'k': str(v.get('k') or POST_CHANNEL), 'm': m, 't': int(float(v.get('t') or 0)), 'r': r}
    try:
        m = int(float(str(v).strip()))
    except Exception:
        return {}
    return {'k': POST_CHANNEL, 'm': m, 't': 0, 'r': {}} if m > 0 else {}


def tahrir_sabab(xato):
    """Tahrir xatosi: 'yoq' — post o'chirilgan, 'begona' — botniki emas (eski bot / qo'lda), '' — boshqa (tarmoq…)."""
    x = str(xato or '').lower()
    if 'message to edit not found' in x or 'message_id_invalid' in x or 'message not found' in x:
        return 'yoq'
    if "can't be edited" in x or 'message_author_required' in x:
        return 'begona'
    return ''


def _retry_after(xato):
    m = re.search(r'retry after (\d+)', str(xato or ''), re.I)
    return int(m.group(1)) if m else None


def _429_bilan(fn, *a):
    """Telegram «Too Many Requests: retry after N» — N soniya kutib qayta (GURUH_429_URINISH martagacha)."""
    for i in range(GURUH_429_URINISH):
        r = fn(*a)
        s = None if r[0] else _retry_after(r[1])
        if s is None or i == GURUH_429_URINISH - 1:
            return r
        _uxla(min(s, 60) + 1)
    return r


def _alohida(g):
    v = (g or {}).get('alohida')
    return v is True or str(v or '').strip().lower() in ('1', 'true', 'ha')


def _gnum(e):
    return int(float((e or {}).get('num', 0) or 0))


def guruh_ol(gid, yangila=False):
    """(guruh, a'zolar [faol / sotilgan e'lonlar, guruh tartibida], models). yangila — avval Sheets'dan qayta yuklash."""
    gid = str(gid or '').strip()
    if yangila or gid not in (_ELON_CACHE.get('guruhlar') or {}):
        elon_cache_load()
    with _elon_cache_lock:
        g = (_ELON_CACHE.get('guruhlar') or {}).get(gid)
        by_num = dict(_ELON_CACHE['by_num'])
        models = dict(_ELON_CACHE['models'])
    if not g:
        return None, [], models
    azolar = []
    for n in g.get('azolar') or []:
        try:
            e = by_num.get(str(int(float(n))))
        except Exception:
            continue
        if not e or elon_status(e) in ('deleted', 'waited') or ('guruh' in e and guruh_idsi(e) != gid):
            continue
        azolar.append(e)
    return g, azolar, models


def _guruh_nomi(g, azolar, models, lang='uz'):
    v = str((g or {}).get('nomUz' if lang == 'uz' else 'nomRu') or '').strip()
    if v or not azolar:
        return v
    return elon_nomi(azolar[0], models.get(str(azolar[0].get('specId', '') or ''), {}), lang)


# 3435 (Owner 2026-11-10): rang guruhi posti — tepada guruh rasmi (katta, doim ko'rinadi) + har rang o'z <details> blokida
#   (bosilganda ochiladi): ichida shu rangning rasmlari. Guruh rasmi yo'q — birinchi sotuvdagi rangning
#   1-rasmi tepaga; umuman rasm yo'q — post chiqmaydi, adminga xabar. Juft guruh (telefon + g'ilof) va bitta rangli post
#   o'zgarmaydi. GURUH_RANG_RASM=0 (env) — 3413 ko'rinishi (ranglar oddiy ro'yxat, rasmsiz).
GURUH_RANG_RASM = os.environ.get('GURUH_RANG_RASM', '1') != '0'
# 3435 (Owner 2026-11-11 23:10, yakuniy tartib): nomi → ranglar (blok ichida faqat rangga oid: rasmlari) → holati (bitta,
#     ranglardan pastda) → «Narxi / Цена» → aloqa va tugmalar
# 3435 (Owner 2026-11-11 23:15): boshi e'lon postidagidek — emoji + nom, «#tur #raqam», «📋 Texnik xarakteristika».
#     A — «Ranglari / Цвета» sarlavhasi yo'q; B — bor, xarakteristikadan keyin. Owner tanlaydi
GURUH_RANG_SARLAVHA = (os.environ.get('GURUH_RANG_SARLAVHA', 'A').strip().upper() or 'A')[:1]


def guruh_rasm_bormi(g, azolar):
    """Guruh postiga qo'yadigan biror rasm bormi — guruh rasmi yoki biror rangning rasmi (3435: rasmsiz post chiqmaydi)."""
    return bool(_guruh_rasmlar(g)) or any(images_of(e) for e in azolar)


def _guruh_rasmsiz_xabar(g, azolar, models):
    """3435: rasmsiz guruh posti yuborilmadi — adminga sababi. Qaytaradi: xato matni (sayt / buyruq javobi uchun)."""
    xato = "Rasm yo'q — guruhga yoki ranglarga rasm qo'shing, keyin qayta yuboring"
    send_msg(admin_joy('post'), f"🖼 Guruh «{html_escape(_guruh_nomi(g, azolar, models))}» posti kanalga chiqmadi: {xato}.")
    return xato


def _guruh_rasmlar(g):
    v = (g or {}).get('rasmlar') or []
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            v = [v]
    return [str(u).strip() for u in v if str(u or '').strip()] if isinstance(v, list) else []


def guruh_post_qur(g, azolar, models, havolalar=None, rang_rasm=None, sarlavha_rang=None, aralash=None, joy='kanal',
                   almash=None):
    """Guruh posti HTML (rich). havolalar — {num: rang posti havolasi}; yo'q rang — saytga (startapp=elon_<num>).
    rang_rasm — 3435 ko'rinishi (har rang blokida o'z rasmi); None — GURUH_RANG_RASM. Juft guruhda doim o'chiq.
    aralash=True — 4869: TashComp guruhi (turli e'lonlar) — har qatorda o'z nomi, narxi va havolasi."""
    g, azolar, models = _guruh_ustiga(g, azolar, models, joy)   # 4909
    havolalar = havolalar or {}
    # 3189 (A55): juft guruh — telefon + g'ilof / aksessuar (rang emas): «…$ dan» yo'q, har qatorda o'z nomi va narxi
    if aralash is None:
        aralash = len({elon_turi(e, models) == 'phone' for e in azolar}) > 1
    rang_rasm = (GURUH_RANG_RASM if rang_rasm is None else bool(rang_rasm)) and not aralash
    juft = [belgi_ajrat(u) for u in _guruh_rasmlar(g)]
    if not juft and rang_rasm:
        # 3435: guruh rasmi yo'q — tepaga birinchi (sotuvdagi) rangning 1-rasmi; qolgani rang bloklarida
        bor = [e for e in azolar if rasm_joylari(e)]
        sotuv = [e for e in bor if elon_status(e) != 'sold']
        juft = [rasm_joylari((sotuv or bor)[0])[0]] if bor else []
    juft = juft or [rasm_joylari(e)[0] for e in azolar if rasm_joylari(e)]
    rasmlar, src = [], {}
    for u, belgi in juft:
        if u and u not in rasmlar:
            rasmlar.append(u)
            src[u] = belgili(u, belgi if len(rasmlar) == 1 else 'yoq', KANAL_RASM_TR)   # #4107: logo faqat 1-rasmda
    media = rich_media(rasmlar[:10], False, src)

    uz, ru = _guruh_nomi(g, azolar, models, 'uz'), _guruh_nomi(g, azolar, models, 'ru')
    sarlavha = html_escape(uz) + (f' / {html_escape(ru)}' if ru and ru != uz else '')
    fmt = lambda n: '%g' % n
    faol = [e for e in azolar if elon_status(e) != 'sold']
    narxlar = [n for n in (_narx_son(e) for e in faol) if n]
    farqli = len(set(narxlar)) > 1
    if not faol:
        narx = '<p>Qolmadi / Нет в наличии</p>'
    elif not narxlar or aralash:
        narx = ''
    elif farqli:
        narx = f'<p><b>{fmt(min(narxlar))}$ dan</b> / <b>от {fmt(min(narxlar))}$</b></p>'
    else:
        narx = f'<p><b>{fmt(narxlar[0])}$</b></p>'
    if rang_rasm and faol:
        # 3435 (yakuniy): «Narxi / Цена: …» bitta qator, ranglar va holatdan keyin
        narx = ''
        if narxlar:
            n = (f'{fmt(min(narxlar))}$ dan / от {fmt(min(narxlar))}$' if farqli else f'{fmt(narxlar[0])}$')
            narx = f'<p>💰 Narxi / Цена: <b>{n}</b></p>'

    # 3189 (A62, Owner 2026-10-25): guruh posti ham TO'LIQ — narx, holati, aloqa. Holati hammasida bir xil — bitta qator,
    #     farqli — har rang qatorida
    hol = lambda e: holati_matni(e.get('condition', 'used') or 'used', str(e.get('cycle', '') or '').replace('.0', ''))
    hollar = {hol(e) for e in faol}
    holat = ''
    if len(hollar) == 1:
        cuz, cru, cem = next(iter(hollar))
        holat = (f'<p>{html_escape(cem)} Holati: <b>{html_escape(cuz)}</b><br/>'
                 f'{html_escape(cem)} Состояние: <b>{html_escape(cru)}</b></p>')

    qatorlar, bloklar = [], []   # bloklar — 3435 (rang_rasm): har rang <details> (sotilgani — oddiy qator)
    for e in azolar:
        num = _gnum(e)
        cuz = clean_color(e.get('color') or '').strip() or elon_nomi(e, models.get(str(e.get('specId', '') or ''), {}), 'uz')
        cru = clean_color(rang_ru(e)).strip()   # BUGUN260-7: colorRu bo'sh — rang lug'atidan
        nom = html_escape(cuz.upper()) + (f' / {html_escape(cru.upper())}' if cru and cru.upper() != cuz.upper() else '')
        if aralash:
            nom = html_escape(elon_nomi(e, models.get(str(e.get('specId', '') or ''), {}), 'uz'))
        if elon_status(e) == 'sold':
            qatorlar.append(f'• <s>{nom}</s> — qolmadi / нет')
            bloklar.append(f'<p>• <s>{nom}</s> — qolmadi / нет</p>')
            continue
        if rang_rasm:
            # 3435 (yakuniy): blok ichida faqat rangga oid — rasmlari (suv belgisi bilan), «Alohida» bo'lsa havola. Yopiq
            #     holatda nomi; narx farqli bo'lsa — o'z narxi, holat farqli bo'lsa — o'z holati («Holati» so'zisiz)
            p = _narx_son(e)
            url = havolalar.get(num) or ''   # «Ranglarni alohida» — rang postiga havola blok ichida
            bloklar.append(
                f'<details><summary>🎨 {nom}' + (f' — {fmt(p)}$' if farqli and p else '')
                + (f' · {html_escape(hol(e)[0])} / {html_escape(hol(e)[1])}' if len(hollar) > 1 else '') + '</summary>'
                + rich_media(images_of(e)[:10], False, belgi_src(e))
                + (f'<p><a href="{html_escape(url)}">📌 Alohida post / Отдельный пост</a></p>' if url else '')
                + '</details>')
            continue
        # 3413 (Owner 2026-11-07): rang guruhida har rangga havola YO'Q — mijoz «🛒 Sotib olish» bilan saytda guruhni ochib,
        #     rangni o'zi tanlaydi. Havola faqat juft guruhda (telefon + g'ilof) va «Ranglarni alohida» yoqilganda (rang posti)
        url = havolalar.get(num) or (f'https://t.me/{BOT_USERNAME}?startapp=elon_{num}' if aralash else '')
        p = _narx_son(e)
        qatorlar.append((f'• <a href="{html_escape(url)}">{nom}</a>' if url else f'• {nom}')
                        + (f' — {fmt(p)}$' if (farqli or aralash) and p else '')
                        + (f' · {html_escape(hol(e)[0])} / {html_escape(hol(e)[1])}' if len(hollar) > 1 else ''))
    ranglar = ('<p><b>Tanlang / Выберите:</b><br/>' if aralash else '<p><b>Ranglari / Цвета:</b><br/>') + '<br/>'.join(qatorlar) + '</p>' if qatorlar else ''
    if rang_rasm and bloklar:
        # 3435: tushuntirish yo'q (Owner); A — sarlavhasiz, B — sarlavha bilan (xarakteristikadan ajratadi)
        ranglar = ('<p><b>Ranglari / Цвета:</b></p>' if (sarlavha_rang or GURUH_RANG_SARLAVHA).upper() == 'B' else '') + ''.join(bloklar)

    izoh = html_escape(str(g.get('izoh') or '').strip()).replace('\n', '<br/>')
    izoh_ru = html_escape(str(g.get('izohRu') or '').strip()).replace('\n', '<br/>')
    mos = []
    if izoh:
        mos.append(f'<b>Mosligi:</b> {izoh}')
    if izoh_ru:
        mos.append(f'<b>Совместимость:</b> {izoh_ru}')
    mosligi = '<p>' + '<br/>'.join(mos) + '</p>' if mos else ''

    birinchi = _gnum(faol[0] if faol else (azolar[0] if azolar else {}))
    # 3413: rang guruhi — «Sotib olish» saytda guruhni rang TANLANMAGAN holda ochadi (startapp=guruh_<num>, 13-boshlash.js)
    sahifa = (f'elon_{birinchi}' if aralash else f'guruh_{birinchi}') if birinchi else 'home'
    aloqa, tugmalar = post_oxiri(sahifa, post_yonalish(azolar[0], models) if azolar else 'mobile')
    bosh = f'<p><b>{sarlavha}</b></p>'
    if rang_rasm and azolar:
        # 3435 (Owner 23:15): e'lon postidagi umumiy shakl — emoji + nom, «#tur #raqam», ochiladigan xarakteristika
        e0 = (faol or azolar)[0]
        tur = elon_turi(e0, models)
        tur_emoji = _rich_emoji('google') if tur == 'phone' else TUR_NOMI.get(tur, TUR_NOMI['phone'])[0]
        m0 = models.get(str(e0.get('specId', '') or ''), {})
        jadval = _rich_table(m0.get('specUz'), m0.get('specRu'))
        bosh = (f'<p><b>{tur_emoji} {sarlavha}</b><br/>#{tur} #{birinchi}</p>'
                + (f'<details><summary>📋 Texnik xarakteristika / Характеристики</summary>{jadval}</details>' if jadval else ''))
    return post_shablon((
        media
        + bosh
        + (ranglar + holat + narx if rang_rasm else holat + narx + ranglar)   # 3435: ranglar → holati → narxi
        + mosligi
        + ('' if rang_rasm else '<p> </p>')   # 3435: ranglar va aloqa orasida bo'sh joy yo'q
        + aloqa
        + tugmalar   # 3189: e'lon postidagi kabi — «Saytda ko'rish» o'rniga «🛒 Sotib olish» + «🛍 Boshqa e'lonlar»
    ), azolar, joy, almash)


def _guruh_havolalar(g, azolar, models, kd):
    """«Ranglarni alohida» yoqilgan bo'lsa — {num: rang posti havolasi}. Test rejimida — kd['r'] dan (Elonlar'ga yozilmagan),
    asl rejimda — e'lonning o'z posti (to'plam posti emas; guruh kanalidagisi afzal)."""
    if not _alohida(g):
        return {}
    out = {}
    for e in azolar:
        num = _gnum(e)
        if guruh_test_rejim():
            m = (kd.get('r') or {}).get(str(num))
            h = post_havola(kd.get('k'), m) if m else ''
        else:
            postlar = [] if toplam_postmi(e, models) else kanal_postlar(e)
            p = next((x for x in postlar if x[1] == kd.get('k')), postlar[0] if postlar else None)
            h = post_havola(p[1], p[2]) if p else ''
        if h:
            out[num] = h
    return out


def guruh_kanaldan_ochirilganmi(g):
    """3452: guruh posti «kanaldan o'chirilgan» ({"o":1}) — navbat uni qayta chiqarmaydi."""
    v = str((g or {}).get('kanal_message_id') or '').strip()
    if not v.startswith('{'):
        return False
    try:
        return bool(json.loads(v).get('o'))
    except Exception:
        return False


def guruh_kanal_yoz(gid, kd, alohida=None):
    """Guruh posti id'si (va «alohida») — Guruhlar varag'iga (Apps Script guruhKanal) va xotiraga. True — ok.
    3452: kd={'o': 1} — «kanaldan o'chirilgan» belgisi (post id'siz)."""
    payload = {'id': str(gid), 'kanal_message_id': json.dumps(kd, separators=(',', ':')) if kd and (kd.get('m') or kd.get('o')) else ''}
    if alohida is not None:
        payload['alohida'] = bool(alohida)
    ok = False
    if SHEET_URL:
        try:
            # 🔴 faqat bot (API_KEY) — guruh posti id'sini begona yozmasin. Logda URL yo'q (kalit bor)
            r = req.get(f'{SHEET_URL}?action=guruhKanal&key={urllib.parse.quote(API_KEY)}'
                        f'&data={urllib.parse.quote(json.dumps(payload))}', timeout=20)
            text = r.text.strip()
            d = json.loads(text[2:-1]) if text.startswith('d(') else r.json()
            ok = bool(d.get('ok'))
        except Exception as e:
            logger.error(f'guruh_kanal_yoz: {type(e).__name__}')
    with _elon_cache_lock:
        g = (_ELON_CACHE.get('guruhlar') or {}).get(str(gid))
        if g is not None:
            g['kanal_message_id'] = payload['kanal_message_id']
            if alohida is not None:
                g['alohida'] = bool(alohida)
    if not ok:
        logger.error(f'guruh_kanal_yoz: guruh {gid} id Sheets ga yozilmadi')
    return ok


def _eski_ochir(eskilar, nom, t=0):
    """Qayta yuborishdan keyin eski post(lar)ni o'chiradi [(yo'nalish, kanal, mid)]. O'chmagani — tahrirlanmaydi,
    adminga «eski postni qo'lda o'chiring» + havola (1B). True — hammasi o'chdi."""
    qoldi = []
    for _, chat, m in eskilar:
        ok, x = delete_msg(chat, m)
        if not ok:
            qoldi.append((chat, m, x))
    if not qoldi:
        return True
    sabab = '48 soatdan eski' if t and time.time() - t > 48 * 3600 else '48 soatdan eski yoki boshqa bot yuborgan'
    qatorlar = [f'• {post_havola(c, m)}' if post_havola(c, m) else f'• {html_escape(c)}, id {m}' for c, m, _ in qoldi]
    send_msg(admin_joy('post'),
             f"🧹 {html_escape(nom)}: yangi post yuborildi, eski post o'chmadi ({sabab}) — eski postni qo'lda o'chiring:\n"
             + '\n'.join(qatorlar) + f"\n<code>{html_escape(qoldi[0][2])}</code>")
    return False


def _guruh_ish(gid, fn, *a):
    """Bitta guruh ustida bir vaqtda bitta ish. Band bo'lsa — None (ish tugagach bir marta tahrir navbatga)."""
    with _GURUH_LOCK:
        if gid in _GURUH_FAOL:
            _GURUH_KUTDI.add(gid)
            return None
        _GURUH_FAOL.add(gid)
    try:
        return fn(gid, *a)
    finally:
        with _GURUH_LOCK:
            _GURUH_FAOL.discard(gid)
            qayta = gid in _GURUH_KUTDI
            _GURUH_KUTDI.discard(gid)
        if qayta:
            guruh_tahrir_fon(gid)


def _guruh_yubor(gid, alohida):
    g, azolar, models = guruh_ol(gid, yangila=True)
    if not g:
        return None, 'Guruh topilmadi', ''
    if not [e for e in azolar if elon_status(e) != 'sold']:
        return None, "Guruhda sotuvdagi rang yo'q", ''
    if GURUH_RANG_RASM and not guruh_rasm_bormi(g, azolar):
        return None, _guruh_rasmsiz_xabar(g, azolar, models), ''
    eski = guruh_kanal_oqi(g)
    chat = (aks_mavzu(azolar[0], models) if guruh_aks_mi(azolar, models) else None) or guruh_kanali(azolar, models)
    kd = {'k': str(int(chat)) if isinstance(chat, Joy) else chat, 'm': None, 't': int(time.time())}
    kd['r'] = dict(eski.get('r') or {}) if eski.get('k') == kd['k'] else {}
    html = guruh_post_qur(g, azolar, models, {})   # havolalar hozircha saytga (alohida — rang postlaridan keyin tahrir)
    mid, xato = _429_bilan(send_rich, chat, html)
    if not mid:
        return None, xato, ''
    kd['m'] = int(mid)
    guruh_kanal_yoz(gid, kd, alohida=None if alohida else False)
    if eski.get('m') and (eski['k'], eski['m']) != (kd['k'], kd['m']):
        _eski_ochir([(None, eski['k'], eski['m'])], f"Guruh «{_guruh_nomi(g, azolar, models)}»", eski.get('t'))
    return kd['m'], '', post_havola(kd['k'], kd['m'])


def guruh_yubor(gid, alohida=False):
    """Guruh posti kanalga (yangi yoki qayta). alohida — keyin fonda har rang o'z posti. (mid, xato, havola)."""
    gid = str(gid or '').strip()
    r = _guruh_ish(gid, _guruh_yubor, bool(alohida))
    if r is None:
        return None, 'Bu guruh posti hozir yuborilmoqda — biroz kuting', ''
    mid, xato, havola = r
    if mid:
        if alohida:
            _fonda(guruh_ranglar_fon, gid)
        else:
            g, azolar, models = guruh_ol(gid)
            send_msg(admin_joy('post'), f"📣 Guruh «{html_escape(_guruh_nomi(g, azolar, models))}» kanalga chiqdi"
                                        f"{' (TEST kanal)' if guruh_test_rejim() else ''}: {havola or mid}")
    return mid, xato, havola


def _guruh_ranglar(gid):
    """Har rang o'z posti (sotilgan / posti borlari o'tkaziladi), orasi ≥ GURUH_ORALIQ_S; oxirida guruh posti tahrir.
    {'yuborildi': [num], 'xatolar': [matn]}."""
    g, azolar, models = guruh_ol(gid, yangila=True)
    if not g:
        return {'yuborildi': [], 'xatolar': ['Guruh topilmadi']}
    kd = guruh_kanal_oqi(g)
    if not kd.get('m'):
        return {'yuborildi': [], 'xatolar': ["Guruh posti kanalda yo'q — avval «Kanalga»"]}
    guruh_kanal_yoz(gid, kd, alohida=True)
    g['alohida'] = True
    test = guruh_test_rejim()
    yuborildi, xatolar, birinchi = [], [], True
    for e in azolar:
        num = _gnum(e)
        if elon_status(e) == 'sold':
            continue
        if test and str(num) in kd['r']:
            continue
        if not test and kanal_msg_id(e) and not toplam_postmi(e, models):
            continue   # o'z posti bor
        if not birinchi:
            _uxla(GURUH_ORALIQ_S)
        birinchi = False
        if test:
            m, x = _429_bilan(kanal_rich_yubor, num, e, models, kd['k'])
            if m:
                kd['r'][str(num)] = int(m)
                guruh_kanal_yoz(gid, kd)
        else:
            m, x = _429_bilan(kanal_yana_keldi if kanal_msg_id(e) else kanal_post, num)   # to'plamda bo'lsa — undan chiqadi
        if m:
            yuborildi.append(num)
        else:
            xatolar.append(f'№{num}: {x}')
    with _GURUH_LOCK:
        _GURUH_KUTDI.discard(gid)   # rang postlari id'si yozilgani — quyidagi tahrir hammasini oladi
    ok, xato = guruh_tahrir(gid)
    if not ok:
        xatolar.append(f'guruh posti tahriri: {xato}')
    return {'yuborildi': yuborildi, 'xatolar': xatolar}


def guruh_ranglar_fon(gid):
    """«Ranglarni alohida yuborish» (fonda) — natija adminga."""
    try:
        r = _guruh_ish(gid, _guruh_ranglar)
        if r is None:
            send_msg(admin_joy('post'), f"⏳ Guruh {html_escape(gid)}: boshqa ish ketyapti — ranglarni keyinroq qayta yuboring.")
            return
        g, azolar, models = guruh_ol(gid)
        izoh = f"🎨 Guruh «{html_escape(_guruh_nomi(g, azolar, models))}»: {len(r['yuborildi'])} ta rang alohida yuborildi"
        izoh += (' (TEST kanal)' if guruh_test_rejim() else '') + (
            f" (№{', №'.join(str(n) for n in r['yuborildi'])})" if r['yuborildi'] else '')
        if r['xatolar']:
            izoh += '\n⚠️ ' + '\n⚠️ '.join(html_escape(x) for x in r['xatolar'])
        send_msg(admin_joy('post'), izoh)
    except Exception as e:
        logger.error(f'guruh_ranglar_fon {gid}: {e}')


# ── 3346 (Owner 2026-11-03): saytdagi «🧪 Test kanal» richagi ──
# Yoqiq bo'lsa sayt so'rovga test: true qo'shadi → «Kanalga» (PC, Mobile, Camera), belgilab «Yuborish» va guruh «Kanalga» —
# hammasi TEST kanalga (KANAL_YOLI['sinov']). Jadvalga HECH NARSA yozilmaydi (channel_message_id, Guruhlar kanal id'si):
# aks holda bot test postni asl kanaldagi post deb tahrirlab / o'chirib yurardi. Asl kanaldagi post o'chmaydi, OLX albomi yo'q.
def kanal_sinov_post(num, yonalish=None):
    """E'lon posti test kanalga — asl postdek (yo'nalish, rasm, matn), id yozilmaydi. (mid, xato)."""
    elon, models = elon_cache_get(num)
    if not elon:
        return None, "e'lon topilmadi"
    if elon_status(elon) in ('deleted', 'waited'):
        return None, "chala yoki o'chirilgan e'lon postlanmaydi"
    if 'olx' in elon_yonalishlar(elon, models):
        return None, "OLX e'loni kanalga chiqmaydi"
    return kanal_rich_yubor(num, elon, models, kanal_tanla('sinov'), yonalish=post_yonalish(elon, models, tanlangan=yonalish))


def _kor_azolar(nums, models):
    """Ko'rinish uchun a'zolar — tirik e'lonlar, berilgan tartibda. (azolar, models)."""
    azolar = []
    for n in dict.fromkeys(str(x) for x in nums):
        e, md = elon_cache_get(n)
        if e and elon_status(e) not in ('deleted', 'waited'):
            azolar.append(e)
            models = md or models
    return azolar, models


def kanal_kor(num, yonalish=None, joy='kanal', almash=None, karta=None):
    """4809 / 4893: Proverka «Kanal» va «TashComp» varag'i — post HTML'i (premium emojisiz, suv belgisisiz), yuborilmaydi.
    Guruhda bo'lsa — hamma a'zoning umumiy bitta posti. karta — Store kartasidagi a'zolar (hali chiqmagan guruh).
    {html, error, azo: [num], shablon: [postdagi shablon qatorlari]}."""
    elon, models = elon_cache_get(num)
    xato = "e'lon topilmadi" if not elon else "OLX e'loni kanalga chiqmaydi" if 'olx' in elon_yonalishlar(elon, models) else ''
    if xato:
        return {'html': '', 'error': xato}
    g, azolar = None, []
    if joy == 'tc':
        tashco_yukla()
        kalit = tashco_bolim(elon) or tashco_avto(elon, models)
        yon = post_yonalish(elon, models, TASHCO_YON.get(kalit, 'pc'))
        azolar, models = _kor_azolar(_tc_tg_azolar(_TC_JOY['h'] or _tc_sukut(), num), models)
    else:
        yon = post_yonalish(elon, models, tanlangan=yonalish)
        gid = guruh_idsi(elon)
        if gid and gid in (_ELON_CACHE.get('guruhlar') or {}):
            g, azolar, models = guruh_ol(gid)
        elif kanal_msg_id(elon):
            post = str(elon.get('channel_message_id', '') or '').strip()
            azolar = [e for e in elon_cache_hammasi()[0].values()
                      if str(e.get('channel_message_id', '') or '').strip() == post and elon_status(e) not in ('deleted', 'waited')]
            azolar.sort(key=lambda e: _tur_kalit(e, models))
    if len(azolar) < 2 and not g and karta:
        azolar, models = _kor_azolar(karta, models)
    if not any(_gnum(e) == _gnum(elon) for e in azolar):
        g, azolar = None, [elon]

    def yasa(al):
        if joy == 'tc' and len(azolar) > 1:
            g2, az2, m2 = _guruh_ustiga({'nomUz': TASHCO_NOM.get(kalit, '')}, azolar, models, 'tc')
            return guruh_post_qur(g2, az2, m2, {}, rang_rasm=False, aralash=True, almash=al)
        if g:
            return guruh_post_qur(g, azolar, models, {}, almash=al)
        if len(azolar) > 1:
            return build_toplam_html(azolar, models)
        e2, m2 = _karta_ustiga(elon, models, 'tc' if joy == 'tc' else 'kanal')
        return build_rich_html(e2, m2, premium=False, yonalish=yon, almash=al)
    asl = yasa({})
    return {'html': post_shablon(asl, azolar, joy, almash), 'error': '', 'azo': [_gnum(e) for e in azolar],
            'shablon': [q for q, b, o in POST_SHABLON if b + q + o in asl]}


# ── 4894: `Kanal` varag'i kartasi — post qanday ketsa, shunday yig'iladi; hech qayerga yuborilmaydi ──

def kanal_karta_qayer(elon, models):
    """Karta qayerga chiqadi (matn): mobil aksessuar — «Aksessuar guruhi / mavzu», boshqasi — o'z kanal(lar)i. Mavzu OCHILMAYDI."""
    aks = elon_turi(elon, models) in TOPLAM_TURLAR and aks_guruh()
    yon = post_yonalish(elon, models)
    out = []
    for y in [yon] + [y for y in elon_yonalishlar(elon, models) if y in YON_KANAL and y != yon]:
        nom = 'Aksessuar guruhi / ' + aks_mavzu_kalit(elon, models)[1] if aks and y == 'mobile' else kanal_nomi(kanal_tanla('elon', y))
        if nom not in out:
            out.append(nom)
    return ', '.join(out)


def _karta_narx(azolar):
    n = sorted({x for x in map(_narx_son, azolar) if x and x > 0})
    return '' if not n else f'{n[0]:g}$' if len(n) == 1 else f'{n[0]:g}–{n[-1]:g}$'


def _karta_nomi(e, models):
    return elon_nomi(e, models.get(str(e.get('specId', '') or ''), {}))


def kanal_karta_qatori(azolar, models, gid=''):
    """Bitta karta qatori (Apps Script kartaOch, joy='kanal'). gid — rang guruhi: matni guruh postiniki."""
    g = (_ELON_CACHE.get('guruhlar') or {}).get(gid) if gid else None
    rasm = list(dict.fromkeys(u for e in azolar for u in (images_of(e) if len(azolar) == 1 else images_of(e)[:1])))
    if g:
        html, nomi = guruh_post_qur(g, azolar, models, {}), _guruh_nomi(g, azolar, models)
    elif len(azolar) == 1:
        e2, m2 = _karta_ustiga(azolar[0], models, 'kanal')   # 4909: matn — qo'lda o'zgargani bilan; ustunlar — Store'niki
        html = build_rich_html(e2, m2, premium=False, yonalish=post_yonalish(azolar[0], models))
        nomi = _karta_nomi(azolar[0], models)
    else:
        html, nomi = build_toplam_html(azolar, models), ' + '.join(dict.fromkeys(_karta_nomi(e, models) for e in azolar))
    specs = list(dict.fromkeys(str((models.get(str(e.get('specId', '') or ''), {}) or {}).get('specUz') or '').strip() for e in azolar))
    narx = _karta_narx(azolar)
    kam = [n for n, bor in (('nomi', nomi), ('narxi', narx), ('rasmi', rasm), ('matni uzun', len(html or '') <= KARTA_MATN_MAX)) if not bor]
    x = {'num': [_gnum(e) for e in azolar], 'nomi': nomi, 'narx': narx, 'spec': '\n\n'.join(s for s in specs if s), 'izoh': html or '',
         'rasm': rasm, 'qayer': kanal_karta_qayer(azolar[0], models), 'kam': kam}
    m = guruh_kanal_oqi(g).get('m') if g else None
    if m:
        x['post'] = str(m)
    return x


KARTA_MATN_MAX = 9000   # AppScript KARTA_KOR.izoh


def _guruh_postlimi(elon):
    """E'lonning rang guruhi kanalda o'z postiga ega yoki posti o'chirilgan — boshqa postga qo'shilmaydi."""
    gid = guruh_idsi(elon)
    if not gid or gid not in (_ELON_CACHE.get('guruhlar') or {}):
        return False
    g = guruh_ol(gid)[0]
    return bool(guruh_kanal_oqi(g).get('m') or guruh_kanaldan_ochirilganmi(g))


def kanal_karta_royxat(nums, guruh=False, birga=False):
    """Nomerlar → (karta qatorlari, [{'num', 'sabab'}]). Rang guruhi — bitta karta; kanalda bitta postda turganlari — bitta karta;
    guruh=True — qolganlari har joyga (kanal / mavzu) bitta karta, aks holda har biri alohida.
    birga=True (6510) — berilganlar bitta e'lon: turli rang guruhidagilari ham bitta kartada (hammasi bitta guruhda bo'lsa — guruh kartasi)."""
    toda, otkazildi, models = {}, [], {}
    if birga:
        gidlar = {guruh_idsi(e) if e else '' for e in (elon_cache_get(str(n))[0] for n in nums)}
        birga = len(gidlar) > 1 or gidlar == {''}
    for n in dict.fromkeys(str(x) for x in nums):
        e, md = elon_cache_get(n)
        models = md or models
        st = elon_status(e) if e else 'deleted'
        post = str(e.get('channel_message_id', '') or '').strip() if e and kanal_msg_id(e) else ''
        if st in ('deleted', 'waited'):
            otkazildi.append({'num': int(n), 'sabab': "topilmadi yoki chala / o'chirilgan"})
        elif 'olx' in elon_yonalishlar(e, models):
            otkazildi.append({'num': int(n), 'sabab': "OLX e'loni kanalga chiqmaydi"})
        elif st == 'sold' and not post:
            otkazildi.append({'num': int(n), 'sabab': 'sotilgan'})
        else:
            gid = guruh_idsi(e)
            if gid and gid in (_ELON_CACHE.get('guruhlar') or {}) and not (birga and not post and not _guruh_postlimi(e)):
                k = ('g', gid)
            elif post:
                k = ('p', post)
            elif birga:
                k = ('b', '')
            else:
                k = ('q', kanal_karta_qayer(e, models)) if guruh else ('n', n)
            toda.setdefault(k, []).append(e)
    out = []
    for (tur, kalit), azolar in toda.items():
        if tur == 'g':
            azolar = guruh_ol(kalit)[1] or azolar
        elif len(azolar) > 1:
            azolar.sort(key=lambda e: _tur_kalit(e, models))
        out.append(kanal_karta_qatori(azolar, models, kalit if tur == 'g' else ''))
    return out, otkazildi


def kanal_karta_och(nums, guruh=False, birga=False):
    """`Kanal` varag'ida karta ochadi — kanalga / guruhga HECH NARSA yuborilmaydi. (natija ro'yxati yoki None, xato, o'tkazilganlar)."""
    try:
        royxat, otkazildi = kanal_karta_royxat(nums, guruh, birga)
        if not royxat:
            return None, "karta ochiladigan e'lon yo'q", otkazildi
        if not SHEET_URL:
            return None, 'jadval ulanmagan', otkazildi
        r = req.post(SHEET_URL, data=json.dumps({'action': 'kartaOch', 'joy': 'kanal', 'key': API_KEY, 'royxat': royxat}),
                     headers={'Content-Type': 'text/plain'}, timeout=60)
        d = r.json()
        if not d.get('ok'):
            return None, str(d.get('msg') or d.get('error') or 'jadvalga yozilmadi')[:200], otkazildi
        return d.get('natija') or [], '', otkazildi
    except Exception as e:
        logger.error(f'kanal_karta_och: {type(e).__name__}')   # URL / kalit logga tushmasin
        return None, 'jadvalga yozilmadi', []


def kanal_sinov_toplam(nums):
    """kanal_toplam'ning test nusxasi: kanalda posti borlari ham olinadi (sinash uchun), id yozilmaydi.
    (mid, xato, yuborilgan nomerlar, [{'num', 'sabab'}])."""
    tanlangan, otkazildi, models = [], [], {}
    for n in dict.fromkeys(str(x) for x in nums):
        elon, md = elon_cache_get(n)
        models = md or models
        if not elon or elon_status(elon) in ('deleted', 'waited'):
            otkazildi.append({'num': int(n), 'sabab': "topilmadi yoki chala / o'chirilgan"})
        elif 'olx' in elon_yonalishlar(elon, models):   # 3228: yashirin bo'lim — test kanalga ham chiqmaydi
            otkazildi.append({'num': int(n), 'sabab': "OLX e'loni kanalga chiqmaydi"})
        elif guruh_idsi(elon):
            otkazildi.append({'num': int(n), 'sabab': "rang guruhida — guruh blokidan «Kanalga»"})
        else:
            tanlangan.append(elon)
    if not tanlangan:
        return None, "yuboriladigan e'lon yo'q", [], otkazildi
    tanlangan.sort(key=lambda e: _tur_kalit(e, models))
    yuborildi = [int(float(e.get('num', 0) or 0)) for e in tanlangan]
    if len(tanlangan) == 1 and elon_turi(tanlangan[0], models) not in TOPLAM_TURLAR:
        mid, xato = kanal_sinov_post(yuborildi[0])
        return mid, xato, (yuborildi if mid else []), otkazildi
    # 3403 dagidek bo'linadi (asl kanalda qanday chiqsa, testda ham shunday ko'rinsin), lekin HAR post test kanalga:
    # toplam_guruhlari kaliti — asl kanal, u faqat guruhlash uchun, unga hech narsa yuborilmaydi
    chat, birinchi, chiqdi, xatolar = kanal_tanla('sinov'), None, [], []
    for y, items in toplam_guruhlari(tanlangan, models).values():
        if len(items) == 1:
            m, x = kanal_rich_yubor(int(float(items[0].get('num', 0) or 0)), items[0], models, chat, yonalish=y)
        else:
            m, x = send_rich(chat, build_toplam_html(items, models))
        if not m:
            xatolar.append(x)
            continue
        birinchi = birinchi or m
        chiqdi += [n for n in (int(float(e.get('num', 0) or 0)) for e in items) if n not in chiqdi]
    if not birinchi:
        return None, '; '.join(str(x) for x in xatolar), [], otkazildi
    otkazildi += [{'num': n, 'sabab': 'test kanalga ketmadi'} for n in yuborildi if n not in chiqdi]
    return birinchi, '', [n for n in yuborildi if n in chiqdi], otkazildi


def guruh_sinov_yubor(gid, alohida=False):
    """Guruh posti test kanalga, Guruhlar'ga yozilmaydi. alohida — fonda har rang test kanalga, keyin guruh postidagi
    havolalar ularga. (mid, xato, havola)."""
    g, azolar, models = guruh_ol(str(gid or '').strip(), yangila=True)
    if not g:
        return None, 'Guruh topilmadi', ''
    if not [e for e in azolar if elon_status(e) != 'sold']:
        return None, "Guruhda sotuvdagi rang yo'q", ''
    if GURUH_RANG_RASM and not guruh_rasm_bormi(g, azolar):
        return None, _guruh_rasmsiz_xabar(g, azolar, models), ''
    chat = kanal_tanla('sinov')
    mid, xato = _429_bilan(send_rich, chat, guruh_post_qur(g, azolar, models, {}))
    if not mid:
        return None, xato, ''
    havola = post_havola(chat, mid)
    if alohida:
        _fonda(_guruh_sinov_ranglar, g, azolar, models, int(mid))
    else:
        send_msg(admin_joy('post'), f"🧪 Guruh «{html_escape(_guruh_nomi(g, azolar, models))}» TEST kanalga: {havola or mid}")
    return int(mid), '', havola


def _guruh_sinov_ranglar(g, azolar, models, mid):
    """guruh_sinov_yubor(alohida) foni: har sotuvdagi rang test kanalga, keyin guruh posti shu havolalar bilan tahrir."""
    try:
        chat, havolalar, xatolar = kanal_tanla('sinov'), {}, []
        for e in [x for x in azolar if elon_status(x) != 'sold']:
            _uxla(GURUH_ORALIQ_S)
            num = _gnum(e)
            m, x = _429_bilan(kanal_rich_yubor, num, e, models, chat)
            if m:
                havolalar[num] = post_havola(chat, m)
            else:
                xatolar.append(f'№{num}: {x}')
        if havolalar:
            ok, x = _429_bilan(edit_rich, chat, mid, guruh_post_qur(g, azolar, models, havolalar))
            if not ok:
                xatolar.append(f'guruh posti tahriri: {x}')
        izoh = (f"🧪 Guruh «{html_escape(_guruh_nomi(g, azolar, models))}» TEST kanalga: guruh posti + "
                f"{len(havolalar)} ta rang ({post_havola(chat, mid) or mid})")
        if xatolar:
            izoh += '\n⚠️ ' + '\n⚠️ '.join(html_escape(x) for x in xatolar)
        send_msg(admin_joy('post'), izoh)
    except Exception as e:
        logger.error(f'_guruh_sinov_ranglar: {e}')


# ── 3184.5 (2026-10-25): kanalga OMMAVIY yuborish (konkursdan oldin — eski e'lonlar) va 15 kunlik TOMCHI ──
# Owner: «test kanalga 4–5 ta; yaxshi bo'lsa kanalga eskilarni hammasini yuboramiz, so'ng konkurs — kirgan odam eski
# e'lonlarni ko'radi; keyin yangi e'lonlar birin-ketin, 15 kun ichida».
# Navbat — kanalda posti YO'Q faol e'lonlar (soni 0 — yo'q) + posti yo'q rang guruhlari (bitta guruh posti; a'zolari alohida emas).
# Chiqqani `channel_message_id` (guruh — Guruhlar.kanal_message_id) bilan belgilanadi — qayta yuborilmaydi; to'xtasa —
# «/ommaviy boshla» qaytadan: qolganidan davom etadi. OLX albomi yuborilmaydi (90 ta albom OLX mavzusini to'ldirmasin).
# 🔴 Navbatdagi biror post TEST kanalga tushadigan bo'lsa (env POST_CHANNEL_ID / POST_KANALLAR / GURUH_KANAL_ID yo'q) —
#    ikkalasi ham ishlamaydi: id test postga yozilib, e'lon asosiy kanalga hech qachon chiqmay qolardi.
OMMAVIY_ORALIQ_S = 4                      # postlar orasi (Telegram kanalga ~20 xabar/daqiqa; 429 — _429_bilan kutadi)
OMMAVIY_XATO_KETMA_KET = 5                # shuncha ketma-ket xato — to'xtaydi (bot kanalda admin emas va h.k.)
# 3189 (A61, Owner 2026-10-25): ommaviyda FAQAT smartfon — g'ilof / qism / aksessuar chiqmaydi (juft guruhdagi telefon —
# alohida posti bilan, g'ilofsiz). Ikki yarim: «/ommaviy boshla 1» — eskilari (raqami kichik), «… 2» — qolgani; eskisi birinchi.
# Yarim chegarasi — HAMMA faol telefonlar (kanalga chiqqani ham) raqam bo'yicha teng ikkiga: 1-yarim chiqqach 2-yarim siljimaydi.
# (3184.5 da hamma tur: qism → g'ilof → aksessuar → kamera → telefon tartibida edi.)
_OMMAVIY = {'ish': False, 'toxta': False}
# 3452 (Owner 2026-11-12): kanalga jadval bo'yicha o'zi yuborish YO'Q — env qo'yilsa ham tomchi ishlamaydi. Kod turibdi.
TOMCHI_YOQIQ = False
KANAL_TOMCHI_BOSHI = os.environ.get('KANAL_TOMCHI_BOSHI', '').strip() if TOMCHI_YOQIQ else ''   # «2026-11-01» (Toshkent) — bo'sh: tomchi O'CHIQ
KANAL_TOMCHI_KUN = 15
TOMCHI_SOAT = (10, 21)                    # Toshkent: kunlik postlar shu oraliqda teng taqsim
_TOMCHI = {'sana': None, 'vaqtlar': [], 'yuborildi': 0, 'xato': set(), 'jim': False}


def _ommaviy_chegara(items, models, faol):
    """1-yarimning oxirgi raqami: faol telefonlar (kanalga chiqqan-chiqmagan) raqam bo'yicha, toq bo'lsa 1-yarim bittaga ko'p."""
    nums = sorted(_gnum(e) for e in items if faol(e) and elon_turi(e, models) == 'phone')
    return nums[(len(nums) - 1) // 2] if nums else 0


def kanal_navbat(tartib='ommaviy', yarim=None):
    """Kanalga hali chiqmagan narsalar [{'num', 'tur', 'gid'?, 'soni'?}], raqam bo'yicha (eskisi birinchi).
    tartib='ommaviy' — faqat smartfon (3189); yarim 1 / 2 — shu yarmi (_ommaviy_chegara). 'tomchi' — hamma tur."""
    with _elon_cache_lock:
        items = list(_ELON_CACHE['by_num'].values())
        models = dict(_ELON_CACHE['models'])
        guruhlar = set((_ELON_CACHE.get('guruhlar') or {}).keys())
    faol = lambda e: elon_status(e) == 'active' and soni_val(e) != 0
    out, korildi = [], set()
    for e in items:
        if not faol(e):
            continue
        gid = guruh_idsi(e)
        if gid and gid in guruhlar:
            if gid in korildi:
                continue
            korildi.add(gid)
            g, azolar, _ = guruh_ol(gid)
            azolar = [a for a in azolar if faol(a)]
            turlar = {elon_turi(a, models) for a in azolar}
            if tartib == 'ommaviy' and 'phone' in turlar and len(turlar) > 1:
                # 3189: juft guruh (telefon + g'ilof) — ommaviyda telefon o'z posti bilan, g'ilof chiqmaydi
                out += [{'num': _gnum(a), 'tur': 'phone'} for a in azolar
                        if elon_turi(a, models) == 'phone' and not kanal_msg_id(a) and not kanaldan_ochirilganmi(a)]
            elif g and azolar and not guruh_kanal_oqi(g).get('m') and not guruh_kanaldan_ochirilganmi(g):
                out.append({'gid': gid, 'num': min(_gnum(a) for a in azolar),
                            'tur': 'phone' if turlar == {'phone'} else elon_turi(azolar[0], models), 'soni': len(azolar)})
            continue
        if not kanal_msg_id(e) and not kanaldan_ochirilganmi(e):   # 3452: Owner o'chirgani — navbatda yo'q
            out.append({'num': _gnum(e), 'tur': elon_turi(e, models)})
    if tartib == 'ommaviy':
        out = [x for x in out if x['tur'] == 'phone']
        if yarim in (1, 2):
            chegara = _ommaviy_chegara(items, models, faol)
            out = [x for x in out if (x['num'] <= chegara) == (yarim == 1)]
    out.sort(key=lambda x: x['num'])
    return out


def _navbat_nomi(x):
    return f"guruh {x['gid']} ({x['soni']} rang)" if x.get('gid') else f"№{x['num']}"


def _navbat_kanallari(x):
    """Shu narsa qaysi kanal(lar)ga tushadi."""
    if x.get('gid'):
        _, azolar, models = guruh_ol(x['gid'])
        return {(aks_guruh() if guruh_aks_mi(azolar, models) else 0) or guruh_kanali(azolar, models)}
    elon, models = elon_cache_get(x['num'])
    return {kanal_tanla('elon', y) for y in elon_yonalishlar(elon, models) if y in YON_KANAL} or {kanal_tanla('elon')}


def navbat_test_xato(navbat):
    """'' — hammasi asosiy kanal(lar)ga; aks holda sabab (TEST kanalga tushadiganlar)."""
    test = [x for x in navbat if TEST_CHANNEL in _navbat_kanallari(x)]
    if not test:
        return ''
    guruh = any(x.get('gid') for x in test)
    return (f"⛔ {len(test)} tasi TEST kanalga ({TEST_CHANNEL}) tushadi: {', '.join(_navbat_nomi(x) for x in test[:5])}"
            + (' …' if len(test) > 5 else '') + ".\nAsosiy kanal sozlanmagan — Render → Environment: MAIN_CHANNEL_ID" + (", GURUH_KANAL_ID=asl" if guruh else '') + '.')


def _navbat_yubor(x):
    """Navbatdagi bittasi kanalga. (mid, xato)."""
    if x.get('gid'):
        r = _guruh_ish(x['gid'], _guruh_yubor, False)
        return (None, 'guruh posti hozir yuborilmoqda') if r is None else (r[0], r[1])
    elon, _ = elon_cache_get(x['num'])
    if elon and kanal_msg_id(elon):
        return kanal_msg_id(elon), ''   # orada chiqib bo'lgan (avto-post / tomchi) — qayta yo'q
    return kanal_post(x['num'], None, False)


def ommaviy_holat():
    """/ommaviy — nima, qayerga, qancha vaqt (yubormaydi)."""
    navbat = kanal_navbat()
    yarimlar = [kanal_navbat(yarim=1), kanal_navbat(yarim=2)]
    with _elon_cache_lock:
        bor = sorted(_gnum(e) for e in _ELON_CACHE['by_num'].values()
                     if elon_status(e) == 'active' and kanal_msg_id(e) and not guruh_idsi(e)
                     and elon_turi(e, _ELON_CACHE['models']) == 'phone')
    guruh = sum(1 for x in navbat if x.get('gid'))
    kanallar = sorted(set().union(*(_navbat_kanallari(x) for x in navbat))) if navbat else []
    q = [f"📣 <b>Kanalga ommaviy yuborish</b> — faqat smartfon, navbatda <b>{len(navbat)}</b> ta post"
         + (f" ({guruh} tasi rang guruhi — bitta post)" if guruh else '')]
    if navbat:
        q.append(f"Kanal: {html_escape(', '.join(kanallar))}")
        for i, y in enumerate(yarimlar, 1):
            q.append(f"{i}-yarim{' (eskilari)' if i == 1 else ''}: {len(y)} ta" + (f" — {html_escape(_navbat_nomi(y[0]))} … {html_escape(_navbat_nomi(y[-1]))}" if y else '')
                     + (f", ~{max(1, round(len(y) * (OMMAVIY_ORALIQ_S + 1.5) / 60))} daqiqa" if y else ''))
        q.append(f"Tartib: eskisi birinchi (har post orasi {OMMAVIY_ORALIQ_S} s); g'ilof / qism / aksessuar ommaviyda chiqmaydi")
    if bor:
        q.append(f"Kanalda posti bor (o'tkaziladi): №{', №'.join(str(n) for n in bor[:15])}" + (' …' if len(bor) > 15 else '')
                 + " — TEST kanaldagi post bo'lsa, avval /postochir")
    xato = navbat_test_xato(navbat)
    if xato:
        q.append(html_escape(xato))
    if _OMMAVIY['ish']:
        q.append("⏳ Hozir yuborilyapti — to'xtatish: /ommaviy toxtat")
    elif navbat and not xato:
        q.append("Boshlash: /ommaviy boshla 1 (keyin /ommaviy boshla 2) · to'xtatish: /ommaviy toxtat (keyin o'sha «boshla» — qolganidan davom)")
    q.append(tomchi_holat())
    return '\n'.join(q)


def ommaviy_ish(chat, yarim):
    """/ommaviy boshla 1|2 (fonda): shu yarim kanalga, orasi OMMAVIY_ORALIQ_S; har 20 tada va oxirida adminga hisob."""
    if _OMMAVIY['ish']:
        send_msg(chat, "⏳ Ommaviy yuborish allaqachon ketyapti — /ommaviy toxtat")
        return
    _OMMAVIY.update(ish=True, toxta=False)
    try:
        elon_cache_load()   # id'lar Sheets'dagidek (boshqa joydan chiqqani qayta ketmasin)
        navbat = kanal_navbat(yarim=yarim)
        xato = navbat_test_xato(navbat)
        if xato or not navbat:
            send_msg(chat, html_escape(xato) if xato else f"📭 {yarim}-yarimda kanalga chiqmagan smartfon yo'q.")
            return
        send_msg(chat, f"▶️ Ommaviy yuborish boshlandi ({yarim}-yarim): {len(navbat)} ta post, ~{max(1, round(len(navbat) * (OMMAVIY_ORALIQ_S + 1.5) / 60))} daqiqa. "
                       "To'xtatish: /ommaviy toxtat")
        chiqdi, xatolar, ketma = 0, [], 0
        for i, x in enumerate(navbat):
            if _OMMAVIY['toxta']:
                break
            if i:
                _uxla(OMMAVIY_ORALIQ_S)
            mid, x_ = _429_bilan(_navbat_yubor, x)
            if mid:
                chiqdi, ketma = chiqdi + 1, 0
            else:
                ketma += 1
                xatolar.append(f'{_navbat_nomi(x)}: {x_}')
                logger.error(f'ommaviy {_navbat_nomi(x)}: {x_}')
                if ketma >= OMMAVIY_XATO_KETMA_KET:
                    xatolar.append(f'{ketma} ta ketma-ket xato — to\'xtadi')
                    break
            if (i + 1) % 20 == 0 and i + 1 < len(navbat):
                send_msg(chat, f"📣 {i + 1}/{len(navbat)} — {chiqdi} ta chiqdi")
        qoldi = len(kanal_navbat(yarim=yarim))
        izoh = (f"{'⏸ To' + chr(39) + 'xtatildi' if _OMMAVIY['toxta'] else '✅ Tugadi'} ({yarim}-yarim): {chiqdi} ta post kanalga chiqdi"
                + (f", navbatda {qoldi} ta qoldi — davom: /ommaviy boshla {yarim}" if qoldi else '')
                + (" · keyingisi: /ommaviy boshla 2" if yarim == 1 and not qoldi and kanal_navbat(yarim=2) else ''))
        if xatolar:
            izoh += '\n⚠️ ' + '\n⚠️ '.join(html_escape(str(x)) for x in xatolar[:10]) + (' …' if len(xatolar) > 10 else '')
        send_msg(chat, izoh)
    except Exception as e:
        logger.error(f'ommaviy_ish: {type(e).__name__}: {e}')
        send_msg(chat, f"❌ Ommaviy yuborish to'xtadi: <code>{html_escape(type(e).__name__)}</code> — /ommaviy boshla {yarim} (qolganidan)")
    finally:
        _OMMAVIY['ish'] = False


# ── 4909: Sardor sayti navbati ──────────────────────────────────────────────────────────────────────
# Owner Sardorda belgilaydi va tartiblaydi — bot shu tartibda, orada pauza bilan chiqaradi. Navbat TashComp holati
# yonida (jadvalda) saqlanadi: Render qayta ishga tushsa — qolganidan davom. Har biri yuborishdan OLDIN «ketyapti»
# deb saqlanadi: natijasi noma'lum qolgani o'zidan qayta YUBORILMAYDI (jadvalda posti bo'lsa — chiqqan, bo'lmasa — xato).
SARDOR_NAVBAT_MAX = 60
SARDOR_XATO_MAX = 20
SARDOR_BOSHQA_S = 120   # deploy paytida ikki nusxa birga ishlaydi — eskisi jim bo'lguncha yangisi kutadi
OLX_VARAQ_KALIT_SHA256 = '069c4cb86ea39a17be8570e266ae0503f4e018790e5df2f09454b6fe4ff0a687'   # AppScript.gs dagi bilan bir xil (kalitning o'zi emas)
_SN_ID = os.urandom(4).hex()
_SN_QULF = threading.Lock()
_SN = {'ish': False}


def sardor_kalit_togri(kalit):
    x = hashlib.sha256(str(kalit or '').encode('utf-8')).hexdigest()
    return bool(kalit) and hmac.compare_digest(x, OLX_VARAQ_KALIT_SHA256)


def _sn_tozala(v):
    """[{n: [num], h: 'y' ketyapti | 'x' xato | yo'q — kutadi, x: sabab, t}]"""
    out = []
    for x in v if isinstance(v, list) else []:
        n = [int(i) for i in x.get('n') or [] if str(i).isdigit()] if isinstance(x, dict) and isinstance(x.get('n'), list) else []
        if not n:
            continue
        y = {'n': n}
        if x.get('h') in ('y', 'x'):
            y['h'] = x['h']
        if x.get('x'):
            y['x'] = str(x['x'])[:60]
        if isinstance(x.get('t'), (int, float)):
            y['t'] = int(x['t'])
        if str(x.get('q')).isdigit():
            y['q'] = int(x['q'])
        out.append(y)
    return out[:SARDOR_NAVBAT_MAX + SARDOR_XATO_MAX + 1]


def _sn_royxat(v):
    return [{'num': x['n'], 'holat': {'y': 'ketyapti', 'x': 'xato'}.get(x.get('h'), 'kutadi'), 'xato': x.get('x', ''),
             'ts': x.get('t', 0)} for x in v]


def _sn_xato_qoy(x, sabab):
    x['h'], x['x'], x['t'] = 'x', re.sub(r'\s+', ' ', str(sabab or 'yuborilmadi')).strip()[:60], int(time.time())


def _sn_kes(v):
    """Eski xatolar ko'paymasin — oxirgi SARDOR_XATO_MAX tasi qoladi."""
    xato = [x for x in v if x.get('h') == 'x']
    tashla = {id(x) for x in sorted(xato, key=lambda x: x.get('t', 0))[:max(0, len(xato) - SARDOR_XATO_MAX)]}
    return [x for x in v if id(x) not in tashla]


def _sn_bor():
    """Kanal navbatida ish bormi (to'xtatilmagan)."""
    h = _TC_JOY.get('h') or {}
    return bool(_TC_JOY.get('yuklandi')) and any(x.get('h') == 'y' or (not x.get('h') and not h.get('kt'))
                                                 for x in h.get('kn') or [])


def _sn_elonlar(nums):
    by_num, models = elon_cache_hammasi()
    return [by_num.get(str(n)) for n in nums], models


def _sn_guruh(elonlar):
    """Hammasi bitta rang guruhida bo'lsa — guruh id."""
    gid = {guruh_idsi(e) if e else '' for e in elonlar}
    gid = gid.pop() if len(gid) == 1 else ''
    return gid if gid and gid in (_ELON_CACHE.get('guruhlar') or {}) else ''


def _sn_post(nums):
    """Kanaldagi posti (jadval bo'yicha) — id yoki None."""
    elonlar, _ = _sn_elonlar(nums)
    gid = _sn_guruh(elonlar)
    if gid:
        return guruh_kanal_oqi(guruh_ol(gid)[0]).get('m')
    idlar = [kanal_msg_id(e) if e else None for e in elonlar]
    return idlar[0] if idlar and all(idlar) else None


# 6503 (Owner #4047, 2026-12-23): yangi yil chegirmasi — kanalda posti bor telefonlar ham yangi narx bilan qayta chiqadi.
# Bir martalik: faqat shu raqamlar, faqat 2026-12-31 gacha. Eski posti o'chirilmaydi. `q` — navbatga qo'yilgandagi eski id.
SARDOR_QAYTA = frozenset((153, 167, 210, 212, 223, 240, 249, 250, 299, 301, 304, 305, 306, 307, 310, 311, 312, 314, 315,
                          331, 333, 334, 337, 338, 339))


def _yangi_yil_oldi():
    from datetime import datetime, timezone, timedelta
    return datetime.now(timezone(timedelta(hours=5))).strftime('%Y-%m-%d') <= '2026-12-31'


def _sn_qayta_mumkin(nums):
    return len(nums) == 1 and nums[0] in SARDOR_QAYTA and _yangi_yil_oldi()


def _sn_qayta_yubor(num, eski):
    """Posti bor telefon — yangi post. (mid, xato). Jadvaldagi id o'zgargan bo'lsa — chiqib bo'lgan, takrorlanmaydi."""
    elon, _ = elon_cache_get(str(num))
    if not elon or elon_status(elon) != 'active':
        return None, 'endi faol emas'
    bor = kanal_msg_id(elon)
    if bor and int(bor) != int(eski):
        return bor, ''
    if navbat_test_xato([{'num': num}]):
        return None, 'asosiy kanal sozlanmagan (test)'
    return kanal_post(num, None, False)


def _sn_karta_yubor(nums):
    """Bitta karta → kanal / guruh. (mid, xato). Kanalda bori qayta yuborilmaydi, o'chirilgani ham."""
    elonlar, models = _sn_elonlar(nums)
    if not elonlar or any(not e or elon_status(e) != 'active' for e in elonlar):
        return None, "endi faol emas"
    karta = karta_top('kanal', nums, yangila=False)
    if not karta:
        return None, 'kartasi topilmadi'
    if str(karta.get('post') or '').strip() == 'ochirildi':
        return None, "kanaldan o'chirilgan — qayta yuborilmaydi"
    gid = _sn_guruh(elonlar)
    if gid:
        bor = _sn_post(nums)
        if bor:
            return bor, ''
        if guruh_kanaldan_ochirilganmi(guruh_ol(gid)[0]):
            return None, "kanaldan o'chirilgan — qayta yuborilmaydi"
        x = {'gid': gid, 'num': nums[0], 'soni': len(nums)}
    else:
        if any(kanaldan_ochirilganmi(e) for e in elonlar):
            return None, "kanaldan o'chirilgan — qayta yuborilmaydi"
        idlar = [kanal_msg_id(e) for e in elonlar]
        if all(idlar):
            return idlar[0], ''
        if any(idlar) or (len(nums) > 1 and any(_guruh_postlimi(e) for e in elonlar)):
            return None, "bir qismi kanalda bor"
        x = {'num': nums[0]}
    if str(karta.get('post') or '').strip():
        return None, 'kanalda allaqachon bor'
    test = navbat_test_xato([x])
    if test:
        return None, 'asosiy kanal sozlanmagan (test)'
    if gid or len(nums) == 1:
        return _navbat_yubor(x)
    mid, xato = kanal_toplam([str(n) for n in nums], birga=True)[:2]
    return mid, xato


def _sn_qayta_oqi():
    """Navbatni boshqa nusxa (deploy paytidagi eski bot) yuritgan bo'lsa — jadvaldagi so'nggisi olinadi."""
    j = _kk_sheet('tashcoHolat', timeout=20)
    if not (j and j.get('ok')):
        return False
    try:
        yangi = _tc_tozala(json.loads(j.get('j') or '{}'))
    except ValueError:
        return False
    with _tc_qulf:
        h = _TC_JOY['h']
        h['kn'], h['kt'], h['kw'] = yangi['kn'], yangi['kt'], yangi['kw']
    return True


def _sn_begona(h):
    kw = h.get('kw') or []
    return bool(kw) and kw[0] != _SN_ID


def _sn_aylan():
    if not _sn_bor() or _TC_JOY.get('iflos'):
        return
    if _sn_begona(_TC_JOY['h']):
        if time.time() - _TC_JOY['h']['kw'][1] < SARDOR_BOSHQA_S or not _sn_qayta_oqi():
            return
        kw = _TC_JOY['h']['kw']
        if _sn_begona(_TC_JOY['h']) and time.time() - kw[1] < SARDOR_BOSHQA_S:
            return
    # Yangi ma'lumotsiz yuborilmaydi: posti borligi va qo'lda o'zgargani shundan bilinadi
    if not elon_cache_load() or not kartalar_yukla('kanal'):
        logger.error("sardor navbat: yangi ma'lumot o'qilmadi — keyinroq")
        return
    chiqqan = []
    with _tc_qulf:
        h = _TC_JOY['h']
        for x in [x for x in h['kn'] if x.get('h') == 'y']:   # uzilganda ketayotgani
            m = _sn_post(x['n'])
            if m and int(m) != int(x.get('q') or 0):
                h['kn'].remove(x)
                chiqqan.append({'num': x['n'], 'post': str(m)})
            else:
                _sn_xato_qoy(x, 'yuborilayotganda uzildi — kanalda bormi, tekshiring')
    if chiqqan:
        karta_belgila('kanal', chiqqan)
    ketma, birinchi = 0, True
    while True:
        if not birinchi:
            _uxla(OMMAVIY_ORALIQ_S)
        birinchi = False
        with _tc_qulf:
            h = _TC_JOY['h']
            x = None if h.get('kt') else next((x for x in h['kn'] if not x.get('h')), None)
            if x:
                x['h'], x['t'], h['kw'] = 'y', int(time.time()), [_SN_ID, int(time.time())]
        if not x:
            break
        if not tashco_saqla():   # belgisi saqlanmadi — yuborilmaydi (uzilsa ikki marta ketardi)
            with _tc_qulf:
                x.pop('h', None)
            return
        try:
            mid, xato = (_429_bilan(_sn_qayta_yubor, x['n'][0], x['q']) if 'q' in x
                         else _429_bilan(_sn_karta_yubor, x['n']))
        except Exception as e:
            logger.error(f'sardor navbat: {type(e).__name__}')
            mid, xato = None, f'{type(e).__name__} — kanalda bormi, tekshiring'
        with _tc_qulf:
            h = _TC_JOY['h']
            if mid:
                h['kn'] = [y for y in h['kn'] if y is not x]
                ketma = 0
            else:
                _sn_xato_qoy(x, xato)
                h['kn'] = _sn_kes(h['kn'])
                ketma += 1
                if ketma >= OMMAVIY_XATO_KETMA_KET:
                    h['kt'] = 1
        if mid:
            logger.info(f"sardor navbat: №{', №'.join(map(str, x['n']))} chiqdi")
            karta_belgila('kanal', [{'num': x['n'], 'post': str(mid)}])
            try:
                kollaj_nusxa_fonda(mid)
            except Exception as e:
                logger.error(f'sardor navbat kollaj: {type(e).__name__}')
    tashco_saqla()


def sardor_navbat_ishla():
    """Navbatni yuritadi — bir vaqtda bitta."""
    with _SN_QULF:
        if _SN['ish']:
            return
        _SN['ish'] = True
    try:
        _sn_aylan()
    except Exception as e:
        logger.error(f'sardor navbat: {type(e).__name__}')
    finally:
        _SN['ish'] = False


# TashComp — Jasur orqali: kuniga nechta, soatlar va pauza umumiy sozlamadan
def _sn_tc_xato(h, ish, sabab):
    """_tc_qulf ichida. Sardor navbatidagi ish chiqmadi — sababi saytda ko'rinadi."""
    if (ish or {}).get('sabab') != 'sardor':
        return
    x = {'n': ish.get('n') or [int(ish['num'])]}
    _sn_xato_qoy(x, sabab)
    h['tn'] = _sn_kes([y for y in h['tn'] if y['n'][0] != x['n'][0]] + [x])


def _sn_tc_kalit(num):
    elon, models = elon_cache_get(str(num))
    if not elon or elon_status(elon) != 'active':
        return ''
    return tashco_bolim(elon) or tashco_avto(elon, models) or ''


def _sn_tc_tick(h):
    """_tc_qulf ichida. Vaqti kelsa — navbatdagi BIRINCHISI Jasurga. True — holat o'zgardi."""
    kutadi = [x for x in h.get('tn') or [] if not x.get('h')]
    if not kutadi or h.get('ish') or h.get('pauza'):
        return False
    hozir, reja = time.time(), h.get('reja') or {}
    if _tc_bugun(h).get('s', 0) + len(_tc_reja_bugun(h, hozir)) >= h['kun'] or \
            not h['bosh'] * 3600 <= _tc_soniya() < h['oxir'] * 3600 or \
            hozir - max([x[0] for x in h['oxirgi']] or [0]) < TASHCO_ORALIQ or \
            any(abs(float(r['t']) - hozir) < TASHCO_ORALIQ for r in reja.values()):
        return False
    x = kutadi[0]
    kalit = _sn_tc_kalit(x['n'][0])
    if not kalit:
        _sn_xato_qoy(x, "endi faol emas yoki bo'limi yo'q")
        return True
    h['tn'] = [y for y in h['tn'] if y is not x]
    _tc_ish_qoy(h, str(x['n'][0]), kalit, 'sardor')
    h['ish']['n'] = x['n']
    return True


def _tc_aylanma_tick(h):
    """#4250 (Owner «5tadan qisek 5kunda aylanib keladi»): bir marta chiqqan e'lonlar navbatma-navbat qayta chiqadi — kuniga
    ay.n ta, ish soatlariga teng yoyilib. Ro'yxat boshidagisi ketadi va oxiriga o'tadi; faol emasi (sotilgan) o'tkazib yuboriladi.
    Qo'lda qo'yilgan navbat (tn) oldin turadi. _tc_qulf ichida; True — holat o'zgardi."""
    ay = h['ay']
    hozir = time.time()
    if not ay['n'] or not ay['r'] or hozir < ay['b'] or h.get('ish') or h.get('pauza') or \
            any(not x.get('h') for x in h.get('tn') or []):
        return False
    sana = _tc_bugun(h)['sana']
    if ay['d'] != sana:
        ay['d'], ay['s'] = sana, 0
    sek, qadam = _tc_soniya(), (h['oxir'] - h['bosh']) * 3600 / ay['n']
    if ay['s'] >= ay['n'] or not h['bosh'] * 3600 + ay['s'] * qadam <= sek < h['oxir'] * 3600 or \
            hozir - max([x[0] for x in h['oxirgi']] or [0]) < max(TASHCO_ORALIQ, qadam / 2):
        return False
    for num in list(ay['r']):
        ay['r'] = [n for n in ay['r'] if n != num] + [num]
        kalit = _sn_tc_kalit(num)
        if kalit and hozir - int(h['log'].get(num) or 0) > 20 * 3600:   # guruh bir kunda takrorni o'chiradi
            ay['s'] += 1
            _tc_ish_qoy(h, num, kalit, 'aylanma')
            return True
    return False


def _sn_tc_tekshir(h, nums):
    """'' — TashComp navbatiga qo'ysa bo'ladi."""
    n = str(nums[0])
    if not _sn_tc_kalit(n):
        return "faol emas yoki bo'limi yo'q"
    if str((h.get('ish') or {}).get('num') or '') == n:
        return 'hozir ketyapti'
    if any(str(i) in (h.get('reja') or {}) for i in nums):
        return 'rejada turibdi'
    qayta = any(x.get('h') == 'x' and x['n'][0] == nums[0] for x in h['tn'])   # xatosini Owner ko'rib, qayta bosdi
    if not qayta:
        if str((karta_top('tc', nums) or {}).get('post') or '').strip():
            return 'allaqachon chiqqan'
        if time.time() - float(h['log'].get(n) or 0) < TASHCO_HAFTA - 86400:
            return 'bu hafta chiqqan'
    return ''


def _sn_kanal_tekshir(h, nums):
    """'' — kanal navbatiga qo'ysa bo'ladi (yuborishdan oldin yangi ma'lumot bilan yana tekshiriladi)."""
    if any(x.get('h') == 'y' and set(x['n']) & set(nums) for x in h['kn']):
        return 'hozir ketyapti'
    elonlar, _ = _sn_elonlar(nums)
    if any(not e or elon_status(e) != 'active' for e in elonlar):
        return 'faol emas'
    return 'allaqachon chiqqan' if _sn_post(nums) else ''


def sardor_yubor(joy, kartalar, qayta=False):
    """Belgilangan kartalar — berilgan tartibda navbat oxiriga. {ok, qoshildi, natija: [{num, xato}]}."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    kalit, tekshir = ('tn', _sn_tc_tekshir) if joy == 'tc' else ('kn', _sn_kanal_tekshir)
    if joy == 'tc' and not kartalar_yukla('tc', 60):
        return {'ok': False, 'xato': 'kartalar yuklanmadi'}
    natija, yangi = [], []
    with _tc_qulf:
        h = _TC_JOY['h']
        eski, eski_kt = [dict(x) for x in h[kalit]], h['kt']
        for nums in kartalar:
            if any(not x.get('h') and set(x['n']) & set(nums) for x in h[kalit] + yangi):
                xato = 'navbatda turibdi'
            elif sum(1 for x in h[kalit] if not x.get('h')) + len(yangi) >= SARDOR_NAVBAT_MAX:
                xato = 'navbat to‘la'
            else:
                xato = tekshir(h, nums)
            y = {'n': nums}
            if qayta and joy != 'tc' and xato in ('', 'allaqachon chiqqan') and _sn_qayta_mumkin(nums):   # 6503
                elon, _ = elon_cache_get(str(nums[0]))
                eski_id = kanal_msg_id(elon) if elon else None
                y['q'], xato = int(eski_id or 0), ''   # 0 — posti ham, kartasi ham yo'q edi
            natija.append({'num': nums, 'xato': xato})
            if not xato:
                yangi.append(y)
        if yangi:
            band = {n for x in yangi for n in x['n']}
            h[kalit] = [x for x in h[kalit] if not (x.get('h') == 'x' and set(x['n']) & band)] + yangi
            if joy != 'tc':
                h['kt'] = 0
    if yangi and not tashco_saqla():
        with _tc_qulf:   # saqlanmagan navbat yuborilmaydi — Owner qayta bosadi
            idlar = {id(x) for x in yangi}
            h = _TC_JOY['h']
            xatolar = [x for x in eski if x.get('h') == 'x' and x not in h[kalit]]
            h[kalit] = [x for x in h[kalit] if id(x) not in idlar] + xatolar
            if joy != 'tc':
                h['kt'] = eski_kt
        return {'ok': False, 'xato': 'saqlanmadi — qayta bosing'}
    if yangi:
        _fonda(tashco_tick if joy == 'tc' else sardor_navbat_ishla)
    return {'ok': True, 'qoshildi': len(yangi), 'natija': natija}


def sardor_ol(joy, nums):
    """Navbatdan olish (kutayotgani yoki xatosi)."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    kalit = 'tn' if joy == 'tc' else 'kn'
    with _tc_qulf:
        h = _TC_JOY['h']
        h[kalit] = [x for x in h[kalit] if x.get('h') == 'y' or x['n'] != nums]
    return {'ok': tashco_saqla()}


def sardor_holat():
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    h = _TC_JOY['h']
    return {'ok': True, 'kanal': {'navbat': _sn_royxat(h['kn']), 'toxta': bool(h['kt'])}, 'tc': tashco_boss_holat()}


def sardor_yangila(joy, nums):
    """Sardorda tahrirdan keyin: yangi karta o'qiladi, kanal kartasida post matni qayta yasaladi."""
    if not kartalar_yukla(joy):
        return {'ok': False, 'xato': 'kartalar yuklanmadi'}
    karta = karta_top(joy, nums, yangila=False)
    if joy != 'kanal' or not karta:
        return {'ok': bool(karta)}
    elonlar, models = _sn_elonlar(nums)
    elonlar = [e for e in elonlar if e]
    if not elonlar:
        return {'ok': False, 'xato': "e'lon topilmadi"}
    izoh = kanal_karta_qatori(elonlar, models, _sn_guruh(elonlar))['izoh']
    if 'izoh' in str(karta.get('qolda') or '') or len(izoh) > KARTA_MATN_MAX:
        return {'ok': True}
    return {'ok': karta_belgila('kanal', [{'num': nums, 'izoh': izoh}])}


def _sn_nums(v):
    v = v if isinstance(v, list) else [v]
    return list(dict.fromkeys(int(n) for n in v if str(n).isdigit()))[:40]


SARDOR_RASM_MAX = 4 * 1024 * 1024


def sardor_rasm(fayl):
    """6510: Sardor saytida yasalgan guruh kollaji (base64 JPEG / PNG) → ImageKit havolasi."""
    try:
        b = base64.b64decode(str(fayl or ''), validate=True)
    except ValueError:
        b = b''
    tur = 'jpg' if b[:3] == b'\xff\xd8\xff' else 'png' if b[:8] == b'\x89PNG\r\n\x1a\n' else ''
    if not tur or len(b) > SARDOR_RASM_MAX:
        return {'ok': False, 'xato': 'rasm yaroqsiz'}
    url = imagekit_yubor(b, f'{int(time.time()*1000)}_guruh.{tur}')
    return {'ok': True, 'url': url} if url else {'ok': False, 'xato': 'rasm yuklanmadi'}


def sardor_amal(d):
    amal, joy = str(d.get('amal') or ''), 'tc' if d.get('joy') == 'tc' else 'kanal'
    if amal == 'rasm':
        return sardor_rasm(d.get('fayl'))
    nums = _sn_nums(d.get('num') or [])
    if amal == 'holat':
        return sardor_holat()
    if amal == 'yubor':
        kartalar = [n for n in map(_sn_nums, (d.get('kartalar') or [])[:SARDOR_NAVBAT_MAX]) if n]
        return sardor_yubor(joy, kartalar, d.get('qayta') is True) if kartalar else {'ok': False, 'xato': 'karta yo‘q'}
    if amal == 'ol' and nums:
        return sardor_ol(joy, nums)
    if amal in ('toxta', 'davom'):   # kanal navbati; TashComp pauzasi — boshqar
        if not tashco_yukla():
            return {'ok': False, 'xato': 'holat yuklanmadi'}
        with _tc_qulf:
            _TC_JOY['h']['kt'] = 1 if amal == 'toxta' else 0
        ok = tashco_saqla()
        if amal == 'davom':
            _fonda(sardor_navbat_ishla)
        return {'ok': ok}
    if amal == 'boshqar' and re.fullmatch(r'pauza|davom|(kun|aylanma)=\d{1,2}|(kun|bosh|oxir|reja|aylanma)[+-]', str(d.get('buyruq') or '')):
        return tashco_boshqar(d['buyruq'])
    if amal == 'aylanma' and nums:
        return tashco_aylanma(nums, d.get('boshi'))
    if amal == 'belgi' and nums:
        return tashco_belgi(nums[0], str(d.get('bolim') or ''))
    if amal == 'korinish' and nums:
        return dict(kanal_kor(str(nums[0]), joy=joy, karta=nums), ok=True)
    if amal == 'yangila' and nums:
        return sardor_yangila(joy, nums)
    if amal == 'tahrir' and len(nums) == 1:   # kanaldagi postni hozirgi ko'rinishga moslaydi
        ok, xato = kanal_tahrir(nums[0])
        return {'ok': ok, 'xato': xato}
    return {'ok': False, 'xato': 'amal'}


def _tomchi_boshi():
    from datetime import date
    try:
        return date.fromisoformat(KANAL_TOMCHI_BOSHI[:10]) if KANAL_TOMCHI_BOSHI else None
    except ValueError:
        return None


def _tomchi_vaqtlar(kun, q):
    """Kunning q ta posti vaqti (unix): TOMCHI_SOAT oralig'i q bo'lakka, har bo'lak o'rtasida (10:00–21:00, 3 ta → 11:50, 15:30, 19:10)."""
    from datetime import datetime, timezone, timedelta
    bosh = datetime(kun.year, kun.month, kun.day, TOMCHI_SOAT[0], tzinfo=timezone(timedelta(hours=5))).timestamp()
    uzun = (TOMCHI_SOAT[1] - TOMCHI_SOAT[0]) * 3600
    return [bosh + uzun * (i + 0.5) / q for i in range(q)]


def tomchi_reja(hozir, jami):
    """Bugungi reja: {'holat': 'ochiq'|'kutadi'|'yoqilgan'|'tugadi', 'kun', 'bugun', 'chiqdi', 'keyingi', 'jami'}.
    Kunlik soni = navbatdagilar / qolgan kunlar (yuqoriga yaxlit) — kun boshida (yoki bot qayta ishga tushganda) hisoblanadi;
    yangi kelgani ertangi hisobga qo'shiladi. Qayta ishga tushganda o'tib ketgan vaqtlar yuborilmaydi (birdan 5 ta post
    tashlanmasin) — ular qolgan kunlarga taqsimlanadi."""
    from datetime import datetime, timezone, timedelta
    bugun = datetime.fromtimestamp(hozir, timezone(timedelta(hours=5))).date()
    boshi = _tomchi_boshi()
    if not boshi:
        return {'holat': 'ochiq', 'jami': jami, 'bugun': -(-jami // KANAL_TOMCHI_KUN)}
    kun = (bugun - boshi).days + 1
    if kun < 1:
        return {'holat': 'kutadi', 'jami': jami, 'kun': kun, 'boshi': boshi}
    if kun > KANAL_TOMCHI_KUN:
        return {'holat': 'tugadi', 'jami': jami, 'kun': kun}
    if _TOMCHI['sana'] != bugun:
        q = -(-jami // (KANAL_TOMCHI_KUN - kun + 1))
        vaqtlar = _tomchi_vaqtlar(bugun, q) if q else []
        _TOMCHI.update(sana=bugun, vaqtlar=vaqtlar, yuborildi=sum(1 for t in vaqtlar if t <= hozir))
    keyingi = next((t for t in _TOMCHI['vaqtlar'][_TOMCHI['yuborildi']:]), None)
    return {'holat': 'yoqilgan', 'jami': jami, 'kun': kun, 'bugun': len(_TOMCHI['vaqtlar']), 'chiqdi': _TOMCHI['yuborildi'],
            'keyingi': keyingi}


def tomchi_holat(hozir=None):
    """«💧 Kanal navbati: bugun 3, jami 41 …» — /tomchi va /ommaviy oxirida."""
    from datetime import datetime, timezone, timedelta
    hozir = time.time() if hozir is None else hozir
    navbat = [x for x in kanal_navbat('tomchi') if x['num'] not in _TOMCHI['xato']]
    r = tomchi_reja(hozir, len(navbat))
    if r['holat'] == 'ochiq':
        if not TOMCHI_YOQIQ:
            return (f"💧 Tomchi O'CHIRILGAN — kanalga o'zi hech narsa yubormaydi. Kanalga chiqmagan: {r['jami']} ta — "
                    "qo'lda: saytdagi «📣 Kanalga» yoki /ommaviy boshla 1|2")
        return (f"💧 Tomchi O'CHIQ. Yoqilsa — kanal navbati: bugun {r['bugun']}, jami {r['jami']} "
                f"({KANAL_TOMCHI_KUN} kunga, {TOMCHI_SOAT[0]}:00–{TOMCHI_SOAT[1]}:00). Yoqish — Render env KANAL_TOMCHI_BOSHI=YYYY-MM-DD")
    if r['holat'] == 'kutadi':
        return f"💧 Tomchi {r['boshi']:%d.%m} dan boshlanadi — kanal navbati: jami {r['jami']}"
    if r['holat'] == 'tugadi':
        return f"💧 Tomchi tugadi ({KANAL_TOMCHI_KUN} kun) — navbatda {r['jami']} ta qoldi"
    vaqt = f", keyingisi {datetime.fromtimestamp(r['keyingi'], timezone(timedelta(hours=5))):%H:%M}" if r['keyingi'] else ''
    return (f"💧 Kanal navbati: bugun {r['bugun']} ({r['chiqdi']} tasi o'tdi{vaqt}), jami {r['jami']} · "
            f"{r['kun']}/{KANAL_TOMCHI_KUN}-kun" + (" · ⏸ ommaviy yuborish ketyapti" if _OMMAVIY['ish'] else ''))


def tomchi_qadam(hozir):
    """Fonda har daqiqa: vaqti kelgan bo'lsa navbatdagi BITTA narsa kanalga (eskisi birinchi). True — post yuborildi."""
    if not TOMCHI_YOQIQ or not _tomchi_boshi() or _OMMAVIY['ish']:
        return False
    navbat = [x for x in kanal_navbat('tomchi') if x['num'] not in _TOMCHI['xato']]
    r = tomchi_reja(hozir, len(navbat))
    if r['holat'] != 'yoqilgan' or not navbat or _TOMCHI['yuborildi'] >= sum(1 for t in _TOMCHI['vaqtlar'] if t <= hozir):
        return False
    xato = navbat_test_xato(navbat[:1])
    if xato:
        if not _TOMCHI['jim']:
            _TOMCHI['jim'] = True   # bir marta — har daqiqa emas
            send_msg(admin_joy('post'), '💧 Tomchi to\'xtab turibdi.\n' + html_escape(xato))
        return False
    x = navbat[0]
    _TOMCHI['yuborildi'] += 1
    mid, x_ = _429_bilan(_navbat_yubor, x)
    if mid:
        send_msg(admin_joy('post'), f"💧 {_navbat_nomi(x)} kanalga chiqdi (id {mid}).\n{tomchi_holat(hozir)}")
        return True
    _TOMCHI['xato'].add(x['num'])   # takror urinib navbatni to'sib qo'ymasin — admin qo'lda (/post)
    send_msg(admin_joy('post'), f"⚠️ 💧 {_navbat_nomi(x)} kanalga chiqmadi: <code>{html_escape(x_)}</code> — navbatdan chiqarildi, /post {x['num']}")
    return False


async def tomchi_loop():
    """KANAL_TOMCHI_BOSHI bo'lsa — har daqiqa tomchi_qadam (alohida ipda). Xato — bot yiqilmaydi."""
    await asyncio.sleep(90)   # ishga tushish yuki o'tsin, e'lon xotirasi yuklansin
    while True:
        try:
            await blok(tomchi_qadam, time.time())
        except Exception as e:
            logger.error(f'tomchi: {type(e).__name__}')
        await asyncio.sleep(60)


def kanal_navbat_buyruq(chat, text):
    """/ommaviy [boshla 1|2 | toxtat] · /tomchi (admin)."""
    qism = text.split()
    cmd, arg = qism[0].split('@')[0], (qism[1].lower() if len(qism) > 1 else '')
    if cmd == '/tomchi':
        send_msg(chat, tomchi_holat())
    elif arg in ('boshla', 'start'):
        if len(qism) > 2 and qism[2] in ('1', '2'):
            _fonda(ommaviy_ish, chat, int(qism[2]))
        else:
            send_msg(chat, "Qaysi yarim? /ommaviy boshla 1 (eskilari) yoki /ommaviy boshla 2 — holat: /ommaviy")
    elif arg in ('toxtat', "to'xtat", 'stop'):
        _OMMAVIY['toxta'] = True
        send_msg(chat, "⏸ To'xtatilmoqda (joriy post tugagach)." if _OMMAVIY['ish'] else "Ommaviy yuborish ketmayapti.")
    else:
        send_msg(chat, ommaviy_holat())


def guruh_tahrir(gid, yangila=False):
    """Guruh postini hozirgi ma'lumotdan qayta yasab tahrirlaydi. Post yo'q — hech narsa; a'zo qolmasa — post o'chadi.
    3452: tahrir rad etilsa (post o'chirilgan / boshqa bot) — YANGI POST YO'Q, adminga sababi; post kanalda yo'q bo'lsa
    guruh «kanaldan o'chirilgan» ({"o":1}) — keyin ham qayta chiqmaydi. Guruh tarqatilgan (Guruhlar'da
    endi yo'q) — posti o'chadi. (True, '') / (False, xato)."""
    with _elon_cache_lock:
        oldin = (_ELON_CACHE.get('guruhlar') or {}).get(str(gid))
    g, azolar, models = guruh_ol(gid, yangila)
    if not g:
        kd = guruh_kanal_oqi(oldin)
        if not (yangila and kd.get('m')):
            return False, 'Guruh topilmadi'
        ok, x = delete_msg(kd['k'], kd['m'])   # guruh tarqatildi (yangi yuklashda yo'q) — kanaldagi posti ham
        if not ok:
            send_msg(admin_joy('post'), f"🧹 Guruh {html_escape(gid)} tarqatildi, kanaldagi posti o'chmadi — qo'lda o'chiring: "
                                        f"{post_havola(kd['k'], kd['m']) or kd['m']}\n<code>{html_escape(x)}</code>")
        return True, ''
    kd = guruh_kanal_oqi(g)
    if not kd.get('m'):
        return True, ''
    if not azolar:
        ok, x = delete_msg(kd['k'], kd['m'])
        if ok:
            guruh_kanal_yoz(gid, {})
        return ok, x
    html = guruh_post_qur(g, azolar, models, _guruh_havolalar(g, azolar, models, kd))
    ok, xato = _429_bilan(edit_rich, kd['k'], kd['m'], html)
    if ok:
        return True, ''
    sabab = tahrir_sabab(xato)
    if not sabab:
        return False, xato
    nom = html_escape(_guruh_nomi(g, azolar, models))
    if sabab == 'yoq':
        guruh_kanal_yoz(gid, {'o': 1})
        send_msg(admin_joy('post'), f"🚫 Guruh «{nom}» kanalda yo'q — qayta yuborilmadi.")
        return True, ''
    send_msg(admin_joy('post'), f"⚠️ Guruh «{nom}» posti yangilanmadi — {TAHRIR_SABAB_MATN[sabab]}. Yangi post yuborilmadi.")
    return True, ''


def guruh_tahrir_fon(gid, yangila=True):
    """Fonda guruh posti tahriri (band bo'lsa — ish tugagach o'zi). Xato — adminga."""
    try:
        with _GURUH_LOCK:
            _GURUH_TAYMER.pop(gid, None)
        r = _guruh_ish(gid, guruh_tahrir, yangila)
        if r and not r[0]:
            send_msg(admin_joy('post'), f"⚠️ Guruh {html_escape(gid)} kanal posti yangilanmadi: <code>{html_escape(r[1])}</code>")
    except Exception as e:
        logger.error(f'guruh_tahrir_fon {gid}: {e}')


def guruh_yangila_keyin(gid):
    """E'lon o'zgardi — guruh posti (kanalda bo'lsa) _GURUH_KECH_S dan keyin bir marta yangilanadi."""
    gid = str(gid or '').strip()
    if not gid:
        return
    with _GURUH_LOCK:
        if gid in _GURUH_FAOL:
            _GURUH_KUTDI.add(gid)
            return
        g = (_ELON_CACHE.get('guruhlar') or {}).get(gid)
        if not g or not guruh_kanal_oqi(g).get('m'):
            return   # guruh kanalga chiqmagan
        eski = _GURUH_TAYMER.pop(gid, None)
        if eski:
            eski.cancel()
        t = _taymer(_GURUH_KECH_S, guruh_tahrir_fon, args=(gid,))
        t.daemon = True
        _GURUH_TAYMER[gid] = t
        t.start()


def html_escape(s):
    """HTML maxsus belgilarini himoyalaydi."""
    if not s:
        return ''
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


# (md_escape olib tashlandi — E7: html_escape ning eski nomi edi, hech qayerda
#  ishlatilmasdi)


def winner_display(w):
    """G'olibni ko'rsatish (HTML parse_mode):
       username bor  -> @username
       username yo'q -> <a href="tg://user?id=ID">Ism</a> (ism ko'rinadi, ID link)
                        agar ID bo'lmasa telefon link.
    HTML ishonchliroq: username'dagi _ buzilmaydi, tg link to'g'ri ishlaydi."""
    try:
        uname = str(w.get('username') or '').lstrip('@').strip()
    except Exception:
        uname = ''
    if uname:
        return '@' + html_escape(uname)
    ism = html_escape(str(w.get('ism') or '').strip() or 'Ishtirokchi')
    uid = str(w.get('user_id') or '').strip()
    phone = str(w.get('phone') or '').strip().lstrip('+')
    if uid:
        return f'<a href="tg://user?id={uid}">{ism}</a>'
    if phone:
        return f'<a href="tg://resolve?phone={phone}">{ism}</a>'
    return ism


# (strip_custom_emoji olib tashlandi — D2: kanalga avto-yuborish qaytarilmadi,
#  uni faqat o'sha yo'l ishlatardi)


def build_olx_text(item, models_by_id):
    """OLX uchun elon matni (premium emoji'siz, oddiy matn).

    Tuzilishi (prompt 5 bo'yicha):
      <e'lon nomi (xotira)> — 3218: OLX sarlavhasiga nusxa (kanal posti / Store nomi bilan bir xil)
      ELON RAQAMI: #150
      <birxil shablon: telegramdan arzon, har oy konkurs, 20+ model>
      • Holati (uz/ru)
      <izoh uz / ru> — 3218: nuqson, to'plam (bo'sh bo'lsa — qator yo'q)
      Narxi: ~~eski~~ yangi
      ---
      Texnik xarakteristika (rang, xotira, ekran... uz+ru)
    """
    num = int(float(item.get('num', 0) or 0))
    storage = elon_xotira(item)   # BUGUN260-7: «MagSafe» xotira emas — alohida «Xususiyat» qatori
    xus_uz, xus_ru = xususiyat_matn(item, 'uz'), xususiyat_matn(item, 'ru')
    price = str(item.get('price', '')).replace('.0', '')
    old = str(item.get('oldPrice', '')).replace('.0', '')
    cond = item.get('condition', 'new')
    cycle = str(item.get('cycle', '') or '').replace('.0', '')
    color_uz = clean_color(item.get('color', ''))
    color_ru = clean_color(rang_ru(item))   # BUGUN260-7: colorRu bo'sh bo'lsa — rang lug'atidan

    model = models_by_id.get(item.get('specId', ''), {})
    spec_uz = model.get('specUz', '') or ''
    spec_ru = model.get('specRu', '') or ''

    cond_uz, cond_ru, _ = holati_matni(cond, cycle)
    # 3218: sarlavha — kanal posti bilan bir xil (e'lonning o'z nomi + qavsda xotira / xususiyat)
    qavs = elon_qavs(item)
    sarlavha = (elon_nomi(item, model, 'uz') + ('' if toliq_nommi(item) else (f" ({qavs})" if qavs else ''))).strip()   # 4805
    izoh_uz, izoh_ru = izoh_matni(item, 'uz'), izoh_matni(item, 'ru')

    lines = []
    if sarlavha:
        lines.append(sarlavha)
        lines.append("")
    lines.append(f"ELON RAQAMI: #{num}")
    lines.append("")
    # ── Birxil shablon (har elon uchun bir xil) ──
    lines.append("Telegram kanal yoki saytimizdan zakaz qilganlarga narxi arzonroq "
                 "va kanalda har oy rozigrish (konkurs) bo'ladi!")
    lines.append("Bundan tashqari 20 ga yaqin modellar va boshqa aksessuarlar, "
                 "ehtiyot qismlar bor!")
    lines.append("Telegramdan yozing — linklarini tashlab beraman.")
    lines.append("")
    # ── Holati ──
    lines.append(f"• Holati: {cond_uz}")
    lines.append(f"• Состояние: {cond_ru}")
    lines.append("")
    # ── 3218: izoh (nuqson, to'plam) — narxdan oldin; xaridor ko'rmasa — janjal, qaytarish ──
    if izoh_uz:
        lines.append(izoh_uz)
        if izoh_ru != izoh_uz:
            lines.append(izoh_ru)
        lines.append("")
    # ── Narx (B5: sotilganini `status` ustuni aytadi) ──
    if is_sold(item):
        narx = price if price and price != '0' else old
        lines.append(f"Цена/Narxi: {narx}$ — SOTILDI ❗️" if narx else "Цена/Narxi: SOTILDI ❗️")
    elif old and old != price:
        lines.append(f"Цена/Narxi: ~~{old}$~~ {price}$")
    else:
        lines.append(f"Цена/Narxi: {price}$")
    lines.append("")
    lines.append("---")
    lines.append("")
    # ── Texnik xarakteristika ──
    lines.append("Texnik xarakteristika/Технические характеристики:")
    # Rang / Xotira (spec ichida ekran va h.k. bor)
    if color_uz:
        lines.append(f"• Rangi: {color_uz}")
    if storage:
        lines.append(f"• Xotira: {storage}")
    if xus_uz:
        lines.append(f"• Xususiyat: {xus_uz}")
    if spec_uz:
        lines.append(spec_uz)
    lines.append("")
    if color_ru:
        lines.append(f"• Цвет: {color_ru}")
    if storage:
        lines.append(f"• Память: {storage}")
    if xus_ru:
        lines.append(f"• Особенности: {xus_ru}")
    if spec_ru:
        lines.append(spec_ru)

    return sarlavha, "\n".join(lines).strip()


def send_elon(chat_id, text, entities):
    payload = {'chat_id': chat_id, 'text': text}
    if entities:
        payload['entities'] = entities
    try:
        r = req.post(f'{TG_API}/sendMessage', json=payload, timeout=10)
        return r.json()
    except Exception as e:
        logger.error(f'send_elon: {e}')
        return None


def send_elon_with_photos(chat_id, text, entities, images, reply_markup=None):
    """Rasm(lar) + caption yuboradi. 1 rasm -> sendPhoto, ko'p -> sendMediaGroup.
    Caption 1024 belgidan uzun bo'lsa -> rasm(lar) + alohida matn.
    Qaytaradi: {'message_id': ..., 'is_media_group': bool, 'text_message_id': ...}"""
    images = [u for u in (images or []) if u]
    CAP_LIMIT = 1024
    caption_fits = _utf16len(text) <= CAP_LIMIT

    # Rasm yo'q — oddiy matn
    if not images:
        payload = {'chat_id': chat_id, 'text': text}
        if entities:
            payload['entities'] = entities
        if reply_markup:
            payload['reply_markup'] = reply_markup
        try:
            r = req.post(f'{TG_API}/sendMessage', json=payload, timeout=10).json()
            mid = r.get('result', {}).get('message_id')
            return {'message_id': mid, 'is_media_group': False, 'text_message_id': mid}
        except Exception as e:
            logger.error(f'send_elon text: {e}')
            return None

    try:
        # Bitta rasm — sendPhoto (caption sig'sa) yoki rasm + alohida matn
        if len(images) == 1:
            if caption_fits:
                payload = {'chat_id': chat_id, 'photo': images[0], 'caption': text}
                if entities:
                    payload['caption_entities'] = entities
                if reply_markup:
                    payload['reply_markup'] = reply_markup
                r = req.post(f'{TG_API}/sendPhoto', json=payload, timeout=15).json()
                mid = r.get('result', {}).get('message_id')
                return {'message_id': mid, 'is_media_group': False, 'text_message_id': mid}
            else:
                # Rasm alohida, matn alohida
                pr = req.post(f'{TG_API}/sendPhoto', json={'chat_id': chat_id, 'photo': images[0]}, timeout=15).json()
                tpayload = {'chat_id': chat_id, 'text': text}
                if entities:
                    tpayload['entities'] = entities
                if reply_markup:
                    tpayload['reply_markup'] = reply_markup
                tr = req.post(f'{TG_API}/sendMessage', json=tpayload, timeout=10).json()
                return {
                    'message_id': pr.get('result', {}).get('message_id'),
                    'is_media_group': False,
                    'text_message_id': tr.get('result', {}).get('message_id')
                }

        # Ko'p rasm — sendMediaGroup (grid). Caption 1-rasmga (agar sig'sa)
        # Media group tugma qo'ya olmaydi. Shuning uchun:
        #  - caption sig'sa VA tugma bo'lsa: rasmlarni caption bilan yuboramiz,
        #    keyin tugmani MATN xabariga emas — caption ostidagi oxirgi rasmga
        #    biriktirib bo'lmaydi, shuning uchun tugmani matn bilan birga yuboramiz.
        #  - Alohida bo'sh '👆' YUBORMAYMIZ (xunuk edi).
        media = []
        # Agar tugma bo'lsa, matnni media group caption'iga QO'YMAYMIZ — matn+tugmani
        # media group'dan keyin bitta xabar qilib yuboramiz (rasmlar tepada, matn+tugma pastda).
        put_caption_in_group = caption_fits and not reply_markup
        for i, url in enumerate(images[:10]):
            item = {'type': 'photo', 'media': url}
            if i == 0 and put_caption_in_group:
                item['caption'] = text
                if entities:
                    item['caption_entities'] = entities
            media.append(item)
        r = req.post(f'{TG_API}/sendMediaGroup', json={'chat_id': chat_id, 'media': media}, timeout=20).json()
        results = r.get('result', [])
        first_mid = results[0].get('message_id') if results else None

        text_mid = first_mid
        # Caption group'ga kirmagan bo'lsa (uzun YOKI tugma bor) — matn+tugmani alohida
        if not put_caption_in_group:
            tpayload = {'chat_id': chat_id, 'text': text}
            if entities:
                tpayload['entities'] = entities
            if reply_markup:
                tpayload['reply_markup'] = reply_markup
            tr = req.post(f'{TG_API}/sendMessage', json=tpayload, timeout=10).json()
            text_mid = tr.get('result', {}).get('message_id')

        return {'message_id': first_mid, 'is_media_group': True, 'text_message_id': text_mid}
    except Exception as e:
        logger.error(f'send_elon_with_photos: {e}')
        return None


# (edit_channel_post olib tashlandi — D2: kanal postini bot tahrirlamaydi,
#  admin qo'lda boshqaradi)


async def send_new_elons(chat_id, text):
    parts = text.split()
    listings, models = await blok(get_products)   # E1
    if listings is None:
        await blok(send_msg, chat_id, "❌ Sheets'dan ma'lumot olib bo'lmadi. SHEET_URL'ni tekshiring.")
        return

    models_by_id = {m.get('id'): m for m in (models or [])}

    # /elon 199  yoki  /elon 199 200 205  -> aniq raqamlar
    nums = [int(p) for p in parts[1:] if p.isdigit()]

    # B5/B6: o'chirilgan va chala e'lonlar HECH QACHON yuborilmaydi
    listings = [it for it in listings if elon_status(it) not in ('deleted', 'waited')]

    if nums:
        targets = [it for it in listings if int(float(it.get('num', 0) or 0)) in nums]
        targets.sort(key=lambda x: int(float(x.get('num', 0) or 0)))
        # Aniq raqamlar ichida sotilgani bo'lsa ogohlantiramiz (lekin yuboramiz — admin qarori)
        sold_nums = [int(float(it.get('num', 0) or 0)) for it in targets if is_sold(it)]
        if sold_nums:
            await blok(send_msg, chat_id, "⚠️ Sotilgan: " + ", ".join('#' + str(n) for n in sold_nums))
    else:
        # /yubor  ->  oxirgi yuborilgandan keyingi yangilar (sotilganlarni chiqarib tashlaymiz)
        last = _last_sent['num']
        targets = [it for it in listings
                   if int(float(it.get('num', 0) or 0)) > last and not is_sold(it)]
        targets.sort(key=lambda x: int(float(x.get('num', 0) or 0)))

    if not targets:
        await blok(send_msg, chat_id,
            f"ℹ️ Yangi elon yo'q. Oxirgi: #{_last_sent['num']}\n"
            f"Aniq raqam: <code>/elon 199</code>")
        return

    sent = 0
    max_num = _last_sent['num']
    for it in targets:
        num, etext, entities = build_elon(it, models_by_id)
        res = await blok(send_elon, chat_id, etext, entities)
        if res and res.get('ok'):
            sent += 1
            if num > max_num:
                max_num = num
        await asyncio.sleep(0.4)  # flood limit'dan saqlanish

    if not nums:
        _last_sent['num'] = max_num
    # Epaqa: natija adminga — ilgari `sent` sanalardi, lekin aytilmasdi (bir qismi ketmasa ham jim tugardi)
    await blok(send_msg, chat_id, f"✅ {sent} ta e'lon yuborildi"
                                  + (f", ⚠️ {len(targets) - sent} tasi ketmadi" if sent < len(targets) else '')
                                  + (f" · oxirgi: #{_last_sent['num']}" if not nums else ''))


def is_member(user_id):
    try:
        r = req.get(f'{TG_API}/getChatMember',
            params={'chat_id': CHANNEL, 'user_id': user_id}, timeout=6)
        status = r.json().get('result', {}).get('status', '')
        return status in ['member', 'administrator', 'creator']
    except Exception as e:
        logger.error(f'getChatMember: {e}')
        return False

def _kanal_azomi(kanal, user_id, nom='kanal'):
    """Kanal a'zoligi: True / False / None (tekshirib bo'lmadi — masalan bot u kanalda admin emas)."""
    try:
        r = req.get(f'{TG_API}/getChatMember', params={'chat_id': kanal, 'user_id': user_id}, timeout=6)
        j = r.json()
    except Exception as e:
        logger.error(f'getChatMember ({nom}): {type(e).__name__}')
        return None
    if isinstance(j, dict) and j.get('ok') and isinstance(j.get('result'), dict):
        return _azo(j['result'])
    logger.error(f"getChatMember ({nom} {kanal}): {str((j or {}).get('description', ''))[:80]} — bot u kanalda admin bo'lishi kerak")
    return None

def _tech_azomi(user_id):
    """BUGUN204: asosiy kanal (Nuqta tech) a'zoligi: True / False / None (tekshirib bo'lmadi — masalan bot u kanalda admin emas).
    Kanal: env TECH_KANAL_ID (@username yoki -100…), bo'sh bo'lsa @nuqta_tech."""
    return _kanal_azomi(TECH_KANAL or TECH_SUKUT, user_id, 'asosiy kanal')

def yetishmagan_kanallar(user_id):
    """BUGUN204: konkursga ikkala kanalga a'zolik shart. A'zo BO'LMAGAN kanallar ro'yxati, tartib: ['tech', 'mobile'];
    bo'sh — hammasiga a'zo. Mobile: tekshirib bo'lmasa — a'zo emas (avvalgidek). Asosiy kanal: tekshirib bo'lmasa
    (None — bot u kanalda admin emas / tarmoq) — to'sib QO'YILMAYDI, jurnalga yoziladi: aks holda hech kim qatnasha olmay qolardi."""
    yet = []
    if _tech_azomi(user_id) is False:
        yet.append('tech')
    if not is_member(user_id):
        yet.append('mobile')
    return yet

# BUGUN232: 2026-10-16 22:05 getKonkurs 10 s da javob bermadi → sayt /kirish_holat «kirmagan» oldi, /start «aktiv konkurs
# yo'q» deyishi mumkin edi. Endi: 20 s + qayta urinish; bir vaqtda bitta so'rov (parallel chaqiruvlar o'sha natijani oladi —
# 20 kishi /start bossa Apps Script'ga 20 ta so'rov ketmaydi); Apps Script baribir javob bermasa — oxirgi olingan
# konkurs (1 soatgacha). Eskirgan bo'lsa ham xavfsiz: _kk_aktivmi tugash vaqtini o'zi tekshiradi, yozish Apps Script'da.
_konkurs_qulf = threading.Lock()
_konkurs_oxirgi = {'avlod': 0, 'natija': None}   # nechanchi o'qish tugadi va nima qaytardi
_konkurs_zaxira = {'data': None, 'time': 0}      # oxirgi muvaffaqiyatli konkurs
KONKURS_ZAXIRA_S = 3600


def get_konkurs():
    now = time.time()
    if _konkurs_cache['data'] and now - _konkurs_cache['time'] < 120:
        return _konkurs_cache['data']
    if not SHEET_URL:
        return None
    avlod = _konkurs_oxirgi['avlod']
    if not _konkurs_qulf.acquire(timeout=90):
        return _konkurs_zaxira['data'] if time.time() - _konkurs_zaxira['time'] < KONKURS_ZAXIRA_S else None
    try:
        if _konkurs_oxirgi['avlod'] != avlod:      # biz kutganda boshqa oqim o'qib bo'ldi — o'sha natija
            return _konkurs_oxirgi['natija']
        natija = None
        try:
            r = _sheet_oqi('get_konkurs', f"{SHEET_URL}?action=getKonkurs&callback=d", timeout=20)
            text = r.text.strip()
            data = json.loads(text[2:-1]) if text.startswith('d(') else r.json()
            if data and data.get('id'):
                _konkurs_cache['data'] = data
                _konkurs_cache['time'] = time.time()
                _konkurs_zaxira.update(data=data, time=time.time())
                natija = data
            else:
                _konkurs_zaxira.update(data=None, time=0)   # jadval aniq aytdi: konkurs yo'q
        except Exception as e:
            logger.error(f'get_konkurs: {type(e).__name__}')
            if time.time() - _konkurs_zaxira['time'] < KONKURS_ZAXIRA_S:
                natija = _konkurs_zaxira['data']
                logger.warning("get_konkurs: Apps Script javob bermadi — oxirgi olingan konkurs ishlatildi")
        _konkurs_oxirgi.update(avlod=avlod + 1, natija=natija)
        return natija
    finally:
        _konkurs_qulf.release()


# ═══════════════════════════════════════════════════════════════
# KONKURS — tugatish va xabar yetkazish (BUGUN108, QOIDALAR_CHUQUR T2)
# 🔴 Nega qayta yozildi: 2026-09-04 bot qayta ishga tushib, ALLAQACHON TUGAGAN konkursga taymer qo'ydi — g'oliblar
# qayta tanlandi, ~90 kishiga 3 tadan xabar ketdi. Holat bot xotirasida edi, yetkazish jurnali yo'q edi.
# Endi:
#  • Holat — faqat JADVALDA (Konkurs: status, yetkazish, kanal_post; Qatnashchilar: xabar). Bot xotirasidagi taymer —
#    faqat «vaqt keldi» SIGNALI; restart, ikki nusxa bot, sayt tugmasi — ikkinchi tanlov ham, ikkinchi xabar ham bermaydi.
#  • endKonkurs IDEMPOTENT: tugagan konkursga — saqlangan g'oliblar qaytadi, qayta tanlanmaydi.
#  • Xabarlar — navbat + ijara: har odam qatori «olindi» → natija. Bot to'xtasa — qolganidan davom etadi.
#    «noaniq» (tarmoq uzildi — ketdimi, bilinmaydi) QAYTA YUBORILMAYDI — faqat admin /konkursdavom … noaniq desa.
#  • 429 — retry_after kutiladi; 403 (bloklagan) — yozib qo'yiladi, keyingisiga o'tiladi.
#  • Tugash vaqtidan 6 soatdan ko'p o'tgan (bot uzoq o'chiq edi) — o'zi tugatmaydi, adminga xabar.
# ═══════════════════════════════════════════════════════════════
# 3452 (Owner 2026-11-12 15:40; 3459 — endi 5 daqiqa): g'olib tugashdan 1 SOAT OLDIN tanlanadi, natija posti TEST kanalga (oldindan
# ko'rish); Owner tekshiradi (tanish bo'lsa — saytda «🎲 Qayta»). G'olib / qatnashchilarga xabar — tanlovdan 1 soat
# keyin (ended_at + 1 soat, jadvaldan — restartda ham). ASOSIY kanalga natija — faqat Owner tugmasi bilan.
# 3459 (Owner 2026-11-12 18:37): 1 soat ko'p — g'olib tanlash va qo'shilishni yopish tugashdan 5 DAQIQA oldin;
# xabarlar — tanlovdan 5 daqiqa keyin (= e'lon qilingan tugash vaqti). Owner'ga eslatma: 1 soat, 30 va 15 daqiqa
# qolganda (faqat admin lichkasiga); 5 daqiqada — «G'oliblar tanlandi» xabari tugmalari bilan.
# 3462 (Owner 2026-11-12 22:18): tanlov — tugashdan 10 DAQIQA oldin; natija Owner lichkasiga «✅ Ko'rdim» tugmasi bilan.
# Natija posti asosiy kanalga — tugash vaqtida O'ZI (Owner bosmasa ham). 2 daqiqada «Ko'rdim» bosilmasa — Jasur
# (kompyuterdagi Telegram akkaunt, tashco.mjs) Owner'ga qo'ng'iroq qiladi (sozlama QONGIROQ=0 — o'chiq). Qayta tanlansa —
# Owner'ga yangi natija + «Ko'rdim» + 2 daqiqa qaytadan.
KONKURS_KORISH_S = 600
KONKURS_TASDIQ_S = 120   # 3462: «Ko'rdim» shuncha soniyada bosilmasa — qo'ng'iroq
KONKURS_ESLATMA_S = (3600, 1800, 900)
KONKURS_KECHIKISH_S = 6 * 3600   # shundan ko'p kechikkan konkursni bot o'zi tugatmaydi
KONKURS_PARTIYA = 10             # navbatdan bir olishda nechta odam
KONKURS_ORALIQ_S = 0.1           # xabarlar orasida (Telegram chegarasi ~30/soniya — ancha past)


def _kk_worker_nomi():
    """Shu jarayon nomi (ijara egasi). Tasodifiy qo'shimcha — qayta ishga tushgan bot eski ijarani «o'ziniki» deb
    olmasin: eski nusxa olgan odamlar ikkinchi marta olinmaydi."""
    import socket
    asos = os.environ.get('RENDER_INSTANCE_ID') or socket.gethostname() or 'bot'
    return re.sub(r'[^A-Za-z0-9_.:-]', '', f'{asos}-{os.getpid()}-{os.urandom(2).hex()}')[-40:] or 'bot'


KONKURS_WORKER = _kk_worker_nomi()
# Tarqatma (konkurs e'loni Mijozlar'ga) — ESKI bot orqali: mijozlar yangi botga hali yozmagan, unga yozib bo'lmaydi.
ESKI_BOT_TOKEN = os.environ.get('ESKI_BOT_TOKEN', '').strip()
ESKI_BOT_USERNAME = 'kraken_mobile_shop_bot'


def _parse_end_time(end_str):
    """end_time matnini UTC timestamp (soniya)ga aylantiradi (Apps Script konkursTugashMs bilan BIR XIL qoida).
      1) zonali ISO satr: '...Z' (Apps Script Date->JSON, masalan '2026-07-08T16:10:00.000Z') yoki '+05:00' —
         zona hisobga olinadi, QAYTA -5 soat QILINMAYDI.
      2) 'YYYY-MM-DD HH:MM[:SS]' (zonasiz, naive) — Toshkent vaqti (UTC+5) deb qabul qilinadi, -5 soat qilinadi.
    Bo'sh / tushunarsiz — None.
    """
    if not end_str:
        return None
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?$',
                 str(end_str).strip(), re.I)
    if not m:
        return None
    from datetime import datetime
    import calendar
    try:
        dt = datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]), int(m[6] or 0))
    except ValueError:
        return None
    ts = calendar.timegm(dt.timetuple())
    zona = m[7]
    if not zona:
        return ts - 5 * 3600
    if zona.upper() == 'Z':
        return ts
    z = zona.replace(':', '')
    return ts - (1 if z[0] == '+' else -1) * (int(z[1:3]) * 3600 + int(z[3:5]) * 60)


def _kk_vaqt(ts):
    """UTC timestamp → 'dd.mm.yyyy HH:MM' Toshkent vaqtida."""
    from datetime import datetime, timezone, timedelta
    return (datetime.fromtimestamp(ts, timezone.utc) + timedelta(hours=5)).strftime('%d.%m.%Y %H:%M')


def _kk_aktivmi(k):
    """Konkursga hozir qatnashsa bo'ladimi: status 'active' va tugash vaqti o'tmagan.
    getKonkurs aktiv yo'q bo'lsa OXIRGI TUGAGAN konkursni qaytaradi — shu yerda ushlanadi."""
    if not k or str(k.get('status', '')).lower() != 'active':
        return False
    end = _parse_end_time(k.get('end_time'))
    return not end or end > time.time()


def _kk_sheet(action, timeout=30, **params):
    """Apps Script (API_KEY bilan). Javob {ok: …} bo'lsa — dict, aks holda None (tarmoq yoki ESKI versiya —
    eskisi noma'lum action'ga e'lonlar ro'yxatini qaytaradi, unda 'ok' yo'q).
    🔴 Xato matnida URL (key=…) bor — logga faqat xato turi yoziladi."""
    if not SHEET_URL or not API_KEY:
        logger.error(f'konkurs sheet {action}: SHEET_URL yoki API_KEY env bo\'sh')
        return None
    p = {'action': action, 'callback': 'd', 'key': API_KEY}
    p.update({k: str(v) for k, v in params.items() if v is not None})
    try:
        r = req.get(SHEET_URL, params=p, timeout=timeout)
        m = re.match(r'^d\((.*)\)\s*;?\s*$', (r.text or '').strip(), re.S)
        j = json.loads(m.group(1)) if m else None
        # BUGUN147: jim None / «ruxsat» — logga (kalit va URL'siz): admin buyrug'i nega ishlamagani ko'rinsin
        if not (isinstance(j, dict) and 'ok' in j):
            logger.error(f'konkurs sheet {action}: javob {r.status_code}, JSONP emas ({len(r.text or "")} belgi)')
        elif j.get('msg') == 'ruxsat':
            logger.error(f'konkurs sheet {action}: ruxsat — Render API_KEY Apps Script API_KEY ga mos emas')
        return j if isinstance(j, dict) and 'ok' in j else None
    except Exception as e:
        logger.error(f'konkurs sheet {action}: {type(e).__name__}')
        return None


# BUGUN173 (2026-10-14): /start → Mijozlar.yangi_bot (yangi bot) yoki eski_bot (eski botga yozgan) — Apps Script botStart.
# 3176 (2026-10-25): konkurs oqimi — /start va kanalga a'zo / chiqish voqealari NAVBATGA yoziladi, fonda har MIJOZ_KOP_S
# soniyada BITTA POST bilan (≤ MIJOZ_KOP_MAX ta) Apps Script botStartKop'ga. Ilgari har /start — alohida so'rov: yuzlab odam
# bir daqiqada kirsa Apps Script'ning bir vaqtdagi so'rov chegarasiga urilardi. Javob yo'q / qulf band — navbatda qoladi,
# keyingi safar qayta (Apps Script birinchi vaqtni qayta yozmaydi — qayta yuborish xavfsiz). Webhook kutmaydi.
_MIJOZ_BOT_YOZILGAN = set()   # (kanal, user_id, manba) — shu jarayonda navbatga tushganlar: har /start'da takror yubormaslik
_MIJOZ_KOP = []               # [{tur, user_id, …, vaqt}] — eng eskisi boshida
_MIJOZ_KOP_QULF = threading.Lock()
MIJOZ_KOP_S = 3
MIJOZ_KOP_MAX = 40            # Apps Script MJ_KOP_MAX = 50
MIJOZ_KOP_CHEGARA = 20000     # xotira himoyasi: Apps Script uzoq yotsa — eng eskisi tashlanadi (logda)
_mijoz_kop_xato = {'vaqt': 0.0}


def _tk_hozir():
    return time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(time.time() + 5 * 3600))   # Toshkent (UTC+5, yozgi vaqt yo'q)


def _mijoz_navbatga(d):
    with _MIJOZ_KOP_QULF:
        _MIJOZ_KOP.append(d)
        if len(_MIJOZ_KOP) > MIJOZ_KOP_CHEGARA:
            del _MIJOZ_KOP[:len(_MIJOZ_KOP) - MIJOZ_KOP_CHEGARA]
            logger.error(f'mijoz navbati {MIJOZ_KOP_CHEGARA} dan oshdi — eng eskilari tashlandi')


async def mijoz_bot_qayd(user, kanal, manba=''):
    """user — Telegram 'from' (id, username, first_name, language_code). kanal: 'yangi' | 'eski'.
    manba — /start parametri (konkurs posti havolasi va h.k.; Apps Script tozalaydi, bo'sh — 'bot')."""
    try:
        uid = str((user or {}).get('id') or '')
        manba = str(manba or '')[:64]
        if not uid or (kanal, uid, manba) in _MIJOZ_BOT_YOZILGAN:
            return
        if len(_MIJOZ_BOT_YOZILGAN) > 20000:
            _MIJOZ_BOT_YOZILGAN.clear()
        _MIJOZ_BOT_YOZILGAN.add((kanal, uid, manba))
        _mijoz_navbatga({'tur': 'start', 'user_id': uid, 'kanal': kanal, 'username': user.get('username') or '',
                         'ism': user.get('first_name') or '', 'til': user.get('language_code') or '', 'manba': manba,
                         'vaqt': _tk_hozir()})
    except Exception as e:
        logger.error(f'mijoz bot qayd ({kanal}): {type(e).__name__}')


def mijoz_kanal_qayd(cm):
    """`chat_member`: kanalga a'zo bo'ldi / chiqdi → Mijozlar.kanal_obuna (+ a'zo bo'lganda manba — taklif havolasi nomi,
    masalan konkurs posti uchun yaratilgan havola). Faqat navbatga — tarmoq yo'q (webhook ichida chaqirsa bo'ladi)."""
    try:
        if not isinstance(cm, dict):
            return ''
        eski, yangi = cm.get('old_chat_member') or {}, cm.get('new_chat_member') or {}
        user = yangi.get('user') or {}
        if user.get('is_bot') or not user.get('id') or _azo(eski) == _azo(yangi):
            return ''
        chat = cm.get('chat') or {}
        holat = 'a' if _azo(yangi) else 'c'
        _mijoz_navbatga({'tur': 'kanal', 'user_id': str(user['id']), 'username': user.get('username') or '',
                         'ism': user.get('first_name') or '', 'til': user.get('language_code') or '',
                         'kanal': chat.get('username') or str(chat.get('id') or ''), 'holat': holat,
                         'havola': ((cm.get('invite_link') or {}).get('name') or '')[:64] if holat == 'a' else '',
                         'vaqt': _tk_hozir()})
        return holat
    except Exception as e:
        logger.error(f'mijoz kanal qayd: {type(e).__name__}')
        return ''


def _kk_post(action, timeout=40, **body):
    """Apps Script doPost — kalit TANADA (katta to'plam GET URL'ga sig'maydi). {ok: …} → dict, aks holda None.
    🔴 Logga faqat xato turi (URL / kalit yo'q)."""
    if not SHEET_URL or not API_KEY:
        logger.error(f'sheet POST {action}: SHEET_URL yoki API_KEY env bo\'sh')
        return None
    try:
        r = req.post(SHEET_URL, data=json.dumps(dict(body, action=action, key=API_KEY), ensure_ascii=False).encode('utf-8'),
                     headers={'Content-Type': 'text/plain;charset=utf-8'}, timeout=timeout)
        j = json.loads(r.text) if (r.text or '').lstrip().startswith('{') else None
        if not (isinstance(j, dict) and 'ok' in j):
            logger.error(f'sheet POST {action}: javob {r.status_code}, JSON emas ({len(r.text or "")} belgi)')
            return None
        return j
    except Exception as e:
        logger.error(f'sheet POST {action}: {type(e).__name__}')
        return None


def _mijoz_kop_yubor():
    """Navbat boshidan ≤ MIJOZ_KOP_MAX tasini botStartKop bilan yozadi (bloklaydi — faqat fon oqimida).
    Yozildi — navbatdan olinadi; yo'q — joyida qoladi. Nechta yozilganini qaytaradi (0 — yozilmadi yoki bo'sh)."""
    with _MIJOZ_KOP_QULF:
        to_plam = _MIJOZ_KOP[:MIJOZ_KOP_MAX]
    if not to_plam:
        return 0
    j = _kk_post('botStartKop', royxat=to_plam)
    if not (j and j.get('ok')):
        hozir = time.time()
        if hozir - _mijoz_kop_xato['vaqt'] >= 600:
            _mijoz_kop_xato['vaqt'] = hozir
            logger.error(f'mijoz navbati: yozilmadi ({(j or {}).get("msg") or "javob yo`q"}), navbatda {len(_MIJOZ_KOP)}')
        return 0
    with _MIJOZ_KOP_QULF:
        # faqat shu oqim boshidan oladi, qolganlar oxiriga qo'shiladi — boshdagi len(to_plam) ta aynan yuborilganlar
        del _MIJOZ_KOP[:len(to_plam)]
    return len(to_plam)


async def mijoz_kop_loop():
    while True:
        await asyncio.sleep(MIJOZ_KOP_S)
        try:
            n = MIJOZ_KOP_MAX
            while n == MIJOZ_KOP_MAX:   # navbat to'la bo'lsa — kutmasdan ketma-ket
                n = await blok(_mijoz_kop_yubor) if _MIJOZ_KOP else 0
            if not _MIJOZ_KOP:
                continue
            if n == 0:
                await asyncio.sleep(12)   # Apps Script javob bermadi / qulf band — biroz kutib qayta
        except Exception as e:
            logger.error(f'mijoz navbat: {type(e).__name__}')


# ── 3184: SAVAT ESLATMASI va TAKROR QATORLAR — kimga (tanlov) va belgi Apps Script'da (savatEslatmaOl), bot faqat yuboradi.
# NEGA bot (Apps Script vaqt trigger'i emas): yangi trigger / tashqi so'rov egasidan qo'lda «Allow» so'raydi; bot esa Telegram'ga
# allaqachon yozadi — 429 ni kutadi, bloklaganni ajratadi (_kk_tg). SAVAT_ESLATMA (Render env): 'quruq' (sukut) — hech kimga
# yozilmaydi, logda faqat id oxirgi 3 raqami, til, № · 'ochiq' — yuboriladi · 'yoq' — o'chiq. Faqat 10:00–21:00 (Toshkent),
# 30 daqiqada bir, bir chaqiruvda ≤ 30 ta. Belgi YUBORISHDAN OLDIN qo'yiladi (qulf ichida) — tarmoq uzilsa ham ikki marta ketmaydi.
SAVAT_ESL_S = 1800
SAVAT_ESL_MAX = 30           # Apps Script SAVAT_ESL_MAX
SAVAT_ESL_SOAT = (10, 21)    # Apps Script SAVAT_ESL_SOAT
SAVAT_ESL_MATN = {'uz': ("Savatingizda tovar qoldi — u hali sotuvda 📱 Ko'rish 👇", 'Savat'),
                  'ru': ('В корзине остался товар — он ещё в продаже 📱 Посмотреть 👇', 'Корзина')}


def _savat_rejim():
    r = (os.environ.get('SAVAT_ESLATMA') or 'quruq').strip().lower()
    return r if r in ('quruq', 'ochiq', 'yoq') else 'quruq'


def _savat_oyna(t=None):
    soat = time.gmtime((time.time() if t is None else t) + 5 * 3600).tm_hour
    return SAVAT_ESL_SOAT[0] <= soat < SAVAT_ESL_SOAT[1]


def _savat_xabar(til):
    matn, tugma = SAVAT_ESL_MATN['ru' if til == 'ru' else 'uz']
    return matn, {'inline_keyboard': [[{'text': tugma, 'web_app': {'url': SAYT_URL + '?p=cart'}}]]}


def _savat_yubor(royxat, tg=None, uxla=0.1):
    """royxat — [{uid, til, nums}] → (yuborildi soni, [bloklagan uid]). Har xabar orasida uxla s (Telegram: ~30 xabar / s)."""
    tg = tg or _kk_tg
    n, bl = 0, []
    for x in (royxat or [])[:SAVAT_ESL_MAX]:
        uid = str(x.get('uid') or '')
        if not uid.isdigit():
            continue
        matn, markup = _savat_xabar(x.get('til'))
        h, _ = tg('sendMessage', {'chat_id': int(uid), 'text': matn, 'reply_markup': markup})
        if h == 'yuborildi':
            n += 1
        elif h == 'bloklagan':
            bl.append(uid)
        time.sleep(uxla)
    return n, bl


def _savat_eslatma_bir(t=None):
    """Bir aylanish. → (rejim, natija dict) yoki None (o'chiq / oyna tashqarisi / Apps Script javob bermadi)."""
    rejim = _savat_rejim()
    if rejim == 'yoq' or not _savat_oyna(t):
        return None
    j = _kk_post('savatEslatmaOl', rejim=rejim)
    if not (j and j.get('ok')):
        logger.error(f'savat eslatma: ro`yxat olinmadi ({(j or {}).get("msg") or "javob yo`q"})')
        return None
    if rejim == 'quruq':
        r = [f'{x.get("id")} {x.get("til")} ' + ' '.join('№' + str(n) for n in (x.get('nums') or [])) for x in (j.get('royxat') or [])]
        logger.info(f'savat eslatma (quruq): {j.get("jami", 0)} ta' + (' — ' + ', '.join(r) if r else ''))
        return 'quruq', {'jami': j.get('jami', 0), 'royxat': r}
    n, bl = _savat_yubor(j.get('royxat') or [])
    if bl:
        _kk_post('savatEslatmaNatija', blok=bl)
    logger.info(f'savat eslatma: {n} yuborildi, {len(bl)} bloklagan (jami {j.get("jami", 0)})')
    return 'ochiq', {'jami': j.get('jami', 0), 'yuborildi': n, 'blok': len(bl)}


async def savat_eslatma_loop():
    if SAVAT_ESLATMA_S:   # 5716: yangi eslatma (1 soat / 1 kun / 3 kun, savat_loop) yoqiq — bu eski 24 soatlik ikkinchi xabar bermasin
        return
    await asyncio.sleep(300)   # ishga tushganda boshqa yuklashlar avval
    while True:
        try:
            await blok(_savat_eslatma_bir)
        except Exception as e:
            logger.error(f'savat_eslatma_loop: {type(e).__name__}')
        await asyncio.sleep(SAVAT_ESL_S)


def _birlashtir_kutish(t=None):
    """Keyingi 04:00 (Toshkent) gacha necha soniya."""
    t = time.time() if t is None else t
    tk = (t + 5 * 3600) % 86400
    return (4 * 3600 - tk) % 86400 or 86400


async def mijoz_birlashtir_loop():
    """Kunda bir marta, 04:00: bir user_id — bitta Mijozlar qatori (ortiqchasi Mijozlar_birlashtirildi ga). Logda — faqat sonlar."""
    while True:
        await asyncio.sleep(_birlashtir_kutish())
        try:
            j = await blok(_kk_post, 'mijozBirlashtir', 120)
            if j and j.get('ok'):
                logger.info(f'mijoz birlashtirish: {j.get("guruh", 0)} odam, {j.get("olindi", 0)} qator olindi, qoldi {j.get("qator", 0)}')
            else:
                logger.error(f'mijoz birlashtirish: {(j or {}).get("msg") or "javob yo`q"}')
        except Exception as e:
            logger.error(f'mijoz_birlashtir_loop: {type(e).__name__}')
        await asyncio.sleep(60)


_KK_BLOK_BELGI = ('blocked', 'deactivated', 'chat not found', 'peer_id_invalid', 'user not found',
                  'bot was kicked', "bot can't initiate")


def _kk_tg(usul, payload, token=None, timeout=20, urinish=3, files=None):
    """Telegram so'rovi → (natija, javob). natija:
      'yuborildi' · 'bloklagan' (403 / foydalanuvchi yo'q) · 'xato' (Telegram aniq rad etdi — ketmadi) ·
      'noaniq' (tarmoq uzildi / 5xx — ketgan bo'lishi mumkin; QAYTA YUBORILMAYDI).
    429 — Telegram aytgan retry_after kutilib, qayta (ilgari xabar jimgina yo'qolardi).
    files — fayl yuklash (multipart; ichidagi fayl — bayt, qayta urinishda ham o'qiladi)."""
    url = f'https://api.telegram.org/bot{token}/{usul}' if token else f'{TG_API}/{usul}'
    for n in range(urinish):
        try:
            if files:
                r = req.post(url, data={k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                                        for k, v in payload.items()}, files=files, timeout=timeout)
            else:
                r = req.post(url, json=payload, timeout=timeout)
        except Exception as e:
            logger.error(f'konkurs tg {usul}: {type(e).__name__}')
            return 'noaniq', None
        try:
            j = r.json()
        except Exception:
            j = None
        j = j if isinstance(j, dict) else {}
        if r.status_code == 200 and j.get('ok'):
            return 'yuborildi', j
        if r.status_code == 429:
            if n + 1 < urinish:
                kut = (j.get('parameters') or {}).get('retry_after') or 5
                time.sleep(min(float(kut), 60) + 0.5)
                continue
            return 'xato', j
        tavsif = str(j.get('description', '')).lower()
        if r.status_code == 403 or (r.status_code == 400 and any(b in tavsif for b in _KK_BLOK_BELGI)):
            return 'bloklagan', j
        if 400 <= r.status_code < 500:
            logger.warning(f'konkurs tg {usul}: {r.status_code} {tavsif[:120]}')
            return 'xato', j
        return 'noaniq', j
    return 'xato', None


def _kk_shaxsiy(chat_id, matn, markup, rasm=None, token=None):
    """Bir odamga BITTA xabar: rasm bilan (bo'lsa), bo'lmasa matn. Keyingi usulga faqat 'xato' (aniq ketmagan) da
    o'tiladi — 'noaniq' da ikkinchi xabar yuborilmaydi (ilgari rasm → matn zaxirasi ba'zan ikkalasini ham yuborardi)."""
    for r in ([rasm] if isinstance(rasm, str) else (rasm or [])):
        if not r or len(matn) > 1024:
            continue
        h, _ = _kk_tg('sendPhoto', {'chat_id': chat_id, 'photo': r, 'caption': matn, 'parse_mode': 'HTML',
                                    'reply_markup': markup}, token=token)
        if h != 'xato':
            return h
    h, _ = _kk_tg('sendMessage', {'chat_id': chat_id, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': markup},
                  token=token)
    return h


def _kk_sinovmi(prize):
    """Sinov konkursi — sovrin nomi «TEST» yoki «🧪» bilan boshlanadi (chiqarish kuni 1–2 kishilik sinov, HOZIR.md).
    Nega: asosiy kanalga sinov xabari HECH QACHON ketmaydi (G11.0, foydalanuvchi) — kanal posti va anons TEST kanalga,
    «/tarqatma … hammaga» (~287 mijoz) — umuman yo'q."""
    p = str(prize or '').strip()
    return p.upper().startswith('TEST') or p.startswith('🧪')


def _kk_kanal_post(matn, toplamlar, markup, kanal=None):
    """Kanalga natija posti. toplamlar: [file_id'lar, url'lar] — birinchi ishlagani (token almashsa file_id o'tmaydi).
    1 rasm — sendPhoto (matn sig'sa — bitta post); ko'p rasm — albom + tugma alohida xabarda (albomga tugma qo'yilmaydi).
    kanal: sukut — CHANNEL; sinov konkursi — TEST_CHANNEL (_kk_sinovmi)."""
    kanal = kanal or kanal_tanla('konkurs')
    sigadi = len(matn) <= 1000
    for rasmlar in toplamlar:
        rasmlar = [r for r in (rasmlar or []) if r][:10]
        if not rasmlar:
            continue
        if len(rasmlar) == 1:
            p = {'chat_id': kanal, 'photo': rasmlar[0]}
            if sigadi:
                p.update(caption=matn, parse_mode='HTML', reply_markup=markup)
            h, _ = _kk_tg('sendPhoto', p)
        else:
            media = [{'type': 'photo', 'media': r} for r in rasmlar]
            if sigadi:
                media[0].update(caption=matn, parse_mode='HTML')
            h, _ = _kk_tg('sendMediaGroup', {'chat_id': kanal, 'media': media}, timeout=40)
        if h == 'xato':
            continue
        if h != 'yuborildi' or (len(rasmlar) == 1 and sigadi):
            return h
        _kk_tg('sendMessage', {'chat_id': kanal, 'text': '🛍' if sigadi else matn, 'parse_mode': 'HTML',
                               'reply_markup': markup})
        return 'yuborildi'
    h, _ = _kk_tg('sendMessage', {'chat_id': kanal, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': markup})
    return h


def _kk_rasmlar(k):
    """Sovrin rasmlari → (file_id'lar, url'lar). file_id — shu bot yuklagan; url — zaxira."""
    fids, urls, kor = [], [], set()
    for ustun in ('prizePicFileIds', 'prizePics'):
        for p in str((k or {}).get(ustun) or '').split(','):
            p = p.strip()
            if p and p not in kor:
                kor.add(p)
                (urls if p.startswith('http') else fids).append(p)
    return fids[:10], urls[:10]


_KK_MEDAL = ['🥇', '🥈', '🥉']


def _kk_medal(o):
    return _KK_MEDAL[o - 1] if 1 <= o <= 3 else f"{o}."


def _kk_orin(w, idx):
    try:
        return int(w.get('place') or idx + 1)
    except (TypeError, ValueError):
        return idx + 1


def _kk_goliblar_matni(winners):
    """G'oliblar qatori (mag'lubga, kanalga, adminga): 🥇 @user — sovg'a."""
    q = []
    for idx, w in enumerate(winners or []):
        wp = w.get('prize', '')
        q.append(f"{_kk_medal(_kk_orin(w, idx))} {winner_display(w)}" + (f" — {html_escape(wp)}" if wp else ""))
    return "\n".join(q) if q else "—"


def _kk_golib_xabari(place, prize):
    cap = (
        f"🏆 <b>Tabriklaymiz! Siz g'olib bo'ldingiz!</b> 🎊\n\n"
        f"{_kk_medal(place)} <b>{place}-o'rin</b> — <b>{html_escape(prize)}</b>\n\n"
        f"🎁 Sovg'angizni olish uchun adminga yozing.\n"
        f"🎁 Для получения приза напишите администратору."
    )
    return cap, {"inline_keyboard": [[{
        "text": "📩 Adminga yozish / Написать админу", "url": f"https://t.me/{ADMIN_USERNAME}"}]]}


def _kk_belgi(e, tugma):
    """3811: konkurs yakun tugmalari belgisi — `konkurs-<YYYYMMDD>-<tugma>` (sana — konkurs tugash kuni, Toshkent; jadvaldagi
    end_time dan o'zi, qo'lda yozilmaydi). Sayt uni `startapp` / `?p=` dan o'qib Korishlar «kirish» qatoriga yozadi (trackUser),
    admin «📊 Tahlil» da har tugma alohida: kirgan odam va keyin pullik xarid. NEGA: 3762 — yakun tugmalari belgisiz edi,
    konkursdan kim kelgani ko'rinmadi. Telegram startapp: faqat A-Z a-z 0-9 _ - (≤ 64); sayt manbaTozala ≤ 30."""
    ts = _parse_end_time((e or {}).get('end_time')) or time.time()
    return 'konkurs-' + time.strftime('%Y%m%d', time.gmtime(ts + 5 * 3600)) + '-' + tugma


def _kk_maglub_xabari(prize, win_text, belgi=''):
    cap = (
        f"🎁 <b>{html_escape(prize)}</b> konkursi yakunlandi!\n\n"
        f"🏆 <b>G'oliblar / Победители:</b>\n{win_text}\n\n"
        f"🎁 Ammo sizga <b>10$lik vaucher</b> sovg'a qilamiz!\n"
        f"Istalgan smartfonni tanlang va 10$ chegirma bilan xarid qiling. 🛒\n"   # epaqa: gap bosh harf bilan
        f"❗️Vaucher faqat 1 kun davomida amal qiladi.\n\n"
        f"🎁 Но мы дарим вам <b>ваучер на 10$</b>!\n"
        f"Выберите любой смартфон и получите скидку 10$ на покупку. 🛒\n"
        f"❗️Ваучер действует только 1 день."
    )
    return cap, {"inline_keyboard": [[{
        "text": "🛍 Smartfonlarni ko'rish / Смотреть смартфоны",
        "web_app": {"url": SAYT_URL + (f'?p={belgi}' if belgi else '')}}]]}   # 3811: web_app — startapp yo'q, ?p= o'qiladi


def _kk_kanal_xabari(prize, win_text, belgi=''):
    matn = (
        f"🎊 <b>KONKURS YAKUNLANDI!</b> 🎊\n"
        f"🎁 <b>{html_escape(prize)}</b>\n\n"
        f"🏆 <b>G'oliblar / Победители:</b>\n{win_text}\n\n"
        f"🇺🇿 G'oliblarni tabriklaymiz! Sovg'ani olish uchun admin bilan bog'laning.\n"
        f"🇷🇺 Поздравляем победителей! Для получения приза свяжитесь с админом.\n\n"
        f"📅 Har oy yangi konkurslar — kuzatib boring!"
    )
    return matn, {"inline_keyboard": [[{
        "text": "🛍 Do'kon / Магазин", "url": f"https://t.me/{BOT_USERNAME}?startapp" + (f'={belgi}' if belgi else '')}]]}


def _kk_sovrinlar(k):
    arr = k.get('prizesArr')
    if not isinstance(arr, list):
        arr = [x.strip() for x in str(k.get('prizes') or '').strip().strip('[]').split(',') if x.strip()]
    return [str(x) for x in arr if str(x).strip()]


def _kk_oz_matn(k, til, prize, end, sovrin):
    """BUGUN125: admin Konkurs varag'iga o'zi yozgan matn (tarqatma_matni / tarqatma_matni_ru). Bo'sh — None (eski matn).
    HTML sifatida emas, oddiy matn sifatida (escape) — <, & xato bermasin; o'rinbosarlar: {sovrin} {sovrinlar} {tugaydi} {bot}."""
    oz = str(k.get('tarqatma_matni_ru' if til == 'ru' else 'tarqatma_matni') or '').strip()
    if not oz:
        return None
    m = html_escape(oz).replace('\r\n', '\n')
    vaqt = f"{_kk_vaqt(end)} ({'по Ташкенту' if til == 'ru' else 'Toshkent vaqti'})" if end else ''
    for kalit, qiymat in (('{sovrin}', f"<b>{prize}</b>"), ('{sovrinlar}', "\n".join(sovrin)),
                          ('{tugaydi}', vaqt), ('{bot}', f"@{BOT_USERNAME}")):
        m = m.replace(kalit, qiymat)
    return m


def _kk_tarqatma_xabari(k, til):
    """Konkurs e'loni (rebranding bilan) — eski botdan Mijozlar'ga. Tugma yangi botda konkursga olib boradi.
    BUGUN125: Konkurs varag'ida o'z matni bo'lsa — o'sha (tugma baribir avtomatik qo'shiladi)."""
    prize = html_escape(str(k.get('prize') or ''))
    end = _parse_end_time(k.get('end_time'))
    sovrin = [f"{_kk_medal(i + 1)} {html_escape(p)}" for i, p in enumerate(_kk_sovrinlar(k))]
    oz = _kk_oz_matn(k, til, prize, end, sovrin)
    tugma = "🎁 Участвовать" if til == 'ru' else "🎁 Qatnashish"
    if oz:
        return oz, {"inline_keyboard": [[{"text": tugma, "url": f"https://t.me/{BOT_USERNAME}?start=konkurs"}]]}
    # BUGUN180 (foydalanuvchi, 2026-10-14, 4-band): eski botdan — yangi botga hali o'tmaganlarga; matn aynan shu
    if til == 'ru':
        q = ["🌚 Вы всё ещё не перешли в бот? Там уже стартовал конкурс",
             "🎁 Чтобы участвовать — нажмите кнопку ниже 👇"]
        tugma = "🎁 Участвовать"
    else:
        q = ["🌚 Siz hali ham botga o'tmadingizmi? U yerda allaqachon konkursga start berildi",
             "🎁 Qatnashish uchun pastdagi tugmani bosing 👇"]
        tugma = "🎁 Qatnashish"
    return "\n".join(q), {"inline_keyboard": [[{"text": tugma, "url": f"https://t.me/{BOT_USERNAME}?start=konkurs"}]]}


def _kk_yangibot_xabari(k, til):
    """BUGUN184 (v169/v170): yangi botga /start bosgan, lekin konkursda qatnashmaganlarga — YANGI bot orqali, bir marta.
    Tugma — callback (ular allaqachon botda): bosilsa start_konkurs_flow (telefon so'rovi) boshlanadi.
    BUGUN190 (foydalanuvchi, 2026-10-14, B): 👋 → 🌚; tugma ikkala tilda «🎯 Qatnashish / Участвовать» — emoji bitta.
    3321 (Owner, 2026-10-31): matn almashdi — qatorlar orasida bitta bo'sh qator, «Toshkent vaqti» yo'q; end bo'sh — ⏰ yo'q."""
    end = _parse_end_time(k.get('end_time'))
    if til == 'ru':
        q = ["🌚 В связи с ребрендингом Nuqta Tech объявляет конкурс!", "🎁 12 победителей, а всем участникам — ваучер на 10$!"]
        if end:
            q.append(f"⏰ Завершится: {_kk_vaqt(end)}")
        q.append("Чтобы участвовать — нажмите кнопку ниже 👇")
    else:
        q = ["🌚 Nuqta tech rebranding munosabati bilan konkurs e'lon qildi!",
             "🎁 G'oliblar 12 ta va barcha qatnashchilarga 10$ vaucher beriladi!"]
        if end:
            q.append(f"⏰ Tugaydi: {_kk_vaqt(end)}")
        q.append("Qatnashish uchun pastdagi tugmani bosing 👇")
    tugma = "🎯 Qatnashish / Участвовать"
    return "\n\n".join(q), {"inline_keyboard": [[{"text": tugma, "callback_data": "kk_qatnash"}]]}


async def _kk_admin(matn, joy=None, markup=None):
    if markup:
        await blok(send_msg, joy or ADMIN_ID, matn, markup)
    else:
        await blok(send_msg, joy or ADMIN_ID, matn)


# ═══ BUGUN147: g'oliblar obunasi, kanaldan chiqish ogohlantirishi, yashirin oyna, /start bloki ═══
def _kk_kanal(k):
    """Shu konkurs uchun obuna talab qilinadigan kanal: sinov (TEST…/🧪) — TEST_CHANNEL, aks holda — CHANNEL."""
    return kanal_tanla('konkurs_sinov' if _kk_sinovmi((k or {}).get('prize')) else 'konkurs')


def _kk_kanal_havola(kanal):
    k = str(kanal or '')
    return f'https://t.me/{k.lstrip("@")}' if k.startswith('@') else CHANNEL_LINK


def _kk_obunami(uid, kanal, urinish=3, oraliq=2):
    """G'olib kanalga obunami: True / False / None (bilib bo'lmadi). 🔴 is_member tarmoq xatosida False qaytaradi —
    bu yerda xato «obuna emas» EMAS (BUGUN147): faqat Telegram aniq holat (left / kicked) aytsa — False."""
    for n in range(urinish):
        try:
            r = req.get(f'{TG_API}/getChatMember', params={'chat_id': kanal, 'user_id': uid}, timeout=10)
            j = r.json()
        except Exception as e:
            logger.error(f'konkurs obuna: {type(e).__name__}')
            j = None
        if isinstance(j, dict) and j.get('ok') and isinstance(j.get('result'), dict):
            return _azo(j['result'])
        if n + 1 < urinish:
            time.sleep(oraliq * (n + 1))
    return None


def _kk_yashirinmi(k):
    """Konkurs oynasi yashirinmi (Script Property KONKURS_YASHIRIN). Maydon yo'q (eski Apps Script) — yashirin."""
    return (k or {}).get('yashirin') is not False


_kk_kalitli = set()   # yashirin konkursga «kalit» bilan (saytda logo 3 marta → ?start=konkurs_y) kelgan user_id'lar


def _kk_korsatsinmi(k, uid):
    """Begona yashirin konkursni ko'rmaydi; admin va kalit bilan kelgan — ko'radi."""
    return not _kk_yashirinmi(k) or uid == ADMIN_ID or uid in _kk_kalitli or uid in SINOVCHI_IDS   # BUGUN213 §6b


def _kk_obunasiz_xabari(prize):
    cap = (
        f"😔 <b>Siz g'olib chiqdingiz, lekin kanalga obuna emassiz — sovg'a berilmaydi, qayta tanlaymiz.</b>\n"
        f"🎁 {html_escape(prize)}\n\n"
        f"😔 <b>Вы стали победителем, но не подписаны на канал — приз не выдаётся, мы выберем победителя заново.</b>"
    )
    return cap, {"inline_keyboard": [[{"text": "📢 Kanal / Канал", "url": CHANNEL_LINK}]]}


async def _kk_obuna_tekshir(kid, e, joy):
    """endKonkurs dan keyin, xabarlar va kanal postidan OLDIN: har g'olib kanalga obunami. Obuna emas (aniq) —
    o'rniga boshqasi (konkursQaytaTanla — jadvalda, idempotent: restartda takrorlanmaydi, o'sha odam qayta tushmaydi).
    Tekshirib bo'lmasa — g'olib QOLADI, adminga «tekshirib bo'lmadi». Qaytaradi (yakuniy g'oliblar, izohlar) yoki
    None — tekshiruv yopilmadi (konkursObunaTugadi javob bermadi; xabarlar kutadi, admin /konkursdavom)."""
    kanal = _kk_kanal(e)
    izoh = []
    for w in list(e.get('winners') or []):
        try:
            place = int(w.get('place') or 0)
        except (TypeError, ValueError):
            continue
        md = _kk_medal(place)
        joriy = w
        for _ in range(30):
            uid = str(joriy.get('user_id') or '')
            ob = await blok(_kk_obunami, uid, kanal)
            if ob is True:
                break
            if ob is None:
                izoh.append(f"⚠️ {md} {winner_display(joriy)} — obunani tekshirib bo'lmadi (Telegram javob bermadi). "
                            f"G'olib o'zgarmadi — o'zingiz tekshiring.")
                break
            r = await _kk_sorov('konkursQaytaTanla', id=kid, place=place, user_id=uid)
            if r is None or not r.get('ok'):
                izoh.append(f"⚠️ {md} {winner_display(joriy)} — obuna emas, lekin qayta tanlab bo'lmadi "
                            f"({html_escape((r or {}).get('msg') or 'Apps Script javob bermadi')}). G'olib o'zgarmadi.")
                break
            if r.get('nomzod_yoq'):
                izoh.append(f"⚠️ {md} {winner_display(joriy)} — obuna emas, boshqa nomzod qolmadi. G'olib o'zgarmadi.")
                break
            yangi = r.get('winner') or {}
            if str(yangi.get('user_id') or '') == uid:
                break
            izoh.append(f"🔁 {md} {winner_display(r.get('old') or joriy)} — kanalga obuna emas → "
                        f"yangi g'olib: {winner_display(yangi)}")
            joriy = yangi
        else:
            izoh.append(f"⚠️ {md} — 30 marta qayta tanlandi, to'xtatildi. Hozirgi: {winner_display(joriy)}")
    t = await _kk_sorov('konkursObunaTugadi', id=kid)
    if t is None or not t.get('ok'):
        await _kk_admin(f"⚠️ Konkurs <b>{html_escape(kid)}</b>: obuna tekshiruvini yopib bo'lmadi "
                        f"({html_escape((t or {}).get('msg') or 'Apps Script javob bermadi')}) — xabarlar va kanal "
                        f"posti hali ketmadi.\nDavom: /konkursdavom {html_escape(kid)}", joy)
        return None
    return t.get('winners') or [], izoh


# Kanaldan chiqish: qatnashchilar ro'yxati — keshda (har chiqishda jadval so'ralmaydi), 5 daqiqada yangilanadi
KK_IDS_UMR_S = 300
_kk_ids = {'kid': None, 'ids': set(), 'vaqt': 0}
_kk_chiqqan = set()   # (kid, uid) — shu jarayonda ogohlantirilgan (jadval javob bermasa ham ikkinchisi ketmaydi)
_kk_ids_lock = threading.Lock()


def _kk_qatnashchimi(kid, uid):
    """True / False — keshdan; None — ro'yxat olinmadi (konkursChiqdi o'zi tekshiradi)."""
    hozir = time.time()
    with _kk_ids_lock:
        if _kk_ids['kid'] == kid and hozir - _kk_ids['vaqt'] < KK_IDS_UMR_S:
            return uid in _kk_ids['ids']
    r = _kk_sheet('konkursQatnashIds', id=kid)
    with _kk_ids_lock:
        if r and r.get('ok'):
            _kk_ids.update(kid=kid, ids={str(x) for x in (r.get('ids') or [])}, vaqt=hozir)
            return uid in _kk_ids['ids']
        if _kk_ids['kid'] == kid:
            return uid in _kk_ids['ids'] or None
    return None


def _kk_qatnashchi_qosh(kid, uid):
    with _kk_ids_lock:
        if _kk_ids['kid'] == str(kid):
            _kk_ids['ids'].add(str(uid))


def _kk_chiqish_matni(kanal):
    k = html_escape(kanal)
    return (
        f"⚠️ <b>Kanaldan chiqib ketdingiz</b> — konkursda g'olib chiqsangiz, sovg'a berilmaydi.\n"
        f"Qaytib obuna bo'ling: {k}\n\n"
        f"⚠️ <b>Вы вышли из канала</b> — если вы победите в конкурсе, приз не будет выдан.\n"
        f"Подпишитесь снова: {k}"
    ), {"inline_keyboard": [[{"text": "📢 Kanalga qaytish / Вернуться в канал", "url": _kk_kanal_havola(kanal)}]]}


def kanal_chiqdi(cm):
    """`chat_member`: konkurs qatnashchisi konkurs paytida kanaldan chiqdi → bot lichkasiga BIR MARTA ogohlantirish
    (konkurs + odam bo'yicha; qaytib kirsa — hech narsa). Natija: 'yuborildi' | 'bloklagan' | 'xato' | 'noaniq' | ''.
    Yuborilmasa — jim (faqat log)."""
    if not isinstance(cm, dict):
        return ''
    eski, yangi = cm.get('old_chat_member') or {}, cm.get('new_chat_member') or {}
    user = yangi.get('user') or {}
    if user.get('is_bot') or not user.get('id') or not _azo(eski) or _azo(yangi):
        return ''
    k = get_konkurs()
    if not _kk_aktivmi(k):
        return ''
    kanal = _kk_kanal(k)
    if not _kanal_mos(cm.get('chat'), kanal):
        return ''
    kid, uid = str(k.get('id') or ''), str(user['id'])
    if not kid or (kid, uid) in _kk_chiqqan or _kk_qatnashchimi(kid, uid) is False:
        return ''
    r = _kk_sheet('konkursChiqdi', id=kid, user_id=uid)
    if r is not None and (not r.get('ok') or not r.get('qatnashchi')):
        return ''
    _kk_chiqqan.add((kid, uid))
    if r is not None and not r.get('yangi'):
        return ''   # avval ogohlantirilgan (bot qayta ishga tushgan bo'lsa ham — jadvalda belgi bor)
    matn, mk = _kk_chiqish_matni(kanal)
    h = _kk_shaxsiy(uid, matn, mk)
    if h != 'yuborildi':
        logger.warning(f'konkurs chiqish ogohlantirishi {uid}: {h}')
    return h


def _kk_start_blok(k):
    """/start dan keyin (aktiv va ochiq konkurs bo'lsa): sovrin, tugash vaqti, «🎁 Qatnashish» tugmasi."""
    prize = html_escape(str(k.get('prize') or ''))
    end = _parse_end_time(k.get('end_time'))
    sovrin = [f"{_kk_medal(i + 1)} {html_escape(p)}" for i, p in enumerate(_kk_sovrinlar(k))]
    q = [f"🎁 <b>Konkurs! / Конкурс!</b>", f"Sovrin / Приз: <b>{prize}</b>"] + sovrin
    if end:
        q.append(f"⏰ Tugaydi / Завершится: {_kk_vaqt(end)} (Toshkent / по Ташкенту)")
    q += ["", "Qatnashish uchun pastdagi tugmani bosing 👇", "Чтобы участвовать — нажмите кнопку ниже 👇"]
    return "\n".join(q), {"inline_keyboard": [[{"text": "🎁 Qatnashish / Участвовать", "callback_data": "kk_qatnash"}]]}


def konkurs_start_xabari(chat_id):
    """Oddiy /start: aktiv va OCHIQ (yashirin emas) konkurs bo'lsa — konkurs bloki. Natija: 'yuborildi' | ''."""
    k = get_konkurs()
    if not _kk_aktivmi(k) or (_kk_yashirinmi(k) and chat_id not in SINOVCHI_IDS):   # BUGUN213 §6b: sinovchi yashirinni ham ko'radi
        return ''
    matn, mk = _kk_start_blok(k)
    return _kk_shaxsiy(chat_id, matn, mk, rasm=(_kk_rasmlar(k)[0][:1] + _kk_rasmlar(k)[1][:1]))


async def _kk_sorov(action, urinish=3, oraliq=5, **params):
    """_kk_sheet — bir necha urinish bilan. None — Apps Script javob bermadi."""
    for n in range(urinish):
        j = await blok(_kk_sheet, action, **params)
        if j is not None:
            return j
        if n + 1 < urinish:
            await asyncio.sleep(oraliq)
    return None


async def _kk_navbat(ol, yoz, yubor):
    """Umumiy navbat (konkurs xabari va tarqatma): ol() → partiya (Apps Script qatorlarni «olindi» qiladi);
    har odamga yubor(x) → natija; yoz(natija) — jadvalga. Holat — jadvalda, shuning uchun to'xtasa davom etadi.
    Qaytaradi (sanoq, sabab): sabab 'tugadi' | 'band' (boshqa nusxa yubormoqda) | 'javobsiz' | Apps Script xatosi."""
    sanoq = {'yuborildi': 0, 'bloklagan': 0, 'xato': 0, 'noaniq': 0}
    kutildi = 0
    while True:
        o = None
        for n in range(5):
            o = await blok(ol)
            if o is not None:
                break
            await asyncio.sleep(5 * (n + 1))
        if o is None:
            return sanoq, 'javobsiz'
        if not o.get('ok'):
            return sanoq, str(o.get('msg') or 'xato')
        if o.get('band'):
            if kutildi >= 1200:
                return sanoq, 'band'
            try:
                kut = min(max(int(o.get('kut_s') or 5), 5), 120)
            except (TypeError, ValueError):
                kut = 30
            kutildi += kut
            await asyncio.sleep(kut)
            continue
        royxat = o.get('royxat') or []
        if o.get('tugadi') or not royxat:
            return sanoq, 'tugadi'
        natija = []
        for x in royxat:
            try:
                h = await blok(yubor, x)
            except Exception as e:   # yuborishdan OLDIN (matn yasashda) — ketmagan
                logger.error(f'konkurs yubor: {type(e).__name__}')
                h = 'xato'
            h = h if h in sanoq else 'noaniq'
            sanoq[h] += 1
            natija.append({'u': str(x.get('user_id', '')), 'h': h})
            await asyncio.sleep(KONKURS_ORALIQ_S)
        for n in range(3):
            if await blok(yoz, natija) is not None:
                break
            await asyncio.sleep(3)


_kk_qulflar = set()   # shu jarayonda hozir ishlanayotgan konkurs id / 'T:'+kampaniya — ikkinchi chaqiruv 'band'


async def konkurs_tugat_va_yetkaz(kid, tugat=True, sabab='', manba='taymer', joy=None):
    """Konkursni tugatadi (tugat=True va hali aktiv bo'lsa) va navbatda qolgan xabarlarni yetkazadi.
    Istalgan joydan, istalgancha chaqirish XAVFSIZ: tanlov Apps Script'da bir marta (idempotent), xabar — navbat
    bo'yicha har odamga bir marta. manba: taymer | tiklash | sayt | buyruq."""
    kid = str(kid or '').strip()
    if not kid:
        return 'id'
    if kid in _kk_qulflar:
        return 'band'
    _kk_qulflar.add(kid)
    try:
        return await _kk_ish(kid, tugat, sabab, manba, joy)
    except Exception as e:
        logger.error(f'konkurs {kid}: {type(e).__name__}')
        await _kk_admin(f"⚠️ Konkurs <b>{html_escape(kid)}</b>: kutilmagan xato ({type(e).__name__}).\n"
                        f"Holat: /konkursholat {html_escape(kid)}", joy)
        return 'xato'
    finally:
        _kk_qulflar.discard(kid)


async def _kk_ish(kid, tugat, sabab, manba, joy):
    ek = html_escape(kid)
    # 1) Holat — jadvaldan. Apps Script javob bermasa yoki ESKI versiya bo'lsa — hech narsa qilinmaydi (yopiq holat).
    h = await _kk_sorov('konkursHolat', id=kid)
    if h is None:
        await _kk_admin(f"⚠️ Konkurs <b>{ek}</b>: Apps Script javob bermadi yoki eski versiya — hech narsa qilinmadi "
                        f"(g'olib tanlanmadi, xabar ketmadi).\nTekshirib, qayta: /konkurstugat {ek}", joy)
        return 'javobsiz'
    if not h.get('ok'):
        if manba != 'sayt':   # saytdan kelgan noma'lum id — jim (ochiq manzil, admin bezovta qilinmaydi)
            await _kk_admin(f"⚠️ Konkurs <b>{ek}</b>: {html_escape(h.get('msg', ''))} — hech narsa qilinmadi.", joy)
        return str(h.get('msg') or 'xato')
    st = str(h.get('status', ''))
    if st == 'active':
        if not tugat:
            return 'aktiv'   # /notify, tiklash — aktiv konkursni TUGATMAYDI
        end = _parse_end_time(h.get('end_time'))
        if manba == 'taymer' and end and end - KONKURS_KORISH_S > time.time() + 5:   # vaqt surilgan — taymer qayta
            konkurs_taymer_qoy({'id': kid, 'status': 'active', 'end_time': h.get('end_time')})
            return 'erta'
    elif st == 'ended':
        y = str(h.get('yetkazish') or '').split('|')[0]
        if not tugat and manba != 'buyruq' and y in ('', 'tugadi', 'yoq') and h.get('kanal_post') != 'navbatda' \
                and str(h.get('obuna') or '').split('|')[0] != 'navbatda':
            return 'tugadi'   # yetkazadigan narsa yo'q
    else:
        if manba == 'buyruq':
            await _kk_admin(f"Konkurs <b>{ek}</b> holati: {html_escape(st or '—')} — hech narsa qilinmadi.", joy)
        return st or 'holat'

    # 2) Tugatish (idempotent: tugagan bo'lsa — saqlangan g'oliblar, qayta tanlanmaydi)
    # BUGUN147: obuna=1 — g'oliblar obunasi tekshirilguncha jadval xabar navbati va kanal postini YOPIQ tutadi
    e = await _kk_sorov('endKonkurs', timeout=60, id=kid, obuna='1')
    if e is None or not e.get('ok'):
        sabab_x = html_escape((e or {}).get('msg') or 'Apps Script javob bermadi')
        await _kk_admin(f"⚠️ Konkurs <b>{ek}</b>: tugatib bo'lmadi ({sabab_x}). Qayta: /konkurstugat {ek}", joy)
        return 'tugatilmadi'
    winners = e.get('winners') or []
    prize = str(e.get('prize') or '')
    # 2b) BUGUN147: g'oliblar kanalga obunami — obuna emas → qayta tanlash (kanal postidan OLDIN)
    obuna_izoh = []
    if str(e.get('obuna') or '').split('|')[0] == 'navbatda':
        t = await _kk_obuna_tekshir(kid, e, joy)
        if t is None:
            return 'obuna'
        winners, obuna_izoh = t
        if obuna_izoh:
            await _kk_admin(f"🔎 <b>Konkurs {ek} — g'oliblar obunasi</b> ({html_escape(_kk_kanal(e))})\n"
                            + "\n".join(obuna_izoh), joy)
    win_text = _kk_goliblar_matni(winners)
    sinov_bosh = (html_escape(prize) + "\n") if _kk_sinovmi(prize) else ''   # 3459: sinov xabari — boshida sovrin nomi
    fids, urls = _kk_rasmlar(e)
    xv = _kk_xabar_vaqti(e)
    xabar_kutadi = manba not in ('buyruq', 'xabar_tugma') and bool(xv) and xv > time.time() + 5
    # 3452: natija hali e'lon qilinmagan, xabar hali boshlanmagan — oldindan ko'rish (bir marta shu jarayonda)
    korish = (kid not in _kk_korildi and str(e.get('kanal_post') or '').split('|')[0] == 'navbatda'
              and str(e.get('yetkazish') or '').split('|')[0] == 'navbatda')
    if korish:
        _kk_korildi.add(kid)
        # natija posti — TEST kanalga (asosiy kanalga o'zidan chiqmaydi), Owner g'olibni ko'radi
        await blok(_kk_korish_post, kid, prize, win_text, fids, urls, _kk_belgi(e, 'kanal'))
    if korish or not e.get('already'):
        # BUGUN125: g'olib bir qurilmadan boshqa akkaunt bilan kirgan bo'lsa — faqat adminga ⚠️ (kanalga emas)
        ogoh = [f"⚠️ {_kk_medal(int(w.get('place') or 1))} {html_escape(str(w.get('ogohlantirish')))}"
                for w in winners if w.get('ogohlantirish')]
        ogoh_t = ("\n\n" + "\n".join(ogoh) + "\n(qayta tanlash — saytda «🎲 Qayta»)") if ogoh else ''
        xq = (f"📨 G'olib va qatnashchilarga xabar: {_kk_vaqt(xv)} da (Toshkent)." if xabar_kutadi
              else "📨 Xabarlar yuborilmoqda…")
        qoldi5 = (f"⏰ Konkurs tugashiga {KONKURS_KORISH_S // 60} daqiqa qoldi — qo'shilish yopildi.\n"
                  if manba == 'taymer' else '')
        kn_kut = str(e.get('kanal_post') or '').split('|')[0] == 'navbatda'
        await _kk_admin(f"{sinov_bosh}🏁 <b>G'oliblar tanlandi</b> ({html_escape(sabab or manba)})\n{qoldi5}🎁 {html_escape(prize)}\n"
                        f"👥 Qatnashchi: {e.get('total', 0)}\n🏆 G'oliblar:\n{win_text}{ogoh_t}\n\n"
                        f"🧪 Natija posti — TEST kanalda. G'olib tanishingiz bo'lsa — saytda «🎲 Qayta».\n{xq}\n"
                        + (_kk_tasdiq_matn(kid, xv, prize) if kn_kut else ''),
                        joy, _kk_natija_tugmalar(kid, xabar=xabar_kutadi, korish=kn_kut))
        if kn_kut:
            _kk_tasdiq_boshla(kid, xv, prize)

    # 3) Shaxsiy xabarlar — navbatdan (har odamga bir marta)
    # 3452: tanlovdan 1 soat o'tmaguncha kutadi (Owner ko'rib, qayta tanlashi mumkin). Owner buyrug'i — darhol.
    if xabar_kutadi:
        _kk_xabar_taymer_qoy(kid, xv)
        return 'kutadi'
    bir_rasm = fids[:1] + urls[:1]

    def yubor(x):
        try:
            place = int(x.get('place') or 0)
        except (TypeError, ValueError):
            place = 0
        if place > 0:
            cap, mk = _kk_golib_xabari(place, x.get('prize') or prize)
        elif x.get('obunasiz'):   # BUGUN147: g'olib edi, kanalga obuna emas — sovg'a berilmaydi
            cap, mk = _kk_obunasiz_xabari(prize)
        else:
            cap, mk = _kk_maglub_xabari(prize, win_text, _kk_belgi(e, 'maglub'))
        return _kk_shaxsiy(x.get('user_id'), cap, mk, rasm=bir_rasm)

    sanoq, holat = await _kk_navbat(
        lambda: _kk_sheet('konkursXabarOl', id=kid, worker=KONKURS_WORKER, n=KONKURS_PARTIYA),
        lambda natija: _kk_sheet('konkursXabarNatija', id=kid, worker=KONKURS_WORKER, natija=json.dumps(natija)),
        yubor)

    # 4) Kanal posti — 3462: tugash vaqtida (xabar vaqti) O'ZI, Owner «Ko'rdim» bosmasa ham. Vaqt kelmagan bo'lsa
    # (Owner «📨 hozir» / buyruq) — taymer qoladi, post o'z vaqtida chiqadi. Bir marta: konkursKanalOl.
    kanal = None
    if str(e.get('kanal_post') or '').split('|')[0] == 'navbatda' and holat == 'tugadi':
        if not xv or time.time() >= xv - 5:
            k_n = await konkurs_kanal_elon(kid, joy, ichki=True)
            kanal = k_n if k_n not in ('id', 'band', 'xato', 'bor') else None
        else:
            _kk_xabar_taymer_qoy(kid, xv)

    # 5) Hisobot — jadvaldagi sanoq bo'yicha
    if sum(sanoq.values()) or kanal or manba == 'buyruq' or holat != 'tugadi':
        hh = await _kk_sorov('konkursHolat', urinish=2, id=kid) or {}
        x = hh.get('xabar') or {}
        kp = kanal or str(hh.get('kanal_post') or '—').split('|')[0]
        q = [f"📨 <b>Konkurs {ek} — xabarlar</b>",
             f"✅ Yuborildi: {x.get('yuborildi', sanoq['yuborildi'])}",
             f"🚫 Bloklagan: {x.get('bloklagan', sanoq['bloklagan'])}",
             f"❌ Xato: {x.get('xato', sanoq['xato'])}",
             f"❔ Noaniq: {x.get('noaniq', sanoq['noaniq'])}",
             f"⏳ Kutmoqda: {x.get('kutmoqda', 0)} · olingan, javobsiz: {x.get('olindi', 0)}",
             f"📢 Kanal: {html_escape(kp)}"]
        if holat == 'obuna':
            q.append(f"⚠️ Xabarlar obuna tekshiruvini kutmoqda. Davom: /konkursdavom {ek}")
        elif holat != 'tugadi':
            q.append(f"⚠️ To'xtadi: {html_escape(holat)}. Davom: /konkursdavom {ek}")
        if x.get('xato'):
            q.append(f"Xatolarni qayta: /konkursdavom {ek}")
        if (x.get('noaniq') or 0) + (x.get('olindi') or 0):
            q.append(f"Noaniqlarni ham (ba'zilariga 2-marta borishi mumkin): /konkursdavom {ek} noaniq")
        kn = str(hh.get('kanal_post') or '').split('|')[0] == 'navbatda'
        await _kk_admin("\n".join(q), joy, _kk_natija_tugmalar(kid, xabar=False) if kn else None)
    return holat


# ── 3452: natija — TEST kanalda oldindan ko'rish, xabar vaqti, asosiy kanalga faqat tugma bilan ──
_kk_korildi = set()          # oldindan ko'rish posti shu jarayonda yuborilgan konkurslar
_kk_xabar_taymerlar = {}     # kid → {'task', 'vaqt'}: g'olib / qatnashchilarga xabar vaqti (tanlov + 1 soat)


def _kk_xabar_vaqti(k):
    """Xabarlar qachon ketadi (UTC soniya): g'olib tanlangan vaqt (ended_at, Toshkent) + 1 soat. Bilinmasa — None."""
    t = _parse_end_time((k or {}).get('ended_at'))
    return t + KONKURS_KORISH_S if t else None


def _kk_xabar_taymer_qoy(kid, vaqt):
    x = _kk_xabar_taymerlar.get(kid)
    if x and x['vaqt'] == vaqt and not x['task'].done():
        return 'bor'
    if x and not x['task'].done():
        x['task'].cancel()

    async def kut():
        try:
            await asyncio.sleep(max(0, vaqt - time.time()))
        except asyncio.CancelledError:
            return
        _kk_xabar_taymerlar.pop(kid, None)
        for _ in range(10):   # 3462: kanal posti shu vaqtda — boshqa ish band bo'lsa, birozdan keyin qayta
            if await konkurs_tugat_va_yetkaz(kid, False, 'xabar vaqti keldi', 'xabar_taymer') != 'band':
                break
            await asyncio.sleep(30)
    _kk_xabar_taymerlar[kid] = {'task': asyncio.create_task(kut()), 'vaqt': vaqt}
    logger.info(f'Konkurs {kid} xabar taymeri: {int(vaqt - time.time())}s')
    return 'qoyildi'


def _kk_natija_tugmalar(kid, xabar=True, korish=False):
    # 3462: «✅ Ko'rdim» — post tugash vaqtida o'zi chiqadi; «📢» — hozir (kutmasdan)
    q = [[{"text": "✅ Ko'rdim", "callback_data": f"kkr:{kid}"[:64]}]] if korish else []
    q.append([{"text": "📢 Asosiy kanalga hozir e'lon qilish", "callback_data": f"kkk:{kid}"[:64]}])
    if xabar:
        q.append([{"text": "📨 Xabarlarni hozir yuborish", "callback_data": f"kkx:{kid}"[:64]}])
    return {"inline_keyboard": q}


# ── 3462: «✅ Ko'rdim» tasdig'i va Jasur qo'ng'irog'i ──
_kk_tasdiq = {}      # kid → {'korildi': bool, 'task', 'xv'}
_KK_QONG = {}        # navbatdagi qo'ng'iroq (bittasi): {'id', 'matn', 'ts', 'holat': kut | berildi | boldi | xato}


def _kk_qongiroq_yoqmi():
    return str(os.environ.get('QONGIROQ', '1')).strip().lower() not in ('0', 'off', 'false', 'yoq')


def _kk_tasdiq_matn(kid, xv, prize=''):
    vaqt = f" ({_kk_vaqt(xv)})" if xv else ''
    q = (f"{KONKURS_TASDIQ_S // 60} daqiqada bosilmasa — Jasur sizga qo'ng'iroq qiladi."
         if _kk_qongiroq_yoqmi() else '')
    return (f"📢 «✅ Ko'rdim» bosing — natija tugash vaqtida{vaqt} "
            f"{'TEST' if _kk_sinovmi(prize) else 'asosiy'} kanalga o'zi chiqadi (bosmasangiz ham chiqadi). {q}").rstrip()


def _kk_tasdiq_boshla(kid, xv, prize=''):
    """Tanlov / qayta tanlov — Owner hali ko'rmagan; KONKURS_TASDIQ_S dan keyin bosilmagan bo'lsa — qo'ng'iroq navbati."""
    eski = _kk_tasdiq.get(kid)
    if eski and eski.get('task') and not eski['task'].done():
        eski['task'].cancel()
    if _KK_QONG.get('id') == kid and _KK_QONG.get('holat') == 'kut':
        _KK_QONG.clear()
    x = {'korildi': False, 'task': None, 'xv': xv}
    _kk_tasdiq[kid] = x

    async def kut():
        try:
            await asyncio.sleep(KONKURS_TASDIQ_S)
        except asyncio.CancelledError:
            return
        if x['korildi'] or _kk_tasdiq.get(kid) is not x:
            return
        if xv and time.time() > xv - 20:
            return   # post vaqti keldi — eslatmaning ma'nosi yo'q
        h = await _kk_sorov('konkursHolat', id=kid)
        if h and h.get('ok') and str(h.get('kanal_post') or '').split('|')[0] != 'navbatda':
            return   # natija allaqachon kanalda
        if not _kk_qongiroq_yoqmi():
            logger.info(f"Konkurs {kid}: Ko'rdim bosilmadi, QONGIROQ=0 — qo'ng'iroq yo'q")
            return
        sinov = _kk_sinovmi(prize)
        _KK_QONG.clear()
        _KK_QONG.update(id=kid, ts=time.time(), holat='kut', matn=(
            ("Sinov. " if sinov else '') + "Konkurs g'oliblari tanlandi. Botda natijani ko'rib, Ko'rdim tugmasini "
            "bosing. Bosmasangiz ham natija tugash vaqtida kanalga o'zi chiqadi."))
        logger.info(f"Konkurs {kid}: Ko'rdim {KONKURS_TASDIQ_S}s bosilmadi — Jasur qo'ng'irog'i navbatda")
        await _kk_admin(f"📞 Konkurs {html_escape(kid)}: «✅ Ko'rdim» bosilmadi — Jasur qo'ng'iroq qiladi "
                        f"(2 daqiqa ichida).")
    x['task'] = asyncio.create_task(kut())


async def _kk_korildi_tugma(kid, joy=None):
    kid = str(kid or '').strip()
    x = _kk_tasdiq.get(kid) or {}
    if x.get('task') and not x['task'].done():
        x['task'].cancel()
    x['korildi'] = True
    _kk_tasdiq[kid] = x
    if _KK_QONG.get('id') == kid and _KK_QONG.get('holat') == 'kut':
        _KK_QONG.clear()
    xv = x.get('xv')
    await _kk_admin(f"✅ Qabul qilindi — konkurs {html_escape(kid)} natijasi "
                    f"{(_kk_vaqt(xv) + ' da') if xv else 'tugash vaqtida'} kanalga o'zi chiqadi.", joy)


def kk_qongiroq_ol():
    """Jasur so'rovi: navbatdagi konkurs qo'ng'irog'i (bir marta beriladi). 10 daqiqadan eski — tashlanadi."""
    q = _KK_QONG
    if not q.get('id') or q.get('holat') != 'kut':
        return None
    x = _kk_tasdiq.get(q['id']) or {}
    if x.get('korildi') or time.time() - q.get('ts', 0) > 600 or (x.get('xv') and time.time() > x['xv']):
        q.clear()
        return None
    q['holat'] = 'berildi'
    return {'id': q['id'], 'matn': q['matn']}


def kk_qongiroq_natija(kid, ok, xato=''):
    if _KK_QONG.get('id') == kid:
        _KK_QONG['holat'] = 'boldi' if ok else 'xato'
    if ok:
        logger.info(f"Konkurs {kid}: Jasur qo'ng'iroq qildi")
    else:
        logger.warning(f"Konkurs {kid}: Jasur qo'ng'iroq qila olmadi — {str(xato)[:150]}")
        send_msg(ADMIN_ID, f"⚠️ Konkurs {html_escape(kid)}: Jasur qo'ng'iroq qila olmadi "
                           f"({html_escape(str(xato)[:150])}). Natija tugash vaqtida kanalga baribir chiqadi.")
    return {'ok': True}


def _kk_korish_post(kid, prize, win_text, fids, urls, belgi=''):
    """3452: konkurs natija posti — faqat TEST kanalga + tagida izoh. Asosiy kanalga hech qachon (kanal tekshiriladi)."""
    kanal = kanal_tanla('konkurs_sinov')
    if not kanal or str(kanal) == str(CHANNEL):
        return ''
    matn, mk = _kk_kanal_xabari(prize, win_text, belgi)
    h = _kk_kanal_post(matn, [fids, urls], mk, kanal)
    _kk_tg('sendMessage', {'chat_id': kanal, 'parse_mode': 'HTML', 'text':
           f"🧪 <b>Oldindan ko'rish</b> — ish 3462, konkurs {html_escape(kid)}\n"
           f"Nima uchun: g'oliblar tanlandi, kanalga hali CHIQMADI.\n"
           f"Tekshiring: g'olib tanishingiz emasmi? Tanish bo'lsa — saytda «🎲 Qayta». "
           f"Natija posti tugash vaqtida kanalga o'zi chiqadi."})
    return h


async def konkurs_kanal_elon(kid, joy=None, ichki=False):
    """ichki=True — konkurs_tugat_va_yetkaz ichidan (qulf o'shanda; 3462: tugash vaqtida o'zi).
    3452: Owner «📢 Asosiy kanalga e'lon qilish» bosdi — natija posti kanalga, bir marta (kanal_post:
    navbatda → olindi → natija). G'oliblar — jadvaldagi HOZIRGI (qayta tanlanganlari bilan)."""
    kid = str(kid or '').strip()
    ek = html_escape(kid)
    if not kid:
        return 'id'
    if not ichki and kid in _kk_qulflar:
        await _kk_admin(f"⏳ Konkurs {ek} hozir ishlanmoqda — birozdan keyin qayta bosing.", joy)
        return 'band'
    if not ichki:
        _kk_qulflar.add(kid)
    try:
        ko = await _kk_sorov('konkursKanalOl', id=kid, worker=KONKURS_WORKER)
        if not ko or not ko.get('ok'):
            m = (ko or {}).get('msg') or 'Apps Script javob bermadi'
            await _kk_admin(f"❌ Kanalga chiqmadi: "
                            f"{'g‘oliblar obunasi hali tekshirilmoqda' if m == 'obuna' else html_escape(m)}", joy)
            return 'xato'
        if not ko.get('ol'):
            await _kk_admin(f"ℹ️ Konkurs {ek} natijasi kanalga allaqachon chiqqan — qayta yuborilmadi.", joy)
            return 'bor'
        e = await _kk_sorov('endKonkurs', timeout=60, id=kid, obuna='1')   # tugagan — saqlangan g'oliblar (already)
        if not e or not e.get('ok'):
            await blok(_kk_sheet, 'konkursXabarNatija', id=kid, worker=KONKURS_WORKER, natija='[]', kanal='xato')
            await _kk_admin(f"❌ Konkurs {ek}: g'oliblar o'qilmadi — kanalga chiqmadi.", joy)
            return 'xato'
        prize = str(e.get('prize') or '')
        fids, urls = _kk_rasmlar(e)
        matn, mk = _kk_kanal_xabari(prize, _kk_goliblar_matni(e.get('winners') or []), _kk_belgi(e, 'kanal'))
        kanal = await blok(_kk_kanal_post, matn, [fids, urls], mk,
                           kanal_tanla('konkurs_sinov' if _kk_sinovmi(prize) else 'konkurs'))
        for n in range(3):
            if await blok(_kk_sheet, 'konkursXabarNatija', id=kid, worker=KONKURS_WORKER, natija='[]',
                          kanal=kanal) is not None:
                break
            await asyncio.sleep(3)
        if _kk_sinovmi(prize) and kanal == 'yuborildi':   # 3462: sinov posti — tagida izoh
            sk = kanal_tanla('konkurs_sinov')
            if sk and str(sk) != str(CHANNEL):
                await blok(_kk_tg, 'sendMessage', {'chat_id': sk, 'parse_mode': 'HTML', 'text':
                           f"🧪 sinov — ish 3462 (konkurs {ek}): natija posti tugash vaqtida o'zi chiqdi. "
                           f"Haqiqiy konkursda — asosiy kanalga."})
        x = _kk_tasdiq.get(kid) or {}
        if x.get('task') and not x['task'].done():
            x['task'].cancel()
        await _kk_admin(f"📢 Konkurs {ek} natijasi kanalga: {html_escape(kanal)}", joy)
        return kanal
    finally:
        if not ichki:
            _kk_qulflar.discard(kid)


# ── Taymer — faqat «vaqt keldi» signali. Tugatishda baribir jadvaldagi holat tekshiriladi.
_kk_taymer_holat = {'task': None, 'id': None, 'end': None}
_kk_ogohlantirilgan = set()   # kechikkan konkurs haqida admin bir marta ogohlantiriladi


def konkurs_taymer_qoy(k):
    """Aktiv konkursga taymer (event loop ichidan chaqiriladi). Qaytaradi:
    'qoyildi' | 'bor' | 'muddatsiz' | 'kechikdi' (6 soatdan ko'p o'tgan — adminga xabar) | 'aktiv_emas'."""
    if not k or str(k.get('status', '')).lower() != 'active':
        return 'aktiv_emas'
    kid = str(k.get('id') or k.get('konkurs_id') or '')
    if not kid:
        return 'aktiv_emas'
    end = _parse_end_time(k.get('end_time'))
    if not end:
        return 'muddatsiz'
    now = time.time()
    if end < now - KONKURS_KECHIKISH_S:
        if kid not in _kk_ogohlantirilgan:
            _kk_ogohlantirilgan.add(kid)
            ek = html_escape(kid)
            asyncio.create_task(_kk_admin(
                f"⚠️ Konkurs <b>{ek}</b> tugash vaqti ({_kk_vaqt(end)}) {int((now - end) // 3600)} soat oldin o'tgan — "
                f"bot o'chiq edi. O'zim tugatmadim: g'olib tanlanmadi, xabar ketmadi.\n"
                f"Tugatish (g'olib + xabarlar): /konkurstugat {ek}\nBekor qilish: /konkursbekor {ek}"))
        return 'kechikdi'
    t = _kk_taymer_holat
    if t['id'] == kid and t['end'] == end and t['task'] and not t['task'].done():
        return 'bor'
    if t['task'] and not t['task'].done():
        t['task'].cancel()
    # 3452/3459/3462: g'olib tugashdan 10 daqiqa oldin tanlanadi; 10 daqiqadan kam qolganda qo'yilsa (bot qayta yondi / qisqa
    # konkurs) — tugash vaqtida (darhol tanlansa — oxirgi daqiqadagilar qolib ketadi)
    tanlov = end - KONKURS_KORISH_S if end - KONKURS_KORISH_S > now else end
    t.update(task=asyncio.create_task(_kk_taymer(kid, max(0, tanlov - now))), id=kid, end=end, tanlov=tanlov)
    logger.info(f'Konkurs {kid} taymeri: {int(tanlov - now)}s')
    _kk_eslatma_qoy(kid, end, str(k.get('prize') or ''))
    return 'qoyildi'


# ── 3459: Owner'ga eslatma — tugashga 1 soat / 30 / 15 daqiqa qolganda (faqat admin lichkasiga, kanalga hech narsa).
# O'tib ketgan vaqt (bot qayta yondi) — yuborilmaydi: takror bo'lmaydi.
_kk_eslatma_holat = {'task': None, 'id': None, 'end': None, 'qolgan': []}
_kk_eslatildi = set()   # (kid, end, s) — yuborilgan eslatma qayta yuborilmaydi (taymer qayta qo'yilsa ham)


def _kk_qoldi_matn(s):
    return f"{s // 3600} soat" if s >= 3600 and s % 3600 == 0 else f"{s // 60} daqiqa"


def _kk_eslatma_qoy(kid, end, prize=''):
    t = _kk_eslatma_holat
    if t['id'] == kid and t['end'] == end and t['task'] and not t['task'].done():
        return 'bor'
    if t['task'] and not t['task'].done():
        t['task'].cancel()
    now = time.time()
    qolgan = [s for s in sorted(KONKURS_ESLATMA_S, reverse=True) if end - s > now + 1 and (kid, end, s) not in _kk_eslatildi]
    t.update(task=None, id=kid, end=end, qolgan=qolgan)
    if qolgan:
        t['task'] = asyncio.create_task(_kk_eslatma(kid, end, prize, qolgan))
    return 'qoyildi'


async def _kk_eslatma(kid, end, prize, qolgan):
    ek = html_escape(kid)
    try:
        for s in list(qolgan):
            await asyncio.sleep(max(0, end - s - time.time()))
            t = _kk_eslatma_holat
            if t['qolgan'] and t['qolgan'][0] == s:
                t['qolgan'].pop(0)
            if (kid, end, s) in _kk_eslatildi:
                continue
            _kk_eslatildi.add((kid, end, s))
            h = await _kk_sorov('konkursHolat', id=kid)
            if h and h.get('ok') and str(h.get('status', '')) != 'active':
                return   # tugatilgan / bekor — eslatma kerak emas
            if h and h.get('ok') and _parse_end_time(h.get('end_time')) != end:
                return   # vaqt surilgan — yangi taymer o'z eslatmalarini qo'yadi
            nomi = str((h or {}).get('prize') or prize or '')
            bosh = (html_escape(nomi) + "\n") if _kk_sinovmi(nomi) else ''
            soni = (h or {}).get('count') if h and h.get('ok') else None
            await _kk_admin(
                f"{bosh}⏰ <b>Konkurs tugashiga {_kk_qoldi_matn(s)} qoldi</b> ({ek})\n"
                + (f"🎁 {html_escape(nomi)}\n" if nomi and not bosh else '')
                + (f"👥 Qatnashchi: {soni}\n" if soni is not None else '')
                + f"⏰ Tugash: {_kk_vaqt(end)} (Toshkent)\n"
                f"🎲 G'olib tanlash va qo'shilish yopilishi — {_kk_vaqt(end - KONKURS_KORISH_S)} "
                f"({KONKURS_KORISH_S // 60} daqiqa oldin): natija sizga «✅ Ko'rdim» tugmasi bilan keladi, "
                f"kanalga — {_kk_vaqt(end)} da o'zi.\nHolat: /konkursholat")
    except asyncio.CancelledError:
        return
    except Exception as x:
        logger.error(f'Konkurs {kid} eslatma: {x}')


async def _kk_taymer(kid, kut):
    try:
        await asyncio.sleep(kut)
    except asyncio.CancelledError:
        return
    if _kk_taymer_holat['id'] == kid:
        _kk_taymer_holat.update(task=None, id=None, end=None)
    # alohida vazifa — keyin taymer bekor qilinsa ham yetkazish uzilmaydi
    asyncio.create_task(konkurs_tugat_va_yetkaz(kid, True, 'tugash vaqti keldi', 'taymer'))


async def konkurs_tiklash():
    """Bot ishga tushganda: aktiv konkursga taymer; tugagan, lekin xabari to'liq yetmagan konkurslar — davom
    (jadvaldagi navbatdan; allaqachon olinganlar qayta yuborilmaydi)."""
    try:
        _konkurs_cache['data'] = None
        _konkurs_cache['time'] = 0
        k = await blok(get_konkurs)
        if k:
            konkurs_taymer_qoy(k)
            await _kk_son_boshlash(k)   # 3324: «har 20 kishi» boshlang'ich qadami
        r = await _kk_sorov('konkursYetkazishKerak')
        if r is None:
            logger.warning('konkurs tiklash: Apps Script javob bermadi (eski versiya yoki tarmoq)')
            return
        if not r.get('ok'):
            await _kk_admin("⚠️ Konkurs tiklash: Apps Script kalitni qabul qilmadi — Render API_KEY va "
                            "Script Properties API_KEY bir xilmi?")
            return
        for x in r.get('royxat') or []:
            if x.get('id'):
                asyncio.create_task(konkurs_tugat_va_yetkaz(x['id'], tugat=False, sabab='bot qayta ishga tushdi',
                                                            manba='tiklash'))
    except Exception as e:
        logger.error(f'konkurs tiklash: {type(e).__name__}')


_korilgan_update = {}


def _update_yangimi(update_id):
    """Telegram javobni kech olsa shu update'ni QAYTA yuboradi — ikkinchisi tashlanadi (QOIDALAR T1, T2)."""
    if update_id is None:
        return True
    if update_id in _korilgan_update:
        return False
    _korilgan_update[update_id] = 1
    if len(_korilgan_update) > 2000:
        for u in list(_korilgan_update)[:500]:
            del _korilgan_update[u]
    return True


def _kk_kampaniya(s):
    return re.sub(r'[^A-Za-z0-9_-]', '', str(s or ''))[:60]


async def konkurs_tarqat(k, kampaniya, ids, joy, yangibot=False):
    """Konkurs e'loni — ESKI bot orqali Mijozlar'ga (navbat bilan; qayta chaqirilsa — qolganidan davom, takror yo'q).
    yangibot (BUGUN184): yangi botga /start bosgan, konkursda qatnashmaganlarga — YANGI bot orqali (v169 matni)."""
    fids, urls = _kk_rasmlar(k)   # file_id — yangi botniki: eski bot yubora olmaydi (faqat url), yangi bot — ikkalasini
    if yangibot:
        matnlar = {'uz': _kk_yangibot_xabari(k, 'uz'), 'ru': _kk_yangibot_xabari(k, 'ru')}
        rasm = fids[:1] + urls[:1]
    else:
        matnlar = {'uz': _kk_tarqatma_xabari(k, 'uz'), 'ru': _kk_tarqatma_xabari(k, 'ru')}
        rasm = urls[:1]

    def yubor(x):
        matn, mk = matnlar.get(x.get('til'), matnlar['uz'])
        return _kk_shaxsiy(x.get('user_id'), matn, mk, rasm=rasm, token=None if yangibot else ESKI_BOT_TOKEN)

    # BUGUN173: 7:30 «hammaga» — yangi botga o'tganlar va shu konkursda qatnashganlar chetda (Apps Script tarqatmaTayyorla);
    # BUGUN184: «yangibot» — aksincha: faqat yangi botga o'tgan, lekin qatnashmaganlar
    return await _kk_tarqat(kampaniya, ids, joy, yubor, konkurs=None if ids else k.get('id'),
                            rejim='yangibot' if yangibot and not ids else None)


async def _kk_tarqat(kampaniya, ids, joy, yubor, konkurs=None, rejim=None):
    """Tarqatma navbati (konkurs e'loni, rebrending): Mijozlar → «tarqatma» varag'i (bir kishiga bir marta), partiya bilan
    yubor(x) → hisobot adminga. ids — faqat shu user_id'lar (sinov); None — botga yozgani ma'lum hamma (BUGUN185:
    Mijozlar + KonkursQatnashchilari, Istaklar, Korishlar, Qidiruvlar — takrorsiz).
    konkurs — faqat konkurs e'loni «hammaga» uchun (rebrending va sinov — None, filtr yo'q).
    rejim — 'yangibot' (BUGUN184): konkurs bilan birga; aks holda — oddiy «hammaga» filtri."""
    kampaniya = _kk_kampaniya(kampaniya)
    qulf = 'T:' + kampaniya
    if qulf in _kk_qulflar:
        await _kk_admin("⏳ Bu tarqatma hozir ketyapti.", joy)
        return 'band'
    _kk_qulflar.add(qulf)
    try:
        if konkurs:
            # BUGUN184: eski Apps Script «konkurs» / «rejim» parametrini bilmaydi — HAMMAGA, filtrsiz tayyorlab qo'yardi
            # (va «tarqatma» varag'ida shu nom bilan qolardi). Yozishdan oldin (faqat o'qiydi) versiyani tekshiramiz.
            h = await _kk_sorov('tarqatmaHolat', urinish=2, kampaniya=kampaniya)
            kerak = rejim or 'konkurs'
            if h is None or kerak not in (h.get('rejimlar') or []):
                sabab = 'Apps Script javob bermadi' if h is None else "Apps Script eski versiya (deploy.js kerak)"
                await _kk_admin(f"❌ Tarqatma boshlanmadi: {sabab}. Hech kimga yuborilmadi.", joy)
                return 'xato'
        t = await _kk_sorov('tarqatmaTayyorla', urinish=2, kampaniya=kampaniya,
                            ids=json.dumps([str(i) for i in ids]) if ids else None,
                            konkurs=str(konkurs) if konkurs else None, rejim=rejim)
        if t is None or not t.get('ok'):
            await _kk_admin(f"❌ Tarqatma tayyorlanmadi: {html_escape((t or {}).get('msg') or 'Apps Script javob bermadi')}",
                            joy)
            return 'xato'
        chetda = f" · chetda: {t['chetda']}" if t.get('chetda') else ''
        # BUGUN185: «hammaga» — Mijozlar + boshqa varaqlardagi user_id (takrorsiz); har varaqdan nechta — faqat son
        manba = ''
        if isinstance(t.get('manbalar'), dict):
            manba = "\nManbalar (bir odam bir nechtasida bo'lishi mumkin): " + " · ".join(
                f"{html_escape(str(k))} {html_escape(str(v))}" for k, v in t['manbalar'].items())
        elif not ids and not t.get('already'):
            manba = "\n⚠️ Apps Script eski versiya — faqat Mijozlar varag'idan (deploy.js kerak)."
        await _kk_admin(f"📣 Tarqatma <b>{kampaniya}</b>: {t.get('soni', 0)} kishi{chetda}"
                        f"{' (davomi)' if t.get('already') else ''} — yuborilmoqda…{manba}", joy)
        sanoq, holat = await _kk_navbat(
            lambda: _kk_sheet('tarqatmaOl', kampaniya=kampaniya, worker=KONKURS_WORKER, n=KONKURS_PARTIYA),
            lambda natija: _kk_sheet('tarqatmaNatija', kampaniya=kampaniya, worker=KONKURS_WORKER,
                                     natija=json.dumps(natija)),
            yubor)
        hh = await _kk_sorov('tarqatmaHolat', urinish=2, kampaniya=kampaniya) or {}
        x = hh.get('holat') or {}
        q = [f"📣 <b>Tarqatma {kampaniya}</b>",
             f"✅ Yuborildi: {x.get('yuborildi', sanoq['yuborildi'])}",
             f"🚫 Bloklagan: {x.get('bloklagan', sanoq['bloklagan'])}",
             f"❌ Xato: {x.get('xato', sanoq['xato'])} · ❔ Noaniq: {x.get('noaniq', sanoq['noaniq'])}",
             f"⏳ Kutmoqda: {x.get('kutmoqda', 0)} · olingan, javobsiz: {x.get('olindi', 0)}"]
        if holat != 'tugadi':
            q.append(f"⚠️ To'xtadi: {html_escape(holat)} — shu buyruqni qayta yuborsangiz, qolganidan davom etadi.")
        await _kk_admin("\n".join(q), joy)
        return holat
    finally:
        _kk_qulflar.discard(qulf)


async def konkurs_tarqat_test_kanal(k, joy):
    """BUGUN125: sinov tarqatma — uz va ru matn TEST kanalga (yangi bot), mijozlar o'rniga. Rasm — mijozga
    boradigani bilan bir xil (1-url), tugma — avtomatik. Admin — natijani ko'radi."""
    if not TEST_CHANNEL:
        await _kk_admin("⚠️ TEST kanal sozlanmagan (TEST_CHANNEL_ID) — faqat sizga keladi.", joy)
        return
    _, urls = _kk_rasmlar(k)
    holat = []
    for til in ('uz', 'ru'):
        matn, mk = _kk_tarqatma_xabari(k, til)
        h = await blok(_kk_kanal_post, matn, [[], urls[:1]], mk, kanal_tanla('konkurs_sinov'))
        holat.append(f"{til}: {'✅' if h == 'yuborildi' else '❌ ' + html_escape(str(h))}")
    await _kk_admin(f"🧪 TEST kanal ({html_escape(kanal_tanla('konkurs_sinov'))}) — {' · '.join(holat)}", joy)


_KK_BUYRUQLAR = ('/konkursholat', '/konkurstugat', '/konkursbekor', '/konkursdavom', '/tarqatma',
                 '/konkursochiq', '/konkursyashir')


async def konkurs_buyruq(chat_id, text):
    """Admin buyruqlari (fonda):
      /konkursholat [id] · /konkurstugat <id> [hozir] · /konkursbekor <id> · /konkursdavom <id> [noaniq]
      /tarqatma <id> sinov (TEST kanal + admin) · /tarqatma <id> hammaga (eski bot, yangi botga o'tmaganlarga)
      /tarqatma <id> yangibot (yangi bot: o'tgan, lekin qatnashmaganlarga) · /tarqatma <id> yangibotsinov (faqat adminga)
      /konkursochiq — konkurs oynasini hammaga ochadi · /konkursyashir — yana yashiradi"""
    q = text.split()
    b = q[0].split('@')[0]
    kid = q[1] if len(q) > 1 else ''
    ek = html_escape(kid)
    logger.info(f'konkurs buyruq: {b} {kid}')
    try:
        if b in ('/konkursochiq', '/konkursyashir'):
            # BUGUN147: yashirin oyna (Script Property KONKURS_YASHIRIN) — sayt banneri, Profil, /start bloki
            r = await _kk_sorov('konkursYashirin', urinish=2, holat='0' if b == '/konkursochiq' else '1')
            if r is None or not r.get('ok'):
                await _kk_admin(f"❌ {html_escape((r or {}).get('msg') or 'Apps Script javob bermadi')}", chat_id)
                return
            _konkurs_cache['data'] = None
            _konkurs_cache['time'] = 0
            if r.get('yashirin'):
                await _kk_admin("🙈 Konkurs oynasi <b>yashirin</b>: begona ko'rmaydi (saytda banner, Profil, "
                                "/start xabari yo'q). Siz — ko'rasiz; saytda logoni 3 marta bossa — ochiladi.\n"
                                "Hammaga ochish: /konkursochiq", chat_id)
            else:
                await _kk_admin("🔓 Konkurs oynasi <b>hammaga ochiq</b>: saytda banner va Profil'da 🎁, /start da "
                                "konkurs xabari.\nSaytda 2 daqiqagacha eski holat turishi mumkin.\n"
                                "Yana yashirish: /konkursyashir", chat_id)
            return

        if b == '/konkursholat':
            if not kid:
                _konkurs_cache['data'] = None
                _konkurs_cache['time'] = 0
                kid = str((await blok(get_konkurs) or {}).get('id') or '')
                ek = html_escape(kid)
            if not kid:
                # BUGUN137: xato emas — konkurs hali ochilmagan (ilgari «Konkurs topilmadi» xatoga o'xshardi)
                await _kk_admin("Hozir ochiq konkurs yo'q.\n"
                                "Yangi konkurs — /konkurs yozing va sovrin rasmini yuboring (keyin Admin panelda "
                                "to'ldirasiz).\nEski konkurs holati — /konkursholat &lt;id&gt;", chat_id)
                return
            h = await _kk_sorov('konkursHolat', urinish=2, id=kid)
            if h is None or not h.get('ok'):
                await _kk_admin(f"⚠️ {ek}: {html_escape((h or {}).get('msg') or 'Apps Script javob bermadi (eski versiyami?)')}",
                                chat_id)
                return
            x = h.get('xabar') or {}
            end = _parse_end_time(h.get('end_time'))
            t = _kk_taymer_holat
            taymer = (f"g'olib tanlash — {_kk_vaqt(t.get('tanlov') or t['end'])}"
                      if t['id'] == kid and t['task'] and not t['task'].done() else "yo'q")
            xt = _kk_xabar_taymerlar.get(kid)
            if xt and not xt['task'].done():
                taymer += f" · xabarlar va kanal posti — {_kk_vaqt(xt['vaqt'])}"
            elif t['id'] == kid and t.get('end'):
                taymer += f" · xabarlar va kanal posti — {_kk_vaqt(t['end'])}"
            tq = _kk_tasdiq.get(kid)
            tasdiq = ("—" if not tq else "✅ bosildi" if tq.get('korildi')
                      else "⏳ kutilmoqda" + (" (Jasur qo'ng'iroq qiladi)" if _KK_QONG.get('id') == kid else ''))
            es = _kk_eslatma_holat
            eslatma = ("yo'q" if not (es['id'] == kid and es['task'] and not es['task'].done() and es['qolgan'])
                       else ", ".join(f"{_kk_qoldi_matn(s)} qolganda — {_kk_vaqt(es['end'] - s)}" for s in es['qolgan']))
            await _kk_admin("\n".join([
                f"📊 <b>Konkurs {ek}</b>",
                f"Holat: <b>{html_escape(h.get('status') or '—')}</b>",
                f"🎁 {html_escape(h.get('prize') or '')}",
                f"⏰ Tugash: {_kk_vaqt(end) if end else '—'} (Toshkent)",
                f"👥 Qatnashchi: {h.get('count', 0)}",
                f"📨 Xabar: jami {x.get('jami', 0)} · ✅ {x.get('yuborildi', 0)} · 🚫 {x.get('bloklagan', 0)} · "
                f"❌ {x.get('xato', 0)} · ❔ {x.get('noaniq', 0)} · ⏳ {x.get('kutmoqda', 0)} · olingan {x.get('olindi', 0)}",
                f"📦 Yetkazish: {html_escape(str(h.get('yetkazish') or '—').split('|')[0])}",
                f"📢 Kanal: {html_escape(str(h.get('kanal_post') or '—').split('|')[0])}",
                f"🔎 G'oliblar obunasi: {html_escape(str(h.get('obuna') or '—').split('|')[0])} · "
                f"obunasiz: {h.get('obunasiz', 0)} · kanaldan chiqqan: {h.get('chiqdi', 0)}",
                f"🙈 Oyna: {'yashirin (/konkursochiq)' if h.get('yashirin', True) else 'hammaga ochiq (/konkursyashir)'}",
                f"⏱ Taymer: {taymer}",
                f"👀 Ko'rdim: {tasdiq}",
                f"🔔 Sizga eslatma: {eslatma}"]), chat_id)
            return

        if not kid:
            await _kk_admin(html_escape(konkurs_buyruq.__doc__.split(':', 1)[1].strip()), chat_id)
            return

        if b == '/konkurstugat':
            h = await _kk_sorov('konkursHolat', urinish=2, id=kid)
            if h and h.get('ok') and h.get('status') == 'active':
                end = _parse_end_time(h.get('end_time'))
                if end and end > time.time() and (len(q) < 3 or q[2] != 'hozir'):
                    await _kk_admin(f"Konkurs {ek} hali tugamagan (tugash: {_kk_vaqt(end)}).\n"
                                    f"Hozir tugatish (g'olib + xabarlar; kanalga — tugma bilan): /konkurstugat {ek} hozir",
                                    chat_id)
                    return
            r = await konkurs_tugat_va_yetkaz(kid, True, "admin buyrug'i", 'buyruq', chat_id)
            if r == 'band':
                await _kk_admin(f"⏳ Konkurs {ek} hozir ishlanmoqda — tugagach hisobot keladi.", chat_id)
            return

        if b == '/konkursbekor':
            r = await _kk_sorov('bekorKonkurs', urinish=2, id=kid)
            if r is None or not r.get('ok'):
                await _kk_admin(f"❌ Bekor qilinmadi: {html_escape((r or {}).get('msg') or 'Apps Script javob bermadi')}"
                                f"{' (tugagan konkurs bekor qilinmaydi)' if (r or {}).get('status') == 'ended' else ''}",
                                chat_id)
                return
            t = _kk_taymer_holat
            if t['id'] == kid:
                if t['task'] and not t['task'].done():
                    t['task'].cancel()
                t.update(task=None, id=None, end=None)
            _konkurs_cache['data'] = None
            _konkurs_cache['time'] = 0
            await _kk_admin(f"🚫 Konkurs {ek} bekor qilindi — g'olib tanlanmaydi, hech kimga xabar ketmaydi.", chat_id)
            return

        if b == '/konkursdavom':
            noaniq = len(q) > 2 and q[2] == 'noaniq'
            r = await _kk_sorov('konkursNoaniqOch', urinish=2, id=kid, noaniq='1' if noaniq else None)
            if r is None or not r.get('ok'):
                if (r or {}).get('msg') == 'band':
                    await _kk_admin(f"⏳ Bot hozir yubormoqda — {r.get('kut_s', '?')} s dan keyin qayta urinib ko'ring.",
                                    chat_id)
                else:
                    await _kk_admin(f"❌ {html_escape((r or {}).get('msg') or 'Apps Script javob bermadi')}", chat_id)
                return
            await _kk_admin(f"🔁 Qayta navbatga: {r.get('ochildi', 0)} kishi{', kanal posti' if r.get('kanal') else ''}.",
                            chat_id)
            if await konkurs_tugat_va_yetkaz(kid, False, 'admin: davom', 'buyruq', chat_id) == 'band':
                await _kk_admin(f"⏳ Konkurs {ek} hozir ishlanmoqda — tugagach hisobot keladi.", chat_id)
            return

        if b == '/tarqatma':
            tur = q[2] if len(q) > 2 else ''
            if tur not in ('sinov', 'hammaga', 'yangibot', 'yangibotsinov'):
                await _kk_admin("/tarqatma &lt;id&gt; sinov — TEST kanalga va sizga (mijozlarga emas)\n"
                                "/tarqatma &lt;id&gt; hammaga — eski bot: yangi botga o'tmaganlarga (bir marta)\n"
                                "/tarqatma &lt;id&gt; yangibot — yangi bot: botga o'tgan, lekin qatnashmaganlarga (bir marta)\n"
                                "/tarqatma &lt;id&gt; yangibotsinov — yangi bot matni faqat sizga", chat_id)
                return
            if tur in ('sinov', 'hammaga') and not ESKI_BOT_TOKEN:
                await _kk_admin("❌ ESKI_BOT_TOKEN qo'yilmagan (Render env) — tarqatma eski bot orqali ketadi.", chat_id)
                return
            _konkurs_cache['data'] = None
            _konkurs_cache['time'] = 0
            k = await blok(get_konkurs)
            if not k or str(k.get('id')) != kid or not _kk_aktivmi(k):
                await _kk_admin(f"❌ Konkurs {ek} aktiv emas — tarqatma faqat ochiq konkursga.", chat_id)
                return
            if tur in ('hammaga', 'yangibot') and _kk_sinovmi(k.get('prize')):
                await _kk_admin(f"❌ {ek} — sinov konkursi (nomi TEST bilan): «{tur}» yuborilmaydi. "
                                f"Faqat: /tarqatma {ek} {'sinov' if tur == 'hammaga' else 'yangibotsinov'}", chat_id)
                return
            if tur in ('hammaga', 'yangibot') and _kk_yashirinmi(k):
                # BUGUN147: yashirin konkurs e'loni mijozlarga ketsa — tugma bosgan odam konkursni ko'rmaydi
                await _kk_admin(f"❌ Konkurs oynasi yashirin — «{tur}» yuborilmaydi.\n"
                                f"Avval oching: /konkursochiq, keyin: /tarqatma {ek} {tur}", chat_id)
                return
            yangibot = tur in ('yangibot', 'yangibotsinov')
            if tur == 'sinov':
                # BUGUN125 (v90-1): sinov — TEST kanal + admin; mijoz user_id'lari qabul qilinmaydi (adashib ketmasin)
                await konkurs_tarqat_test_kanal(k, chat_id)
                ids = [str(ADMIN_ID)]
                kampaniya = f'{kid}-sinov{int(time.time())}'
            elif tur == 'yangibotsinov':
                # BUGUN184: yangi bot matni — faqat adminga (yangi bot orqali; admin unga /start bosgan)
                ids = [str(ADMIN_ID)]
                kampaniya = f'{kid}-yangibotsinov{int(time.time())}'
            elif tur == 'yangibot':
                ids, kampaniya = None, f'{kid}-yangibot'
            else:
                ids, kampaniya = None, f'{kid}-hammaga'
            await konkurs_tarqat(k, kampaniya, ids, chat_id, yangibot=yangibot)
    except Exception as e:
        logger.error(f'konkurs buyruq {b}: {type(e).__name__}')
        await _kk_admin(f"⚠️ {html_escape(b)}: kutilmagan xato ({type(e).__name__})", chat_id)


# ── BUGUN137: rebrending xabari — ESKI bot nomidan (mijozlar yangi botga hali yozmagan, faqat eski bot yoza oladi) ──
# Matn — foydalanuvchiniki, HARFMA-HARF (BOSHQARUV/BER-2026-10-12-javoblar.md «Ilova»; testda solishtiriladi) — tuzatilmaydi.
# Qalin va premium 👀 — entities bilan (parse_mode yo'q). Premium emoji Bot API orqali o'tadi (sinov 2026-10-12, (a) usul).
REBREND_MATN = (
    "👀Kraken Mobile endi — Nuqta tech!\n\n"
    "📱Smartfonlarni ko’rish uchun yangi botimizga o’ting.\n"
    "🎁 Shuningdek, saytimizda konkurs boshlandi! Ishtirok eting va sovg’alarni yutib oling.\n\n"
    "🇷🇺 Kraken Mobile теперь — Nuqta Tech.\n\n"
    "📱 Чтобы посмотреть смартфоны, переходите в наш новый бот \n"
    "🎁 А ещё на нашем сайте стартовал конкурс! Участвуйте и выигрывайте призы."
)
REBREND_EMOJI_ID = '5210956306952758910'   # 👀 premium (foydalanuvchi bergan)
REBREND_RASM = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rebrending.png')


def _rebrend_entities():
    def ent(tur, qism, **q):
        i = REBREND_MATN.index(qism)
        return dict(type=tur, offset=_utf16len(REBREND_MATN[:i]), length=_utf16len(qism), **q)
    return [ent('custom_emoji', '👀', custom_emoji_id=REBREND_EMOJI_ID),
            ent('bold', 'Kraken Mobile endi — Nuqta tech!'),
            ent('bold', 'Kraken Mobile теперь — Nuqta Tech.')]


REBREND_ENT = _rebrend_entities()
REBREND_KB = {"inline_keyboard": [[{"text": "📱 Yangi botga o'tish", "url": f"https://t.me/{BOT_USERNAME}"}]]}
_rebrend = {'bayt': None, 'fid': {}}   # rasm baytlari (bir marta o'qiladi) · token → file_id (bir marta yuklanadi)


def _rebrend_yubor(chat_id, token):
    """Bir odamga rebrending xabari: rasm + matn + tugma. Natija — _kk_tg kabi. Rasm birinchi marta fayl bilan
    yuklanadi, keyin file_id bilan; rasm o'tmasa ('xato') — faqat matn ('noaniq' da ikkinchi xabar yo'q)."""
    asos = {'chat_id': chat_id, 'caption': REBREND_MATN, 'caption_entities': REBREND_ENT, 'reply_markup': REBREND_KB}
    fid = _rebrend['fid'].get(token)
    if fid:
        h, _ = _kk_tg('sendPhoto', dict(asos, photo=fid), token=token)
    else:
        if _rebrend['bayt'] is None:
            try:
                with open(REBREND_RASM, 'rb') as f:
                    _rebrend['bayt'] = f.read()
            except OSError:
                _rebrend['bayt'] = b''
        h = 'xato'
        if _rebrend['bayt']:
            h, j = _kk_tg('sendPhoto', asos, token=token, timeout=60,
                          files={'photo': ('rebrending.png', _rebrend['bayt'], 'image/png')})
            rasm = ((j or {}).get('result') or {}).get('photo') or []
            if h == 'yuborildi' and rasm:
                _rebrend['fid'][token] = rasm[-1].get('file_id')
    if h != 'xato':
        return h
    h, _ = _kk_tg('sendMessage', {'chat_id': chat_id, 'text': REBREND_MATN, 'entities': REBREND_ENT,
                                  'reply_markup': REBREND_KB}, token=token)
    return h


_REBREND_BUYRUQLAR = ('/forwardxabari', '/rebrending')


async def rebrend_buyruq(chat_id, text):
    """Admin buyruqlari (fonda) — rebrending xabari eski bot nomidan:
      /forwardxabari — faqat sizning lichkangizga (ko'rib chiqish uchun)
      /rebrending sinov — navbat orqali, faqat sizga (mijozlarga emas)
      /rebrending hammaga — botga yozgani ma'lum hammaga (Mijozlar + boshqa varaqlar), har kishiga bir marta"""
    q = text.split()
    b = q[0].split('@')[0]
    try:
        if not ESKI_BOT_TOKEN:
            await _kk_admin("❌ ESKI_BOT_TOKEN qo'yilmagan (Render env) — rebrending xabari eski bot orqali ketadi.",
                            chat_id)
            return
        if b == '/forwardxabari':
            h = await blok(_rebrend_yubor, ADMIN_ID, ESKI_BOT_TOKEN)
            if h == 'yuborildi':
                await _kk_admin(f"✅ Rebrending xabari @{ESKI_BOT_USERNAME} nomidan lichkangizga keldi — ko'ring.\n"
                                f"Mijozlarga (hammaga): /rebrending hammaga", chat_id)
            elif h == 'bloklagan':
                await _kk_admin(f"Avval @{ESKI_BOT_USERNAME} ga /start bosing", chat_id)
            else:
                await _kk_admin(f"❌ Yuborilmadi ({html_escape(h)}) — birozdan keyin qayta /forwardxabari", chat_id)
            return
        tur = q[1] if len(q) > 1 else ''
        if tur == 'sinov':
            # mijoz user_id'lari qabul qilinmaydi — sinov faqat adminga (adashib ketmasin)
            ids, kampaniya = [str(ADMIN_ID)], f'rebrending-sinov{int(time.time())}'
        elif tur == 'hammaga':
            ids, kampaniya = None, 'rebrending-hammaga'
        else:
            await _kk_admin(html_escape(rebrend_buyruq.__doc__.split(':', 1)[1].strip()), chat_id)
            return
        await _kk_tarqat(kampaniya, ids, chat_id, lambda x: _rebrend_yubor(x.get('user_id'), ESKI_BOT_TOKEN))
    except Exception as e:
        logger.error(f'rebrend buyruq {b}: {type(e).__name__}')
        await _kk_admin(f"⚠️ {html_escape(b)}: kutilmagan xato ({type(e).__name__})", chat_id)


# (save_participant olib tashlandi — epaqa: hech qayerda chaqirilmasdi; qatnashish — _kk_qatnash_yoz, kalit bilan, BUGUN125)


def get_participants(konkurs_id):
    """Konkurs ishtirokchilari (telefon raqami bilan) — FAQAT API_KEY bilan.
    Kalit bo'lmasa Apps Script bo'sh ro'yxat qaytaradi (mijoz raqamlari yopiq)."""
    if not SHEET_URL:
        return []
    if not API_KEY:
        logger.error('get_participants: API_KEY yo\'q (Render env) — ro\'yxat olinmadi')
        return []
    try:
        r = req.get(
            f"{SHEET_URL}?action=getParticipants&callback=d"
            f"&id={urllib.parse.quote(str(konkurs_id))}"
            f"&key={urllib.parse.quote(API_KEY)}",
            timeout=15)
        text = r.text.strip()
        data = json.loads(text[2:-1]) if text.startswith('d(') else r.json()
        if not data.get('ok'):
            logger.error(f"get_participants rad etildi: {data.get('msg')}")
        return data.get('participants', [])
    except Exception as e:
        logger.error(f'get_participants: {e}')
        return []


def purge_chat(user_id, count):
    """Chatga belgi xabar yuborib, undan OLDINGI `count` ta xabarni o'chiradi.
    Shaxsiy chatda message_id lar ketma-ket bo'lgani uchun ishlaydi.
    Belgi xabarning o'zi ham o'chiriladi. O'chirilgan eski xabarlar sonini qaytaradi."""
    try:
        r = req.post(f'{TG_API}/sendMessage',
                     json={'chat_id': user_id, 'text': '✨'}, timeout=10)
        mid = r.json().get('result', {}).get('message_id')
    except Exception as e:
        logger.error(f'purge send {user_id}: {e}')
        return 0
    if not mid:
        return 0
    n = 0
    for i in range(1, count + 1):
        try:
            d = req.post(f'{TG_API}/deleteMessage',
                         json={'chat_id': user_id, 'message_id': mid - i}, timeout=10)
            if d.json().get('ok'):
                n += 1
        except Exception:
            pass
    try:
        req.post(f'{TG_API}/deleteMessage',
                 json={'chat_id': user_id, 'message_id': mid}, timeout=10)
    except Exception:
        pass
    return n


async def handle_tozala(chat_id, text):
    """/tozala_test <user_id> <n> — bitta odamda sinash
       /tozala <n> [konkurs_id]   — barcha ishtirokchida (id'siz = hammasi)"""
    parts = text.split()
    try:
        if parts[0] == '/tozala_test':
            uid, cnt = parts[1], int(parts[2])
            n = await blok(purge_chat, uid, cnt)
            await blok(send_msg, chat_id, f"{uid}: {n} ta xabar o'chirildi.")
            return
        cnt = int(parts[1])
        kid = parts[2] if len(parts) > 2 else ''
    except (IndexError, ValueError):
        await blok(send_msg, chat_id, "Format: <code>/tozala_test 123456789 3</code> yoki <code>/tozala 3</code>")
        return

    ps = await blok(get_participants, kid)
    uids, seen = [], set()
    for p in ps:
        u = str(p.get('user_id', '')).strip()
        if u and u not in seen:
            seen.add(u)
            uids.append(u)
    await blok(send_msg, chat_id, f"{len(uids)} ta ishtirokchi — boshlandi...")
    total = 0
    for u in uids:
        total += await blok(purge_chat, u, cnt)
        await asyncio.sleep(0.4)
    await blok(send_msg, chat_id, f"Tugadi: {total} ta xabar o'chirildi.")


def azo_kanal_tugmalari(yetishmagan=None):
    """BUGUN204: «a'zo emas» xabarlarida FAQAT a'zo bo'lmagan kanal(lar) — tartib: 1) asosiy (Nuqta tech), 2) Nuqta tech · Mobile.
    yetishmagan — ['tech', 'mobile'] dan (None — ikkalasi). Asosiy kanal manzili: env TECH_KANAL_ID @username bo'lsa — o'sha,
    aks holda (bo'sh yoki -100…) @nuqta_tech."""
    yetishmagan = ['tech', 'mobile'] if yetishmagan is None else yetishmagan
    tech = TECH_KANAL.lstrip('@') if TECH_KANAL.startswith('@') else 'nuqta_tech'
    q = []
    if 'tech' in yetishmagan:
        q.append([{"text": f"📢 {BREND}", "url": f"https://t.me/{tech}"}])
    if 'mobile' in yetishmagan:
        q.append([{"text": f"📢 {YON_KANAL['mobile'][0]}", "url": CHANNEL_LINK}])
    return q

def not_member_msg(chat_id, yetishmagan=None):
    yetishmagan = ['tech', 'mobile'] if yetishmagan is None else yetishmagan
    nomlar = [BREND if k == 'tech' else YON_KANAL['mobile'][0] for k in ('tech', 'mobile') if k in yetishmagan]
    ro = "\n".join(f"{i}) {n}" for i, n in enumerate(nomlar, 1))
    kop = len(nomlar) > 1
    return send_msg(chat_id,
        f"❗ <b>Konkursda qatnashish uchun {'kanallarga' if kop else 'kanalga'} a'zo bo'ling:</b>\n{ro}\n\n"
        f"❗ <b>Для участия подпишитесь на {'каналы' if kop else 'канал'}:</b>\n{ro}",
        keyboard={"inline_keyboard": azo_kanal_tugmalari(yetishmagan) + [
            [{"text": "✅ A'zo bo'ldim — qatnashish", "callback_data": "check_member"}]
        ]})

async def start_konkurs_flow(chat_id, user):
    """/start konkurs, «Qatnashish» tugmasi va saytdan (/konkurs/boshla, BUGUN233) — bitta yo'l.
    Natija: (holat, yetdi) — holat 'ok' | 'yopiq' | 'obuna'; yetdi — xabar mijozga bordimi (botni boshlamagan — yo'q)."""
    # E1: Sheets va Telegram so'rovlari alohida ipda — event loop to'xtamaydi
    k = await blok(get_konkurs)
    # getKonkurs aktiv yo'q bo'lsa oxirgi TUGAGANINI qaytaradi (BUGUN108). BUGUN147: yashirin — begonaga ham shu javob
    if not _kk_aktivmi(k) or not _kk_korsatsinmi(k, user.get('id', chat_id)):
        return 'yopiq', await blok(send_msg, chat_id, f"😕 Hozirda aktiv konkurs yo'q.\n\nKanalimizni kuzating: {CHANNEL}")

    # 4266 (Owner 2026-11-24): admin chatiga «📱 Raqamni ulashish» (reply klaviatura) HECH QACHON chiqmaydi — u pastda qolib
    # ketadi, Owner uni mijoz tugmasi deb ko'radi; 'phone' holati ham qo'yilmaydi — aks holda Owner'ning keyingi matni
    # (taksi havolasi) konkurs raqami deb olinardi. Admin konkurs xabarini ko'radi, tugmasiz (qolgan tugma ham olinadi).
    if _admin_mi(chat_id) or _admin_mi(user.get('id')):
        return 'ok', await blok(send_msg, chat_id,
            f"🎁 <b>{html_escape(k.get('prize','Sovrin'))}</b>\n\n"
            "🛡 Siz adminsiz — mijozga shu yerda «📱 Raqamni ulashish» tugmasi chiqadi, sizga chiqmaydi.",
            {'remove_keyboard': True})

    yet = await blok(yetishmagan_kanallar, chat_id)
    if yet:
        return 'obuna', await blok(not_member_msg, chat_id, yet)

    user_states[chat_id] = {
        'step': 'phone',
        'konkurs_id': k['id'],
        'prize': k.get('prize', ''),
        'user_id': user.get('id', chat_id),
        'username': user.get('username', ''),
    }

    return 'ok', await blok(send_msg, chat_id,
        f"🎁 <b>{html_escape(k.get('prize','Sovrin'))}</b>\n\n"
        f"🇺🇿 Konkursda qatnashish uchun telefon raqamingizni ulashing 👇\n"
        f"🇷🇺 Чтобы участвовать в розыгрыше, поделитесь номером телефона 👇",
        {
            "keyboard": [[{"text": "📱 Raqamni ulashish / Поделиться номером", "request_contact": True}]],
            "resize_keyboard": True, "one_time_keyboard": True
        })

async def handle_phone(chat_id, phone, user):
    # E2: matn telefon raqamiga o'xshamasa — QABUL QILMAYMIZ va holatni
    # saqlab qolamiz (mijoz qayta urinsin). Ilgari «salom» ham raqam bo'lib
    # Sheets'ga tushardi.
    if user_states.get(chat_id, {}).get('step') == 'captcha':
        await _kk_captcha_tugma(chat_id)
        return
    if not _phone_ok(phone):
        await blok(send_msg, chat_id,
            "📱 Bu telefon raqamiga o'xshamadi.\n"
            "Pastdagi <b>«Raqamni ulashish»</b> tugmasini bosing yoki raqamni "
            "<code>+998901234567</code> ko'rinishida yozing.\n\n"
            "📱 Это не похоже на номер телефона.\n"
            "Нажмите кнопку <b>«Поделиться номером»</b> ниже или напишите номер "
            "в виде <code>+998901234567</code>.")
        return

    state = user_states.pop(chat_id, {})
    if not state:
        return
    _mijoz_tel_qosh(chat_id, phone, 'konkurs')   # BUGUN225: konkursda olingan raqam — profildagi akkaunt raqami
    if state.get('step') == 'captcha':        # BUGUN125: raqam allaqachon olingan — tekshiruv tugmasini qayta beramiz
        user_states[chat_id] = state
        await _kk_captcha_tugma(chat_id)
        return

    yet = await blok(yetishmagan_kanallar, chat_id)
    if yet:
        user_states[chat_id] = state          # a'zo bo'lgach qaytadan so'ramaymiz
        await blok(not_member_msg, chat_id, yet)
        return

    username = state.get('username') or user.get('username', '')
    user_id = state.get('user_id', chat_id)
    konkurs_id = state.get('konkurs_id', '')
    # Ism (first_name + last_name) — g'olib username'siz bo'lsa ko'rsatish uchun
    ism = (user.get('first_name', '') or '').strip()
    _ln = (user.get('last_name', '') or '').strip()
    if _ln:
        ism = (ism + ' ' + _ln).strip()

    # ── BUGUN125 (v97 a): raqam olindi, lekin HALI QATNASHMADI. Qatnashish — faqat Mini App'dagi oddiy tekshiruvdan
    # (captcha) o'tgach, /konkurs/qatnash yozganda. Ilgari bu yerda darrov yozilib, saytdagi «Tasdiqlash» — faqat
    # ko'rinish edi (hech narsani tekshirmasdi). Holat xotirada: bot qayta yonsa — mijoz raqamni qayta yuboradi.
    user_states[chat_id] = {'step': 'captcha', 'konkurs_id': konkurs_id, 'prize': state.get('prize', ''),
                            'user_id': user_id, 'username': username or '', 'ism': ism, 'phone': str(phone),
                            'vaqt': time.time()}
    await _kk_captcha_tugma(chat_id)


# ══ BUGUN125: Konkurs Mini App — captcha + qurilma belgisi ══
# Oqim: raqam → «✅ Tasdiqlash» (web_app, sayt/konkurs.html) → POST /konkurs/captcha (savol) → mijoz tanlaydi →
# POST /konkurs/qatnash (javob + qurilma belgisi) → Apps Script joinKonkurs (kalit bilan) → faqat ok bo'lsa «qatnashdingiz».
# Bir qurilmadan 2+ akkaunt — BLOKLANMAYDI (foydalanuvchi: «qisman ushlab qolamiz»): jadvalda ⚠️ + adminga ikkalasi.
KONKURS_MINI_URL = SAYT_URL + 'konkurs.html'
_KK_CAPTCHA_BELGI = (('🍎', 'olma', 'яблоко'), ('🚗', 'mashina', 'машина'), ('🐱', 'mushuk', 'кошка'),
                     ('⚽', "to'p", 'мяч'), ('🌙', 'oy', 'луна'), ('🔑', 'kalit', 'ключ'), ('🎈', 'shar', 'шарик'),
                     ('🐟', 'baliq', 'рыба'), ('📱', 'telefon', 'телефон'), ('⭐', 'yulduz', 'звезда'),
                     ('🍌', 'banan', 'банан'), ('🏠', 'uy', 'дом'))
KK_CAPTCHA_MIN_S = 1.5          # tezroq javob — odam emas
KK_CAPTCHA_UMR_S = 600          # savol 10 daqiqa yaroqli
KK_CAPTCHA_OTDI_S = 300         # o'tgan tekshiruv — 5 daqiqa (tarmoq xatosida «Qayta urinish» captcha'siz)
KK_CAPTCHA_SOAT_MAX = 20        # bir akkauntga soatiga ko'pi bilan shuncha savol
_kk_captcha = {}                # uid → {id, javob, vaqt, otdi}
_kk_captcha_soni = {}           # uid → [oyna_boshi, soni]


async def _kk_captcha_tugma(chat_id):
    await blok(send_msg, chat_id,
               # BUGUN180 (foydalanuvchi, 2026-10-14, 3-band): matn aynan shu; BUGUN190 (3-band): tugma emojisi 🧩 → ✅
               "⚡️ Oxirgi qadam — pastdagi tugmani bosing va saytda tasdiqlang.\n"
               "⚡️ Последний шаг — нажмите кнопку ниже и подтвердите участие на сайте.",
               {"inline_keyboard": [[{"text": "✅ Tasdiqlash / Подтвердить", "web_app": {"url": KONKURS_MINI_URL}}]]})


def _kk_xesh(qiymat):
    """Qurilma id / izi → qisqa HMAC (jadvalda xom qiymat turmaydi; tenglikni solishtirish uchun yetadi)."""
    import hmac
    import hashlib
    v = re.sub(r'[^A-Za-z0-9_-]', '', str(qiymat or ''))[:128]
    if len(v) < 8:
        return ''
    kalit = (API_KEY or BOT_TOKEN or 'kraken').encode()
    return hmac.new(kalit, b'konkurs-qurilma:' + v.encode(), hashlib.sha256).hexdigest()[:16]


def _kk_qatnash_yoz(st, qurilma, iz):
    """Apps Script joinKonkurs — kalit bilan (qurilma belgisi yoziladi). Javob dict yoki None (tarmoq / kalit yo'q)."""
    data = json.dumps({'konkurs_id': str(st.get('konkurs_id') or ''), 'user_id': str(st.get('user_id') or ''),
                       'username': st.get('username') or '', 'ism': st.get('ism') or '', 'phone': st.get('phone') or '',
                       'qurilma': qurilma, 'qurilma_izi': iz, 'captcha': st.get('captcha') or ''}, ensure_ascii=False)
    return _kk_sheet('joinKonkurs', timeout=25, data=data)   # BUGUN232: 15 → 25 s (sayt 30 s kutadi)


def _kk_kim(username, ism, uid):
    nom = html_escape(ism or '—')
    return f"{nom} · {'@' + html_escape(username) if username else 'username yo‘q'} · <code>{html_escape(str(uid))}</code>"


# BUGUN220 (foydalanuvchi, 2026-10-16): «qatnashyapsiz» xabari oxirida konkurs SHARTLARI — keyin «ogohlantirilmagandik»
# demasin. Matn — foydalanuvchi tasdiqlagan (saytdagi «Tasdiqlandi» oynasida ham aynan shu: sayt/js/11-konkurs.js).
# Til — Mini App initData'dagi language_code (imzolangan): ru / uz bo'lsa — faqat o'sha til, bilinmasa — ikkalasi.
_KK_QATNASH_MATN = {
    'uz': ("✅ <b>Siz konkursda qatnashyapsiz!</b>\nG'olib e'lon qilinganda xabar beramiz.\n\n"
           "📋 <b>Shartlar:</b>\n"
           "• 1 kishi — 1 akkaunt. Bir telefondan bir nechta akkaunt bilan qatnashganlar g'oliblikdan chiqariladi.\n"
           "• G'olib e'lon qilinguncha kanaldan chiqmang — chiqsangiz, sovg'a berilmaydi."),
    'ru': ("✅ <b>Вы участвуете в розыгрыше!</b>\nСообщим, когда объявим победителя.\n\n"
           "📋 <b>Условия:</b>\n"
           "• 1 человек — 1 аккаунт. Участники с нескольких аккаунтов на одном телефоне исключаются из числа победителей.\n"
           "• Не выходите из канала до объявления победителя — иначе приз не выдаётся."),
}


def _kk_init_til(init_data):
    """initData → 'uz' | 'ru' | None (bilinmaydi). Imzo oldin check_init_data'da tekshirilgan."""
    try:
        got = dict(urllib.parse.parse_qsl(init_data or '', keep_blank_values=True))
        kod = str(json.loads(got.get('user') or '{}').get('language_code') or '').lower()
    except Exception:
        return None
    return 'ru' if kod.startswith('ru') else 'uz' if kod.startswith('uz') else None


def _kk_qatnash_matn(til):
    if til in _KK_QATNASH_MATN:
        return _KK_QATNASH_MATN[til]
    return _KK_QATNASH_MATN['uz'] + '\n\n' + _KK_QATNASH_MATN['ru']


async def konkurs_captcha_endpoint(request):
    """Mini App: yangi savol. Faqat raqam bergan (step=captcha) akkauntga."""
    import secrets
    import random
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'ok': False, 'sabab': 'imzo'}, status=401)
        uid = int(uid)
        st = user_states.get(uid) or {}
        if st.get('step') != 'captcha':
            return web.json_response({'ok': False, 'sabab': 'holat'})
        now = time.time()
        c = _kk_captcha.get(uid)
        if c and c.get('otdi') and now - c['otdi'] <= KK_CAPTCHA_OTDI_S:
            return web.json_response({'ok': True, 'id': c['id'], 'otdi': True, 'konkurs_id': str(st.get('konkurs_id'))})
        oyna = _kk_captcha_soni.get(uid)
        if not oyna or now - oyna[0] > 3600:
            oyna = _kk_captcha_soni[uid] = [now, 0]
        if oyna[1] >= KK_CAPTCHA_SOAT_MAX:
            return web.json_response({'ok': False, 'sabab': 'kop'})
        oyna[1] += 1
        tanlov = random.sample(_KK_CAPTCHA_BELGI, 6)
        maqsad = random.choice(tanlov)
        variantlar = [{'t': secrets.token_hex(4), 'e': b[0]} for b in tanlov]
        javob = variantlar[tanlov.index(maqsad)]['t']
        cid = secrets.token_hex(6)
        _kk_captcha[uid] = {'id': cid, 'javob': javob, 'vaqt': now, 'otdi': 0}
        return web.json_response({'ok': True, 'id': cid, 'savol_uz': maqsad[1], 'savol_ru': maqsad[2],
                                  'variantlar': variantlar, 'konkurs_id': str(st.get('konkurs_id'))})
    except Exception as e:
        logger.error(f'konkurs_captcha: {type(e).__name__}')
        return web.json_response({'ok': False, 'sabab': 'xato'}, status=500)


# ── 3322 (foydalanuvchi, 2026-10-31): 19:00 tarqatmadan keyin ~500 kishi birdan «Qatnashish» bosdi — har biri alohida
# joinKonkurs (Apps Script bitta _kQulf — ketma-ket yozadi), sayt 30 s kutib «❌ Участие не засчитано» ko'rsatdi.
# Endi: imzo va savol tekshirilgach so'rov NAVBATGA qo'yiladi, sayt darhol ✅ oladi. Bitta fon ishchi navbatni
# ≤ KK_NAVBAT_PARTIYA tadan BITTA joinKonkursKop bilan yozadi (bitta qulf, jadval bir marta o'qiladi), keyin Telegram xabari.
# Captcha natijasi qatnashishni TO'SMAYDI — jadvalda «⚠️ captcha: …» belgi (foydalanuvchi: hech kim «не засчитано» olmasin).
# Takror yo'q: navbatda bir akkaunt — bitta; jadvalda user_id / telefon tekshiruvi — Apps Script'da (eskicha). Javob kelmasa
# (tarmoq / qulf band) — partiya navbatda qoladi va qayta yuboriladi: yozilib ulgurganlari «already» bo'ladi, ikkinchi qator yo'q.
# Navbat faylda (KK_NAVBAT_FAYL) — jarayon qayta yonsa davom etadi; Render deploy'da disk yangi bo'ladi, shu sabab SIGTERM
# kelganda navbat ≤ KK_NAVBAT_TUGAT_S ichida yozib bo'linadi (Render ~30 s beradi).
KK_NAVBAT_FAYL = os.environ.get('KK_NAVBAT_FAYL',
                                os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kk_navbat.json'))
KK_NAVBAT_PARTIYA = 20      # Apps Script KONKURS_KOP_MAX = 25
KK_NAVBAT_TAKROR = 3        # ketma-ket shuncha javobsiz — ishchi to'xtaydi, navbat joyida (kk_navbat_loop qayta uyg'otadi)
KK_NAVBAT_S = 15
KK_NAVBAT_TUGAT_S = 25
_KK_NAVBAT = []             # faqat event loop ichida o'zgaradi
_kk_navbat_ish = {'task': None, 'saqla': None}
_KK_NAVBAT_MAYDON = ('qid', 'konkurs_id', 'user_id', 'username', 'ism', 'phone', 'qurilma', 'qurilma_izi', 'captcha')
_KK_RAD_MATN = {   # yozilmadi — sabab Telegram'da (sayt allaqachon ✅ ko'rsatgan)
    'telefon': {'uz': "☎️ Bu raqam bilan konkursda allaqachon qatnashilgan — bitta raqam bilan bir marta qatnashiladi.",
                'ru': "☎️ С этим номером уже участвуют в розыгрыше — один номер участвует один раз."},
    'yopiq': {'uz': "⌛ Konkurs tugagan — qatnashish yopildi.",
              'ru': "⌛ Розыгрыш завершён — участие закрыто."},
}


def _kk_rad_matn(sabab, til):
    m = _KK_RAD_MATN[sabab]
    return m[til] if til in m else m['uz'] + '\n' + m['ru']


def _kk_navbat_yuklash():
    try:
        with open(KK_NAVBAT_FAYL, encoding='utf-8') as f:
            d = json.load(f)
        _KK_NAVBAT[:] = [x for x in d if isinstance(x, dict) and x.get('qid') and x.get('user_id')]
        if _KK_NAVBAT:
            logger.info(f'konkurs navbat: fayldan {len(_KK_NAVBAT)} ta')
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f'konkurs navbat yuklash: {type(e).__name__}')


def _kk_navbat_saqla():
    try:
        vaq = KK_NAVBAT_FAYL + '.tmp'
        with open(vaq, 'w', encoding='utf-8') as f:
            json.dump(_KK_NAVBAT, f, ensure_ascii=False)
        os.replace(vaq, KK_NAVBAT_FAYL)
    except Exception as e:
        logger.error(f'konkurs navbat saqlash: {type(e).__name__}')


async def _kk_navbat_saqla_kech():
    """0,5 s ichidagi hamma o'zgarish — bitta yozuv (500 kishi birdan kirsa 500 marta to'liq fayl yozilmasin)."""
    await asyncio.sleep(0.5)
    _kk_navbat_ish['saqla'] = None
    _kk_navbat_saqla()


def _kk_navbat_ozgardi():
    t = _kk_navbat_ish.get('saqla')
    if t is None or t.done():
        _kk_navbat_ish['saqla'] = asyncio.create_task(_kk_navbat_saqla_kech())


def _kk_navbat_uygot():
    t = _kk_navbat_ish.get('task')
    if _KK_NAVBAT and (t is None or t.done()):
        _kk_navbat_ish['task'] = asyncio.create_task(_kk_navbat_ishla())


def _kk_kop_yoz(partiya):
    """BITTA joinKonkursKop (kalit tanada). {qid: natija} yoki None (tarmoq / Apps Script javob bermadi).
    Eski Apps Script (joinKonkursKop yo'q → msg 'action') — har biri eski joinKonkurs bilan."""
    royxat = [{k: str(x.get(k) or '') for k in _KK_NAVBAT_MAYDON} for x in partiya]
    r = _kk_post('joinKonkursKop', timeout=90, royxat=royxat)
    if r and r.get('ok') and isinstance(r.get('natija'), list):
        return {str(n.get('qid')): n for n in r['natija'] if isinstance(n, dict) and n.get('qid')}
    if r and r.get('msg') == 'action':
        javob = {}
        for x in partiya:
            n = _kk_qatnash_yoz(x, x.get('qurilma'), x.get('qurilma_izi'))
            if n:
                javob[x['qid']] = n
        return javob
    if r:
        logger.error(f"konkurs navbat: joinKonkursKop {r.get('msg') or 'xato'}")
    return None


async def _kk_navbat_ishla():
    xato = 0
    while _KK_NAVBAT:
        partiya = _KK_NAVBAT[:KK_NAVBAT_PARTIYA]
        natija = await blok(_kk_kop_yoz, partiya)
        tayyor = [x for x in partiya if natija and x['qid'] in natija]
        if not tayyor:
            xato += 1
            if xato >= KK_NAVBAT_TAKROR:
                logger.error(f'konkurs navbat: jadval javob bermadi — {len(_KK_NAVBAT)} ta navbatda qoldi')
                return
            await asyncio.sleep(5 * xato)
            continue
        xato = 0
        olindi = {x['qid'] for x in tayyor}
        _KK_NAVBAT[:] = [x for x in _KK_NAVBAT if x['qid'] not in olindi]
        _kk_navbat_ozgardi()
        # Xabarlar — alohida vazifada: keyingi partiya Telegram'ni kutmasdan yoziladi
        asyncio.create_task(_kk_navbat_xabar([(x, natija[x['qid']]) for x in tayyor]))


async def _kk_navbat_xabar(juftlar):
    for x, r in juftlar:
        try:
            await _kk_qatnash_natija(x, r)
        except Exception as e:
            logger.error(f'konkurs navbat xabar: {type(e).__name__}')


async def _kk_qatnash_natija(x, r):
    uid, kid, msg = int(x['user_id']), x.get('konkurs_id'), r.get('msg')
    if r.get('ok') or (msg == 'already' and r.get('sabab') != 'telefon'):
        _konkurs_cache['time'] = 0
        _kk_qatnashchi_qosh(kid, uid)   # BUGUN147: kanaldan chiqish keshiga darhol
        if r.get('ok'):
            await _kk_son_xabari(kid, r.get('count'))   # BUGUN226: har 20 kishida adminga
        await blok(send_msg, uid, _kk_qatnash_matn(x.get('til')))
        if r.get('shubha'):
            q = [f"⚠️ <b>Konkurs {html_escape(str(kid))}: bir qurilmadan bir nechta akkaunt</b>",
                 "(bloklanmadi — jadvalda «ogohlantirish» ustunida belgilandi)", "",
                 f"🆕 Hozir kirgan: {_kk_kim(x.get('username'), x.get('ism'), x.get('user_id'))}"]
            for s in r['shubha']:
                sabab = 'shu qurilma' if s.get('sabab') == 'qurilma' else "o'xshash qurilma, 5 daq ichida"
                q.append(f"👤 Avvalgi ({sabab}): {_kk_kim(s.get('username'), s.get('ism'), s.get('user_id'))}")
            await _kk_admin("\n".join(q))
    elif msg in ('already', 'yopiq'):
        await blok(send_msg, uid, _kk_rad_matn('telefon' if msg == 'already' else 'yopiq', x.get('til')))
    else:
        logger.error(f"konkurs navbat: {msg or 'xato'} (…{str(uid)[-3:]})")


async def kk_navbat_loop():
    while True:
        await asyncio.sleep(KK_NAVBAT_S)
        try:
            _kk_navbat_uygot()
        except Exception as e:
            logger.error(f'konkurs navbat sikl: {type(e).__name__}')


async def _kk_navbat_tugat():
    """SIGTERM (Render deploy / qayta ishga tushirish): navbatni ≤ KK_NAVBAT_TUGAT_S yozib, faylga saqlab chiqadi."""
    try:
        if _KK_NAVBAT:
            logger.info(f'SIGTERM: konkurs navbatida {len(_KK_NAVBAT)} ta — yozilyapti')
            _kk_navbat_uygot()
            t = _kk_navbat_ish.get('task')
            if t:
                await asyncio.wait([t], timeout=KK_NAVBAT_TUGAT_S)
        _kk_navbat_saqla()
        logger.info(f'SIGTERM: konkurs navbatida {len(_KK_NAVBAT)} ta qoldi')
    finally:
        logging.shutdown()
        os._exit(0)


async def konkurs_qatnash_endpoint(request):
    """Mini App: javob + qurilma belgisi → navbat (3322). ok:true — navbatga qo'yildi (yoki allaqachon navbatda);
    jadvalga fon ishchi yozadi, natija — Telegram xabarida. ok:false — faqat imzo / savol yo'q / holat yo'q."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'ok': False, 'sabab': 'imzo'}, status=401)
        uid = int(uid)
        if any(x['user_id'] == str(uid) for x in _KK_NAVBAT):   # ikki marta bosdi / tarmoq qayta yubordi
            return web.json_response({'ok': True, 'already': False, 'navbat': True})
        now = time.time()
        c = _kk_captcha.get(uid)
        if not c or c['id'] != str(data.get('id') or ''):
            return web.json_response({'ok': False, 'sabab': 'captcha'})
        belgi = ''
        if not c.get('otdi'):
            if now - c['vaqt'] > KK_CAPTCHA_UMR_S:
                belgi = 'eskirgan'
            elif now - c['vaqt'] < KK_CAPTCHA_MIN_S:
                belgi = 'tez'
            elif str(data.get('javob') or '') != c['javob']:
                belgi = 'notogri'
        st = user_states.get(uid) or {}
        if st.get('step') != 'captcha':
            return web.json_response({'ok': False, 'sabab': 'holat'})
        user_states.pop(uid, None)
        _kk_captcha.pop(uid, None)
        _KK_NAVBAT.append({
            'qid': f'{uid}-{int(now * 1000)}', 'konkurs_id': str(st.get('konkurs_id') or ''), 'user_id': str(uid),
            'username': st.get('username') or '', 'ism': st.get('ism') or '', 'phone': st.get('phone') or '',
            'qurilma': _kk_xesh(data.get('qurilma')), 'qurilma_izi': _kk_xesh(data.get('iz')), 'captcha': belgi,
            'til': _kk_init_til(data.get('initData')), 'vaqt': now})
        _kk_navbat_ozgardi()
        _kk_navbat_uygot()
        return web.json_response({'ok': True, 'already': False, 'navbat': True})
    except Exception as e:
        logger.error(f'konkurs_qatnash: {type(e).__name__}')
        return web.json_response({'ok': False, 'sabab': 'xato'}, status=500)


# ── BUGUN233: «Konkursda qatnashish» — saytdan to'g'ridan-to'g'ri (eski Telegram ?start= ni yubormaydi) ──
_kk_boshla_vaqt = {}   # user_id → oxirgi so'rov vaqti (ikki marta bosilsa — xabar bir marta)
KK_BOSHLA_ORALIQ = 5


async def konkurs_boshla_endpoint(request):
    """POST /konkurs/boshla {initData, kalit?} → /start konkurs bilan bir xil yo'l (obuna tekshiruvi bilan).
    Javob: {ok, sabab: ''|'yopiq'|'obuna'|'yetmadi'|'imzo'|'xato', xabar: xabar mijozga yetdimi}.
    xabar=false bo'lsa sayt eski ?start=konkurs havolasiga o'tadi."""
    try:
        try:
            data = await request.json()
        except Exception:
            data = {}
        init_data = str(data.get('initData') or '')
        uid = check_init_data(init_data)
        if not uid:
            return web.json_response({'ok': False, 'sabab': 'imzo', 'xabar': False}, status=401)
        try:
            u = json.loads(dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True)).get('user') or '{}')
        except Exception:
            u = {}
        user = {'id': uid, 'username': u.get('username') or '', 'first_name': u.get('first_name') or '',
                'language_code': u.get('language_code') or ''}
        hozir = time.time()
        if hozir - _kk_boshla_vaqt.get(uid, 0) < KK_BOSHLA_ORALIQ:
            return web.json_response({'ok': True, 'sabab': '', 'xabar': True, 'takror': True})
        _kk_boshla_vaqt[uid] = hozir
        if data.get('kalit'):   # BUGUN147: yashirin konkurs — ?start=konkurs_y bilan bir xil kalit
            _kk_kalitli.add(uid)
        holat, yetdi = await start_konkurs_flow(uid, user)
        if yetdi:
            asyncio.create_task(mijoz_bot_qayd(user, 'yangi'))   # BUGUN173 — /start kabi (xabar yetdi = bot ochiq)
        else:
            _kk_boshla_vaqt.pop(uid, None)   # eski havola bilan qayta urinish to'silmasin
        sabab = holat if holat != 'ok' else ('' if yetdi else 'yetmadi')
        return web.json_response({'ok': holat == 'ok' and bool(yetdi), 'sabab': sabab, 'xabar': bool(yetdi)})
    except Exception as e:
        logger.error(f'konkurs_boshla: {type(e).__name__}')
        return web.json_response({'ok': False, 'sabab': 'xato', 'xabar': False}, status=500)


# ── BUGUN226 (foydalanuvchi, 2026-10-16): konkursda har 20 yangi ishtirokchida adminga «🎁 Konkursda 40 kishi».
# Son — Apps Script joinKonkurs javobidagi `count` (jadval qulfi ichida hisoblangan: har qo'shilishga o'z soni) — shu sabab bot
# qayta yonsa ham bir son ikki marta chiqmaydi (holat jadvalda — T2); `_kk_son_yuborilgan` — shu jarayondagi qo'shimcha himoya.
# 3324 (Owner, 2026-10-31): 40 xabari kelmadi — endi «aynan 40» emas, CHEGARADAN O'TISH (partiyada 39 → 41 bo'lsa ham
# bir marta, hozirgi son bilan); yuborilmasa qadam belgilanmaydi — keyingi qo'shilishda qayta urinadi; natija logda.
KK_SON_QADAM = 20
_kk_son_qadam = {}   # konkurs_id → adminga aytilgan oxirgi qadam (soni // KK_SON_QADAM)
# 3324: tuzatish chiqqanda bugungi o'tib ketgan 40 uchun bir martalik «hozir N kishi» — faqat shu vaqtgacha yonsa
KK_SON_QUVISH_GACHA = 1793476800   # 2026-11-01 01:00 Toshkent


async def _kk_son_xabari(konkurs_id, soni):
    try:
        soni = int(soni)
    except (TypeError, ValueError):
        return
    kid, qadam = str(konkurs_id), soni // KK_SON_QADAM
    oldin = _kk_son_qadam.setdefault(kid, (soni - 1) // KK_SON_QADAM)   # boshlang'ich yo'q — oldingi son soni-1
    if qadam <= oldin:
        return
    _kk_son_qadam[kid] = qadam   # await'dan oldin — parallel chaqiruv ikkinchi marta yubormasin
    yetdi = await blok(send_msg, ADMIN_ID, f"🎁 Konkursda {soni} kishi")
    logger.info(f"konkurs son: {soni} — adminga {'yuborildi' if yetdi else 'YUBORILMADI'}")
    if not yetdi and _kk_son_qadam.get(kid) == qadam:
        _kk_son_qadam[kid] = oldin


async def _kk_son_boshlash(k):
    """Bot ishga tushganda: aktiv konkursning jadvaldagi soni — boshlang'ich qadam (o'chib yonganda o'tilgan chegara ham
    keyingi qo'shilishda aytiladi, aytilgani qaytarilmaydi). 3324: KK_SON_QUVISH_GACHA dan oldin — bir martalik xabar."""
    if not k or str(k.get('status', '')).lower() != 'active':
        return
    try:
        soni = int(k.get('count'))
    except (TypeError, ValueError):
        return
    kid = str(k.get('id') or k.get('konkurs_id') or '')
    if not kid or kid in _kk_son_qadam:
        return
    _kk_son_qadam[kid] = soni // KK_SON_QADAM
    if soni >= KK_SON_QADAM and time.time() < KK_SON_QUVISH_GACHA:
        yetdi = await blok(send_msg, ADMIN_ID, f"🎁 Konkursda {soni} kishi")
        logger.info(f"konkurs son (bir martalik): {soni} — adminga {'yuborildi' if yetdi else 'YUBORILMADI'}")


def _tg_mid(r):
    """Telegram javobidan birinchi xabar raqami (sendMediaGroup — ro'yxat). Xato / tushunarsiz — None."""
    try:
        j = r.json() if r is not None and r.status_code == 200 else None
        res = j.get('result') if isinstance(j, dict) and j.get('ok') else None
        if isinstance(res, list):
            res = res[0] if res else None
        mid = res.get('message_id') if isinstance(res, dict) else None
        return int(mid) if mid else None
    except Exception:
        return None


def send_konkurs_channel_post(chat_id, text, images, reply_markup):
    """Konkurs natijasini kanalga yuboradi (HTML parse_mode):
    1 rasm  -> sendPhoto (caption + tugma birga)
    ko'p rasm -> sendMediaGroup (caption 1-rasmga) + tugma alohida qisqa xabar.
    3185: postning (ko'p rasmda — 1-rasm, matni shunda) message_id sini qaytaradi; yuborilmadi — None.
    3319: matn rasm izohiga sig'masa — rasm(lar) alohida, matn tugma bilan alohida xabar (1 rasmda ham). Albom ketmasa —
    tugma / matn ham ketmaydi: kanalda yarim post qolmasin."""
    imgs = [i for i in (images or []) if i][:10]
    if not imgs:
        return _tg_mid(req.post(f'{TG_API}/sendMessage', json={
            'chat_id': chat_id, 'text': text,
            'parse_mode': 'HTML', 'reply_markup': reply_markup
        }, timeout=10))
    caption_fits = len(text.encode('utf-16-le')) // 2 <= 1000   # chegara 1024 — Telegram birligida (emoji — 2 ta)
    if len(imgs) == 1 and not caption_fits:
        rasm = _tg_mid(req.post(f'{TG_API}/sendPhoto', json={'chat_id': chat_id, 'photo': imgs[0]}, timeout=15))
        if not rasm:
            return None
        return _tg_mid(req.post(f'{TG_API}/sendMessage', json={
            'chat_id': chat_id, 'text': text,
            'parse_mode': 'HTML', 'reply_markup': reply_markup
        }, timeout=10)) or rasm
    if len(imgs) == 1:
        r = req.post(f'{TG_API}/sendPhoto', json={
            'chat_id': chat_id, 'photo': imgs[0],
            'caption': text, 'parse_mode': 'HTML',
            'reply_markup': reply_markup
        }, timeout=15)
        if r.status_code == 200 and r.json().get('ok'):
            return _tg_mid(r)
        return _tg_mid(req.post(f'{TG_API}/sendMessage', json={
            'chat_id': chat_id, 'text': text,
            'parse_mode': 'HTML', 'reply_markup': reply_markup
        }, timeout=10))
    # Ko'p rasm — caption 1-rasmga biriktiriladi (matn+rasm birga)
    media = []
    for i, u in enumerate(imgs):
        item = {'type': 'photo', 'media': u}
        if i == 0 and caption_fits:
            item['caption'] = text
            item['parse_mode'] = 'HTML'
        media.append(item)
    mid = _tg_mid(req.post(f'{TG_API}/sendMediaGroup', json={'chat_id': chat_id, 'media': media}, timeout=20))
    if not mid:
        return None
    if caption_fits:
        req.post(f'{TG_API}/sendMessage', json={
            'chat_id': chat_id, 'text': '🛍', 'reply_markup': reply_markup
        }, timeout=10)
    else:
        # matn sig'madi — rasmlar matnsiz ketdi, post matni shu xabarda: havola shunga
        mid = _tg_mid(req.post(f'{TG_API}/sendMessage', json={
            'chat_id': chat_id, 'text': text,
            'parse_mode': 'HTML', 'reply_markup': reply_markup
        }, timeout=10)) or mid
    return mid


# 3319: /konkursyuborish — post avval admin lichkasiga, kanalga faqat «✅ Kanalga chiqarish» dan keyin (tasodifan bosilsa
# post qaytarib bo'lmaydi; Owner, 2026-10-31). Kutayotgan post — BITTA: yangi ko'rsatish eskisining «✅» ini eskirtiradi.
# Takror himoyasi: _konkurs_post bir marta olinadi (event loop ichida, await'siz — qulf kerak emas) + konkursning post_havola si
# (jadvalda — bot qayta yonsa ham qoladi, QOIDALAR T2) + _konkurs_chiqdi (havola jadvalga yozilmagan bo'lsa — shu ishlash davomida).
KK_BELGI = ['🥇', '🥈', '🥉', '4️⃣', '5️⃣', '6️⃣', '7️⃣', '8️⃣', '9️⃣', '🔟']
_konkurs_post = {}             # {'token', 'id', 'kanal', 'anons', 'pics', 'markup'}
_konkurs_post_olindi = set()   # bosilgan tokenlar: tez ikkinchi bosish natija xabarini buzmasin
_konkurs_chiqdi = {}           # konkurs id → chiqqan post (jadvalga yozilmaganlar)


def konkurs_anons(k):
    """Konkurs anonsi posti: (matn, rasmlar, tugma). Sovg'alar — hammasi: 1-3 medal, 4-10 raqam emoji, keyin «11.»."""
    prize = html_escape(k.get('prize', 'Konkurs'))
    # prizes: JSON array (["...","..."]) yoki vergulli matn
    raw = k.get('prizes', '') or ''
    items = []
    if raw:
        try:
            parsed = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(parsed, list):
                items = [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            # [ va ] qavslarni olib tashlab, vergul bo'yicha bo'lamiz
            cleaned = str(raw).strip().lstrip('[').rstrip(']')
            items = [s.strip().strip('"').strip("'") for s in cleaned.split(',') if s.strip()]
    # Sana -> Toshkent, "25.07.2026 20:00". Zonasiz satr — Toshkent vaqti (ilgari UTC deb +5 qo'shilardi)
    def _fmt_end(s):
        ts = _parse_end_time(s)
        return _kk_vaqt(ts) if ts else str(s)
    lines = [f"🎊 <b>{prize}</b> konkursga start berdik! 🎊", ""]
    if items:
        lines.append("🎁 Sovg'alar:")
        for i, it in enumerate(items):
            belgi = KK_BELGI[i] if i < len(KK_BELGI) else f"{i + 1}."
            lines.append(f"{belgi} {html_escape(it)}")
        lines.append("")
    lines.append(f"⏰ Konkurs tugashi: {_fmt_end(k.get('end_time', ''))}")
    lines.append("")
    lines.append("Hoziroq qatnashing 👇")
    anons = "\n".join(lines)
    # Rasmlar: yig'ilgan sovrin rasmlari
    pics = []
    praw = k.get('prizePics', '') or ''
    if praw:
        pics = [p.strip() for p in str(praw).split(',') if p.strip()]
    markup = {"inline_keyboard": [[{
        "text": "🎁 Konkursda qatnashish",
        "url": f"https://t.me/{BOT_USERNAME}?startapp=konkurs"
    }]]}
    return anons, pics, markup


def _kk_post_chiqqan(k):
    """Shu konkurs anonsi kanalga chiqqanmi: havola ('' — chiqmagan)."""
    return str(k.get('post_havola') or '').strip() or _konkurs_chiqdi.get(k.get('id'), '')


def _kk_post_xabar(chat, xabar_id, matn, tugmalar=None):
    """Tasdiq xabarini almashtiradi; tugmalar berilmasa — eskilari olib tashlanadi."""
    tana = {'chat_id': int(chat), 'message_id': xabar_id, 'text': matn, 'parse_mode': 'HTML',
            'disable_web_page_preview': True}
    try:
        r = req.post(f'{TG_API}/editMessageText', json={**tana, 'reply_markup': {'inline_keyboard': tugmalar or []}}, timeout=10)
        if tugmalar and not _tg_mid(r):   # tugma rad etilsa ham matn yangilansin — «⏳» da qolib ketmasin
            req.post(f'{TG_API}/editMessageText', json=tana, timeout=10)
    except Exception as e:
        logger.error(f"konkurs tasdiq xabari: {type(e).__name__}")


def _kk_post_tugmalar(token):
    return [[{"text": "✅ Kanalga chiqarish", "callback_data": f"kpost_ok:{token}"},
             {"text": "↩️ Bekor", "callback_data": f"kpost_no:{token}"}]]


async def konkurs_post_korsat(chat_id):
    """/konkursyuborish: anons posti faqat admin lichkasiga, ostida «✅» · «↩️». Kanalga hech narsa ketmaydi."""
    _konkurs_cache['time'] = 0
    k = await blok(get_konkurs)
    if not k or not k.get('id') or not _kk_aktivmi(k):
        await blok(send_msg, chat_id, "😕 Hozirda aktiv konkurs yo'q.")
    elif _kk_yashirinmi(k) and not _kk_sinovmi(k.get('prize')):
        # BUGUN147: yashirin konkurs anonsi kanalga ketsa — tugma bosgan obunachi konkursni ko'rmaydi
        await blok(send_msg, chat_id, "❌ Konkurs oynasi yashirin — anons kanalga yuborilmadi.\n"
                                      "Avval oching: /konkursochiq, keyin qayta /konkursyuborish")
    elif _kk_post_chiqqan(k):
        await blok(send_msg, chat_id, f"ℹ️ Bu konkurs posti allaqachon chiqqan: {html_escape(_kk_post_chiqqan(k))}"
                   + ("\nQayta chiqarish kerak bo'lsa — admin panelda post havolasini o'chiring." if k.get('post_havola') else ""))
    else:
        anons, pics, markup = konkurs_anons(k)
        kanal = _kk_kanal(k)   # sinov — asosiy kanalga emas (KANAL_YOLI)
        try:
            mid = await blok(send_konkurs_channel_post, ADMIN_ID, anons, pics, markup)
        except Exception as e:
            logger.error(f"konkurs ko'rsatish: {type(e).__name__}")
            mid = None
        if not mid:
            await blok(send_msg, chat_id, "❌ Postni ko'rsatib bo'lmadi (rasm yoki Telegram xatosi). Qayta: /konkursyuborish")
            return
        token = os.urandom(4).hex()
        _konkurs_post.clear()
        _konkurs_post.update(token=token, id=k['id'], kanal=kanal, anons=anons, pics=pics, markup=markup)
        await blok(send_msg, ADMIN_ID, f"👆 Kanalda shunday chiqadi.\nKanal: {html_escape(str(kanal))}\n"
                                       "Hali hech narsa ketmadi — tasdiqlang:",
                   {"inline_keyboard": _kk_post_tugmalar(token)})
        if chat_id != ADMIN_ID:
            await blok(send_msg, chat_id, "📩 Post lichkangizga yuborildi — o'sha yerda tasdiqlang.")


async def konkurs_post_tugma(chat, xabar_id, data):
    """«✅ Kanalga chiqarish» (kpost_ok:<token>) · «↩️ Bekor» (kpost_no:<token>)."""
    amal, token = data.split(':', 1)
    if _konkurs_post.get('token') != token:
        if token not in _konkurs_post_olindi:
            await blok(_kk_post_xabar, chat, xabar_id, "⌛ Bu tasdiq ishlatilgan yoki eskirgan — kanalga qayta ketmaydi.\n"
                                                       "Yangisi: /konkursyuborish")
        return
    p = dict(_konkurs_post)
    _konkurs_post.clear()
    _konkurs_post_olindi.add(token)
    if amal == 'kpost_no':
        await blok(_kk_post_xabar, chat, xabar_id, "↩️ Bekor qilindi — kanalga hech narsa ketmadi.")
        return
    await blok(_kk_post_xabar, chat, xabar_id, "⏳ Kanalga chiqarilmoqda…")
    _konkurs_cache['time'] = 0
    k = await blok(get_konkurs)
    if not k or not k.get('id'):
        qaytdi = not _konkurs_post   # shu orada yangi ko'rsatish bo'lmagan bo'lsa — tugmalar qaytadi
        if qaytdi:
            _konkurs_post.update(p)
            _konkurs_post_olindi.discard(token)
        await blok(_kk_post_xabar, chat, xabar_id, "⚠️ Jadval javob bermadi — kanalga hech narsa ketmadi."
                   + (" Qayta bosing:" if qaytdi else " Qayta: /konkursyuborish"), _kk_post_tugmalar(token) if qaytdi else None)
        return
    if k['id'] == p['id'] and _kk_post_chiqqan(k):
        await blok(_kk_post_xabar, chat, xabar_id, f"ℹ️ Post allaqachon chiqqan — qayta ketmadi: {html_escape(_kk_post_chiqqan(k))}")
        return
    sabab = ''
    if k['id'] != p['id'] or not _kk_aktivmi(k):
        sabab = "Bu konkurs endi aktiv emas."
    elif _kk_yashirinmi(k) and not _kk_sinovmi(k.get('prize')):
        sabab = "Konkurs oynasi yashirin: /konkursochiq, keyin qayta /konkursyuborish"
    elif konkurs_anons(k)[:2] != (p['anons'], p['pics']):
        sabab = "Konkurs ko'rsatilgandan keyin o'zgargan — yangisini ko'ring: /konkursyuborish"
    if sabab:
        await blok(_kk_post_xabar, chat, xabar_id, f"❌ Kanalga ketmadi. {sabab}")
        return
    kanal = p['kanal']
    try:
        mid = await blok(send_konkurs_channel_post, kanal, p['anons'], p['pics'], p['markup'])
    except Exception as e:   # kutish tugagan bo'lsa post chiqqan bo'lishi mumkin — o'zi qayta yubormaydi
        logger.error(f"konkurs post: {type(e).__name__}")
        mid = None
    if not mid:
        await blok(_kk_post_xabar, chat, xabar_id, f"❌ Kanalga chiqqani tasdiqlanmadi. {html_escape(str(kanal))} ni tekshiring; "
                                                   "chiqmagan bo'lsa — qayta /konkursyuborish")
        return
    # 3185: saytdagi «Do'stlarga ulashish» shu postni ulashadi — havola konkursga o'zi yoziladi
    havola = post_havola(kanal, mid)
    _konkurs_chiqdi[k['id']] = havola or f"{kanal}, xabar {mid}"
    await blok(_kk_post_xabar, chat, xabar_id, f"✅ Konkurs anonsi kanalga chiqdi: {html_escape(str(kanal))}",
               [[{"text": f"✅ Chiqdi: {havola.replace('https://', '')}", "url": havola}]] if havola else None)
    if havola and '/t.me/c/' not in havola:   # yopiq kanal posti — do'st ocholmaydi
        r = await _kk_sorov('konkursPostHavola', urinish=2, id=k['id'], havola=havola)
        if r and r.get('ok'):
            _konkurs_cache['time'] = 0
            _konkurs_chiqdi.pop(k['id'], None)   # endi jadvalda: admin panelda o'chirilsa — qayta chiqarsa bo'ladi
            await blok(send_msg, chat, f"🔗 Saytdagi «Do'stlarga ulashish» endi shu postni ulashadi:\n{havola}")
        else:
            await blok(send_msg, chat, f"⚠️ Post havolasi saytga yozilmadi — admin panelda qo'lda qo'ying:\n{havola}")


def _maxfiy(e):
    """Xato matni — BOT_TOKEN siz (requests xatosida URL bo'ladi: /bot<token>/getFile, /file/bot<token>/…)."""
    t = str(e)
    return t.replace(BOT_TOKEN, '***') if BOT_TOKEN else t


def _qayta_urin(nom, fn, kutish=None):
    """BUGUN222: fn() — xato (vaqt tugadi, ulanish uzildi…) yoki None bo'lsa, RASM_QAYTA_KUTISH oraliqlari bilan qayta.
    Boshqa har qanday qiymat (bo'sh satr ham — «qayta urinish foyda bermaydi») darrov qaytadi. Oxiri ham bo'lmasa — None."""
    kutish = RASM_QAYTA_KUTISH if kutish is None else kutish
    for urinish in range(len(kutish) + 1):
        try:
            v = fn()
            if v is not None:
                return v
            sabab = "bo'sh javob"
        except Exception as e:
            sabab = _maxfiy(e)
        if urinish < len(kutish):
            logger.warning(f'{nom}: {sabab} — {urinish + 1}-urinish, {kutish[urinish]} s dan keyin qayta')
            time.sleep(kutish[urinish])
        else:
            logger.error(f"{nom}: {sabab} — {urinish + 1} urinishdan keyin ham bo'lmadi")
    return None


def tg_file_url(file_id):
    """Telegram file_id dan yuklab olinadigan URL qaytaradi. BUGUN222: vaqt tugasa / 5xx / 429 — qayta urinadi
    (2026-10-15: «getFile Read timed out» — 2 rasm yo'qolgan); Telegram «ok: false» desa — darrov ''."""
    def bir():
        r = req.get(f'{TG_API}/getFile?file_id={file_id}', timeout=10)
        if r.status_code == 429 or r.status_code >= 500:
            raise RuntimeError(f'HTTP {r.status_code}')
        fi = r.json()
        if fi.get('ok'):
            fp = fi['result']['file_path']
            return f'https://api.telegram.org/file/bot{BOT_TOKEN}/{fp}'
        logger.error(f"getFile: {fi.get('description')}")
        return ''
    return _qayta_urin('getFile', bir) or ''


def upload_to_imagekit(file_id, papka='/kraken', kengaytma='jpg'):
    """Telegram file_id'ni yuklab olib, ImageKit'ga yuboradi. Barqaror URL qaytaradi, bo'lmasa — ''.
    BUGUN252: papka — «🖼 Rasmlar» mavzusidan '/rasmlar'; kengaytma — fayl (document) bo'lib kelgan rasmniki.
    BUGUN222: har qadam (getFile, yuklab olish, ImageKit) — 3 marta qayta urinish; 0 baytli fayl — xato (e'longa
    qo'shilmaydi, 2026-10-15 №253). Telegram URL'iga «fallback» OLIB TASHLANDI: unda BOT_TOKEN bor (jadvalga, saytga
    chiqardi) va havola ~1 soatda o'ladi — e'londa keyin buzuq rasm qolardi. Endi admin «N-rasm yuklanmadi» xabarini oladi."""
    tg_url = tg_file_url(file_id)
    if not tg_url:
        return ''

    # 1) Telegram'dan rasmni yuklab olamiz
    def yuklab_ol():
        img = req.get(tg_url, timeout=20)
        if img.status_code != 200 or not img.content:
            raise RuntimeError(f'yuklab olish: HTTP {img.status_code}, {len(img.content or b"")} bayt')
        return img.content
    content = _qayta_urin('rasm yuklab olish', yuklab_ol)
    if not content:
        return ''

    # 2) ImageKit'ga yuklaymiz (Basic Auth: private_key username, parol bo'sh)
    return imagekit_yubor(content, f"{int(time.time()*1000)}_{file_id[:8]}.{kengaytma}", papka)


def imagekit_yubor(content, fname, papka='/kraken'):
    """Tayyor baytlarni ImageKit'ga yuklaydi → URL | ''. 6510: Sardor saytidagi kollaj ham shu yo'ldan."""
    def ik():
        r = req.post(
            IK_UPLOAD_URL,
            auth=(IK_PRIVATE_KEY, ''),
            files={'file': (fname, content)},
            data={'fileName': fname, 'folder': papka},
            timeout=30
        )
        try:
            j = r.json()
        except ValueError:
            j = {}
        if r.status_code == 200 and j.get('url'):
            return j['url']
        if r.status_code == 429 or r.status_code >= 500 or not j:
            raise RuntimeError(f'ImageKit HTTP {r.status_code}')
        logger.error(f'ImageKit upload: {r.status_code} {j}')
        return ''
    return _qayta_urin('ImageKit', ik) or ''


def rasmlar_yukla(file_ids, papka='/kraken', har_rasm=None, kengaytma='jpg'):
    """BUGUN252: 4 tadan parallel yuklash (tartib saqlanadi) → [url | '']. har_rasm() — har rasm tugaganda (progress)."""
    def bir(fid):
        try:
            return upload_to_imagekit(fid, papka, kengaytma)
        finally:
            if har_rasm:
                try:
                    har_rasm()
                except Exception as e:
                    logger.warning(f'progress: {_maxfiy(e)}')
    if not file_ids:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, len(file_ids))) as ex:
        return list(ex.map(bir, file_ids))


def create_bot_elon(file_ids, yonalish=None, har_rasm=None):
    """Rasm(lar)dan chala elon yaratadi. file_id -> ImageKit URL -> Sheets.
    yonalish (MS3.2) — Apps Script'ga ham boradi (hozir yozilmaydi — ustun yo'q; e'lon yo'nalishi modeldan).
    BUGUN222: rasmlar 4 tadan parallel yuklanadi (tartib saqlanadi); yuklanmaganlari — res['yuklanmadi'] (1 dan sanaladi).
    Hech biri yuklanmasa — {'ok': False, 'yuklanmadi': [...]}, e'lon ochilmaydi. botCreateElon — 45 s (Apps Script qulfda
    navbat kutishi mumkin), qayta yuborilmaydi: yetib borgan bo'lsa ikkinchi e'lon ochilardi."""
    if not file_ids:
        return None
    natija = rasmlar_yukla(file_ids, har_rasm=har_rasm)
    urls = [u for u in natija if u]
    yuklanmadi = [i + 1 for i, u in enumerate(natija) if not u]
    if not urls:
        return {'ok': False, 'yuklanmadi': yuklanmadi}
    try:
        payload = urllib.parse.quote(json.dumps(dict({'images': urls}, **({'yonalish': yonalish} if yonalish else {}))))
        r = req.get(f'{SHEET_URL}?action=botCreateElon&key={urllib.parse.quote(API_KEY)}&data={payload}', timeout=45)
        res = r.json()
    except Exception as e:
        logger.error(f'create_bot_elon: {_maxfiy(e)}')
        return None
    if not res.get('ok'):
        logger.error(f'create_bot_elon: {res}')
        return None
    if yuklanmadi:
        res['yuklanmadi'] = yuklanmadi
    return res


def _navbat_ishi(chat_id, fn, *args):
    """Navbat ipida: xato yashirinmasin (ilgari run_in_executor xatoni jim yutardi) — logga va hisobotga.
    BUGUN252: fn natijasi (dict | None) progress sessiyasiga boradi — oxirgi ish tugaganda bitta hisobot."""
    try:
        natija = fn(*args)
    except Exception as e:
        logger.error(f'elon navbati ({fn.__name__}): {_maxfiy(e)}')
        natija = {'tur': 'xato'}
    try:
        _jarayon_ish(chat_id, natija)
    except Exception as e:
        logger.error(f'rasm hisoboti: {_maxfiy(e)}')
        try:
            send_msg(chat_id, "❌ Hisobot yuborilmadi — saytda tekshiring.")
        except Exception:
            pass


# ── BUGUN252 §2: bitta progress xabar ──
# Sessiya — har joy (chat + mavzu) uchun: navbatga tushgan ishlar (albom / bitta rasm) va rasmlar soni. Rasm yuklangan sari
# «⏳ 12/20» xabari JARAYON_ORALIQ da bir marta tahrirlanadi (ilk xabar ham faqat shuncha vaqt o'tsa — tez tugagan 1 rasmga
# ortiqcha xabar yo'q). Oxirgi ish tugaganda — progress xabari o'chadi, BITTA hisobot keladi (qaysi albomdan nechta rasm
# yuklanmadi). Bitta e'lon bo'lsa — avvalgi «✅ Yangi elon yaratildi» xabari.
# Progress yozuvi va hisobot — ikkalasi ham e'lon navbati ipida (rasm yuklash havzasi ish ichida tugaydi) — bir vaqtda emas.
_jarayon = {}
_jarayon_qulf = threading.Lock()


def _jkalit(chat_id):
    return (int(chat_id), getattr(chat_id, 'thread', None))


def _jarayon_qosh(chat_id, rasm=0, ish=0, tur='elon'):
    """Event loop ipida: rasm keldi (rasm=1) / yangi ish navbatga tushdi (ish=1)."""
    with _jarayon_qulf:
        k = _jkalit(chat_id)
        j = _jarayon.get(k)
        if j is None:
            j = _jarayon[k] = {'chat': chat_id, 'tur': tur, 'jami': 0, 'tayyor': 0, 'ishlar': 0, 'tugadi': 0,
                               'mid': None, 'oxirgi': time.monotonic(), 'natija': []}
        j['jami'] += rasm
        j['ishlar'] += ish


def _jarayon_matn(j):
    elon = sum(1 for n in j['natija'] if n and n.get('tur') == 'elon' and (n.get('res') or {}).get('ok'))
    return (("⏳ Rasmlar omboriga: " if j['tur'] == 'rasmlar' else "⏳ Rasmlar yuklanmoqda: ")
            + f"<b>{j['tayyor']}/{j['jami']}</b>" + (f"\n✅ {elon} ta e'lon tayyor" if elon else ''))


def _jarayon_yoz(chat_id, mid, matn):
    """Progress xabari: yo'q bo'lsa — yuboriladi (ovozsiz), bor bo'lsa — tahrirlanadi. message_id qaytaradi."""
    try:
        if mid:
            req.post(f'{TG_API}/editMessageText', json={'chat_id': chat_id, 'message_id': mid, 'text': matn,
                                                         'parse_mode': 'HTML'}, timeout=8)
            return mid
        r = req.post(f'{TG_API}/sendMessage', json={'chat_id': chat_id, 'text': matn, 'parse_mode': 'HTML',
                                                     'disable_notification': True}, timeout=8).json()
        return (r.get('result') or {}).get('message_id')
    except Exception as e:
        logger.warning(f'progress xabari: {_maxfiy(e)}')
        return mid


def _jarayon_rasm(chat_id):
    """Rasm yuklandi (yoki yuklanmadi) — sanoq +1; oxirgi yozuvdan JARAYON_ORALIQ o'tgan bo'lsa — xabar yangilanadi."""
    with _jarayon_qulf:
        j = _jarayon.get(_jkalit(chat_id))
        if not j:
            return
        j['tayyor'] += 1
        hozir = time.monotonic()
        if hozir - j['oxirgi'] < JARAYON_ORALIQ or j['tayyor'] >= j['jami']:
            return
        j['oxirgi'] = hozir
        matn, mid = _jarayon_matn(j), j['mid']
    mid = _jarayon_yoz(chat_id, mid, matn)
    with _jarayon_qulf:
        j['mid'] = j['mid'] or mid


def _jarayon_ish(chat_id, natija):
    """Ish tugadi. Sessiyadagi oxirgi ish bo'lsa — hisobot (sessiya yopiladi)."""
    with _jarayon_qulf:
        k = _jkalit(chat_id)
        j = _jarayon.get(k)
        if j is None:     # sessiyasiz chaqiruv (eski yo'l / sinov) — shu natijaning o'zi
            j = {'chat': chat_id, 'tur': (natija or {}).get('tur', 'elon'), 'jami': 0, 'ishlar': 1, 'tugadi': 0,
                 'mid': None, 'natija': []}
        else:
            j['tugadi'] += 1
            if natija:
                j['natija'].append(natija)
            if j['tugadi'] < j['ishlar']:
                return
            _jarayon.pop(k, None)
            natija = None
    if natija:
        j['natija'].append(natija)
    _jarayon_yakun(j)


def _jarayon_yakun(j):
    chat_id, nat = j['chat'], [n for n in j['natija'] if n]
    if nat:
        if len(nat) == 1 and nat[0].get('tur') == 'elon':
            n = nat[0]
            _elon_tayyor_xabar(chat_id, n.get('res'), n.get('cnt', 0), n.get('yon'))
        elif len(nat) == 1 and nat[0].get('matn'):      # bitta Rasmlar / kech ishi — o'z qatori («📸 Jami» ortiqcha)
            send_msg(chat_id, nat[0]['matn'])
        else:
            matn, tugma = _hisobot(nat, j.get('jami') or sum(n.get('soni', 0) for n in nat))
            send_msg(chat_id, matn, tugma)
    if j.get('mid'):
        delete_msg(chat_id, j['mid'])


def _hisobot(nat, jami):
    """Bir nechta ish (albom / rasm) natijasi → (matn, tugma). Qaysi albomdan qaysi rasm yuklanmadi — alohida qator."""
    qator, ok_num, saqlandi, yonlar = [], [], 0, []
    for n in nat:
        tur = n.get('tur')
        if tur == 'elon':
            res, soni = n.get('res') or {}, n.get('soni', 0)
            yuk = res.get('yuklanmadi') or []
            if res.get('ok'):
                ok_num.append(f"№{res.get('num', '?')}")
                yonlar.append(n.get('yon'))
                saqlandi += soni - len(yuk)
                if yuk:
                    qator.append(f"⚠️ №{res.get('num', '?')}: {', '.join(f'{i}-rasm' for i in yuk)} yuklanmadi "
                                 f"({soni} tadan)")
            else:
                qator.append(f"❌ {'Albom' if soni > 1 else 'Rasm'} ({soni} rasm): "
                             + ("hech biri yuklanmadi" if yuk else "xatolik") + " — e'lon ochilmadi, qayta yuboring")
        elif tur == 'xato':
            qator.append("❌ Bir albomda xatolik — e'lon ochilmadi, qayta yuboring")
        else:                      # 'rasmlar' / 'kech' — tayyor qator
            saqlandi += n.get('saqlandi', 0)
            if n.get('matn'):
                qator.append(n['matn'])
    bosh = []
    if ok_num:
        yon = yonlar[0] if len(set(yonlar)) == 1 else None
        bolim = f" · {YON_KANAL[yon][0]}" if yon in YON_KANAL else ''
        bosh.append(f"✅ <b>{len(ok_num)} ta e'lon yaratildi</b>{bolim}: {', '.join(ok_num)}")
    matn = '\n'.join(bosh + qator + [f"📸 Jami: {saqlandi}/{jami} rasm saqlandi."])
    if not ok_num:
        return matn, None
    yon = yonlar[0] if len(set(yonlar)) == 1 else None
    return (matn + "\n\nEndi saytdagi admin panelda ma'lumotlarini to'ldiring 👇",
            {"inline_keyboard": [[{"text": "🛠 Admin panel / Saytga kirish",
                                   "web_app": {"url": SAYT_URL + (f'?p=y_{yon}' if yon in YON_KANAL else '')}}]]})


# ── BUGUN252 §1: albom bo'laklari ──
def _albom_bolak(key, chat_id, mid, file_id, tur, izoh='', kengaytma='jpg'):
    """Event loop ipida: albom bo'lagi keldi. 1-bo'lak — albom ochiladi va ishi DARROV navbatga qo'yiladi (kelgan tartib
    saqlansin); ish bo'laklar tugashini kutadi: har bo'lakda taymer qayta (ALBOM_KUTISH), 1-bo'lakdan ALBOM_MAKS dan oshmaydi.
    Ish boshlangandan keyin kelgan kech bo'lak — yangi e'lon EMAS: alohida ish o'sha e'longa qo'shadi."""
    loop = asyncio.get_event_loop()
    hozir = time.monotonic()
    yangi_ish = None
    with _photo_qulf:
        grp = _photo_groups.get(key)
        if grp is None:
            for k in [k for k, g in _photo_groups.items() if g.get('tugadi') and hozir - g.get('boshi', 0) > 600]:
                _photo_groups.pop(k, None)
            grp = _photo_groups[key] = {'bolaklar': [], 'izohlar': [], 'chat_id': chat_id, 'tur': tur,
                                        'kengaytma': kengaytma, 'yonalish': rasm_yonalish(chat_id), 'boshi': hozir,
                                        'tayyor': threading.Event()}
            yangi_ish = (_albom_ishi, key)
        if izoh:
            grp['izohlar'].append((mid, izoh))
        if grp.get('olindi'):
            grp.setdefault('kech', []).append((mid, file_id))
            if not grp.get('kech_navbatda'):
                grp['kech_navbatda'] = True
                yangi_ish = (_kech_ishi, key)
        else:
            grp['bolaklar'].append((mid, file_id))
            old = grp.get('timer')
            if old:
                old.cancel()
            qoldi = max(0.0, grp['boshi'] + ALBOM_MAKS - hozir)
            grp['timer'] = loop.call_later(min(ALBOM_KUTISH, qoldi), grp['tayyor'].set)
    _jarayon_qosh(chat_id, rasm=1, ish=1 if yangi_ish else 0, tur=tur)
    if yangi_ish:
        _elon_navbat.submit(_navbat_ishi, chat_id, *yangi_ish)


def _albom_izoh(grp):
    """Albom izohi — eng kichik message_id li izohli bo'lakdan (odatda 1-rasm): butun albomga."""
    return sorted(grp.get('izohlar') or [])[0][1] if grp.get('izohlar') else ''


def _albom_ishi(key):
    """Navbat ipida: albom bo'laklari tugashini kutadi, message_id bo'yicha tartiblaydi, e'lon / Rasmlar."""
    with _photo_qulf:
        grp = _photo_groups.get(key)
    if not grp:
        return None
    grp['tayyor'].wait(ALBOM_MAKS + 5)      # taymer (event loop) — bo'laklar tugadi; ehtiyot chegarasi bilan
    with _photo_qulf:
        grp['olindi'] = True
        t = grp.get('timer')
        if t:
            t.cancel()
        fids = [f for _, f in sorted(grp['bolaklar'])]
        izoh = _albom_izoh(grp)
    chat_id = grp['chat_id']
    try:
        if grp['tur'] == 'rasmlar':
            natija = _rasmlar_ishi(chat_id, fids, izoh, grp.get('kengaytma', 'jpg'))
        else:
            natija = _elon_ishi(chat_id, fids, grp.get('yonalish'))
    finally:
        with _photo_qulf:
            grp['tugadi'] = True
    grp['natija'] = natija
    return natija


def _kech_ishi(key):
    """Ish boshlangandan keyin kelgan bo'lak(lar) — o'sha e'longa (ochilmagan bo'lsa — yangi e'lon) / Rasmlar ga."""
    with _photo_qulf:
        grp = _photo_groups.get(key) or {}
        kech = sorted(grp.pop('kech', []))
        grp['kech_navbatda'] = False
    if not kech:
        return None
    chat_id, fids = grp['chat_id'], [f for _, f in kech]
    if grp.get('tur') == 'rasmlar':
        return _rasmlar_ishi(chat_id, fids, _albom_izoh(grp), grp.get('kengaytma', 'jpg'))
    num = ((grp.get('natija') or {}).get('res') or {}).get('num')
    if not num:
        return _elon_ishi(chat_id, fids, grp.get('yonalish'))
    natija = rasmlar_yukla(fids, har_rasm=lambda: _jarayon_rasm(chat_id))
    urls = [u for u in natija if u]
    j = _kk_sheet('rasmBiriktir', timeout=45, data=json.dumps({'num': num, 'urls': urls, 'majburiy': True})) if urls else None
    if j and j.get('ok'):
        return {'tur': 'kech', 'saqlandi': len(urls), 'soni': len(fids),
                'matn': f"➕ №{num} ga kech kelgan {len(urls)} rasm qo'shildi"
                        + (f" ({len(fids) - len(urls)} tasi yuklanmadi)" if len(urls) < len(fids) else '')}
    return {'tur': 'kech', 'saqlandi': 0, 'soni': len(fids),
            'matn': f"❌ №{num} ga kech kelgan {len(fids)} rasm qo'shilmadi — qayta yuboring"}


def _elon_ishi(chat_id, fids, yon):
    """Rasm(lar) → chala e'lon. Natija — hisobot uchun."""
    res = create_bot_elon(fids, yon, har_rasm=lambda: _jarayon_rasm(chat_id))
    return {'tur': 'elon', 'res': res, 'cnt': (res or {}).get('images', len(fids)), 'yon': yon, 'soni': len(fids)}


# ── BUGUN252 §4: «🖼 Rasmlar» mavzusi ──
# BUGUN246 §7 jadvali: raqam bor — «✅ №213 ga qo'shildi» · raqam yo'q — «№999 topilmadi — rasm Rasmlar omborida qoldi» ·
# sotilgan / o'chirilgan — «№213 sotilgan — baribir qo'shaymi?» (tugma) · izoh raqam emas — izoh bo'lib saqlanadi ·
# albomda faqat 1-rasmda izoh — butun albom o'sha raqamga · rasm emas — e'tiborsiz, bir marta yo'l-yo'riq.
_rasm_kutish = {}           # tugma tokeni → {'num', 'urls', 'vaqt'} («baribir qo'shaymi?» javobi kutilmoqda)
_rasmlar_yol = {'korsatildi': False}


def rasm_izoh(matn):
    """Izoh → (raqam | None, izoh). «213», «№213», «#213» — raqam; boshqasi — izoh (500 belgigacha)."""
    m = re.fullmatch(r'\s*[#№]?\s*(\d{1,6})\s*', matn or '')
    return (int(m.group(1)), '') if m else (None, (matn or '').strip()[:500])


def rasmlar_mavzusi(joy):
    t = getattr(joy, 'thread', None)
    return bool(t and GURUH.get('id') and GURUH.get('rasmlar') and int(joy) == GURUH['id'] and t == GURUH['rasmlar'])


def _rasmlar_ishi(chat_id, fids, izoh_matn='', kengaytma='jpg'):
    """Rasm(lar) → ImageKit /rasmlar → Store «Rasmlar» (botRasmlar); izohda raqam bo'lsa — o'sha e'longa ham."""
    natija = rasmlar_yukla(fids, '/rasmlar', lambda: _jarayon_rasm(chat_id), kengaytma)
    urls = [u for u in natija if u]
    yuk = [i + 1 for i, u in enumerate(natija) if not u]
    soni = len(fids)
    if not urls:
        return {'tur': 'rasmlar', 'saqlandi': 0, 'soni': soni, 'matn': f"❌ {soni} rasm yuklanmadi — qayta yuboring"}
    num, izoh = rasm_izoh(izoh_matn)
    j = _kk_sheet('botRasmlar', timeout=45, data=json.dumps({'urls': urls, 'izoh': izoh, 'num': num}))
    if not j or not j.get('ok'):
        logger.error(f'botRasmlar: {(j or {}).get("msg", "javob yoq")}')
        return {'tur': 'rasmlar', 'saqlandi': 0, 'soni': soni,
                'matn': f"❌ {len(urls)} rasm Rasmlar varag'iga yozilmadi — qayta yuboring"}
    qism = f" ({', '.join(f'{i}-rasm' for i in yuk)} yuklanmadi)" if yuk else ''
    holat = j.get('holat')
    if num and holat == 'qoshildi':
        matn = f"✅ №{num} ga qo'shildi — {len(urls)} rasm{qism}"
    elif num and holat in ('sotilgan', 'ochirilgan'):
        import secrets
        tok = secrets.token_hex(4)
        with _photo_qulf:
            for k in [k for k, v in _rasm_kutish.items() if time.time() - v['vaqt'] > 86400]:
                _rasm_kutish.pop(k, None)
            _rasm_kutish[tok] = {'num': num, 'urls': urls, 'vaqt': time.time()}
        nima = 'sotilgan' if holat == 'sotilgan' else "o'chirilgan"
        send_msg(chat_id, f"№{num} {nima} — baribir qo'shaymi? ({len(urls)} rasm Rasmlar omborida turibdi)",
                 {"inline_keyboard": [[{"text": "✅ Ha, qo'shilsin", "callback_data": f"rqo:{tok}"},
                                       {"text": "✖️ Yo'q", "callback_data": f"rqy:{tok}"}]]})
        matn = f"❓ №{num} {nima} — savol alohida xabarda{qism}"
    elif num:
        matn = f"№{num} topilmadi — rasm Rasmlar omborida qoldi ({len(urls)} rasm){qism}"
    else:
        matn = f"📥 {len(urls)} rasm Rasmlar omboriga saqlandi" + (f" · izoh: {html_escape(izoh)}" if izoh else '') + qism
    return {'tur': 'rasmlar', 'saqlandi': len(urls), 'soni': soni, 'matn': matn}


def rasm_baribir_tugma(chat_id, message_id, data):
    """«№213 sotilgan — baribir qo'shaymi?» tugmasi: rqo — qo'shiladi (rasmBiriktir, majburiy), rqy — omborda qoladi."""
    tok = data[4:]
    with _photo_qulf:
        k = _rasm_kutish.pop(tok, None)
    if not k:
        matn = "⌛ Bu savol eskirgan — rasm Rasmlar omborida, saytda «🖼 Rasmlardan tanlash» bilan qo'shing."
    elif data.startswith('rqy:'):
        matn = f"✖️ №{k['num']} ga qo'shilmadi — rasm Rasmlar omborida qoldi."
    else:
        j = _kk_sheet('rasmBiriktir', timeout=45, data=json.dumps({'num': k['num'], 'urls': k['urls'], 'majburiy': True}))
        matn = (f"✅ №{k['num']} ga qo'shildi — {len(k['urls'])} rasm" if j and j.get('ok') else
                f"❌ №{k['num']} ga qo'shilmadi — saytda «🖼 Rasmlardan tanlash» bilan qo'shing.")
    try:
        req.post(f'{TG_API}/editMessageText', json={'chat_id': chat_id, 'message_id': int(message_id or 0), 'text': matn},
                 timeout=8)
    except Exception as e:
        logger.warning(f'rasm tugmasi: {_maxfiy(e)}')
        send_msg(chat_id, matn)


async def handle_rasmlar_xabar(chat_id, message):
    """«🖼 Rasmlar» mavzusidagi admin xabari. Rasm / rasm-fayl — navbatga; boshqasi — e'tiborsiz, bir marta yo'l-yo'riq."""
    mid = message.get('message_id', 0)
    izoh = message.get('caption', '')
    mgid = message.get('media_group_id')
    photo = message.get('photo')
    doc = message.get('document') or {}
    kengaytma = 'jpg'
    if photo:
        fid = photo[-1].get('file_id', '')
    elif str(doc.get('mime_type', '')).startswith('image/'):
        if int(doc.get('file_size') or 0) > 20 * 1024 * 1024:
            await blok(send_msg, chat_id, "⚠️ Fayl katta (20 MB dan ortiq) — bot ololmaydi. Rasm sifatida yuboring.")
            return
        fid = doc.get('file_id', '')
        kengaytma = (re.findall(r'\.([A-Za-z0-9]{2,5})$', doc.get('file_name') or '') or ['jpg'])[0].lower()
    else:
        if not _rasmlar_yol['korsatildi']:
            _rasmlar_yol['korsatildi'] = True
            await blok(send_msg, chat_id, "🖼 Bu mavzuga rasm tashlang (izohga e'lon raqami — masalan 213 — yozsangiz, "
                                          "o'sha e'longa qo'shiladi). Matn, stiker, video — e'tiborsiz.")
        return
    if not fid:
        return
    if mgid:
        _albom_bolak(f'r:{mgid}', chat_id, mid, fid, 'rasmlar', izoh, kengaytma)
    else:
        _jarayon_qosh(chat_id, rasm=1, ish=1, tur='rasmlar')
        _elon_navbat.submit(_navbat_ishi, chat_id, _rasmlar_ishi, chat_id, [fid], izoh, kengaytma)


async def handle_konkurs_photo(chat_id, file_id, media_group_id=None):
    """#6.5: Admin konkurs rejimida rasm yuborsa — elon kabi GROUP qilib yig'adi,
    hammasi kelgach BITTADA javob beradi. Har rasm: file_id (kanalga yuborish uchun)
    + ImageKit URL (saytda ko'rsatish uchun) — ikkalasi Sheetsga saqlanadi."""
    if media_group_id:
        # Albom: rasmlarni yig'amiz, 2 sekund kutib, keyin bittada saqlaymiz
        key = f'konkurs_{media_group_id}'
        grp = _photo_groups.get(key)
        if not grp:
            grp = {'file_ids': [], 'chat_id': chat_id, 'is_konkurs': True}
            _photo_groups[key] = grp
        grp['file_ids'].append(file_id)
        old = grp.get('timer')
        if old:
            old.cancel()
        loop = asyncio.get_event_loop()
        # E1: call_later EVENT LOOP ipida ishlaydi. Ichida ImageKit va Sheets
        # so'rovlari bor — shuning uchun ish alohida ipga uzatiladi.
        grp['timer'] = loop.call_later(
            2.0, lambda: loop.run_in_executor(None, finalize_konkurs_photos, key, chat_id))
    else:
        # Bitta rasm — darrov
        loop = asyncio.get_event_loop()
        loop.run_in_executor(None, _save_konkurs_photos, chat_id, [file_id])


def finalize_konkurs_photos(key, chat_id):
    """Albom to'planib bo'lgach — barcha konkurs rasmlarini bittada saqlaydi."""
    grp = _photo_groups.pop(key, None)
    if not grp:
        return
    file_ids = grp.get('file_ids', [])
    _save_konkurs_photos(chat_id, file_ids)


def _save_konkurs_photos(chat_id, file_ids):
    """Konkurs rasmlarini ImageKit'ga yuklaydi va BITTA 'waited' konkurs yaratadi
    (elon logikasi kabi): rasmlar bitta qatorga [,] bilan (prizePics), file_id'lar
    ham saqlanadi (25 kun kanalga yuborish uchun). Javobda 'admin panel' tugmasi."""
    if not file_ids:
        return
    urls = []
    fids = []
    for fid in file_ids:
        url = upload_to_imagekit(fid)
        if url:
            urls.append(url)
            fids.append(fid)
    if not urls:
        send_msg(chat_id, "❌ Rasm saqlashda xatolik. Qayta urining.")
        # rejimni yopamiz
        user_states.pop(chat_id, None)
        return
    # Bitta waited konkurs yaratamiz — rasmlar bitta qatorda vergul bilan
    try:
        payload = urllib.parse.quote(json.dumps({
            'prizePics': ','.join(urls),
            'prizePicFileIds': ','.join(fids)
        }))
        r = req.get(f'{SHEET_URL}?action=createWaitedKonkurs&key={urllib.parse.quote(API_KEY)}&data={payload}', timeout=15)
        ok = r.json().get('ok')
    except Exception as e:
        logger.error(f'createWaitedKonkurs: {e}')
        ok = False
    # Rejimni yopamiz (bir marta yig'ildi)
    user_states.pop(chat_id, None)
    if ok:
        send_msg(chat_id,
            f"✅ <b>{len(urls)} ta sovrin rasmi qabul qilindi!</b>\n\n"
            f"Admin panelda konkursni to'ldiring 👇",
            keyboard={"inline_keyboard": [[{
                "text": "⚙️ Admin panelni ochish",
                "web_app": {"url": SAYT_URL + "#admin"}
            }]]})
    else:
        send_msg(chat_id, "❌ Konkurs yaratishda xatolik. Qayta urining.")


async def handle_admin_photo(chat_id, file_id, media_group_id, mid=0):
    """Admin rasm yuborsa — chala elon yaratadi.
    Albom (media group) bo'lsa, barcha rasmlar to'planguncha kutadi (BUGUN252: _albom_bolak — qayta boshlanuvchi taymer,
    maks. ALBOM_MAKS; tartib — message_id). MS3.2: guruhning «Rasm · …» mavzusidan kelsa — e'lon o'sha bo'limniki.
    4881: RASM_ELON o'chiq (sukut) — e'lon ochilmaydi, bitta qator javob (albomga bir marta)."""
    if not RASM_ELON:
        if media_group_id:
            hozir = time.time()
            for k in [k for k, t in _RASM_ELON_YOPIQ_ALBOM.items() if hozir - t > 600]:
                _RASM_ELON_YOPIQ_ALBOM.pop(k, None)
            if media_group_id in _RASM_ELON_YOPIQ_ALBOM:
                return
            _RASM_ELON_YOPIQ_ALBOM[media_group_id] = hozir
        await blok(send_msg, chat_id, "Tovar endi Ombordan qo'shiladi")
        return
    if media_group_id:
        _albom_bolak(media_group_id, chat_id, mid, file_id, 'elon')
    else:
        # Bitta rasm — e'lon navbatiga (oldingi albom / rasm tugagach)
        _jarayon_qosh(chat_id, rasm=1, ish=1)
        _elon_navbat.submit(_navbat_ishi, chat_id, _elon_ishi, chat_id, [file_id], rasm_yonalish(chat_id))


def _elon_tayyor_xabar(chat_id, res, cnt, yon=None):
    """Chala e'lon yaratildi / xato — admin javobi. MS3.2: bo'lim mavzusidan — nomi va sayt o'sha bo'limda ochiladi (?p=y_pc)."""
    yuk = ', '.join(f'{n}-rasm' for n in ((res or {}).get('yuklanmadi') or []))
    if not res or not res.get('ok'):
        # BUGUN222: hech bir rasm yuklanmadi — e'lon ochilmadi (bo'sh e'lon qolmaydi)
        send_msg(chat_id, f"❌ {yuk} yuklanmadi — e'lon ochilmadi, qayta yuboring." if yuk
                 else "❌ Elon yaratishda xatolik. Qayta urining.")
        return
    send_msg(chat_id, *_elon_tayyor_matn(res, cnt, yon))


def _elon_tayyor_matn(res, cnt, yon=None):
    """«✅ Yangi elon yaratildi» matni va tugmasi (3214.1: /guruh namuna ham shuni ko'rsatadi)."""
    yuk = ', '.join(f'{n}-rasm' for n in ((res or {}).get('yuklanmadi') or []))
    num = res.get('num', '?')
    bolim = f" · {YON_KANAL[yon][0]}" if yon in YON_KANAL else ''
    return (f"✅ Yangi elon yaratildi: <b>№{num}</b>{bolim}\n"
            f"📸 {cnt} ta rasm saqlandi.\n"
            + (f"⚠️ {yuk} yuklanmadi, qayta yuboring.\n" if yuk else '') +
            f"\nEndi saytdagi admin panelda ma'lumotlarini to'ldiring 👇",
            {"inline_keyboard": [[{
                "text": "🛠 Admin panel / Saytga kirish",
                "web_app": {"url": SAYT_URL + (f'?p=y_{yon}' if yon in YON_KANAL else '')}
            }]]})


# ══════════════════════════════════════════════════════════════════════════
#  BUGUN16 §1 (2026-09-25): INLINE REJIM — «@bot 248», «@bot pixel 10 pro xl»
#
#  Foydalanuvchi: «yuborishdan oldin rasmi chiqib tursin; kod yozmagan paytimda
#  esa barcha e'lonlar chiqib tursin va nomni yozsam ham nomi bilan chiqib
#  kelsin». Tanlanganda — KANALDAGI rich post (build_rich_html, premium=False —
#  kanal_post bilan bir xil matn, rasmlar tartibi bir xil).
#
#  🔴 TUZOQ: inline rich xabarda «Only previously uploaded files may be used» —
#  ImageKit URL ishlamaydi, Telegram file_id kerak. Shu sabab rasm bir marta
#  RASM_YUKLASH_CHAT ga ovozsiz yuboriladi, file_id olinadi, xabar DARROV
#  o'chiriladi. file_id Elonlar jadvalidagi `rasm_file_id` ustuniga ham yoziladi (BUGUN148) — restart / deploydan keyin
#  qayta yuklanmaydi (jadvaldan olinadi). Hali yuklanmagan
#  e'lon ro'yxatda chiqmaydi (cache_time 0), keyingi so'rovda chiqadi — 4703: boshqa ko'rinish yo'q.
#  Yuklash faqat inline so'rov kelganda boshlanadi (BotFather'da yoqilmaguncha jim).
#  Ma'lumot — _ELON_CACHE (G10.3) + jadvaldagi file_id (rasm_file_id).
# ══════════════════════════════════════════════════════════════════════════

INLINE_SAHIFA = 50            # Telegram: bitta javobda ≤ 50 natija
INLINE_KUTISH = 5.0           # rasm yuklanishini kutish (s) — so'ng tayyori chiqadi, qolgani keyingi so'rovda
INLINE_KUTISH_BITTA = 8.0     # 4703: «!#N» (Madina, bitta e'lon) — ko'proq kutiladi; Telegram javobni ~10 s kutadi
INLINE_EKRAN = 6              # 9000: telefonda birinchi ekranga sig'adigan natija — faqat shularning rasmi kutiladi
# BUGUN19 §1 (S130 = b + ovozsiz, 2026-09-26): rasm TEST kanalga yuklanadi (lichka toza qoladi).
# BUGUN148 (2026-10-13, foydalanuvchi: «deploydan keyin qayta jo'natmasin, yozib qo'ysin sheets'da»): file_id Elonlar'ning
# `rasm_file_id` ustuniga yoziladi — JSON {kalit: file_id}. Kalit: rasm URL'i (toza); 2+ rasmli e'londa 1-rasm «suring» belgili —
# kalit `URL#b`. Kalit rasm manzili bilan bog'liq: rasm almashsa eski file_id o'zi tushib qoladi (jadvalga qayta yozilganda).
# 🔴 Ombor botining file_id si bu botda ISHLAMAYDI — ko'chirilmaydi, Store boti o'zi yuklaydi.
RASM_YUKLASH_CHAT = kanal_tanla('rasm_yuklash')
_RASM_ZAXIRA_CHAT = ADMIN_ID  # TEST kanal rad etsa (bot a'zo/admin emas, kanal yo'q) — lichka, ovozsiz (BUGUN16 yo'li)
_RASM_CHAT = {'id': RASM_YUKLASH_CHAT}
_RASM_XATO_KUTISH = 3600      # yuklanmagan rasm 1 soat qayta urinilmaydi
_RASM_FID = {}                # kalit (rasm URL / URL#b) → Telegram file_id
_RASM_EGA = {}                # kalit → e'lon raqami (file_id ni jadvalga yozish uchun)
_URL_FID = {}                 # kanal / albom rasmi (yuklangan manzil) → file_id (BUGUN148 2-urinish)
_fid_saqla_lock = threading.Lock()
_RASM_XATO = {}               # rasm URL → yuklanmagan vaqti
_rasm_navbat = []             # yuklash navbati (URL)
_rasm_kutilmoqda = set()      # navbatda yoki yuklanayotgan URL'lar
_rasm_ishchi = {'bor': False}
_rasm_lock = threading.Lock()


def _inline_norm(s):
    """Qidiruv uchun: kichik harf, bo'shliq/tinish belgisiz («Pixel 10 Pro XL» = «pixel10proxl»)."""
    return re.sub(r'[\W_]+', '', str(s or '').lower())


def inline_nomlari(elon, models):
    """E'lonning qidiriladigan nomlari — o'z nomi va model nomi, uz va ru.
    BUGUN17: nomga brend qo'shilmaydi, shuning uchun «anker nano» ham topilsin — brend + nom alohida."""
    model = (models or {}).get(str(elon.get('specId', '') or ''), {})
    nomlar = [elon_nomi(elon, model, 'uz'), elon_nomi(elon, model, 'ru'),
              model_display_name(model, 'uz'), model_display_name(model, 'ru')]
    brand = model_brand(model)
    if brand and not brendsizmi(brand):
        nomlar += [f'{brand} {n}' for n in nomlar if n and not n.lower().startswith(brand.lower())]
    return nomlar


def _elon_vaqti(elon):
    v = str(elon.get('created', '') or '').strip()
    if not v:
        return 0.0
    try:
        from datetime import datetime
        return datetime.fromisoformat(v.replace('Z', '+00:00')).timestamp()
    except Exception:
        return 0.0


def _num_int(elon):
    try:
        return int(float(elon.get('num', 0) or 0))
    except (ValueError, TypeError):
        return 0


# 9000 (2026-10-25, Owner: «@bot so'z → darrov natija»): «telefon», «zaryad» nomda yo'q — e'lonning TURKUMI nomi ham
# qidiriladi (Turkumlar varag'i: «Zaryadlovchilar», «Kabellar», «Наушники»; turkumsiz — bo'lim nomi TUR_NOMI). Turkum nomida
# yo'q so'zlar — bo'lim bo'yicha, so'z boshi mos kelsa («telefonlar», «чехол»). Nomda bo'lsa ham topiladi («phone» — iPhone).
INLINE_TUR_SOZ = {
    'phone': ('telefon', 'телефон', 'phone', 'smartfon', 'смартфон'),
    'camera': ('kamera', 'камера', 'camera'),
    'accessory': ('aksessuar', 'аксессуар'),
    'case': ('chexol', 'чехол', 'case'),
    'part': ('zapchast', 'запчаст', 'ehtiyot'),
}
# 9000: e'lon → (bo'lim, toza nomlar, toza turkum nomlari) — har harf bosilganda qayta hisoblanmaydi. Jadval qayta yuklansa
# (vaqt, seriyalar, turkumlar, modellar boshqa) — kesh yangidan.
_INLINE_IDX = {'v': None, 'd': {}}


def _inline_turkum(e, models, tur):
    """E'lon turkumining nomlari (uz, ru): model → lineyka → Turkumlar varag'i; topilmasa — bo'lim nomi."""
    model = (models or {}).get(str(e.get('specId', '') or ''), {})
    sk = str((model or {}).get('series', '') or '')
    ser = next((s for s in (_ELON_CACHE.get('series') or []) if str(s.get('key', '')) == sk), None) or {}
    tk = str(ser.get('turkum', '') or '').strip().lower()
    t = next((t for t in (_ELON_CACHE.get('turkumlar') or []) if tk and str(t.get('key', '')).strip().lower() == tk), None)
    nomlar = [t.get('labelUz'), t.get('labelRu')] if t else list(TUR_NOMI.get(tur, ('', '', ''))[1:])
    return [_inline_norm(n) for n in nomlar if n]


def _inline_tur_sozmi(w, tur):
    return any(w.startswith(p) for p in INLINE_TUR_SOZ.get(tur, ()))


def _inline_ind(e, models):
    c = _ELON_CACHE
    v = (c.get('time'), id(c.get('series')), id(c.get('turkumlar')), id(models))
    if _INLINE_IDX['v'] != v:
        _INLINE_IDX['v'], _INLINE_IDX['d'] = v, {}
    k = tuple(str(e.get(x, '') or '') for x in ('num', 'specId', 'nameUz', 'nameRu', 'name'))
    r = _INLINE_IDX['d'].get(k)
    if r is None:
        tur = elon_turi(e, models or {})
        r = (tur, [_inline_norm(n) for n in inline_nomlari(e, models) if n], _inline_turkum(e, models, tur))
        _INLINE_IDX['d'][k] = r
    return r


def inline_topish(query, by_num, models):
    """So'rov bo'yicha FAOL e'lonlar (yangisi birinchi). Sotilgan/o'chirilgan/kutilayotgan — yo'q.
    '' — hammasi; '248' / '#248' / '№248' — shu raqamli e'lon BIRINCHI, keyin nomida shu son borlari
    («15» — №15 va iPhone 15'lar); matn — nomida HAMMA so'zlar bor e'lonlar (harf katta-kichikligi,
    uz/ru, bo'shliq farqsiz). Turkum / bo'lim so'zi («telefon», «zaryad», «kabel», …) — nomda bo'lmasa ham mos (9000)."""
    faol = [e for e in (by_num or {}).values() if isinstance(e, dict) and elon_status(e) == 'active']
    faol.sort(key=lambda e: (_elon_vaqti(e), _num_int(e)), reverse=True)
    q = str(query or '').strip()
    birinchi = []
    m = re.fullmatch(r'[#№]\s*(\d{1,6})|(\d{1,6})', q)
    if m:
        raqam = int(m.group(1) or m.group(2))
        birinchi = [e for e in faol if _num_int(e) == raqam]
        if m.group(1):                  # «#248» — faqat raqam
            return birinchi
    sozlar = [w for w in (_inline_norm(s) for s in q.split()) if w]
    if not sozlar:
        return faol
    natija = list(birinchi)
    for e in faol:
        if any(e is b for b in birinchi):
            continue
        tur, nomlar, turkum = _inline_ind(e, models)
        turdagi = {w for w in sozlar if _inline_tur_sozmi(w, tur) or (len(w) >= 3 and any(w in t for t in turkum))}
        if any(all(w in n or w in turdagi for w in sozlar) for n in nomlar):
            natija.append(e)
    return natija


def _ik_olcham(url, tr):
    """ImageKit rasmiga o'lcham (tr=…) qo'shadi; boshqa manzil o'zgarmaydi. Suv belgisi joyi («#nb=…») avval kesiladi —
    aks holda «?tr=» fragmentdan keyin qolib, Telegram o'lchamsiz asl rasmni olardi (B36)."""
    url = belgi_ajrat(url)[0]
    if 'ik.imagekit.io' in url and 'tr=' not in url:
        return url + ('&' if '?' in url else '?') + 'tr=' + tr
    return url


def _rasm_fid(xabar):
    """Xabardagi eng katta rasmning file_id si."""
    rasmlar = (xabar or {}).get('photo') or []
    return rasmlar[-1].get('file_id') if rasmlar else None


def _rasm_tg(metod, payload):
    """Telegram so'rovi; 429 da kutib BIR marta qayta uradi. Javob (dict)."""
    for urinish in range(2):
        try:
            r = req.post(f'{TG_API}/{metod}', json=payload, timeout=60).json()
        except Exception as ex:
            return {'ok': False, 'description': f'tarmoq: {ex}'}
        kut = ((r.get('parameters') or {}).get('retry_after')) if not r.get('ok') else None
        if kut and urinish == 0:
            time.sleep(min(float(kut), 30))
            continue
        return r
    return r


def _chat_xatosi(r):
    """Javob rasm emas, CHAT sababli rad etilganmi (kanal yo'q, bot a'zo/admin emas)."""
    t = str((r or {}).get('description', '')).lower()
    return (r or {}).get('error_code') in (400, 403) and any(
        s in t for s in ('chat not found', 'not a member', 'not enough rights', 'forbidden',
                         'need administrator', 'have no rights', 'chat_write_forbidden'))


def _fid_manba(kalit):
    """Kalit → yuklanadigan manzil: `URL#b` — «suring» belgili 1-rasm, aks holda oddiy w-1600."""
    if kalit.endswith('#b'):
        return keyingi_belgi(_ik_olcham(kalit[:-2], 'w-1600,q-85'))
    return _ik_olcham(kalit, 'w-1600,q-85')


def inline_kalitlari(elon):
    """E'lonning inline rasm kalitlari (≤10, tartib bilan): 2+ rasmda 1-rasm — belgili (`URL#b`)."""
    rasmlar = images_of(elon)[:10]
    if len(rasmlar) >= 2 and KEYINGI_BELGI:
        rasmlar[0] += '#b'
    return rasmlar


def _fid_h(manba):
    """Jadvaldagi kalit — yuklangan manzilning qisqa izi (manzil uzun: logo + belgi layer'lari; GET so'rovi sig'sin).
    Manzil o'zgarsa (rasm almashdi, logo joyi, belgi) — iz ham o'zgaradi, eski file_id o'z-o'zidan tashlanadi."""
    return hashlib.sha1(manba.encode('utf-8')).hexdigest()[:12]


def kanal_manbalari(elon):
    """Kanal posti rasmlari — Telegram yuklaydigan manzillar (logo; 2+ rasmda 1-si «suring» belgili), ≤10."""
    src = belgi_src(elon)
    return [src.get(u, u) for u in images_of(elon)[:10]]


def albom_manbalari(elon):
    """OLX albomi rasmlari — logo bilan, belgisiz, ≤10."""
    return [belgili(t, j) for t, j in rasm_joylari(elon)][:10]


def _fid_xom(elon):
    """Jadvaldagi `rasm_file_id` — {iz: file_id}."""
    xom = elon.get('rasm_file_id')
    try:
        d = json.loads(xom) if isinstance(xom, str) and xom.strip() else (xom if isinstance(xom, dict) else {})
    except Exception:
        d = {}
    return {k: v for k, v in d.items() if isinstance(v, str) and v} if isinstance(d, dict) else {}


def _fid_jadvaldan(elon):
    """Jadvaldagi `rasm_file_id` dan HOZIRGI rasmlarga (inline, kanal, albom) to'g'ri kelganlarini xotiraga oladi —
    almashgan rasmniki tashlanadi. Qaytaradi: {iz: file_id} — jadvaldagi (tozalangan) holat."""
    d = _fid_xom(elon)
    num = _num_int(elon)
    qolgan = {}
    for k in inline_kalitlari(elon):
        _RASM_EGA[k] = num
        h = _fid_h(_fid_manba(k))
        if h in d:
            qolgan[h] = d[h]
            _RASM_FID.setdefault(k, d[h])
    for m in kanal_manbalari(elon) + albom_manbalari(elon):
        h = _fid_h(m)
        if h in d:
            qolgan[h] = d[h]
            _URL_FID.setdefault(m, d[h])
    return qolgan


def _fid_hozir(elon):
    """Xotiradagi hozirgi rasmlar file_id'si — {iz: file_id}."""
    hozir = {}
    for k in inline_kalitlari(elon):
        if k in _RASM_FID:
            hozir[_fid_h(_fid_manba(k))] = _RASM_FID[k]
    for m in kanal_manbalari(elon) + albom_manbalari(elon):
        if m in _URL_FID:
            hozir[_fid_h(m)] = _URL_FID[m]
    return hozir


def fid_olindi(num, manbalar, fidlar):
    """Kanal / albom yuborilgach Telegram bergan file_id'lar xotiraga. Soni mos kelmasa — olinmaydi. True — yangisi bor."""
    if not manbalar or len(manbalar) != len(fidlar) or not all(fidlar):
        return False
    yangi = False
    for m, f in zip(manbalar, fidlar):
        if _URL_FID.get(m) != f:
            _URL_FID[m] = f
            yangi = True
    return yangi


def _fid_num_saqla(num):
    """E'lon rasmlarining file_id'larini qatoriga (`rasm_file_id`) yozadi — faqat jadvaldagidan farq qilsa."""
    with _fid_saqla_lock:
        with _elon_cache_lock:
            elon = _ELON_CACHE['by_num'].get(str(num))
        if not elon:
            return
        _fid_jadvaldan(elon)
        hozir = _fid_hozir(elon)
        if not hozir or hozir == _fid_xom(elon):
            return
        qiymat = json.dumps(hozir, separators=(',', ':'))
        if _sheets_update({'num': int(num), 'rasm_file_id': qiymat}):
            with _elon_cache_lock:
                elon['rasm_file_id'] = qiymat
        else:
            logger.error(f'rasm_file_id: №{num} jadvalga yozilmadi')


def fid_saqla_fonda(num):
    threading.Thread(target=_fid_num_saqla, args=(num,), daemon=True).start()


def _fid_saqla(kalitlar):
    """Yangi yuklangan inline file_id larni e'lon qatoriga yozadi. Faqat o'zgargan bo'lsa."""
    for num in {_RASM_EGA.get(k) for k in kalitlar} - {None}:
        _fid_num_saqla(num)


def _rasm_yubor(guruh):
    """≤10 rasmni TEST kanalga (RASM_YUKLASH_CHAT) ovozsiz yuboradi, file_id'larni oladi, xabarlarni o'chiradi.
    Kanal chat sababli rad etsa — shu seans oxirigacha lichkaga (_RASM_ZAXIRA_CHAT), ovozsiz."""
    chat = _RASM_CHAT['id']
    if len(guruh) == 1:
        r = _rasm_tg('sendPhoto', {'chat_id': chat, 'photo': _fid_manba(guruh[0]),
                                   'disable_notification': True})
        xabarlar = [r.get('result')] if r.get('ok') else None
    else:
        r = _rasm_tg('sendMediaGroup', {'chat_id': chat, 'disable_notification': True,
                                        'media': [{'type': 'photo', 'media': _fid_manba(u)} for u in guruh]})
        xabarlar = r.get('result') if r.get('ok') else None
    if not xabarlar and chat != _RASM_ZAXIRA_CHAT and _chat_xatosi(r):
        logger.error(f"inline rasm: {chat} rad etdi ({r.get('description')}) — endi lichkaga, ovozsiz")
        _RASM_CHAT['id'] = _RASM_ZAXIRA_CHAT
        return _rasm_yubor(guruh)
    if not xabarlar:
        if len(guruh) > 1:
            for u in guruh:             # bitta buzuq rasm butun albomni yiqitadi — bittalab
                _rasm_yubor([u])
            return
        logger.warning(f"inline rasm yuklanmadi: {guruh[0]} — {r.get('description')}")
        _RASM_XATO[guruh[0]] = time.time()
        return
    for u, x in zip(guruh, xabarlar):
        fid = _rasm_fid(x)
        if fid:
            _RASM_FID[u] = fid
            _RASM_XATO.pop(u, None)
        else:
            _RASM_XATO[u] = time.time()
    ids = [x.get('message_id') for x in xabarlar if isinstance(x, dict) and x.get('message_id')]
    if ids:
        o = _rasm_tg('deleteMessages', {'chat_id': chat, 'message_ids': ids})
        if not o.get('ok'):             # kanalda «Delete messages» huquqi yo'q — rasm qolib ketadi
            logger.warning(f"inline rasm o'chirilmadi ({chat}): {o.get('description')}")


def _rasm_ishchi_ish():
    """Fon ipi: navbatdagi rasmlarni 10 tadan yuklaydi (webhook'ni to'xtatmaydi — T1)."""
    while True:
        with _rasm_lock:
            guruh = _rasm_navbat[:10]
            del _rasm_navbat[:10]
            if not guruh:
                _rasm_ishchi['bor'] = False
                return
        try:
            _rasm_yubor(guruh)
            _fid_saqla(guruh)
        except Exception as ex:
            logger.error(f'inline rasm ishchisi: {ex}')
            for u in guruh:
                if u not in _RASM_FID:
                    _RASM_XATO[u] = time.time()
        finally:
            with _rasm_lock:
                _rasm_kutilmoqda.difference_update(guruh)
        time.sleep(1.0)                 # Telegram cheklovi — bir chatga tez-tez yubormaslik


def rasm_navbatga(urls, ishga=True):
    """file_id'i yo'q rasmlarni navbatning BOSHIGA qo'yadi (hozir so'ralgani birinchi)."""
    hozir = time.time()
    yangi = []
    for u in urls:
        if u in _RASM_FID or u in _rasm_kutilmoqda or u in yangi:
            continue
        if hozir - _RASM_XATO.get(u, 0) < _RASM_XATO_KUTISH:
            continue
        yangi.append(u)
    if not yangi:
        return
    with _rasm_lock:
        yangi = [u for u in yangi if u not in _rasm_kutilmoqda]
        _rasm_kutilmoqda.update(yangi)
        _rasm_navbat[:0] = yangi
        boshlash = ishga and not _rasm_ishchi['bor']
        if boshlash:
            _rasm_ishchi['bor'] = True
    if boshlash:
        threading.Thread(target=_rasm_ishchi_ish, daemon=True).start()


def inline_natija(elon, models):
    """Bitta e'lon — inline natija: KANAL rich posti (kanal_post bilan bir xil matn va tugmalar).
    4703 (Owner #3516): boshqa ko'rinish yo'q — rasmi hali yuklanmagan e'lon None (keyingi so'rovda chiqadi)."""
    num = _num_int(elon)
    model = (models or {}).get(str(elon.get('specId', '') or ''), {})
    rasmlar = images_of(elon)[:10]
    kalitlar = inline_kalitlari(elon)
    _fid_jadvaldan(elon)
    if not rasmlar or not all(k in _RASM_FID for k in kalitlar):
        return None
    nom = elon_nomi(elon, model, 'uz')
    xotira = elon_qavs(elon)   # BUGUN260-7: xotira + xususiyat
    rang = clean_color(elon.get('color') or '')
    sarlavha = nom if toliq_nommi(elon) else nom + (f' ({xotira})' if xotira else '') + (f' {rang}' if rang else '')   # 4805
    narx = str(elon.get('price', '') or '').replace('.0', '')
    cycle = str(elon.get('cycle', '') or '').replace('.0', '')
    cond_uz, _cond_ru, _emoji = holati_matni(elon.get('condition', 'used') or 'used', cycle)
    izoh = ' · '.join(x for x in ((f'{narx}$' if narx else ''), cond_uz, f'№{num}') if x)
    src = {u: f'tg://photo?id=r{i}' for i, u in enumerate(rasmlar)}
    return {
        'type': 'article',
        'id': f'r{num}',
        'title': sarlavha,
        'description': izoh,
        'thumbnail_url': _ik_olcham(rasmlar[0], 'w-200,q-70'),
        'input_message_content': {'rich_message': {
            'html': build_rich_html(elon, models, premium=False, rasm_src=src),
            'media': [{'id': f'r{i}', 'media': {'type': 'photo', 'media': _RASM_FID[k]}}
                      for i, k in enumerate(kalitlar)],
        }},
    }


def elon_cache_hammasi():
    """(by_num nusxasi, models) — xotira hech yuklanmagan bo'lsa bir urinish (60 s da bir)."""
    c = _ELON_CACHE
    if not c['time'] and time.time() - c['last_try'] > 60:
        elon_cache_load()
    with _elon_cache_lock:
        return dict(c['by_num']), c['models']


async def inline_javob(iq):
    """inline_query → answerInlineQuery (sahifa 50 tadan, next_offset bilan)."""
    try:
        by_num, models = await blok(elon_cache_hammasi)
        # 4703: «!#334» — Madina userbot'i (bitta e'lon). Natija boshqalarniki kabi kanal rich posti; «!» — faqat belgi
        sorov = str(iq.get('query', '') or '')
        bitta = sorov.lstrip().startswith('!')
        if bitta:
            sorov = sorov.lstrip()[1:]
        topildi = inline_topish(sorov, by_num, models)
        try:
            boshi = max(0, int(iq.get('offset') or 0))
        except ValueError:
            boshi = 0
        sahifa = topildi[boshi:boshi + INLINE_SAHIFA]
        keyingi = str(boshi + INLINE_SAHIFA) if boshi + INLINE_SAHIFA < len(topildi) else ''

        for e in sahifa:
            _fid_jadvaldan(e)       # jadvaldagi file_id — qayta yuklanmaydi (BUGUN148)
        urls = [k for e in sahifa for k in inline_kalitlari(e)]
        rasm_navbatga(urls)
        # 9000: faqat birinchi ekrandagilar kutiladi (navbatda ular oldinda) — «telefon» 50 ta natijada 500 rasm kutilmaydi
        kut = [k for e in sahifa[:INLINE_EKRAN] for k in inline_kalitlari(e)]
        oxiri = time.monotonic() + (INLINE_KUTISH_BITTA if bitta else INLINE_KUTISH)
        while any(u in _rasm_kutilmoqda for u in kut) and time.monotonic() < oxiri:
            await asyncio.sleep(0.25)

        natijalar = [n for n in (inline_natija(e, models) for e in sahifa) if n]
        r = await blok(req.post, f'{TG_API}/answerInlineQuery', json={
            'inline_query_id': iq.get('id'),
            'results': natijalar,
            'next_offset': keyingi,
            'cache_time': 30 if len(natijalar) == len(sahifa) else 0,   # chala bo'lsa keyingi so'rovda qolgani ham chiqsin
            'is_personal': False,
        }, timeout=15)
        javob = r.json() if hasattr(r, 'json') else {}
        if not javob.get('ok'):
            logger.error(f"inline rich rad etildi: {javob.get('description')}")
    except Exception as ex:
        logger.error(f'inline_javob: {ex}')


# 3227: webhook maxfiy kaliti — env WEBHOOK_SECRET (kodda / logda / md'da yo'q). Bor bo'lsa setWebhook(secret_token=…) va
# har so'rovda X-Telegram-Bot-Api-Secret-Token tekshiriladi: mos emas — 403 (begona so'rov ishlanmaydi). Yo'q — avvalgidek.
WEBHOOK_SECRET = os.environ.get('WEBHOOK_SECRET', '').strip()


def webhook_begona(request):
    """True — kalit sozlangan va so'rov sarlavhasidagi kalit mos emas (qiymati logga yozilmaydi)."""
    if not WEBHOOK_SECRET:
        return False
    kelgan = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
    return not hmac.compare_digest(kelgan.encode(), WEBHOOK_SECRET.encode())


def sozlama_yetishmaydi():
    """4081: xavfsizlik uchun shart env'lar — yo'qlari nomi (qiymat hech qayerga yozilmaydi).
    WEBHOOK_SECRET yo'q — begona odam /webhook ga soxta admin xabari yubora oladi; IK_PRIVATE_KEY yo'q — rasm yuklanmaydi."""
    yoq = []
    if not WEBHOOK_SECRET:
        yoq.append("WEBHOOK_SECRET (webhook himoyasi yo'q)")
    if not IK_PRIVATE_KEY:
        yoq.append('IK_PRIVATE_KEY (rasm yuklash ishlamaydi)')
    return yoq


async def sozlama_ogohlantir():
    """4081: shart env yo'q bo'lsa — log + adminga bitta xabar (faqat nomlar). Hammasi bor — jim."""
    yoq = sozlama_yetishmaydi()
    if not yoq:
        return False
    logger.warning('sozlama yetishmaydi: %s', ', '.join(yoq))
    try:
        await blok(send_msg, ADMIN_ID, '⚠️ Bot sozlamasi yetishmaydi (Render env):\n• ' + '\n• '.join(yoq))
    except Exception as e:
        logger.error(f'sozlama ogohlantirish: {type(e).__name__}')
    return True


def webhook_sozlama(url, allowed_updates):
    """setWebhook so'rovi tanasi (kalit bo'lsa — secret_token bilan)."""
    d = {'url': url, 'allowed_updates': allowed_updates}
    if WEBHOOK_SECRET:
        d['secret_token'] = WEBHOOK_SECRET
    return d


# ══ 3248: Nuqta tech kanali posti → «🛒 Sotuvda» tugmasi (faqat YANGI postlar, faqat admin ✅ dan keyin) ══
# Owner: kanalda model haqida post chiqsa, tagida Store'dagi shu modelga tugma bo'lsin. Avtomatik QO'YILMAYDI — yangilik postlariga
# («Pixel 11 taqdim etildi») tushmasin: bot admin guruhining 📢 Postlar mavzusiga so'raydi, ✅ bosilsa post tagiga URL tugma
# (editMessageReplyMarkup — post MATNI o'zgarmaydi). Model topilmasa — xabar yo'q. Tahrirlangan (edited_channel_post) va eski
# postlarga tegilmaydi. Bot kanalda admin bo'lishi va «Xabarlarni tahrirlash» (can_edit_messages) huquqi bo'lishi shart — /nt_huquq.
NT_SRC = 'nt'                 # Store'da manba belgisi: startapp=m_<model>__src_nt
_NT_ESKI_S = 86400            # bundan eski post (webhook kechikib kelgan) — taklif yo'q
_NT_TAKLIF = {}               # (kanal id, post id) → {'markup': postning o'z tugmalari, 't'} — ✅ da ular saqlanadi
_NT_TAKLIF_MAX = 300
_NT_HUQUQ = {'t': 0.0, 'v': None, 'izoh': ''}
NT_HUQUQ_KORSATMA = ("Nuqta tech kanali → ⚙️ Boshqaruv → Administratorlar → bot (@{bot}) → "
                     "«Xabarlarni tahrirlash» (Edit messages of others / can_edit_messages) ni yoqing.")


def nt_kanalmi(chat):
    """Update'dagi kanal — Nuqta tech (env TECH_KANAL_ID, bo'sh bo'lsa @nuqta_tech)."""
    return _kanal_mos(chat, TECH_KANAL or TECH_SUKUT)


def _nt_sotuvda():
    """({model id: sotuvdagi (faol) e'lonlar soni}, models) — xotiradagi jadvaldan."""
    with _elon_cache_lock:
        items = list(_ELON_CACHE['by_num'].values())
        models = dict(_ELON_CACHE['models'])
    son = {}
    for e in items:
        k = str((e or {}).get('specId', '') or '')
        if k in models and elon_status(e) == 'active':
            son[k] = son.get(k, 0) + 1
    return son, models


def nt_model_top(matn, son=None, models=None):
    """Post matnidagi Store'da sotuvda bor model → (model id, nom, N) yoki None.
    Moslik — 3297 dagi kabi (_model_shakllar, _soz_re): nom brend bilan ham, brendsiz ham («Google Pixel 10 Pro» / «Pixel 10 Pro»),
    so'z chegarasi bilan, katta-kichik harf farqsiz, uz va ru nomi. Uzunroq model nomi ichidagi qisqasi hisoblanmaydi
    («Pixel 10 Pro XL» posti — «Pixel 10 Pro» emas). Bir so'zli nom («Nano») — hisoblanmaydi (tasodifiy so'z bo'lmasin).
    Bir nechta model bo'lsa — matnda birinchi kelgani."""
    if son is None:
        son, models = _nt_sotuvda()
    t = ' '.join(str(matn or '').lower().split())
    if not son or not t:
        return None
    topildi = []
    for k, m in (models or {}).items():
        for s in {s for lang in ('uz', 'ru') for s in _model_shakllar(model_display_name(m, lang))}:
            if len(s.split()) >= 2:
                topildi += [(x.start(), x.end(), k) for x in re.finditer(_soz_re(s), t)]
    qoldi = [a for a in topildi if son.get(a[2]) and not any(
        b[0] <= a[0] and a[1] <= b[1] and b[1] - b[0] > a[1] - a[0] for b in topildi)]
    if not qoldi:
        return None
    k = min(qoldi, key=lambda a: (a[0], a[0] - a[1]))[2]
    return k, model_display_name(models[k], 'uz'), son[k]


def nt_sotuvda_url(model_id):
    """Store Mini App — shu model filtri bilan, manba belgisi src=nt. Telegram startapp: faqat A-Z a-z 0-9 _ - (≤ 64)."""
    k = str(model_id or '')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,40}', k):
        return None
    return f'https://t.me/{BOT_USERNAME}?startapp=m_{k}__src_{NT_SRC}'


def nt_tugma(model_id, nom, n):
    """Kanal posti tagidagi URL tugma (uz + ru)."""
    return {'text': f'🛒 Sotuvda — {nom} ({n} ta) / В продаже ({n} шт.)', 'url': nt_sotuvda_url(model_id)}


def nt_huquq(majbur=False):
    """Bot Nuqta tech kanalida admin va «Xabarlarni tahrirlash» huquqi bormi: True / False / None (tekshirib bo'lmadi).
    Natija 1 soat eslab qolinadi; izoh — _NT_HUQUQ['izoh']."""
    h = _NT_HUQUQ
    if not majbur and h['t'] and time.time() - h['t'] < 3600:
        return h['v']
    bot_id = str(BOT_TOKEN or '').split(':')[0]
    if not bot_id.isdigit():
        h.update(t=0.0, v=None, izoh='BOT_TOKEN yo\'q')
        return None
    try:
        j = req.get(f'{TG_API}/getChatMember', params={'chat_id': TECH_KANAL or TECH_SUKUT, 'user_id': int(bot_id)},
                    timeout=6).json()
    except Exception as e:
        h.update(t=0.0, v=None, izoh=f'tarmoq: {type(e).__name__}')
        return None
    r = (j or {}).get('result') if isinstance(j, dict) and j.get('ok') else None
    if not isinstance(r, dict):
        h.update(t=0.0, v=None, izoh=str((j or {}).get('description', ''))[:120])
        return None
    s = r.get('status')
    v = s == 'creator' or (s == 'administrator' and bool(r.get('can_edit_messages')))
    izoh = ('admin, «Xabarlarni tahrirlash» bor' if v else
            "admin, lekin «Xabarlarni tahrirlash» (can_edit_messages) YO'Q" if s == 'administrator' else f'admin emas ({s})')
    h.update(t=time.time(), v=v, izoh=izoh)
    return v


def nt_huquq_matn(majbur=True):
    """/nt_huquq javobi."""
    v = nt_huquq(majbur)
    kanal = html_escape(TECH_KANAL or TECH_SUKUT)
    if v:
        return f"✅ {kanal}: bot {_NT_HUQUQ['izoh']} — «🛒 Sotuvda» tugmasi qo'shiladi."
    return (f"⚠️ {kanal}: {html_escape(_NT_HUQUQ['izoh'] or 'tekshirib bo‘lmadi')}.\n"
            + html_escape(NT_HUQUQ_KORSATMA.format(bot=BOT_USERNAME)))


def nt_post_keldi(post):
    """Yangi channel_post: Nuqta tech posti bo'lsa va matnida sotuvdagi model topilsa — 📢 Postlar mavzusiga taklif.
    Natija — topilgan model id yoki None (taklif yuborilmadi)."""
    post = post or {}
    chat = post.get('chat') or {}
    cid, pid = chat.get('id'), post.get('message_id')
    if not nt_kanalmi(chat) or not isinstance(cid, int) or not isinstance(pid, int):
        return None
    if post.get('date') and time.time() - float(post['date']) > _NT_ESKI_S:
        return None
    top = nt_model_top(post.get('text') or post.get('caption') or '')
    if not top or not nt_sotuvda_url(top[0]):
        return None
    k, nom, n = top
    ok_data = f'nts:ok:{cid}:{pid}:{k}'
    if len(ok_data.encode()) > 64:
        return None
    _NT_TAKLIF[(cid, pid)] = {'markup': post.get('reply_markup'), 't': time.time()}
    while len(_NT_TAKLIF) > _NT_TAKLIF_MAX:
        _NT_TAKLIF.pop(next(iter(_NT_TAKLIF)))
    havola = f"https://t.me/{chat['username']}/{pid}" if chat.get('username') else ''
    matn = (f"📰 Nuqta tech posti: <b>{html_escape(nom)}</b> — tagiga \"🛒 Sotuvda ({n} ta)\" tugmasini qo'shaymi?"
            + (f'\n<a href="{havola}">Postni ochish</a>' if havola else ''))
    if nt_huquq() is False:
        matn += '\n\n⚠️ ' + html_escape(f"Botda bu kanalda tahrirlash huquqi yo'q — ✅ ishlamaydi. "
                                        + NT_HUQUQ_KORSATMA.format(bot=BOT_USERNAME))
    send_msg(admin_joy('post'), matn, {'inline_keyboard': [[
        {'text': "✅ Qo'sh", 'callback_data': ok_data}, {'text': '✖ Kerak emas', 'callback_data': f'nts:no:{cid}:{pid}'}]]})
    return k


def nt_tugma_bosildi(admin_chat, xabar_id, data):
    """📢 Postlar mavzusidagi «✅ Qo'sh» / «✖ Kerak emas». ✅ — kanal postiga «🛒 Sotuvda» (N — HOZIRGI soni)."""
    p = str(data).split(':')
    if len(p) < 4 or p[1] not in ('ok', 'no') or not re.fullmatch(r'-100\d{5,15}', p[2]) or not p[3].isdigit():
        return
    cid, pid = int(p[2]), int(p[3])
    holat = lambda t: req.post(f'{TG_API}/editMessageReplyMarkup', json={
        'chat_id': admin_chat, 'message_id': xabar_id,
        'reply_markup': {'inline_keyboard': [[{'text': t, 'callback_data': 'nts:-'}]]}}, timeout=10)
    try:
        if p[1] == 'no':
            _NT_TAKLIF.pop((cid, pid), None)
            holat("✖ Qo'shilmadi")
            return
        if len(p) != 5 or not nt_sotuvda_url(p[4]):
            return
        son, models = _nt_sotuvda()
        k = p[4]
        if not son.get(k):
            send_msg(admin_joy('post'), "ℹ️ Bu model endi sotuvda yo'q — tugma qo'shilmadi.")
            holat("ℹ️ Sotuvda yo'q — qo'shilmadi")
            return
        eski = (_NT_TAKLIF.get((cid, pid)) or {}).get('markup') or {}
        qatorlar = [q for q in (eski.get('inline_keyboard') or []) if isinstance(q, list)
                    and not any(str((t or {}).get('url', '')).endswith(f'__src_{NT_SRC}') for t in q)]
        qatorlar.append([nt_tugma(k, model_display_name(models[k], 'uz'), son[k])])
        try:
            j = req.post(f'{TG_API}/editMessageReplyMarkup', json={
                'chat_id': cid, 'message_id': pid, 'reply_markup': {'inline_keyboard': qatorlar}}, timeout=10).json()
        except Exception as e:
            j = {'ok': False, 'description': f'tarmoq: {type(e).__name__}'}
        if (j or {}).get('ok') or 'not modified' in str((j or {}).get('description', '')):
            _NT_TAKLIF.pop((cid, pid), None)
            holat(f"✅ Qo'shildi ({son[k]} ta)")
            return
        desc = str((j or {}).get('description', ''))
        huquqsiz = any(s in desc.lower() for s in ('not enough rights', 'have no rights', 'need administrator',
                                                    "can't be edited", 'message_author_required', 'chat_admin_required'))
        if huquqsiz:
            _NT_HUQUQ.update(t=time.time(), v=False, izoh="«Xabarlarni tahrirlash» huquqi yo'q")
        send_msg(admin_joy('post'), f"❌ Tugma qo'shilmadi: <code>{html_escape(desc[:150])}</code>"
                 + ('\n' + html_escape(NT_HUQUQ_KORSATMA.format(bot=BOT_USERNAME)) if huquqsiz else ''))
    except Exception as e:
        logger.error(f'nt tugma: {type(e).__name__}')


async def webhook(request):
    """🔴 QOIDALAR T1: Telegram'ga DARROV 200 qaytariladi.

    Butun ish fonda (`asyncio.create_task`) bajariladi. Ilgari ish tugamaguncha
    javob berilmasdi: Sheets sekin bo'lsa Telegram javobni kutmay xabarni qayta
    yuborardi va ish ikki marta bajarilardi.
    """
    if webhook_begona(request):
        logger.warning('webhook: maxfiy kalit mos emas — 403')
        return web.Response(status=403)
    try:
        data = await request.json()
    except Exception as e:
        logger.error(f'webhook json: {e}')
        return web.json_response({'ok': True})
    if not isinstance(data, dict) or not _update_yangimi(data.get('update_id')):
        return web.json_response({'ok': True})   # Telegram qayta yuborgan update — bir marta ishlanadi (T2)
    asyncio.create_task(handle_update(data))
    return web.json_response({'ok': True})


# ═══ 3428 (Owner 2026-11-11): TashkentComp ochiq guruhiga e'lonlarni bot tarqatadi (kuniga ~5 ta, hafta davomida) ═══
# Saytda e'longa «🏷 TashComp'ga» belgisi (jadval `tashco` ustuni — TashkentComp bo'limi kaliti). 4815 (Owner 2026-11-28):
# TashComp'ga kanal postining o'zi forward qilinadi (rasm, bezak, tugmalar bilan); kanalda posti yo'q e'lon — kanal postini
# yasaydigan o'sha funksiya (kanal_rich) bilan, kanalga yuborgandek. Alohida TashComp shabloni yo'q. Bir e'lon — haftada ko'pi bilan
# bir marta, sotilgani — hech qachon. Boshqaruv — Owner lichkasida /tashco matn buyruqlari (4242: panellar yo'q; klon
# forum-guruh — faqat sinov uchun). Holat — Apps Script «Script Properties» (TASHCO_HOLAT, action tashcoHolat).
# 🔴 Klon guruh id'si logga / xabarga yozilmaydi (faqat holat ichida). Avtomat yoqilishi uchun avval 1 ta jonli e'lon
#    yuboriladi va Owner «👀 Ko'rdim» bosadi.
TASHCO_NISHON = (os.environ.get('TASHCO_NISHON', '') or '@TashkentComp').strip()
TASHCO_BOLIMLAR = [   # (kalit, qisqa nom, mavzu nomi, TashkentComp mavzu id'si)
    ('jihoz', 'Jihozlar', 'Комплектующие / Jihozlar', 902519),
    ('periferiya', 'Periferiya', 'Периферия / Periferiya', 1694249),
    ('telefon', 'Telefonlar', 'Телефоны / Telefon', 908147),
    ('foto', 'Foto/Video', 'Фото/Видео техника', 2875873),
    ('aksessuar', 'Aksessuarlar', 'Аксессуары / Aksessuarlar', 917420),
    ('noutbuk', 'Noutbuklar', 'Ноутбуки / Noutbuklar', 917422),
    ('monitor', 'Monitorlar', 'Мониторы / Monitorlar', 996908),
]
TASHCO_NOM = {k: n for k, n, _, _ in TASHCO_BOLIMLAR}
TASHCO_THREAD = {k: t for k, _, _, t in TASHCO_BOLIMLAR}
TASHCO_HAFTA = 7 * 86400        # bir e'lon — haftada ko'pi bilan bir marta
TASHCO_AYLANMA_MAX = 20         # #4250: aylanmada kuniga ko'pi
TASHCO_AYLANMA_ROYXAT = 200
TASHCO_ORALIQ = 15 * 60         # ikki jonli yuborish orasi kamida (Owner 2026-12-23 #4072: har 15 daqiqada)
# 5707: kanal posti forward qilinsa (albom / kollaj) TashComp'da rasm(lar) bo'lib, richtext va tugmalarsiz ketardi (4815 dan).
# Endi kanal postining o'zi rich (richtext + tugmalar) — Owner 2026-12-23 #4048: TashComp'ga KANAL POSTI forward qilinadi;
# kanalda yo'q bo'lsa — NUSXA guruhdagi post. O'chirish — TASHCO_KANAL_FORWARD=0.
TASHCO_KANAL_FORWARD = os.environ.get('TASHCO_KANAL_FORWARD', '').strip() != '0'
TASHCO_YON = {'foto': 'camera', 'telefon': 'mobile', 'aksessuar': 'mobile'}   # bo'lim → kanal yo'nalishi (boshqasi — pc)
# 3428 (Owner 2026-11-11 23:10): bot TashkentComp'ga qo'shilmaydi — e'lonni Jasur (foydalanuvchi akkaunti) yuboradi.
#   Bot — «miya»: navbatdan bitta ISH qo'yadi (h['ish']); Jasur kompyuterdagi skript (BOSHQARUV/claude_userbot/tashco.mjs)
#   /tashco/jasur dan oladi, yuboradi, natijani qaytaradi. Kuniga ko'pi bilan 5 ta (spam xavfi).
#   3465: Jasur so'rab turmaydi — bitta ochiq ulanishda ('kut') kutadi, ish qo'yilishi bilan bot uni uyg'otadi.
TASHCO_KUN_MAX = 60               # Owner #4072 (avval 5)
TASHCO_ISH_KUT = 60 * 60          # Jasur 1 soatda olmasa — ish bekor (kompyuter o'chiq)
TASHCO_ISH_BERILDI = 2 * 3600     # oldi-yu natija qaytarmadi — yuborilgan deb hisoblanadi (qayta yubormaslik — spam emas)
# 5476 (Owner 2026-12-12): Jasur «🏷 TashComp'ga» belgili e'lonlarni Telegram REJALASHTIRILGAN xabar (schedule_date) qilib oldindan
#   qo'yadi — kompyuter o'chiq bo'lsa ham chiqadi. Necha kun oldinga — holatda 'rk' (sukut 2, ko'pi 3, 0 — o'chiq; /tashco reja+ / reja-).
TASHCO_REJA_KUN = 2
TASHCO_REJA_MAX = 3
TASHCO_REJA_KECH = 10 * 60        # eng yaqin reja vaqti — hozirdan kamida 10 daqiqa keyin
_TC_MONITOR = ('monitor', 'монитор')
_TC_NOUT = ('noutbuk', 'laptop', 'ноутбук', 'macbook', 'notebook', 'thinkpad', 'chromebook')
_TC_PERIF = ('keyboard', 'mouse', 'mousepad', 'headphones', 'hub')
_TC_JOY = {'h': None, 'yuklandi': False, 'iflos': False, 'oxirgi_urinish': 0.0, 'izoh': ''}
_tc_qulf = threading.RLock()


def tashco_link(mid):
    u = TASHCO_NISHON.lstrip('@')
    return f'https://t.me/{u}/{int(mid)}' if TASHCO_NISHON.startswith('@') and mid else ''


def _tc_sukut():
    return {'yoq': False, 'korildi': False, 'pauza': False, 'kun': 5, 'bosh': 9, 'oxir': 21,
            'b': {k: {'on': 1, 'n': 0} for k in TASHCO_NOM},
            'log': {}, 'oxirgi': [], 'klon': {}, 'kunlik': {}, 'sinov': {}, 'ish': {}, 'w': {},
            'rk': TASHCO_REJA_KUN, 'reja': {}, 'tg': {},
            'kn': [], 'tn': [], 'kt': 0, 'kw': [],   # 4909: Sardor sayti navbati (kanal / TashComp)
            'ay': {'n': 0, 'r': [], 'b': 0, 'd': '', 's': 0}}   # #4250: aylanma — _tc_aylanma_tick


def _tc_tozala(h):
    """Jadvaldan kelgan holat → to'liq, chegaralangan (noto'g'ri qiymat — sukut)."""
    s = _tc_sukut()
    if not isinstance(h, dict):
        return s
    for k in ('yoq', 'korildi', 'pauza'):
        s[k] = bool(h.get(k))
    for k, a, b in (('kun', 1, TASHCO_KUN_MAX), ('bosh', 0, 23), ('oxir', 1, 24), ('rk', 0, TASHCO_REJA_MAX)):
        try:
            s[k] = min(b, max(a, int(h.get(k, s[k]))))
        except (TypeError, ValueError):
            pass
    if s['oxir'] <= s['bosh']:
        s['bosh'], s['oxir'] = 9, 21
    for k, v in (h.get('b') or {}).items() if isinstance(h.get('b'), dict) else []:
        if k in s['b'] and isinstance(v, dict):
            s['b'][k] = {'on': 1 if v.get('on', 1) else 0, 'n': min(TASHCO_KUN_MAX, max(0, int(v.get('n') or 0)))}
    if isinstance(h.get('log'), dict):
        s['log'] = {str(k): float(v) for k, v in h['log'].items() if str(k).isdigit() and isinstance(v, (int, float))}
    if isinstance(h.get('oxirgi'), list):
        s['oxirgi'] = [x for x in h['oxirgi'] if isinstance(x, list) and len(x) == 5][-10:]
    for k in ('klon', 'kunlik', 'sinov', 'ish', 'w', 'aks'):   # 6209: aks — aksessuar guruhi
        if isinstance(h.get(k), dict):
            s[k] = h[k]
    if isinstance(h.get('tg'), dict):   # 4869: TashComp guruhlari {vakil: [num, ...]} — bitta post
        s['tg'] = {str(v): [str(n) for n in ns if str(n).isdigit()][:TC_GURUH_MAX] for v, ns in h['tg'].items()
                   if str(v).isdigit() and isinstance(ns, list) and len(ns) > 1}
    if isinstance(h.get('reja'), dict):   # 5476: {num: {t, k, h: 'b'|'ok', bt, mid}}
        s['reja'] = {str(n): r for n, r in h['reja'].items()
                     if str(n).isdigit() and isinstance(r, dict) and isinstance(r.get('t'), (int, float)) and r.get('k') in TASHCO_NOM}
    s['kn'], s['tn'] = _sn_tozala(h.get('kn')), _sn_tozala(h.get('tn'))   # 4909
    s['kt'] = 1 if h.get('kt') else 0
    ay = h.get('ay')
    if isinstance(ay, dict):
        try:
            s['ay'] = {'n': min(TASHCO_AYLANMA_MAX, max(0, int(ay.get('n') or 0))), 'b': int(ay.get('b') or 0),
                       'r': list(dict.fromkeys(str(n) for n in ay.get('r') or [] if str(n).isdigit()))[:TASHCO_AYLANMA_ROYXAT],
                       'd': str(ay.get('d') or '')[:10], 's': max(0, int(ay.get('s') or 0))}
        except (TypeError, ValueError):
            pass
    kw = h.get('kw')
    if isinstance(kw, list) and len(kw) == 2 and isinstance(kw[1], (int, float)):
        s['kw'] = [str(kw[0])[:12], int(kw[1])]
    return s


def tashco_yukla():
    """Holat jadvaldan (bir marta). True — tayyor. Jadval o'qilmasa — False (saqlash ham yo'q: eskisini bosib ketmasin)."""
    if _TC_JOY['yuklandi']:
        return True
    _TC_JOY['oxirgi_urinish'] = time.time()
    j = _kk_sheet('tashcoHolat', timeout=20)
    if not (j and j.get('ok')):
        logger.error("tashco: holat jadvaldan o'qilmadi (tarmoq yoki Apps Script eski)")
        return False
    try:
        h = json.loads(j.get('j') or '{}')
    except ValueError:
        h = {}
    with _tc_qulf:
        _TC_JOY['h'] = _tc_tozala(h)
        _TC_JOY['yuklandi'] = True
        _TC_JOY['reja_kerak'] = True   # 5476: bot qayta ishga tushdi — Jasur rejani bir tekshirsin
    logger.info(f"tashco: holat yuklandi ({'yoqiq' if _TC_JOY['h']['yoq'] else 'oʻchiq'}, "
                f"{'klon bor' if _TC_JOY['h']['klon'].get('id') else 'klon yoʻq'})")
    return True


def tashco_saqla():
    """Holat → jadval. Ishlamasa — `iflos` (sikl qayta urinadi)."""
    with _tc_qulf:
        if not _TC_JOY['yuklandi']:
            return False
        h = _TC_JOY['h']
        chegara = time.time() - 8 * 86400
        h['log'] = {k: v for k, v in h['log'].items() if v >= chegara}
        h['oxirgi'] = h['oxirgi'][-10:]
        matn = json.dumps(h, ensure_ascii=False, separators=(',', ':'))
    j = _kk_sheet('tashcoHolat', timeout=20, yoz=1, j=matn)
    ok = bool(j and j.get('ok'))
    _TC_JOY['iflos'] = not ok
    if not ok:
        logger.error('tashco: holat jadvalga saqlanmadi — keyinroq qayta')
    return ok


async def tashco_tiklash():
    try:
        if await blok(tashco_yukla):
            _fonda(sardor_navbat_ishla)   # 4909: uzilgan navbat davom etadi
            await blok(tashco_eski_panel_ochir)   # 4242: eski panel xabarlari
    except Exception as e:
        logger.error(f'tashco_tiklash: {type(e).__name__}')


def tashco_klon_id():
    h = _TC_JOY['h'] or {}
    try:
        return int((h.get('klon') or {}).get('id') or 0)
    except (TypeError, ValueError):
        return 0


def tashco_guruhmi(chat):
    """Xabar TashkentComp'danmi (username yoki id) — u yerda bot hech narsaga javob bermaydi."""
    chat = chat or {}
    u = str(chat.get('username') or '').lower()
    return bool(u) and TASHCO_NISHON.startswith('@') and u == TASHCO_NISHON[1:].lower() or \
        str(chat.get('id')) == TASHCO_NISHON


def tashco_avto(elon, models):
    """E'lon turidan TashkentComp bo'limi (saytda «🤖 Avto»). Admin saytda boshqasini tanlay oladi."""
    elon = elon or {}
    model = models.get(str(elon.get('specId', '') or ''), {}) if isinstance(models, dict) else {}
    matn = ' '.join(str(v or '') for v in (elon.get('nameUz'), elon.get('nameRu'), elon.get('name'),
                                           (model or {}).get('name'))).lower()
    tur = elon_turi(elon, models)
    if any(s in matn for s in _TC_MONITOR) and tur != 'case':
        return 'monitor'
    yon = elon_yonalishlar(elon, models)
    if tur == 'camera':
        return 'foto'
    if tur == 'case':
        return 'aksessuar'
    if tur == 'accessory':
        k = aks_kalit(elon, models)
        if k == 'laptop':
            return 'noutbuk'
        if k in _TC_PERIF:
            return 'periferiya'
        if k == 'storage':
            return 'jihoz'
        if k == 'camera-acc':
            return 'foto'
        return 'aksessuar'
    if tur == 'part':
        return 'jihoz' if 'pc' in yon else 'aksessuar'
    if 'camera' in yon:
        return 'foto'
    if 'pc' in yon and 'mobile' not in yon:
        return 'noutbuk' if any(s in matn for s in _TC_NOUT) else 'jihoz'
    return 'telefon'


def tashco_bolim(elon):
    v = str((elon or {}).get('tashco', '') or '').strip().lower()
    return v if v in TASHCO_NOM else ''


def _tc_post_tanla(elon, kalit):
    """Asosiy kanaldagi post (kanal, mid) — bo'limga mos yo'nalishdagisi, bo'lmasa birinchisi. Test rejimda — None."""
    if not MAIN_KANALLAR:
        return None
    postlar = kanal_postlar(elon)
    if not postlar:
        return None
    kerak = TASHCO_YON.get(kalit, 'pc')
    for y, ch, mid in postlar:
        if y == kerak:
            return ch, mid
    return postlar[0][1], postlar[0][2]


def tashco_yubor(num, klonga=False, kalit=None):
    """Bitta e'lon: kanal posti forward, yo'q bo'lsa — kanal posti yasovchisi bilan. (mid, 'f'|'b', kalit, xato).
    klonga=True — faqat klon guruhga (sinov). kalit — bo'lim (3826: saytdan berilgan)."""
    elon, models = elon_cache_get(str(num))
    if not elon:
        return None, '', '', "e'lon topilmadi"
    if elon_status(elon) != 'active':
        return None, '', '', "e'lon faol emas (sotilgan / kutilmoqda)"
    kalit = kalit if kalit in TASHCO_NOM else (tashco_bolim(elon) or tashco_avto(elon, models))
    h = _TC_JOY['h'] or _tc_sukut()
    if klonga:
        chat = tashco_klon_id()
        thread = int(((h.get('klon') or {}).get('m') or {}).get(kalit) or 0)
        if not chat or not thread:
            return None, '', kalit, 'klon guruh sozlanmagan (/tashco)'
    else:
        chat, thread = TASHCO_NISHON, TASHCO_THREAD[kalit]
    mid, usul, xato = _tc_post_yubor(chat, thread, elon, models, kalit)
    return (mid, usul, kalit, '') if mid else (None, '', kalit, xato)


def _tc_rich(chat, thread, elon, models, kalit):
    """Kanal posti yasovchisi (kanal_rich) bilan — kanalga yuborgandek (rasm, rich matn, tugmalar). (mid, xato).
    chat oddiy (Joy emas) va mavzu aniq: _TgReq mavzusiz (General'ga) qayta yubormaydi."""
    yon = post_yonalish(elon, models, TASHCO_YON.get(kalit, 'pc'))
    elon, models = _karta_ustiga(elon, models, 'tc')   # 4909
    html, media, _ = kanal_rich(elon, models, yonalish=yon, joy='tc')

    def yub(h, md):
        rich = {'html': h}
        if md:
            rich['media'] = md
        try:
            j = {'chat_id': chat, 'rich_message': rich}
            if thread:   # 3826: test kanal — mavzusiz
                j['message_thread_id'] = thread
            return req.post(f'{TG_API}/sendRichMessage', json=j, timeout=30).json()
        except Exception as ex:
            return {'ok': False, 'description': f'tarmoq: {type(ex).__name__}'}
    j = yub(html, media)
    if not j.get('ok') and media:
        j = yub(build_rich_html(elon, models, premium=False, belgi=True, yonalish=yon, joy='tc'), None)
    if j.get('ok'):
        return (j.get('result') or {}).get('message_id'), ''
    return None, str(j.get('description') or 'xato')[:200]


def _tc_post_yubor(chat, thread, elon, models, kalit):
    """4815: kanal posti bor — forward; yo'q — _tc_rich (kanal posti yasovchisi). (mid, 'f'|'b', xato).
    Sukut — kanal posti (Owner 2026-12-23 #4048); TASHCO_KANAL_FORWARD=0 — har doim _tc_rich."""
    post = _tc_post_tanla(elon, kalit) if TASHCO_KANAL_FORWARD else None
    if not post:
        mid, xato = _tc_rich(chat, thread, elon, models, kalit)
        return mid, 'b', xato
    j = {'chat_id': chat, 'from_chat_id': post[0], 'message_id': post[1]}
    if thread:
        j['message_thread_id'] = thread
    r = _tg_j('forwardMessage', j)
    if r.get('ok'):
        return (r.get('result') or {}).get('message_id'), 'f', ''
    logger.warning(f"tashco №{elon.get('num')}: forward bo'lmadi ({str(r.get('description') or '')[:120]}) — kanal_rich bilan")
    mid, xato = _tc_rich(chat, thread, elon, models, kalit)
    return mid, 'b', xato


def tashco_test_yubor(num, kalit):
    """3826: klon guruh sozlanmagan / mavzusi yo'q va saytda «🧪 TEST kanal» yoqiq — TashComp posti test kanalga.
    Haqiqiy TashComp guruhiga hech qachon emas. (mid, xato)."""
    elon, models = elon_cache_get(str(num))
    if not elon or elon_status(elon) != 'active':
        return None, "e'lon topilmadi / faol emas"
    mid, _u, xato = _tc_post_yubor(kanal_tanla('sinov'), None, elon, models, kalit)
    return mid, xato

def _tc_klonga_nusxa(kalit, mid):
    """Jonli yuborilgan xabar — klon guruhning o'sha mavzusiga (Owner ko'rib tursin). Bo'lmasa — jim."""
    h = _TC_JOY['h'] or {}
    chat = tashco_klon_id()
    thread = int(((h.get('klon') or {}).get('m') or {}).get(kalit) or 0)
    if chat and thread and mid:
        _tg_j('forwardMessage', {'chat_id': chat, 'message_thread_id': thread, 'from_chat_id': TASHCO_NISHON,
                                 'message_id': int(mid), 'disable_notification': True})


def _tc_bugun(h):
    """Bugungi hisob (Toshkent sanasi) — yangi kun bo'lsa nolga."""
    from datetime import datetime, timezone, timedelta
    sana = datetime.now(timezone(timedelta(hours=5))).strftime('%Y-%m-%d')
    if (h.get('kunlik') or {}).get('sana') != sana:
        h['kunlik'] = {'sana': sana, 's': 0, 'b': {}}
    return h['kunlik']


def _tc_soniya():
    """Toshkent yarim tunidan beri soniya."""
    from datetime import datetime, timezone, timedelta
    t = datetime.now(timezone(timedelta(hours=5)))
    return t.hour * 3600 + t.minute * 60 + t.second


def _tc_slotlar(h):
    span = (h['oxir'] - h['bosh']) * 3600
    return [h['bosh'] * 3600 + (i + 0.5) * span / h['kun'] for i in range(h['kun'])]


# 4869 (Owner #3401): saytda belgilangan bir nechta e'lon — TashComp'da BITTA post (guruh). Holatda h['tg'] = {vakil: [num, ...]};
#   Jasur navbatida guruhdan faqat birinchi tirik a'zo (vakil) turadi, posti — guruh posti, yuborilgach hamma a'zo «yuborildi».
#   Aksessuar bo'limi guruhlanmaydi.
TC_GURUH_MAX = 10


def _tc_tg_tirik(h, by_num=None):
    """{guruh kaliti: [tirik a'zolar]} — faol, TashComp belgili (aksessuar emas); 2 tadan kami — guruh emas."""
    if by_num is None:
        with _elon_cache_lock:
            by_num = dict(_ELON_CACHE['by_num'])
    out = {}
    for v, ns in (h.get('tg') or {}).items():
        tirik = [n for n in ns if (lambda e: e is not None and elon_status(e) == 'active'
                                   and tashco_bolim(e) not in ('', 'aksessuar'))(by_num.get(str(n)))]
        if len(tirik) > 1:
            out[v] = tirik
    return out


def _tc_tg_azolar(h, num, by_num=None):
    """num guruhda bo'lsa — guruhning tirik a'zolari (num ham ichida), aks holda []."""
    num = str(num)
    for v, ns in (h.get('tg') or {}).items():
        if num in ns:
            return _tc_tg_tirik({'tg': {v: ns}}, by_num).get(v, [])
    return []


def _tc_tg_log(h, num, ts):
    """Vakil yuborildi — guruhning qolgan a'zolariga ham shu vaqt (haftalik chegara)."""
    for n in _tc_tg_azolar(h, num):
        if n != str(num):
            h['log'][n] = int(ts)


def _tc_tg_qoy(h, nums):
    """Yangi guruh: nums boshqa guruhlardan olinadi, 2 tadan kam qolgani o'chadi. Vakil — birinchisi."""
    nums = [str(n) for n in nums][:TC_GURUH_MAX]
    tg = {v: [n for n in ns if n not in nums] for v, ns in (h.get('tg') or {}).items()}
    tg = {v: ns for v, ns in tg.items() if len(ns) > 1}
    if len(nums) > 1:
        tg[nums[0]] = nums
    h['tg'] = tg


def _tc_guruh_post(chat, thread, nums, kalit):
    """Bir nechta e'lon — mavzuga BITTA post (rang guruhi yasovchisi, har qatorda o'z nomi / narxi / havolasi). (mid, xato)."""
    azolar, models = [], {}
    for n in nums:
        e, m = elon_cache_get(str(n))
        if e and elon_status(e) == 'active':
            azolar.append(e)
            models = m or models
    if not azolar:
        return None, "e'lonlar faol emas"
    try:
        html = guruh_post_qur({'nomUz': TASHCO_NOM.get(kalit, '')}, azolar, models, {}, rang_rasm=False, aralash=True,
                              joy='tc')
    except Exception as ex:
        return None, f'post yasalmadi: {type(ex).__name__}'
    j = {'chat_id': chat, 'rich_message': {'html': html}}
    if thread:
        j['message_thread_id'] = thread
    try:
        r = req.post(f'{TG_API}/sendRichMessage', json=j, timeout=30).json()
    except Exception as ex:
        return None, f'tarmoq: {type(ex).__name__}'
    if r.get('ok'):
        return (r.get('result') or {}).get('message_id'), ''
    return None, str(r.get('description') or 'xato')[:200]


def tashco_navbat(h, by_num=None):
    """{kalit: [(oxirgi_vaqt, -num, num)]} — hozir yuborsa bo'ladiganlar (faol, haftalik chegara o'tgan), tartibda."""
    if by_num is None:
        by_num, _ = elon_cache_hammasi()
    hozir = time.time()
    out = {k: [] for k in TASHCO_NOM}
    tg_ichi = {n for v in _tc_tg_tirik(h, by_num).values() for n in v[1:]}   # 4869: guruh — vakili bilan bitta post
    for num, e in by_num.items():
        k = tashco_bolim(e)
        if not k or not str(num).isdigit() or elon_status(e) != 'active' or str(num) in (h.get('reja') or {}) \
                or str(num) in tg_ichi:
            continue
        ts = float(h['log'].get(str(num), 0) or 0)
        if hozir - ts < TASHCO_HAFTA:
            continue
        out[k].append((ts, -int(num), str(num)))
    for v in out.values():
        v.sort()
    return out


def tashco_tanla(h, navbat=None):
    """Keyingi yuboriladigan (num, kalit) yoki None — yoqilgan, kunlik chegarasi to'lmagan bo'limlardan,
    bugun eng kam yuborilgani; ichida — hech yuborilmagani, keyin eng eskisi."""
    navbat = navbat if navbat is not None else tashco_navbat(h)
    kb = _tc_bugun(h)['b']
    eng = None
    for k in TASHCO_NOM:
        s = h['b'][k]
        if not s['on'] or not navbat.get(k) or (s['n'] and kb.get(k, 0) >= s['n']):
            continue
        kalit = (kb.get(k, 0), navbat[k][0][0], navbat[k][0][1])
        if eng is None or kalit < eng[0]:
            eng = (kalit, navbat[k][0][2], k)
    return (eng[1], eng[2]) if eng else None


def _tc_qayd(h, num, kalit, mid, usul):
    hozir = time.time()
    h['log'][str(num)] = int(hozir)
    h['oxirgi'] = (h['oxirgi'] + [[int(hozir), int(num), kalit, int(mid), usul]])[-10:]
    kb = _tc_bugun(h)
    kb['s'] = kb.get('s', 0) + 1
    kb['b'][kalit] = kb['b'].get(kalit, 0) + 1


def tashco_jasur_kalit():
    """Jasur skripti kaliti — bot tokenidan (Render'ga yangi o'zgaruvchi kerak emas; token o'zi chiqmaydi)."""
    return hmac.new(BOT_TOKEN.encode(), b'tashco-jasur', hashlib.sha256).hexdigest()[:32] if BOT_TOKEN else ''


def _tc_ish_qoy(h, num, kalit, sabab):
    h['ish'] = {'num': int(num), 'k': kalit, 'ts': int(time.time()), 'sabab': sabab, 'holat': 'kut'}


def _tc_ish_eskir(h):
    """Jasur olmagan (1 soat) / olib natija bermagan (2 soat) ish — bekor. True — holat o'zgardi."""
    ish = h.get('ish') or {}
    if not ish.get('num'):
        return False
    hozir = time.time()
    if ish.get('holat') == 'berildi':
        if hozir - float(ish.get('bt') or ish.get('ts') or 0) < TASHCO_ISH_BERILDI:
            return False
        h['log'][str(ish['num'])] = int(hozir)   # yuborilgan bo'lishi mumkin — bir hafta qayta yuborilmaydi
        _TC_JOY['izoh'] = f"⚠️ №{ish['num']}: Jasur natija qaytarmadi — TashkentComp'da bormi, tekshiring"
        _sn_tc_xato(h, ish, "natija kelmadi — TashComp'da bormi, tekshiring")   # 4909
    elif hozir - float(ish.get('ts') or 0) < TASHCO_ISH_KUT:
        return False
    else:
        _TC_JOY['izoh'] = f"⚠️ №{ish['num']}: Jasur 1 soatda olmadi — kompyuter yoqiqmi?"
        if ish.get('sabab') == 'sardor':
            h['tn'].insert(0, {'n': ish.get('n') or [int(ish['num'])]})   # 4909: yuborilmagan — navbat boshiga qaytadi
        elif ish.get('sabab') == 'aylanma':   # #4250: kompyuter o'chiq edi — shu e'lon boshga qaytadi
            ay = h['ay']
            ay['r'] = [str(ish['num'])] + [n for n in ay['r'] if n != str(ish['num'])]
            ay['s'] = max(0, ay['s'] - 1)
    h['ish'] = {}
    return True


def _tc_kun0(ts):
    """5476: ts kunining Toshkent yarim tuni (epoch)."""
    return int((ts + 5 * 3600) // 86400 * 86400 - 5 * 3600)


def _tc_reja_bugun(h, hozir=None):
    """5476: bugun (Toshkent) rejada turgan, hali chiqmaganlar — [(t, num, k)]."""
    hozir = hozir or time.time()
    k0 = _tc_kun0(hozir)
    return sorted((int(r['t']), n, r['k']) for n, r in (h.get('reja') or {}).items()
                  if k0 <= r['t'] < k0 + 86400 and r['t'] > hozir)


def _tc_reja_rejala(h, band, hozir, navbat):
    """5476: keyingi h['rk'] kunga (bugun ham) bo'sh slotlarga e'lon tanlash — [(t, num, k)]. Har kuni ko'pi h['kun'] ta
    (bugun yuborilganlar, Telegram'dagi rejadagilar `band` va h['reja'] ham hisob), bo'lim kunlik chegarasi, har qanday
    ikki yuborish orasi ≥ TASHCO_ORALIQ, eng yaqini hozirdan ≥ TASHCO_REJA_KECH. Hech narsa yozmaydi."""
    rk = int(h.get('rk') or 0)
    if rk <= 0:
        return []
    # 4909: Sardorda Owner o'zi tartiblagan navbat oldin — kunlik joy avval unga, rejaga o'zi tanlab qo'ymaydi
    ozi = {str(n) for x in h.get('tn') or [] if not x.get('h') for n in x['n']}
    kutgan = sum(1 for x in h.get('tn') or [] if not x.get('h'))
    nav = {k: [x for x in v if str(x[2]) not in ozi] for k, v in navbat.items()}
    reja = h.get('reja') or {}
    tlar = {int(t) for t in band} | {int(r['t']) for r in reja.values()}
    hamma = sorted(tlar | {int(x[0]) for x in h['oxirgi']})
    kb = _tc_bugun(h)
    k0 = _tc_kun0(hozir)
    out = []
    for d in range(rk):
        kun0 = k0 + d * 86400
        soni = sum(1 for t in tlar if kun0 <= t < kun0 + 86400) + (int(kb.get('s', 0)) if d == 0 else 0)
        bs = dict(kb.get('b') or {}) if d == 0 else {}
        for r in reja.values():
            if kun0 <= r['t'] < kun0 + 86400:
                bs[r['k']] = bs.get(r['k'], 0) + 1
        chek = kun0 + h['oxir'] * 3600
        joy = min(kutgan, max(0, h['kun'] - soni))   # 4909
        soni, kutgan = soni + joy, kutgan - joy
        for sl in _tc_slotlar(h):
            if soni >= h['kun']:
                break
            t = int(kun0 + sl)
            if t < hozir + TASHCO_REJA_KECH:
                continue
            while True:
                yaqin = [u for u in hamma if abs(u - t) < TASHCO_ORALIQ]
                if not yaqin:
                    break
                t = max(yaqin) + TASHCO_ORALIQ
            if t >= chek:
                continue
            eng = None
            for k in TASHCO_NOM:
                s = h['b'][k]
                if not s['on'] or not nav.get(k) or (s['n'] and bs.get(k, 0) >= s['n']):
                    continue
                kalit = (bs.get(k, 0), nav[k][0][0], nav[k][0][1])
                if eng is None or kalit < eng[0]:
                    eng = (kalit, k)
            if not eng:
                return out
            k = eng[1]
            num = nav[k].pop(0)[2]
            out.append((t, num, k))
            soni += 1
            bs[k] = bs.get(k, 0) + 1
            hamma = sorted(hamma + [t])
    return out


def tashco_reja_ber(band=None):
    """5476: Jasur so'rovi — oldindan rejalashtirish. band — Jasur TashComp'da ko'rgan rejadagi xabarlar vaqti (epoch).
    → {ok, reja: [ish + vaqt], ochir: [{num, mid}]} (ochir — endi faol emas / belgi olingan / pauza)."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    h = _TC_JOY['h']
    by_num, _m = elon_cache_hammasi()
    hozir = time.time()
    band = [int(x) for x in (band or []) if isinstance(x, (int, float)) and x > hozir]
    with _tc_qulf:
        _TC_JOY['reja_kerak'] = False
        _TC_JOY['jasur_ts'] = hozir
        reja = h.setdefault('reja', {})
        ochir = []
        for num, r in reja.items():
            if r.get('h') != 'ok' or not r.get('mid') or r['t'] <= hozir + 60:
                continue
            e = by_num.get(num)
            if h.get('pauza') or not e or elon_status(e) != 'active' or tashco_bolim(e) != r['k']:
                ochir.append({'num': int(num), 'mid': int(r['mid'])})
        tanlov = []
        if h.get('rk') and h['korildi'] and not h.get('pauza'):
            tanlov = _tc_reja_rejala(h, band, hozir, tashco_navbat(h, by_num))
            for t, num, k in tanlov:
                reja[num] = {'t': int(t), 'k': k, 'h': 'b', 'bt': int(hozir), 'l0': int(h['log'].get(num, 0) or 0)}
    if tanlov:
        tashco_saqla()
    ishlar, xatolar = [], []
    for t, num, k in tanlov:
        elon, models = elon_cache_get(num)
        ish = tashco_ish_shakl(num, elon, k) if elon else None
        xato = "e'lon topilmadi"
        if elon and not ish:
            post, xato = _tc_jasurga_post(elon, models, k, h)
            ish = tashco_ish_shakl(num, elon, k, post) if post else None
        if ish:
            ishlar.append(dict(ish, vaqt=int(t)))
        else:
            xatolar.append(f'№{num}: {str(xato)[:80]}')
            with _tc_qulf:
                reja.pop(num, None)
    if xatolar:
        with _tc_qulf:
            _TC_JOY['izoh'] = "⚠️ Rejaga qo'yilmadi — " + '; '.join(xatolar)[:300]
        tashco_saqla()
    if ishlar or ochir:
        logger.info(f'tashco reja: {len(ishlar)} ta Jasurga, {len(ochir)} ta o‘chirish')
    return {'ok': True, 'reja': ishlar, 'ochir': ochir, 'nishon': TASHCO_NISHON}


def tashco_reja_natija(natija=None, ochirildi=None):
    """5476: Jasur rejalashtirdi — natija [{num, mid, xato}], ochirildi [num]."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    h = _TC_JOY['h']
    xato, soni = [], 0
    with _tc_qulf:
        reja = h.setdefault('reja', {})
        for n in natija or []:
            if not isinstance(n, dict):
                continue
            num = str(n.get('num', ''))
            r = reja.get(num)
            if not r or r.get('h') != 'b':
                continue
            mid = n.get('mid')
            if str(mid or '').isdigit() and int(mid) > 0:
                r['h'], r['mid'] = 'ok', int(mid)
                h['log'][num] = int(r['t'])   # haftalik chegara — chiqish vaqtidan
                _tc_tg_log(h, num, r['t'])   # 4869: guruh a'zolari ham
                soni += 1
            else:
                reja.pop(num, None)
                h['log'][num] = int(time.time() - TASHCO_HAFTA + 86400)   # bugun qayta urinilmaydi
                xato.append(f"№{num}: {str(n.get('xato', ''))[:80]}")
        for num in ochirildi or []:
            r = reja.pop(str(num), None)
            if r:
                if r.get('l0'):
                    h['log'][str(num)] = int(r['l0'])
                else:
                    h['log'].pop(str(num), None)
        if soni:
            _TC_JOY['izoh'] = f'🗓 Rejaga qo‘yildi: {soni} ta'
    tashco_saqla()
    if xato:
        logger.warning('tashco reja: ' + '; '.join(xato)[:300])
        send_msg(ADMIN_ID, "⚠️ TashkentComp rejasi — qo'yilmadi:\n" + html_escape('\n'.join(xato)[:600]))
    return {'ok': True}


def _tc_reja_tick(h, by_num):
    """5476 (har daqiqa): chiqqan rejadagilar → «oxirgi» va kunlik hisob; natijasiz qolgan → qo'yilgan deb; yangi kun yoki
    rejadagi e'lon sotilgan / belgisi olingan bo'lsa — Jasurga «reja» (reja_kerak). True — holat o'zgardi."""
    from datetime import datetime, timezone, timedelta
    hozir = time.time()
    ozg = False
    reja = h.get('reja') or {}
    for num, r in list(reja.items()):
        if r.get('h') == 'b' and hozir - float(r.get('bt') or 0) >= TASHCO_ISH_BERILDI:
            r['h'], r['mid'] = 'ok', 0   # Jasur natija qaytarmadi — qo'yilgan bo'lishi mumkin, qayta qo'yilmaydi
            h['log'][num] = int(r['t'])
            ozg = True
        if r.get('h') == 'ok' and r['t'] <= hozir:
            h['oxirgi'] = (h['oxirgi'] + [[int(r['t']), int(num), r['k'], 0, 'r']])[-10:]
            if _tc_kun0(r['t']) == _tc_kun0(hozir):
                kb = _tc_bugun(h)
                kb['s'] = kb.get('s', 0) + 1
                kb['b'][r['k']] = kb['b'].get(r['k'], 0) + 1
            _fonda(karta_belgila, 'tc', [{'num': [int(n) for n in _tc_tg_azolar(h, num)] or [int(num)], 'chiqqan': True,
                                          'post': str(r.get('mid') or '')}])
            reja.pop(num, None)
            ozg = True
    if not h.get('rk'):
        return ozg
    sana = datetime.now(timezone(timedelta(hours=5))).strftime('%Y-%m-%d')
    if _TC_JOY.get('reja_sana') != sana:
        _TC_JOY['reja_sana'] = sana
        _TC_JOY['reja_kerak'] = True
    elif hozir - _TC_JOY.get('reja_tek', 0) >= 600:
        _TC_JOY['reja_tek'] = hozir
        for num, r in reja.items():
            e = by_num.get(num)
            if r.get('h') == 'ok' and r.get('mid') and (not e or elon_status(e) != 'active' or tashco_bolim(e) != r['k']):
                _TC_JOY['reja_kerak'] = True
                break
    return ozg


def _tc_keyingi_vaqt(h):
    """Avtomatda keyingi yuborish soati «15:00» / «tugadi» / ''."""
    kb = _tc_bugun(h)
    if not (h['yoq'] and h['korildi']):
        return ''
    if kb['s'] >= h['kun']:
        return 'tugadi'
    sl = _tc_slotlar(h)[kb['s']]
    oxirgi = max([x[0] for x in h['oxirgi']] or [0])
    sl = max(sl, _tc_soniya() + max(0, oxirgi + TASHCO_ORALIQ - time.time()))
    return _tc_soat(sl) if sl < h['oxir'] * 3600 else 'tugadi'


# 3452 (Owner 2026-11-12): TashkentComp'ga kunlik avto navbat YO'Q — har e'lon faqat Owner «1 ta yuborish» bosganda.
TASHCO_AVTO = False


def tashco_tick():
    """Fon (har daqiqa): vaqti kelsa — Jasurga BITTA ish. Faqat yoqilgan va sinov e'loni ko'rilgan bo'lsa."""
    if not _TC_JOY['yuklandi']:
        if time.time() - _TC_JOY['oxirgi_urinish'] > 300:
            tashco_yukla()
        return
    if _TC_JOY['iflos']:
        tashco_saqla()
    ozg = False
    by_num, _m = elon_cache_hammasi()
    with _tc_qulf:
        h = _TC_JOY['h']
        ozg = _tc_ish_eskir(h)
        ozg = _tc_reja_tick(h, by_num) or ozg   # 5476
        tanlov = None
        if TASHCO_AVTO and h['yoq'] and h['korildi'] and not h.get('ish'):   # 3452: avto o'chiq
            kb = _tc_bugun(h)
            sek = _tc_soniya()
            oxirgi = max([x[0] for x in h['oxirgi']] or [0])
            if kb['s'] < h['kun'] and h['oxir'] * 3600 > sek >= _tc_slotlar(h)[kb['s']] and \
                    time.time() - oxirgi >= TASHCO_ORALIQ:
                tanlov = tashco_tanla(h)
                if tanlov:
                    _tc_ish_qoy(h, tanlov[0], tanlov[1], 'avto')
                    ozg = True
        ozg = _sn_tc_tick(h) or ozg   # 4909: Sardor navbati
        ozg = _tc_aylanma_tick(h) or ozg   # #4250
    if ozg:
        tashco_saqla()
    if tanlov:
        logger.info(f'tashco: №{tanlov[0]} → Jasur navbatiga ({TASHCO_NOM[tanlov[1]]})')


async def tashco_loop():
    await asyncio.sleep(45)
    while True:
        try:
            await blok(tashco_tick)
            if _sn_bor():
                _fonda(sardor_navbat_ishla)   # 4909
        except Exception as e:
            logger.error(f'tashco_loop: {type(e).__name__}: {_maxfiy(e)}')
        await asyncio.sleep(60)


# ── Panel (klon guruh General'i) ──
def _tc_soat(sek):
    sek = int(sek)
    return f'{sek // 3600:02d}:{sek % 3600 // 60:02d}'


# 4242 (Owner 2026-11-23 «barcha control panellarni o'chir»): lichkadagi HTML vidjet (/tashco) va A/B namuna panellari
# (/panelab) olib tashlandi. Boshqaruv — oddiy matn buyruqlari (tugmasiz): /tashco [amal] → tashco_buyruq.


def _tc_vaqt(ts):
    from datetime import datetime, timezone, timedelta
    return datetime.fromtimestamp(ts, timezone(timedelta(hours=5))).strftime('%d.%m %H:%M')


TASHCO_YORDAM = ("<b>/tashco</b> — holat\n"
                 "<code>/tashco bir</code> — hozir 1 ta e'lon (Jasur yuboradi)\n"
                 "<code>/tashco kor</code> — sinov e'lonini ko'rdim\n"
                 "<code>/tashco yoq</code> — yoqish / to'xtatish\n"
                 "<code>/tashco kun+</code> · <code>kun-</code> · <code>bosh+</code> · <code>bosh-</code> · "
                 "<code>oxir+</code> · <code>oxir-</code> — jadval\n"
                 "<code>/tashco reja+</code> · <code>reja-</code> — necha kun oldindan rejalash (0–3)\n"
                 "<code>/tashco b:telefon:on</code> · <code>b:telefon:+</code> · <code>b:telefon:-</code> — "
                 "bo'lim (yoqish, kuniga)\n"
                 "<code>/tashco sinov</code> — klon guruhga sinov")


def tashco_holat_matn(h):
    """4242: holat — oddiy matn (tugmasiz). Toshkent vaqtida."""
    by_num, _ = elon_cache_hammasi()
    navbat = tashco_navbat(h, by_num)
    kb = _tc_bugun(h)
    ky = _tc_keyingi_vaqt(h)
    q = [f"🏷 <b>TashkentComp</b> — {'● ishlayapti' if h['yoq'] and h['korildi'] else '⏸ to‘xtagan'}"
         + (' · ⏸ pauza (Boss)' if h.get('pauza') else ''),
         f"Bugun: {kb['s']} / {h['kun']}" + (' · bugungisi tugadi' if ky == 'tugadi' else
                                              f' · keyingisi ≈ {ky}' if ky else ''),
         f"Jadval: {h['bosh']:02d}:00 – {h['oxir']:02d}:00"]
    rj = sorted(r['t'] for r in (h.get('reja') or {}).values())
    q.append(f"🗓 Oldindan: {h.get('rk', 0)} kun · rejada {len(rj)} ta" + (f' · keyingisi {_tc_vaqt(rj[0])}' if rj else ''))
    ish = h.get('ish') or {}
    if ish.get('num'):
        q.append(f"⏳ №{ish['num']} ({TASHCO_NOM.get(ish.get('k'), '')}) — Jasur " +
                 ('yuboryapti' if ish.get('holat') == 'berildi' else 'olishini kutyapti'))
    jt = _TC_JOY.get('jasur_ts')
    q.append('👤 Jasur: ' + (f"{max(0, round((time.time() - jt) / 60))} daq oldin" if jt else 'hali ulanmagan'))
    if not h['korildi']:
        q.append("Sinov e'loni chiqdi — ko'rib <code>/tashco kor</code>." if h['sinov'].get('mid')
                 else "Avval <code>/tashco bir</code>, TashkentComp'da ko'ring.")
    q.append('\nBo‘limlar (navbatda · kuniga):')
    for k in TASHCO_NOM:
        b = h['b'][k]
        q.append(f"{'✓' if b['on'] else '·'} {TASHCO_NOM[k]} ({k}) — {len(navbat[k])} ta · {b['n'] or '∞'}")
    if h['oxirgi']:
        q.append('\nOxirgi:')
        for ts, num, k, mid, u in reversed(h['oxirgi'][-3:]):
            q.append(f"{_tc_vaqt(ts)} — №{num} {TASHCO_NOM.get(k, '')} {'🔁' if u == 'f' else '🗓' if u == 'r' else '🤖'}"
                     + (f' · <a href="{tashco_link(mid)}">ochish</a>' if mid else ''))
    izoh = (_TC_JOY['izoh'] + ('\n⚠️ Sozlama jadvalga saqlanmadi — bot qayta urinadi' if _TC_JOY['iflos'] else '')).strip()
    if izoh:
        q.append('\n' + html_escape(izoh))
    return '\n'.join(q)


def tashco_eski_panel_ochir():
    """4242: eski panel xabarlari (lichkadagi vidjet, klon guruhdagi tugmali panel) — bir marta o'chiriladi."""
    with _tc_qulf:
        h = _TC_JOY['h']
        if not h:
            return False
        w = dict(h.get('w') or {})
        klon = h.get('klon') or {}
        p, klon_id = int(klon.get('p') or 0), tashco_klon_id()
        if not w.get('m') and not p:
            return False
        h['w'] = {}
        if p:
            klon['p'] = 0
    if w.get('m'):
        _tg_j('deleteMessage', {'chat_id': w['c'], 'message_id': w['m']})
    if p and klon_id:
        _tg_j('deleteMessage', {'chat_id': klon_id, 'message_id': p})
    tashco_saqla()
    logger.info("tashco: eski panel xabarlari o'chirildi (4242)")
    return True


def tashco_buyruq(chat, soz):
    """/tashco [amal] (Owner lichkasi): amal bajariladi, javob — holat matni (tugmasiz)."""
    if not tashco_yukla():
        send_msg(chat, "⚠️ Sozlama jadvaldan o'qilmadi — 1 daqiqadan keyin /tashco ni qayta yuboring.")
        return
    amal = (soz[0] if soz else '').strip().lower()
    if amal in ('yordam', 'help', '?'):
        send_msg(chat, TASHCO_YORDAM)
        return
    if amal:
        saqla, keyin = _tc_amal(amal)
        if not saqla and not keyin and not _TC_JOY['izoh']:
            send_msg(chat, "⚠️ Bunday amal yo'q.\n\n" + TASHCO_YORDAM)
            return
        _tc_keyin(saqla, keyin, None)
    with _tc_qulf:
        matn = tashco_holat_matn(_TC_JOY['h'])
        _TC_JOY['izoh'] = ''
    send_msg(chat, matn + ('' if amal else '\n\n' + TASHCO_YORDAM))


def _tc_amal(amal):
    """Tugma amali (xotirada, tez). → (saqlash kerakmi, keyin: '' | 'sinov' | 'bir')."""
    h = _TC_JOY['h']
    with _tc_qulf:
        _TC_JOY['izoh'] = ''
        if amal == 'yoq':
            if not TASHCO_AVTO and not h['yoq']:
                _TC_JOY['izoh'] = "⏸ Avtomatik yuborish o'chirilgan — har e'lon faqat «1 ta yuborish» tugmasi bilan."
                return False, ''
            if not h['yoq'] and not h['korildi']:
                _TC_JOY['izoh'] = "⚠️ Avval «1 ta yuborish», TashkentComp'da ko'rib «👀 Ko'rdim» bosing."
                return False, ''
            h['yoq'] = not h['yoq']
            return True, ''
        if amal in ('pauza', 'davom'):   # 4249: Boss panelidan — Jasur yubormaydi / yana yuboradi
            h['pauza'] = amal == 'pauza'
            _TC_JOY['reja_kerak'] = True   # 5476: pauza — rejadagilar o'chadi, davom — qayta rejalanadi
            _TC_JOY['izoh'] = ("⏸ Jasur pauzada — TashComp'ga hech narsa ketmaydi." if h['pauza']
                               else '▶️ Jasur yana ishlaydi.')
            return True, ''
        if amal == 'kor':
            if not h['sinov'].get('mid'):
                _TC_JOY['izoh'] = "⚠️ Hali TashkentComp'ga sinov e'loni chiqmagan — avval «1 ta yuborish»."
                return False, ''
            h['korildi'] = True
            return True, ''
        m = re.fullmatch(r'kun=(\d{1,2})', amal)   # #4072: kunlik son birdaniga
        if m:
            h['kun'] = min(TASHCO_KUN_MAX, max(1, int(m.group(1))))
            _TC_JOY['reja_kerak'] = True
            return True, ''
        m = re.fullmatch(r'aylanma(?:=(\d{1,2})|([+-]))', amal)   # #4250: aylanma — kuniga nechta (0 — o'chiq)
        if m:
            n = int(m.group(1)) if m.group(1) else h['ay']['n'] + (1 if m.group(2) == '+' else -1)
            h['ay']['n'] = min(TASHCO_AYLANMA_MAX, max(0, n))
            return True, ''
        m = re.fullmatch(r'(kun|bosh|oxir|reja):?([+-])', amal)
        if m:
            k, d = m.group(1), 1 if m.group(2) == '+' else -1
            _TC_JOY['reja_kerak'] = True   # 5476
            if k == 'reja':
                h['rk'] = min(TASHCO_REJA_MAX, max(0, int(h.get('rk') or 0) + d))
            elif k == 'kun':
                h['kun'] = min(TASHCO_KUN_MAX, max(1, h['kun'] + d))
            elif k == 'bosh':
                h['bosh'] = min(h['oxir'] - 1, max(0, h['bosh'] + d))
            else:
                h['oxir'] = min(24, max(h['bosh'] + 1, h['oxir'] + d))
            return True, ''
        # bo'lim: vidjetda «b2o» (raqam), eski tugmada «b:telefon:on»
        m = re.fullmatch(r'b(\d)([o+-])', amal) or re.fullmatch(r'b:([a-z]+):(on|[+-])', amal)
        if m:
            k = m.group(1)
            k = list(TASHCO_NOM)[int(k)] if k.isdigit() and int(k) < len(TASHCO_NOM) else k
            s = h['b'].get(k)
            if s is None:
                return False, ''
            a = m.group(2)
            if a in ('o', 'on'):
                s['on'] = 0 if s['on'] else 1
            else:
                s['n'] = min(TASHCO_KUN_MAX, max(0, s['n'] + (1 if a == '+' else -1)))
            return True, ''
        if amal in ('sinov', 'bir'):
            return False, amal
        return False, ''


def _tc_keyin(saqla, keyin, chat=None):
    if keyin == 'sinov':
        tashco_sinov(chat or tashco_klon_id())
    elif keyin == 'bir':
        tashco_bir()
        saqla = False   # tashco_bir o'zi saqlaydi
    if saqla:
        tashco_saqla()


def tashco_sinov(chat, num=None):
    """🧪 Klon guruhga: kanal posti bor bitta e'lon (forward) — TashkentComp'ga hech narsa ketmaydi."""
    h = _TC_JOY['h']
    by_num, _ = elon_cache_hammasi()
    if not tashco_klon_id():
        _TC_JOY['izoh'] = "⚠️ Klon guruh ulanmagan — o'sha guruhda /tashco yozing."
        return _TC_JOY['izoh']
    if num:
        nomzod = [str(num)]
    else:
        navbat = tashco_navbat(h, by_num)
        nomzod = [x[2] for v in navbat.values() for x in v] or \
                 [n for n, e in sorted(by_num.items(), key=lambda x: -int(x[0]) if str(x[0]).isdigit() else 0)
                  if str(n).isdigit() and elon_status(e) == 'active'][:30]
    n = next((n for n in nomzod if _tc_post_tanla(by_num.get(n), 'telefon')), None)
    if not n:
        natija = "🔁 kanal posti bor e'lon topilmadi"
    else:
        mid, _u, kalit, xato = tashco_yubor(n, klonga=True)
        natija = f'🔁 №{n} → {TASHCO_NOM.get(kalit, kalit)} ✅' if mid else f'🔁 №{n}: ❌ {xato}'
    _TC_JOY['izoh'] = '🧪 Klon guruhga sinov:\n' + natija
    return _TC_JOY['izoh']


def tashco_bir():
    """1️⃣ TashkentComp'ga BITTA e'lon — Jasurga ish. Owner ko'rmaguncha ikkinchisi yo'q; kunlik chegara va 30 daqiqa
    oraliq ham tekshiriladi (spam xavfi)."""
    h = _TC_JOY['h']
    with _tc_qulf:
        _tc_ish_eskir(h)
        ish = h.get('ish') or {}
        kb = _tc_bugun(h)
        oxirgi = max([x[0] for x in h['oxirgi']] or [0])
        if ish.get('num'):
            _TC_JOY['izoh'] = f"⏳ №{ish['num']} Jasur navbatida — biroz kuting."
            return
        if h.get('pauza'):
            _TC_JOY['izoh'] = "⚠️ Jasur pauzada — avval «▶️ Davom»."
            return
        if not h['korildi'] and h['sinov'].get('mid'):
            _TC_JOY['izoh'] = "⚠️ Sinov e'loni allaqachon chiqqan — avval ko'ring, keyin «👀 Ko'rdim»."
            return
        rb = _tc_reja_bugun(h)   # 5476: bugun rejada turganlar ham kunlik songa kiradi
        if kb['s'] + len(rb) >= h['kun']:
            _TC_JOY['izoh'] = f"⚠️ Bugun {kb['s']} ta yuborildi, {len(rb)} ta rejada — kunlik chegara. Ertaga."
            return
        yaqin = [t for t, _n, _k in rb if abs(t - time.time()) < TASHCO_ORALIQ]
        if yaqin:
            _TC_JOY['izoh'] = f"⚠️ {_tc_vaqt(yaqin[0])[-5:]} da rejadagi e'lon chiqadi — 15 daqiqa oraliq."
            return
        if time.time() - oxirgi < TASHCO_ORALIQ:
            _TC_JOY['izoh'] = (f"⚠️ Oxirgisidan 15 daqiqa o'tmagan — {_tc_vaqt(oxirgi + TASHCO_ORALIQ)[-5:]} dan keyin "
                               "(guruh qoidasi).")
            return
        tanlov = tashco_tanla(h)
        if not tanlov:
            _TC_JOY['izoh'] = "⚠️ Yuboradigan e'lon yo'q — saytda e'longa «🏷 TashComp'ga» belgisini qo'ying."
            return
        num, kalit = tanlov
        _tc_ish_qoy(h, num, kalit, 'bir')
        _TC_JOY['izoh'] = f'⏳ №{num} ({TASHCO_NOM[kalit]}) — Jasur hozir yuboradi.'
    logger.info(f'tashco: 1 ta — №{num} → Jasur navbatiga ({TASHCO_NOM[kalit]})')
    tashco_saqla()


# ── Jasur (foydalanuvchi akkaunti) — /tashco/jasur ──
def tashco_ish_shakl(num, elon, kalit, post=None):
    """Jasurga beriladigan ish — qaysi postni qayerga forward qilish (Jasur matn yig'maydi). Yagona joy: tashco_ish_ber va
    4806.3 ko'rinishi (/tashco_kor). post — (chat, mid); berilmasa kanal posti. Yo'q — None. Hech narsa yozmaydi."""
    post = post or (_tc_post_tanla(elon, kalit) if TASHCO_KANAL_FORWARD and not _tc_tg_azolar(_TC_JOY['h'] or {}, num)
                    else None)   # 5707; 4869: guruh — kanal posti emas, guruh posti
    if not post:
        return None
    return {'num': int(num), 'nishon': TASHCO_NISHON, 'thread': TASHCO_THREAD[kalit], 'bolim': TASHCO_NOM[kalit],
            'usul': 'f', 'kanal': post[0], 'kanal_mid': int(post[1])}


def _tc_ish_azolar(ish):
    """6510: Sardor navbatidagi guruh kartasi — sotuvdagi a'zolari (bitta post bo'lib ketadi). [] — yakka e'lon yoki hammasi
    kanalda bitta postda turibdi (o'sha post forward qilinadi)."""
    azo = []
    for n in dict.fromkeys(str(n) for n in ish.get('n') or []):
        e = elon_cache_get(n)[0]
        if e and elon_status(e) == 'active':
            azo.append((n, e))
    if len(azo) < 2:
        return []
    postlar = {str(e.get('channel_message_id', '') or '').strip() if kanal_msg_id(e) else '' for _, e in azo}
    return [] if TASHCO_KANAL_FORWARD and MAIN_KANALLAR and len(postlar) == 1 and '' not in postlar else [n for n, _ in azo]


def _tc_jasurga_post(elon, models, kalit, h, azo=None):
    """4815: kanal posti yo'q e'lon — bot kanal posti yasovchisi bilan NUSXA guruhning bo'lim mavzusiga chiqaradi, Jasur
    shuni TashComp'ga forward qiladi (tugmalar saqlanadi). ((chat, mid), '') yoki (None, xato)."""
    chat = tashco_klon_id()
    thread = int(((h.get('klon') or {}).get('m') or {}).get(kalit) or 0)
    if not chat or not thread or chat == TASHCO_NISHON:
        return None, 'NUSXA guruh sozlanmagan (/tashco)'
    azo = azo or (_tc_tg_azolar(h, elon.get('num')) if kalit != 'aksessuar' else [])   # 4869: guruh — bitta post
    if azo:
        mid, xato = _429_bilan(_tc_guruh_post, chat, thread, azo, kalit)
    else:
        mid, xato = _tc_rich(chat, thread, elon, models, kalit)
    return ((chat, mid), '') if mid else (None, xato)


def tashco_ish_ber():
    """Jasur so'rovi: navbatdagi ish (bo'lsa) — nima, qayerga, qanday. Ish «berildi» bo'ladi (ikki marta berilmaydi)."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    h = _TC_JOY['h']
    with _tc_qulf:
        _TC_JOY['jasur_ts'] = time.time()
        ozg = _tc_ish_eskir(h)
        ish = dict(h.get('ish') or {})
    if not ish.get('num') or ish.get('holat') != 'kut' or h.get('pauza'):   # 4249: pauzada ish berilmaydi
        if ozg:
            tashco_saqla()
        return {'ok': True, 'ish': None}
    num, kalit = str(ish['num']), ish['k']
    elon, models = elon_cache_get(num)
    if not elon or elon_status(elon) != 'active':
        with _tc_qulf:
            _sn_tc_xato(h, ish, "endi faol emas")   # 4909
            h['ish'] = {}
            _TC_JOY['izoh'] = f"⚠️ №{num} endi faol emas (sotilgan?) — o'tkazib yuborildi."
        tashco_saqla()
        return {'ok': True, 'ish': None}
    azo = _tc_ish_azolar(ish)   # 6510: karta guruhi — birinchisining posti emas, hammasi bitta postda
    javob = None if azo else tashco_ish_shakl(num, elon, kalit)
    if not javob:
        post, xato = _tc_jasurga_post(elon, models, kalit, h, azo)
        javob = tashco_ish_shakl(num, elon, kalit, post) if post else None
        if not javob:
            with _tc_qulf:
                _sn_tc_xato(h, ish, xato)   # 4909
                h['ish'] = {}
                _TC_JOY['izoh'] = f"⚠️ №{num}: {xato}"
            tashco_saqla()
            return {'ok': True, 'ish': None}
    with _tc_qulf:
        if (h.get('ish') or {}).get('num') == ish['num']:
            h['ish']['holat'], h['ish']['bt'] = 'berildi', int(time.time())
    tashco_saqla()
    return {'ok': True, 'ish': javob}


def tashco_natija(num, mid, usul, xato=''):
    """Jasur natijasi: yuborildi (mid) yoki xato. Sinov e'loni — Owner lichkasiga havola."""
    h = _TC_JOY['h']
    with _tc_qulf:
        ish = h.get('ish') or {}
        if not ish.get('num') or str(ish['num']) != str(num):
            return {'ok': False, 'xato': "bunday ish yo'q"}
        kalit, h['ish'] = ish['k'], {}
        sinov = False
        if mid:
            _fonda(karta_belgila, 'tc', [{'num': ish.get('n') or [int(n) for n in _tc_tg_azolar(h, str(num))] or [int(num)],
                                          'chiqqan': True, 'post': str(int(mid))}])   # 4909: «Chiqqan» ga havola
            _tc_qayd(h, num, kalit, mid, 'f' if usul == 'f' else 'b')
            _tc_tg_log(h, num, time.time())   # 4869
            for n in ish.get('n') or []:   # 6510: karta guruhi — haftalik chegara hammasiga
                h['log'][str(n)] = int(time.time())
            if not h['korildi'] and not h['sinov'].get('mid'):
                h['sinov'] = {'num': int(num), 'mid': int(mid), 'ts': int(time.time())}
                sinov = True
            _TC_JOY['izoh'] = f'✅ №{num} → {TASHCO_NOM[kalit]}'
        else:
            h['log'][str(num)] = int(time.time() - TASHCO_HAFTA + 86400)   # bugun qayta urinilmaydi
            _sn_tc_xato(h, ish, str(xato))   # 4909
            _TC_JOY['izoh'] = f'❌ №{num} yuborilmadi (Jasur): {str(xato)[:150]}'
    tashco_saqla()
    if mid:
        logger.info(f'tashco: №{num} → {TASHCO_NOM[kalit]} (Jasur, {"forward" if usul == "f" else "o‘zi"}, id {mid})')
        if sinov:
            send_msg(ADMIN_ID, f"🏷 TashkentComp'ga birinchi e'lon chiqdi: №{num} ({TASHCO_NOM[kalit]})\n"
                               f"{tashco_link(mid)}\n\nKo'rib chiqing — hammasi joyida bo'lsa, panelda «👀 Ko'rdim».")
    else:
        logger.warning(f'tashco №{num}: Jasur yubora olmadi — {str(xato)[:150]}')
        send_msg(ADMIN_ID, f"⚠️ TashkentComp: №{num} yuborilmadi (Jasur): {html_escape(str(xato)[:150])}")
    return {'ok': True}


# 3465 (Owner 2026-11-12): Jasur har 2 daqiqada «ish bormi?» deb so'ramaydi. Bitta ochiq ulanish (amal 'kut'):
#   bot ish qo'yilishi bilan «ish» deydi — Jasur shu zahoti oladi. Har 25 s bitta «.» (oradagi proksi ~100 s jim
#   ulanishni uzadi), 50 daqiqada «tamom» — Jasur qayta ulanadi. Telegram'ga ham, jadvalga ham so'rov yo'q — faqat xotira.
TASHCO_KUT_MAX = 50 * 60
TASHCO_KUT_PING = 25


def _tc_ish_kutyapti():
    if _KK_QONG.get('id') and _KK_QONG.get('holat') == 'kut':
        return True   # 3462: konkurs «Ko'rdim» qo'ng'irog'i navbatda — Jasur darhol «ol» qiladi
    h = _TC_JOY.get('h') or {}
    ish = h.get('ish') or {}
    if _TC_JOY.get('reja_kerak') and h.get('rk') and h.get('korildi'):
        return True   # 5476: oldindan rejalashtirish (pauzada — rejadagilarni o'chirish uchun)
    return bool(ish.get('num')) and ish.get('holat') == 'kut' and not h.get('pauza')


async def _tc_jasur_kut(request):
    if not _TC_JOY['yuklandi'] and not await blok(tashco_yukla):
        return web.json_response({'ok': False, 'xato': 'holat'}, status=503)
    javob = web.StreamResponse(headers={'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-cache',
                                        'X-Accel-Buffering': 'no', 'Access-Control-Allow-Origin': '*'})
    await javob.prepare(request)
    boshi = oxirgi = time.monotonic()
    _TC_JOY['jasur_ts'] = time.time()
    try:
        await javob.write(b'ulandi\n')
        while True:
            if _tc_ish_kutyapti():
                await javob.write(b'ish\n')
                break
            if time.monotonic() - boshi >= TASHCO_KUT_MAX:
                await javob.write(b'tamom\n')
                break
            if time.monotonic() - oxirgi >= TASHCO_KUT_PING:
                oxirgi = time.monotonic()
                _TC_JOY['jasur_ts'] = time.time()
                await javob.write(b'.\n')
            await asyncio.sleep(1)
        await javob.write_eof()
    except (ConnectionError, RuntimeError):
        pass   # Jasur uzildi (kompyuter uxladi, internet) — o'zi qayta ulanadi
    return javob


# 4249 (Owner 2026-11-24): Boss ilovasidagi Jasur paneli — Malika (kompyuter) shu kalit bilan holatni oladi, buyruq beradi va
#   «🏷 TashComp'ga» belgisini o'zgartiradi. Telegram'ga hech narsa yozilmaydi — faqat xotira / jadval.
TASHCO_PANEL_MAX = 40


def tashco_boss_holat():
    """Boss paneli uchun holat (JSON). Vaqtlar — epoch soniya (Toshkent vaqtiga sahifa o'zi o'giradi)."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    by_num, models = elon_cache_hammasi()
    h = _TC_JOY['h']
    with _tc_qulf:
        _tc_ish_eskir(h)
        navbat = tashco_navbat(h, by_num)
        kb = dict(_tc_bugun(h))
        tanlov = tashco_tanla(h, navbat)
        ish = dict(h.get('ish') or {})
        oxirgi = max([x[0] for x in h['oxirgi']] or [0])
        navbatda = {x[2] for v in navbat.values() for x in v}
        belgili = []
        for num, e in by_num.items():
            k = str((e or {}).get('tashco', '') or '').strip().lower()
            if not str(num).isdigit() or k not in TASHCO_NOM or elon_status(e) != 'active':
                continue
            model = (models or {}).get(str(e.get('specId', '') or ''), {})
            belgili.append({'num': int(num), 'nom': str(elon_nomi(e, model, 'uz'))[:60], 'b': k,
                            'ts': int(h['log'].get(str(num), 0) or 0), 'n': str(num) in navbatda})
        belgili.sort(key=lambda x: (not x['n'], x['ts'], -x['num']))
        return {'ok': True, 'pauza': bool(h.get('pauza')), 'korildi': bool(h['korildi']),
                'sinov': tashco_link(h['sinov'].get('mid')) if h['sinov'].get('mid') and not h['korildi'] else '',
                'ish': {'num': ish['num'], 'b': ish.get('k', ''), 'holat': ish.get('holat', ''), 'ts': ish.get('ts', 0)}
                if ish.get('num') else None,
                'bugun': int(kb.get('s', 0)), 'kun': h['kun'], 'oraliq': TASHCO_ORALIQ,
            'bosh': h['bosh'], 'oxir': h['oxir'], 'kun_max': TASHCO_KUN_MAX, 'tn': _sn_royxat(h['tn']),   # 4909
                'reja_kun': int(h.get('rk') or 0),   # 5476
                'aylanma': dict(h['ay'], max=TASHCO_AYLANMA_MAX),   # #4250
                'reja': sorted([{'num': int(n), 'b': r['k'], 't': int(r['t'])} for n, r in (h.get('reja') or {}).items()],
                               key=lambda x: x['t']),
                'keyingi': int(oxirgi + TASHCO_ORALIQ) if time.time() < oxirgi + TASHCO_ORALIQ else 0,
                'navbatdagi': int(tanlov[0]) if tanlov else 0,
                'jasur_ts': int(_TC_JOY.get('jasur_ts') or 0),
                'bolimlar': dict(TASHCO_NOM),
                'belgili': belgili[:TASHCO_PANEL_MAX], 'belgili_soni': len(belgili),
                'oxirgi': [{'ts': ts, 'num': num, 'b': k, 'link': tashco_link(mid)}
                           for ts, num, k, mid, _u in reversed(h['oxirgi'][-5:])],
                'izoh': _TC_JOY['izoh']}


def tashco_boshqar(buyruq):
    """Boss paneli buyrug'i: bir | kor | pauza | davom → {ok, izoh}."""
    if buyruq not in ('bir', 'kor', 'pauza', 'davom') and not re.fullmatch(r'(kun|aylanma)=\d{1,2}|(kun|bosh|oxir|reja|aylanma)[+-]', str(buyruq)):   # 4909
        return {'ok': False, 'izoh': "Bunday buyruq yo'q"}
    if not tashco_yukla():
        return {'ok': False, 'izoh': "Holat jadvaldan o'qilmadi — keyinroq"}
    saqla, keyin = _tc_amal(buyruq)
    if saqla or keyin:
        _tc_keyin(saqla, keyin, None)
    with _tc_qulf:
        izoh = _TC_JOY['izoh'] or '✅'
        _TC_JOY['izoh'] = ''
    return {'ok': not izoh.startswith(('⚠️', '⏳')) or (buyruq == 'bir' and 'hozir yuboradi' in izoh), 'izoh': izoh}


def tashco_aylanma(nums, boshi=None):
    """#4250: aylanma ro'yxati (berilgan tartibda) va qachondan boshlanishi (epoch). Kuniga nechta — boshqar «aylanma=N»."""
    if not tashco_yukla():
        return {'ok': False, 'xato': 'holat yuklanmadi'}
    with _tc_qulf:
        ay = _TC_JOY['h']['ay']
        ay['r'] = [str(n) for n in nums][:TASHCO_AYLANMA_ROYXAT]
        if str(boshi or '').isdigit():
            ay['b'] = int(boshi)
        javob = dict(ay)
    return {'ok': tashco_saqla(), 'ay': javob}


def tashco_belgi(num, bolim):
    """Boss paneli: e'longa «🏷 TashComp'ga» belgisi (bo'lim kaliti | 'avto') yoki olib tashlash ('')."""
    num = str(num or '').strip()
    bolim = str(bolim or '').strip().lower()
    if not re.fullmatch(r'\d{1,6}', num):
        return {'ok': False, 'izoh': "Nomer noto'g'ri"}
    if bolim and bolim != 'avto' and bolim not in TASHCO_NOM:
        return {'ok': False, 'izoh': "Bo'lim noto'g'ri"}
    elon, models = elon_cache_get(num)
    if not elon:
        return {'ok': False, 'izoh': f"№{num} topilmadi"}
    if bolim == 'avto':
        bolim = tashco_avto(elon, models)
        if not bolim:
            return {'ok': False, 'izoh': f"№{num}: bo'limni o'zim topa olmadim — qo'lda tanlang"}
    if not _sheets_update({'num': int(num), 'tashco': bolim}):
        return {'ok': False, 'izoh': 'Jadvalga yozilmadi'}
    with _elon_cache_lock:
        e = _ELON_CACHE['by_num'].get(num)
        if e is not None:
            e['tashco'] = bolim
    _TC_JOY['reja_kerak'] = True   # 5476
    return {'ok': True, 'b': bolim,
            'izoh': f"✅ №{num} → {TASHCO_NOM[bolim]}" if bolim else f"✅ №{num} — belgi olindi"}


async def tashco_jasur_endpoint(request):
    """POST {kalit, amal: 'ol' | 'natija' | 'sinov' | 'kut', …} — faqat Jasur skripti (kalit — tashco_jasur_kalit)."""
    try:
        data = await request.json()
        kalit = tashco_jasur_kalit()
        if not kalit or not hmac.compare_digest(str(data.get('kalit', '')), kalit):
            return web.json_response({'ok': False, 'xato': 'kalit'}, status=401)
        amal = data.get('amal')
        if amal == 'ol':
            j = await blok(tashco_ish_ber)
            q = kk_qongiroq_ol()   # 3462: konkurs «Ko'rdim» eslatmasi — qo'ng'iroq
            if q:
                j['qongiroq'] = q
            return web.json_response(j)
        if amal == 'qongiroq_natija':   # 3462
            return web.json_response(await blok(kk_qongiroq_natija, str(data.get('id', '')), bool(data.get('ok')),
                                                str(data.get('xato', ''))))
        if amal == 'kut':   # 3465: ochiq ulanish — ish qo'yilganda «ish» (yuqorida)
            return await _tc_jasur_kut(request)
        if amal == 'natija':
            mid = data.get('mid')
            mid = int(mid) if str(mid or '').isdigit() else None
            return web.json_response(await blok(tashco_natija, str(data.get('num', '')), mid,
                                                str(data.get('usul', '')), str(data.get('xato', ''))))
        if amal == 'reja':   # 5476: oldindan rejalashtirish
            band = data.get('band') if isinstance(data.get('band'), list) else []
            return web.json_response(await blok(tashco_reja_ber, band))
        if amal == 'reja_natija':
            n = data.get('natija') if isinstance(data.get('natija'), list) else []
            o = data.get('ochirildi') if isinstance(data.get('ochirildi'), list) else []
            return web.json_response(await blok(tashco_reja_natija, n, o))
        if amal == 'ochiq_yop':   # 5518: Boss yopadi — 📦 / ❌ tugmasi bilan bir xil yo'l
            return web.json_response(await _ochiq_boss_yop(str(data.get('order', '')).upper(), str(data.get('holat', ''))))
        if amal == 'chala':   # 5716: «Sotib olish» bosib chala qolganlar — 3 kunda bir Boss'ga (chala_boss.mjs), Owner'ga emas
            return web.json_response(await blok(_chala_boss_matn, data.get('kun')))
        if amal == 'ochiq':   # 5518: ochiq buyurtmalar — oyda bir Boss'ga (kompyuterdagi ochiq_boss.mjs), Owner'ga emas
            return web.json_response(await blok(_ochiq_boss_matn))
        if amal == 'panel':   # 4249: Boss paneli (Malika orqali)
            return web.json_response(await blok(tashco_boss_holat))
        if amal == 'boshqar':
            return web.json_response(await blok(tashco_boshqar, str(data.get('buyruq', ''))))
        if amal == 'belgi':
            return web.json_response(await blok(tashco_belgi, data.get('num'), data.get('bolim', '')))
        if amal == 'sinov':   # klon guruhga (Owner'ning o'z guruhi) — forward + bot e'loni; TashkentComp'ga emas
            if not await blok(tashco_yukla):
                return web.json_response({'ok': False, 'xato': 'holat'})
            izoh = await blok(tashco_sinov, tashco_klon_id())
            return web.json_response({'ok': True, 'izoh': izoh})
        return web.json_response({'ok': False, 'xato': 'amal'}, status=400)
    except Exception as e:
        logger.error(f'tashco_jasur_endpoint: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'xato': 'server'}, status=500)


def tashco_sozla(chat, forum, xabar_joy, soz):
    """/tashco (klon guruhda, admin): 7 mavzu (borlari takrorlanmaydi); eski tugmali panel o'chiriladi (4242).
    «/tashco yangi» — boshqa guruh ulangan bo'lsa ham shu guruhga o'tadi. «/tashco sinov 123» — №123 shu guruhga."""
    if not forum:
        send_msg(xabar_joy, "⚠️ Bu guruhda «Topics» (Mavzular) yoqilmagan: sozlamalar → Topics → yoqing, keyin /tashco.")
        return
    if not tashco_yukla():
        send_msg(xabar_joy, "⚠️ Sozlama jadvaldan o'qilmadi — 1 daqiqadan keyin /tashco ni qayta yuboring.")
        return
    h = _TC_JOY['h']
    eski = tashco_klon_id()
    if eski and eski != chat and soz[:1] != ['yangi']:
        send_msg(xabar_joy, "⚠️ Panel boshqa guruhga ulangan. Shu guruhga ko'chirish: <code>/tashco yangi</code>")
        return
    if soz[:1] == ['sinov'] and eski == chat:
        num = soz[1] if len(soz) > 1 and re.fullmatch(r'\d{1,6}', soz[1]) else None
        send_msg(xabar_joy, html_escape(tashco_sinov(chat, num)))
        return
    with _tc_qulf:
        if eski != chat:
            h['klon'] = {'id': chat, 'm': {}, 'p': 0}
        m = h['klon'].setdefault('m', {})
    ochildi, xato = 0, ''
    for k, _, mavzu, _ in TASHCO_BOLIMLAR:
        if m.get(k) and mavzu_bormi(chat, m[k]) is not False:
            continue
        j = _tg_j('createForumTopic', {'chat_id': chat, 'name': mavzu})
        if j.get('ok'):
            m[k] = j['result']['message_thread_id']
            ochildi += 1
        else:
            m.pop(k, None)
            xato = str(j.get('description', ''))[:150]
    tashco_saqla()
    if xato:
        send_msg(xabar_joy, f"⚠️ Ba'zi mavzular ochilmadi: <code>{html_escape(xato)}</code>\n"
                            "Botga «Mavzularni boshqarish» huquqi bering va /tashco ni qayta yuboring.")
    send_msg(xabar_joy, f"✅ Mavzular tayyor ({len(m)}/7). Boshqaruv — lichkada: botga <b>/tashco</b> yozing.")
    with _tc_qulf:
        p = int(h['klon'].get('p') or 0)
        h['klon']['p'] = 0
    if p:
        _tg_j('deleteMessage', {'chat_id': chat, 'message_id': p})   # eski tugmali panel
        tashco_saqla()
    logger.info(f'tashco: klon guruh sozlandi ({ochildi} mavzu ochildi)')


async def tashco_endpoint(request):
    """3428: saytdagi «🏷 TashComp'ga» — e'longa TashkentComp bo'limi. {initData, num, bolim: 'avto'|kalit|''} → {ok, bolim, nom}."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        num = str(data.get('num', '') or '').strip()
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        bolim = str(data.get('bolim', '') or '').strip().lower()
        if bolim and bolim not in ('avto', 'yoq') and bolim not in TASHCO_NOM:
            return web.json_response({'error': "Bo'lim notogri"}, status=400)
        # 3828 (Owner 2026-11-19 16:48): 3826 dan oldin ochilgan mini-ilova (eski JS) `klon` yubormasdi — bot faqat jadvalga yozib
        # «ok» qaytarar, sayt «✅» ko'rsatar, post esa hech qayerga ketmasdi (jim «muvaffaqiyat»). Endi eski sahifa — ochiq xato.
        if 'klon' not in data:
            return web.json_response({'ok': False, 'error': "Sahifa eski — ilovani yopib, qayta oching"})
        elon, models = await blok(elon_cache_get, num)
        if bolim == 'avto':
            if not elon:
                return web.json_response({'ok': False, 'error': "E'lon topilmadi"})
            bolim = tashco_avto(elon, models)
        # 3826 (Owner 2026-11-19): klon=true — post DARHOL o'zimizning klon guruhga (bo'lim mavzusiga). Haqiqiy TashComp'ga
        # to'g'ridan-to'g'ri hech qachon — u yerga faqat navbat (Owner yoqqan tarqatish, dona-dona). test=true («🧪 TEST kanal»
        # yoqiq) — jadvalga / navbatga yozilmaydi; klon sozlanmagan bo'lsa — test kanalga.
        # 3828: 'yoq' — «bu e'lonni TashComp'ga hech qachon yubormaslik» (jadvalda belgi; tashco_bolim uni navbatga olmaydi)
        klon = data.get('klon') is True and bool(bolim) and bolim != 'yoq'
        test = data.get('test') is True
        if test and not klon:
            return web.json_response({'ok': False, 'error': 'Test rejimda faqat yuborish'})
        if not test:
            ok = await blok(_sheets_update, {'num': int(num), 'tashco': bolim})
            if not ok:
                return web.json_response({'ok': False, 'error': 'Jadvalga yozilmadi'})
            with _elon_cache_lock:
                e = _ELON_CACHE['by_num'].get(num)
                if e is not None:
                    e['tashco'] = bolim
            _TC_JOY['reja_kerak'] = True   # 5476: Jasur yangi belgilini oldindan rejalaydi
        javob = {'ok': True, 'bolim': bolim, 'nom': TASHCO_NOM.get(bolim, ''), 'test': test}
        if klon:
            if not _TC_JOY.get('yuklandi'):
                await blok(tashco_yukla)
            mid, _u, _k, xato = await blok(tashco_yubor, num, True, bolim)
            joy = 'klon'
            if not mid and test:
                logger.warning(f'tashco №{num}: klonga ketmadi ({xato}) — test kanalga')
                mid, xato = await blok(tashco_test_yubor, num, bolim)
                joy = 'test'
            javob.update({'mid': mid or 0, 'joy': joy if mid else '', 'xato': '' if mid else (xato or 'xato')[:150]})
            logger.info(f"tashco №{num}: {'test ' if test else ''}{joy if mid else 'yuborilmadi'} → {bolim}"
                        + ('' if mid else f' ({xato})'))
            if test and not mid:
                javob.update({'ok': False, 'error': (xato or 'yuborilmadi')[:150]})
        return web.json_response(javob)
    except Exception as e:
        logger.error(f'tashco_endpoint: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


# 4869 (Owner #3399–#3402): saytdagi ko'p tanlab «📮 TashComp'ga» — FONDA: sayt darhol ish raqamini oladi, bot 5 tadan parallel
#   yuboradi (sahifa yopilsa ham tugaydi), sayt holatni so'rab ikonkalarni yangilaydi. Har e'lon — /tashco (klon=true) mantig'i:
#   test emas — jadvalga `tashco` (Jasur navbati), keyin o'zimizning klon guruhga; test — faqat klon / test kanal. Haqiqiy TashComp'ga
#   to'g'ridan-to'g'ri hech qachon. guruh=true — bir bo'limdagi 2+ e'lon klonga BITTA post va Jasur navbatida ham bitta (aksessuar — yo'q).
TC_TOPLAM_PARALEL = 5
TC_TOPLAM_MAX = 60
_TC_TOPLAM = {}   # ish → {jami, tayyor, natija: {num: {ok, mid, joy, xato, bolim, tg}}, tugadi, ts, test}


def _tc_toplam_jadval(num, bolim):
    ok = _sheets_update({'num': int(num), 'tashco': bolim})
    if ok:
        with _elon_cache_lock:
            e = _ELON_CACHE['by_num'].get(str(num))
            if e is not None:
                e['tashco'] = bolim
    return ok


def _tc_toplam_klon(nums, kalit, test, guruh):
    """Bitta yuborish (bitta e'lon yoki guruh posti) — klonga, test bo'lsa va klon ishlamasa test kanalga. (mid, joy, xato)."""
    h = _TC_JOY['h'] or _tc_sukut()
    chat = tashco_klon_id()
    thread = int(((h.get('klon') or {}).get('m') or {}).get(kalit) or 0)
    mid, xato, joy = None, 'klon guruh sozlanmagan (/tashco)', 'klon'
    if chat and thread:
        if guruh:
            mid, xato = _429_bilan(_tc_guruh_post, chat, thread, nums, kalit)
        else:
            mid, xato = _429_bilan(lambda: (lambda r: (r[0], r[3]))(tashco_yubor(nums[0], True, kalit)))
        if mid and test:   # 4869: klondagi sinov posti tagida izoh — haqiqiy e'lon emasligi ko'rinsin
            try:
                req.post(f'{TG_API}/sendMessage', json={
                    'chat_id': chat, 'message_thread_id': thread, 'disable_notification': True,
                    'text': "🧪 Sinov (saytdagi to'plam yuborish tekshiruvi) — Jasur navbatiga yozilmagan, TashComp'ga ketmaydi",
                    'reply_parameters': {'message_id': mid, 'allow_sending_without_reply': True}}, timeout=15)
            except Exception:
                pass
    if not mid and test:
        joy = 'test'
        if guruh:
            mid, xato = _429_bilan(_tc_guruh_post, kanal_tanla('sinov'), None, nums, kalit)
        else:
            mid, xato = _429_bilan(tashco_test_yubor, nums[0], kalit)
    return mid, (joy if mid else ''), ('' if mid else (xato or 'xato')[:150])


async def _tc_toplam_ish(ish, rejalar, test, guruh):
    """rejalar — [(num, kalit)]. Fon ishi: avval jadval (test emas), keyin 5 tadan parallel yuborish."""
    d = _TC_TOPLAM[ish]
    sem = asyncio.Semaphore(TC_TOPLAM_PARALEL)

    def yoz(nums, **kw):
        for n in nums:
            d['natija'][n] = dict(d['natija'].get(n) or {}, **kw)
        d['tayyor'] = sum(1 for v in d['natija'].values() if 'ok' in v)

    try:
        if not _TC_JOY.get('yuklandi'):
            await blok(tashco_yukla)
        bolimlar = {}
        for num, k in rejalar:
            bolimlar.setdefault(k, []).append(num)
        birlik = []   # [(nums, kalit, guruhmi)]
        for k, ns in bolimlar.items():
            if guruh and k != 'aksessuar' and len(ns) > 1:
                birlik += [(ns[i:i + TC_GURUH_MAX], k, True) for i in range(0, len(ns), TC_GURUH_MAX)]
            else:
                birlik += [([n], k, False) for n in ns]
        birlik = [(ns, k, g and len(ns) > 1) for ns, k, g in birlik]

        async def bir(ns, k, g):
            async with sem:
                if not test:
                    oklar = await asyncio.gather(*[blok(_tc_toplam_jadval, n, k) for n in ns])
                    yomon = [n for n, ok in zip(ns, oklar) if not ok]
                    if yomon:
                        yoz(yomon, ok=False, xato='Jadvalga yozilmadi', bolim=k)
                    ns = [n for n in ns if n not in yomon]
                    g = g and len(ns) > 1
                    if not ns:
                        return
                    _TC_JOY['reja_kerak'] = True
                    if g:
                        with _tc_qulf:
                            if _TC_JOY['h'] is not None:
                                _tc_tg_qoy(_TC_JOY['h'], ns)
                        d['tg_ozg'] = True
                mid, joy, xato = await blok(_tc_toplam_klon, ns, k, test, g)
                yoz(ns, ok=bool(mid) or not test, mid=mid or 0, joy=joy, xato=xato, bolim=k,
                    tg=(ns[0] if g and (mid or not test) else ''))
                logger.info(f"tashco to'plam {ish}: {'test ' if test else ''}{','.join(ns)} → {k}"
                            + (f" ({joy}{', guruh' if g else ''})" if mid else f' — {xato}'))

        await asyncio.gather(*[bir(ns, k, g) for ns, k, g in birlik])
        if d.get('tg_ozg'):
            await blok(tashco_saqla)
    except Exception as e:
        logger.error(f'tashco toplam {ish}: {type(e).__name__}: {_maxfiy(e)}')
        for v in d['natija'].values():
            if 'ok' not in v:
                v.update(ok=False, xato='Server xatosi')
    finally:
        d['tugadi'] = True
        d['tayyor'] = d['jami']
        d['sek'] = round(time.time() - d['ts'], 1)
        logger.info(f"tashco to'plam {ish}: tugadi {d['sek']} s — "
                    f"{sum(1 for v in d['natija'].values() if v.get('mid'))}/{d['jami']} klon/testga chiqdi")


async def tashco_toplam_endpoint(request):
    """4869: {initData, nums: [..], bolim: kalit | '' (har biri o'z bo'limi — bolimlar {num: kalit}), bolimlar, test, guruh}
    → darhol {ok, ish, jami}. Yuborish fonda."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        nums = [str(n).strip() for n in (data.get('nums') or []) if re.fullmatch(r'\d{1,6}', str(n).strip())]
        nums = list(dict.fromkeys(nums))
        if not nums or len(nums) > TC_TOPLAM_MAX:
            return web.json_response({'ok': False, 'error': f"1–{TC_TOPLAM_MAX} ta e'lon kerak"})
        bolim = str(data.get('bolim', '') or '').strip().lower()
        bm = data.get('bolimlar') if isinstance(data.get('bolimlar'), dict) else {}
        rejalar = []
        for n in nums:
            k = bolim or str(bm.get(n, '') or '').strip().lower()
            if k not in TASHCO_NOM:
                return web.json_response({'ok': False, 'error': f"№{n}: bo'lim noto'g'ri"})
            rejalar.append((n, k))
        test = data.get('test') is True
        hozir = time.time()
        for k in [k for k, v in _TC_TOPLAM.items() if v.get('tugadi') and hozir - v['ts'] > 3600]:
            _TC_TOPLAM.pop(k, None)
        ish = f'{int(hozir * 1000) % 100000000:x}'
        _TC_TOPLAM[ish] = {'jami': len(nums), 'tayyor': 0, 'natija': {n: {} for n in nums}, 'tugadi': False,
                           'ts': hozir, 'test': test}
        asyncio.create_task(_tc_toplam_ish(ish, rejalar, test, data.get('guruh') is True))
        return web.json_response({'ok': True, 'ish': ish, 'jami': len(nums)})
    except Exception as e:
        logger.error(f'tashco_toplam_endpoint: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


async def tashco_toplam_holat_endpoint(request):
    """4869: {initData, ish?} → {ok, holat: {jami, tayyor, natija, tugadi, sek} | None, tg: {num: vakil}}.
    tg — saytda guruhdagi e'longa belgi (ish berilmasa ham)."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        if not _TC_JOY.get('yuklandi'):
            await blok(tashco_yukla)
        d = _TC_TOPLAM.get(str(data.get('ish', '') or ''))
        holat = None
        if d:
            holat = {k: d.get(k) for k in ('jami', 'tayyor', 'natija', 'tugadi', 'sek', 'test')}
        tg = {}
        with _tc_qulf:
            for v, ns in ((_TC_JOY['h'] or {}).get('tg') or {}).items():
                for n in ns:
                    tg[n] = v
        return web.json_response({'ok': True, 'holat': holat, 'tg': tg, 'topilmadi': bool(data.get('ish')) and not d})
    except Exception as e:
        logger.error(f'tashco_toplam_holat: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


async def tashco_kor_endpoint(request):
    """4806.3: saytdagi «🔍 Proverka» — TashComp ko'rinishi. {initData, nums: [..≤20]} → {ok, kor: {num: shakl}, navbat: {kalit: [num]},
    belgili: N}. shakl — tashco_ish_shakl (Jasur oladiganning o'zi) + kalit, tanlangan (jadval `tashco`), faol, oxirgi, post.
    Faqat o'qiydi: hech narsa yuborilmaydi, ish berilmaydi, jadvalga yozilmaydi."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        nums = [str(n).strip() for n in (data.get('nums') or [])][:20]

        def ish():
            tashco_yukla()
            h = _TC_JOY['h'] or _tc_sukut()
            by_num, _ = elon_cache_hammasi()
            navbat = tashco_navbat(h, by_num)
            kor = {}
            for num in nums:
                if not re.fullmatch(r'\d{1,6}', num):
                    continue
                elon, models = elon_cache_get(num)
                if not elon:
                    continue
                tanlangan = tashco_bolim(elon)
                kalit = tanlangan or tashco_avto(elon, models)
                sh = tashco_ish_shakl(num, elon, kalit) or {'num': int(num), 'usul': 'b'}   # 'b' — kanal_rich bilan
                sh.update(kalit=kalit, tanlangan=bool(tanlangan), faol=elon_status(elon) == 'active',
                          oxirgi=int(float(h['log'].get(num, 0) or 0)),
                          post=post_havola(sh['kanal'], sh['kanal_mid']) if sh.get('kanal') else '')
                kor[num] = sh
            belgili = sum(1 for e in by_num.values() if tashco_bolim(e) and elon_status(e) == 'active')
            return {'ok': True, 'kor': kor, 'navbat': {k: [x[2] for x in v] for k, v in navbat.items()}, 'belgili': belgili}
        return web.json_response(await blok(ish))
    except Exception as e:
        logger.error(f'tashco_kor: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


def tashco_namuna(num):
    """4815: TashComp'ga ketadiganning o'zi (kanal posti forward, yo'q bo'lsa kanal_rich) — NUSXA (klon) guruhining o'sha
    bo'lim mavzusiga. TashComp'ning o'ziga hech qachon emas; ish berilmaydi, jadvalga yozilmaydi. (mid, kalit, xato)."""
    if not tashco_yukla():
        return None, '', 'holat yuklanmadi'
    elon, models = elon_cache_get(str(num))
    if not elon:
        return None, '', "e'lon topilmadi"
    h = _TC_JOY['h'] or _tc_sukut()
    kalit = tashco_bolim(elon) or tashco_avto(elon, models)
    chat = tashco_klon_id()
    thread = int(((h.get('klon') or {}).get('m') or {}).get(kalit) or 0)
    if not chat or not thread or chat == TASHCO_NISHON:
        return None, kalit, 'NUSXA guruh sozlanmagan (/tashco)'
    mid, _u, xato = _tc_post_yubor(chat, thread, elon, models, kalit)
    return mid, kalit, xato


async def tashco_namuna_endpoint(request):
    """4810: {initData, num} → {ok, mid, kalit} — faqat admin. Namuna NUSXA guruhga (tashco_namuna)."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        num = str(data.get('num') or '').strip()
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'ok': False, 'error': 'num'}, status=400)
        mid, kalit, xato = await blok(tashco_namuna, num)
        return web.json_response({'ok': bool(mid), 'mid': mid, 'kalit': kalit, 'xato': xato})
    except Exception as e:
        logger.error(f'tashco_namuna: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


async def tashco_taxmin_endpoint(request):
    """3828: «⭐ mos» — saytdagi bo'lim menyusi uchun har e'lonning taxminiy TashComp bo'limi (tashco_avto, hech narsa yozilmaydi).
    {initData, nums: [..]} → {ok, taxmin: {num: kalit}}."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        nums = [str(n).strip() for n in (data.get('nums') or [])][:200]
        taxmin = {}
        for num in nums:
            if not re.fullmatch(r'\d{1,6}', num):
                continue
            elon, models = await blok(elon_cache_get, num)
            if elon:
                taxmin[num] = tashco_avto(elon, models)
        return web.json_response({'ok': True, 'taxmin': taxmin})
    except Exception as e:
        logger.error(f'tashco_taxmin: {type(e).__name__}: {_maxfiy(e)}')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


def _cq_toast(cq_data):
    """answerCallbackQuery matni ('' — toast yo'q). Ishlovchisi ATAYLAB yo'q tugmalar bosilganda — nega hech narsa bo'lmagani.
    Epaqa: «🧪 NAMUNA» xabaridagi tugmalar (callback «namuna», 3214.1) bosilsa jim edi — endi tushuntiriladi."""
    if cq_data == 'bh:-':
        return "✔️ Bu bosqich bajarilgan — holat xabar matnida"
    if not KOLLAJ_YOQIQ and cq_data.startswith(('kollaj:', 'kg:')):
        return "🖼 Kollaj hozircha o'chiq"   # 3244
    if cq_data == 'namuna':
        return "🧪 Bu namuna — tugma ishlamaydi (haqiqiy xabardagisi ishlaydi)"
    return ''


async def handle_update(data):
    try:
        # BUGUN16 §1: «@bot …» — inline rejim
        if data.get('inline_query'):
            await inline_javob(data['inline_query'])
            return

        # BUGUN6 §2: kanalga yangi a'zo → faqat o'ziga ko'rinadigan xush kelibsiz (fonda — T1)
        if data.get('chat_member'):
            asyncio.create_task(blok(kanal_xush_kelibsiz, data['chat_member']))
            asyncio.create_task(blok(kanal_chiqdi, data['chat_member']))   # BUGUN147: qatnashchi kanaldan chiqdi
            mijoz_kanal_qayd(data['chat_member'])   # 3176: Mijozlar.kanal_obuna (faqat navbatga — tarmoqsiz)
            return

        # 3248: Nuqta tech kanalidagi YANGI post — sotuvdagi model topilsa adminga «🛒 Sotuvda» taklifi (fonda, T1)
        if data.get('channel_post'):
            asyncio.create_task(blok(nt_post_keldi, data['channel_post']))
            return

        message = data.get('message', {})
        text = message.get('text', '')
        chat_id = message.get('chat', {}).get('id')
        user = message.get('from', {})
        contact = message.get('contact')

        # B33 (BUGUN42): guruhda /guruh (faqat admin) — mavzularni ochadi. Sozlangan guruhda faqat admin xabari qabul
        # qilinadi; chat_id — mavzuli (Joy), javob o'sha mavzuga ketadi. Boshqa guruhlar — eskicha.
        guruhdan = False
        if message.get('chat', {}).get('type') in ('group', 'supergroup'):
            # 3428: TashkentComp (begona ochiq guruh) — bot u yerda hech narsaga javob bermaydi
            if tashco_guruhmi(message.get('chat')):
                return
            buyruq = text.split(' ')[0].split('@')[0]
            if buyruq == '/tashco':   # 3428: klon guruhda — 7 mavzu + boshqaruv paneli (faqat admin)
                if user.get('id') == ADMIN_ID:
                    asyncio.create_task(blok(tashco_sozla, chat_id, bool(message['chat'].get('is_forum')),
                                             Joy(chat_id, message.get('message_thread_id')), text.split()[1:3]))
                return
            if buyruq == '/aksessuar':   # 6209: aksessuar guruhi — mavzular (faqat admin)
                if user.get('id') == ADMIN_ID:
                    asyncio.create_task(blok(aks_sozla, chat_id, bool(message['chat'].get('is_forum')),
                                             Joy(chat_id, message.get('message_thread_id'))))
                return
            if tashco_klon_id() and chat_id == tashco_klon_id():
                return   # 3428: klon guruh — faqat /tashco
            if buyruq == '/guruh':
                if user.get('id') == ADMIN_ID and text.split()[1:2] == ['namuna']:   # 3214.1: fonda (T1 — 10 namuna + xulosa)
                    asyncio.create_task(blok(guruh_namuna, chat_id, Joy(chat_id, message.get('message_thread_id'))))
                elif user.get('id') == ADMIN_ID:
                    await blok(guruh_sozla, chat_id, bool(message['chat'].get('is_forum')),
                               Joy(chat_id, message.get('message_thread_id')),
                               text.split()[1:2] == ['yangi'])   # 3213.1: «/guruh yangi» — hammasi noldan
                return
            if GURUH.get('id') and chat_id == GURUH['id']:
                if user.get('id') != ADMIN_ID:
                    return
                guruhdan = True
                chat_id = Joy(chat_id, message.get('message_thread_id'))
                if text.startswith('/') and '@' in text.split(' ')[0]:
                    text = buyruq + text[len(text.split(' ')[0]):]
        adm = chat_id == ADMIN_ID or guruhdan

        cq = data.get('callback_query', {})
        if cq:
            cq_msg = cq.get('message', {})
            cq_chat = cq_msg.get('chat', {}).get('id')
            cq_user = cq.get('from', {})
            cq_adm = cq_user.get('id') == ADMIN_ID and admin_mi(cq_chat)
            if cq_adm and cq_chat != ADMIN_ID:
                cq_chat = Joy(cq_chat, cq_msg.get('message_thread_id'))
            cq_data = cq.get('data', '')
            cq_id = cq.get('id')
            if tashco_guruhmi(cq_msg.get('chat')):
                return   # 3428: TashkentComp'da bot hech narsaga javob bermaydi
            toast = _cq_toast(cq_data)
            await blok(req.post, f'{TG_API}/answerCallbackQuery',
                       json={'callback_query_id': cq_id, **({'text': toast} if toast else {})}, timeout=5)
            if cq_data == 'kk_qatnash' and cq_chat:   # BUGUN147: /start dagi konkurs bloki tugmasi
                await start_konkurs_flow(cq_chat, cq_user)
            if cq_data.startswith('yon:') and cq_chat:   # BUGUN213: oddiy /start dagi 3 yo'nalish tugmasi
                await blok(yonalish_post, cq_chat, cq_data[4:])
            if cq_data == 'check_member' and cq_chat:
                yet = await blok(yetishmagan_kanallar, cq_chat)
                if not yet:
                    await start_konkurs_flow(cq_chat, cq_user)
                else:
                    await blok(send_msg, cq_chat,
                        "❌ Hali a'zo emassiz! Avval kanallarga a'zo bo'ling.\n"
                        "❌ Вы ещё не подписаны! Сначала подпишитесь на каналы.",
                        {"inline_keyboard": azo_kanal_tugmalari(yet) + [
                            [{"text": "✅ A'zo bo'ldim", "callback_data": "check_member"}]
                        ]})
            # 3452: konkurs natijasi — «📢 Asosiy kanalga e'lon» / «📨 Xabarlarni hozir» (faqat admin)
            if cq_data.startswith('kkk:') and cq_adm:
                asyncio.create_task(konkurs_kanal_elon(cq_data[4:], cq_chat))
            if cq_data.startswith('kkr:') and cq_adm:   # 3462: «✅ Ko'rdim»
                asyncio.create_task(_kk_korildi_tugma(cq_data[4:], cq_chat))
            if cq_data.startswith('kkx:') and cq_adm:
                asyncio.create_task(konkurs_tugat_va_yetkaz(cq_data[4:], False, 'Owner: xabarlar hozir', 'xabar_tugma',
                                                            cq_chat))
            # 3452: yangi telefon / kamera — «📣 Kanalga yuborish» taklifi (faqat admin)
            if cq_data.startswith(('apost:', 'apost_no:')) and cq_adm:
                asyncio.create_task(blok(avto_post_tugma, cq_chat, cq_msg.get('message_id'), cq_data))
            # G11.2: /toplam va /katalog tasdiqi (faqat admin lichkasi)
            if cq_data.startswith(('kanal_ok:', 'kanal_no:')) and cq_adm:
                asyncio.create_task(blok(kanal_tasdiq, cq_chat, cq_data.split(':', 1)[1], cq_data.startswith('kanal_ok:')))
            # 3319: konkurs anonsi tasdiqi (faqat admin lichkasiga keladi)
            if cq_data.startswith(('kpost_ok:', 'kpost_no:')) and cq_adm:
                asyncio.create_task(konkurs_post_tugma(cq_chat, cq.get('message', {}).get('message_id'), cq_data))
            # B28: «🖼 Kollajga o'tkazish» / «🎞 Slaydga qaytarish» (faqat admin); 3238: Kollajlar mavzusidagi «✅ Kanalda shunga o'tkazish» / «↩»
            if cq_data.startswith(('kollaj:', 'slayd:', 'kg:', 'kgq:')) and cq_adm:
                asyncio.create_task(blok(kollaj_almashtir, cq_chat, cq.get('message', {}).get('message_id'), cq_data))
            # 3248: Nuqta tech posti — «✅ Qo'sh» / «✖ Kerak emas» (📢 Postlar mavzusi)
            if cq_data.startswith(('nts:ok:', 'nts:no:')) and cq_adm:
                asyncio.create_task(blok(nt_tugma_bosildi, cq_chat, cq_msg.get('message_id'), cq_data))
            # BUGUN208: «🔓 Bronni bekor qilish» (faqat admin lichkasi)
            if cq_data.startswith('cs:') and cq_adm:   # 4825: «⏳ Chala qoldi» — ✅ Sotildi / Yo'q / raqamsiz / bekor
                asyncio.create_task(blok(_chala_tugma_ish, cq_chat, cq_msg.get('message_id'), cq_data))
            if cq_data.startswith('bo:') and cq_adm:   # 4651: ochiq buyurtmalar ro'yxati — 📦 / ❌
                asyncio.create_task(ochiq_tugma(cq_chat, cq_msg, cq_data))
            if cq_data.startswith('bkb:') and cq_adm:   # 4868: «❌ Buyurtmani bekor qilish» — tasdiq bilan
                asyncio.create_task(bkb_tugma(cq_chat, cq_msg, cq_data))
            if cq_data.startswith('bron_och:') and cq_adm:
                asyncio.create_task(bron_bekor_tugma(cq_chat, cq_data))
            # BUGUN227: buyurtma holati — «✅ To'lov keldi» / «🚚 Yo'lda» / «📦 Yetkazildi» (faqat admin lichkasi)
            # 3301: «🚚 Yo'lda» — avval isbot so'raladi; bhy: — savol tagidagi «O'tkazib yuborish» / «Bekor»
            if cq_data.startswith('bh:') and cq_adm:
                asyncio.create_task((buyurtma_yolda_soroq if cq_data.startswith('bh:yolda:') else buyurtma_holat_tugma)(
                    cq_chat, cq.get('message', {}).get('message_id'), cq_data, cq.get('message') or {}))
            if cq_data.startswith('bht:') and cq_adm:   # 4895: «Mijoz to'ladimi?»
                asyncio.create_task(qarz_tugma(cq_chat, cq.get('message', {}).get('message_id'), cq_data, cq.get('message') or {}))
            if cq_data.startswith('bhy:') and cq_adm:
                asyncio.create_task(buyurtma_yolda_tugma(cq_chat, cq.get('message', {}).get('message_id'), cq_data,
                                                         cq.get('message') or {}))
            # BUGUN252 §4: «№213 sotilgan — baribir qo'shaymi?» (🖼 Rasmlar mavzusi)
            if cq_data.startswith(('rqo:', 'rqy:')) and cq_adm:
                asyncio.create_task(blok(rasm_baribir_tugma, cq_chat, cq_msg.get('message_id'), cq_data))
            # B34: «🗑 Postni o'chirish» (faqat admin lichkasi)
            if cq_data.startswith('pochir') and cq_adm:
                asyncio.create_task(blok(post_ochir_tugma, cq_chat, cq.get('message', {}).get('message_id'), cq_data))
            # BUGUN296: mijoz — «🧾 To'landim — chek yuborish» (chk:) va «bu chek qaysi buyurtma?» (chm:); faqat o'z lichkasida
            if cq_data.startswith(('chk:', 'chm:')) and cq_user.get('id') and cq_chat == cq_user.get('id'):
                asyncio.create_task(chek_tugma(cq_user['id'], cq_data, cq_user))
            # 3262: mijoz — baho yulduzi (bb:) va «Yozmayman» (bbn:), faqat o'z lichkasida; admin — «✅ Chiqarish» / «❌» / «🙈» (shm:)
            if cq_data.startswith(('bb:', 'bbn:')) and cq_user.get('id') and cq_chat == cq_user.get('id'):
                asyncio.create_task(blok(_sharh_tugma_ish, cq_user['id'], cq_chat, cq_msg.get('message_id'), cq_data))
            if cq_data.startswith('shm:') and cq_adm:
                asyncio.create_task(blok(_sharh_mod_ish, cq_chat, cq_msg.get('message_id'), cq_data))
            return

        if not chat_id:
            return

        # 3428 / 4242: /tashco lichkada (faqat Owner) — TashkentComp holati va amallari, oddiy matn (panel yo'q)
        if not guruhdan and chat_id == ADMIN_ID and user.get('id') == ADMIN_ID and text.split(' ')[0].split('@')[0] == '/tashco':
            asyncio.create_task(blok(tashco_buyruq, chat_id, text.split()[1:2]))
            return

        # 4825: «⏳ Chala qoldi» → «📞 Raqam yo'q» savoliga javob (raqam)
        if adm and user.get('id') == ADMIN_ID and chat_id == ADMIN_ID:
            ck = _chala_tel_javobmi(message, text)
            if ck:
                asyncio.create_task(blok(_chala_tel_qabul, chat_id, ck[0], ck[1], text))
                return

        # 3301: «🚚 Yo'lda» bosilgan, isbot kutilmoqda — rasm-e'lon / istak javobidan OLDIN
        if adm and user.get('id') == ADMIN_ID:
            yk = _yolda_javobmi(chat_id, message, text)
            if yk:
                if yk is not _YOLDA_YUT:
                    asyncio.create_task(yolda_isbot_qabul(chat_id, message, yk))
                return

        # BUGUN10 §3b: admin «🔔 Yangi istak» xabariga reply qilsa — javob mijozga (rasm-e'lon yasashdan OLDIN
        # tekshiriladi: istakka rasm bilan javob chala e'lon bo'lib qolmasin). Buyruqlar (/…) — eski yo'lda. Fonda (T1).
        if adm and message.get('reply_to_message') and not text.startswith('/'):
            manzil = istak_javob_manzil(message.get('reply_to_message'))
            if manzil:
                asyncio.create_task(blok(istak_javob_yubor, chat_id, message, manzil))
                return

        # BUGUN252 §4: «🖼 Rasmlar» mavzusi — e'lon ochilmaydi (rasm omborga); buyruqlar (/…) — eski yo'lda
        if guruhdan and rasmlar_mavzusi(chat_id) and not text.startswith('/'):
            await handle_rasmlar_xabar(chat_id, message)
            return

        # BUGUN296: lichkada rasm / fayl — mijozning cheki (admin bo'lsa — faqat o'zi «chek kutilmoqda» qo'ygan bo'lsa,
        # ya'ni sinab ko'rayotgan bo'lsa; aks holda admin rasmi eskicha e'lon yaratadi).
        # 3386: «chek kutilmoqda» (To'landim bosilgan) yoki chek qabul qilingach 30 daqiqa (qo'shimcha) — HAR QANDAY xabar (matn, ovoz,
        # video, stiker, joylashuv…) ham chek: rad etilmaydi, buyurtmaga bog'lanib adminga boradi. Buyruq (/…), eski tugma, faol
        # konkursga qo'lda yozilgan telefon — o'z yo'lida; sharh (yulduzdan keyingi matn) kutilsa — qo'shimcha emas, sharh.
        if (message.get('chat', {}).get('type') == 'private' and user.get('id') == chat_id and _chek_mazmun(message)
                and not text.startswith('/') and not _eski_tugmami(text)):
            chek_kod = await blok(_chek_oyna, chat_id)
            if _chek_fayl(message) is not None and (not adm or chek_kod == 'kut'):
                asyncio.create_task(chek_qabul(chat_id, user, message))
                return
            if (chek_kod and (not adm or chek_kod == 'kut') and chat_id not in user_states
                    and (chek_kod == 'kut' or not _sharh_kutyapti(chat_id))
                    and not (text and _phone_ok(text) and await tiklash_holati(chat_id, user))):
                asyncio.create_task(chek_qabul(chat_id, user, message))
                return

        # 3262: yulduz bosilgach 30 daqiqa ichidagi matn — sharh. Konkurs raqami, e'lon raqami, eski tugma — o'z yo'lida
        if (text and not text.startswith('/') and message.get('chat', {}).get('type') == 'private' and user.get('id') == chat_id
                and chat_id not in user_states and not _elon_num_from_text(text) and not _eski_tugmami(text)):
            sharh_order = _sharh_kutyapti(chat_id)
            if sharh_order:
                asyncio.create_task(blok(_sharh_matn_qabul, chat_id, sharh_order, text))
                return

        # ── ADMIN rasm yuborsa ──
        photo = message.get('photo')
        if photo and adm:
            largest = photo[-1]  # eng katta o'lcham
            file_id = largest.get('file_id', '')
            mgid = message.get('media_group_id')
            # #6.5: Konkurs sovrin rasmi rejimida bo'lsa — elon emas, sovrin rasmi saqlaymiz
            st = user_states.get(chat_id, {})
            if st.get('step') == 'konkurs_photo':
                await handle_konkurs_photo(chat_id, file_id, mgid)
                return
            # Aks holda — eski logika: chala elon yaratamiz
            await handle_admin_photo(chat_id, file_id, mgid, message.get('message_id', 0))
            return

        # 4816: buyruq — birinchi so'z aniq (ilgari startswith: «/statXYZ» ham /stat, «/elonlar» ham /elon edi)
        buyruq0 = text.split()[0].split('@')[0] if text.split() else ''
        if buyruq0 in ('/yubor', '/elon'):
            if not adm:
                return
            await send_new_elons(chat_id, text)
            return

        # B34 (BUGUN42): demo saytni Telegram ICHIDA ochish tugmasi — «📣 Yuborish» (B29) initData bilan ishlaydi, oddiy
        # brauzerda initData yo'q. Manzil faqat Render env DEMO_URL da (repo ochiq — demo havolasi kodga yozilmaydi).
        if buyruq0 == '/demo' and adm:
            demo = os.environ.get('DEMO_URL', '').strip()
            if not demo.startswith('https://'):
                await blok(send_msg, chat_id, "DEMO_URL sozlanmagan (Render → Environment → DEMO_URL = demo sayt manzili, https://…).")
            else:
                await blok(send_msg, chat_id, "🧪 Demo sayt — Telegram ichida (admin):",
                           {"inline_keyboard": [[{"text": "🧪 Demo'ni ochish", "web_app": {"url": demo}}]]})
            return

        # G11.0: Rich Message sinovi — faqat admin, faqat lichka + TEST kanal. Fonda (T1).
        if text.split(' ')[0].split('@')[0] in ('/richtest', '/testpost') and adm:   # 3227: /testpost — xuddi shu
            m_num = re.search(r'\d{1,6}', text)
            if not m_num:
                await blok(send_msg, chat_id, "Foydalanish: /testpost 248 (yoki /richtest 248) — faqat test kanalga")
                return
            asyncio.create_task(blok(richtest, chat_id, m_num.group(0)))
            return

        # G11.2: kanal buyruqlari (admin). Fonda (T1).
        if adm and text.split(' ')[0] in ('/toplam', '/katalog', '/post', '/yana', '/postochir'):
            cmd = text.split(' ')[0]
            m_num = re.search(r'\d{1,6}', text[len(cmd):])
            if cmd == '/toplam':
                asyncio.create_task(blok(kanal_taklif, chat_id, 'toplam'))
            elif cmd == '/katalog':
                asyncio.create_task(blok(kanal_taklif, chat_id, 'katalog'))
            elif not m_num:
                await blok(send_msg, chat_id, f"Foydalanish: {cmd} 248")
            else:
                asyncio.create_task(kanal_buyruq(chat_id, cmd, m_num.group(0)))
            return

        # 3248: bot Nuqta tech kanalida admin va «Xabarlarni tahrirlash» huquqi bormi
        if adm and text.split() and text.split()[0].split('@')[0] == '/nt_huquq':
            asyncio.create_task(blok(lambda: send_msg(chat_id, nt_huquq_matn())))
            return

        # 3184.5: kanalga ommaviy yuborish (eski e'lonlar) va 15 kunlik tomchi holati — fonda
        if adm and text.split() and text.split()[0].split('@')[0] in ('/ommaviy', '/tomchi'):
            asyncio.create_task(blok(kanal_navbat_buyruq, chat_id, text))
            return

        # F1: do'kon hisoboti. Fonda — Sheets hisobi sekin, webhook kutmasin (T1).
        if buyruq0 == '/stat' and adm:
            asyncio.create_task(handle_stat(chat_id, text))
            return

        if buyruq0 in ('/tozala', '/tozala_test') and adm:
            # Fonda ishlaydi — Telegram javobni kutmasin (aks holda buyruqni qayta yuboradi)
            asyncio.create_task(handle_tozala(chat_id, text))
            return

        # BUGUN108: konkurs boshqaruvi (holat, tugatish, bekor, davom, tarqatma) — fonda
        if adm and text.split() and text.split()[0].split('@')[0] in _KK_BUYRUQLAR:
            asyncio.create_task(konkurs_buyruq(chat_id, text))
            return
        # BUGUN137: rebrending xabari (eski bot nomidan) — /forwardxabari, /rebrending sinov | hammaga — fonda
        if adm and text.split() and text.split()[0].split('@')[0] in _REBREND_BUYRUQLAR:
            asyncio.create_task(rebrend_buyruq(chat_id, text))
            return

        if text.startswith('/start'):
            parts = text.split(' ', 1)
            deep = parts[1].strip() if len(parts) > 1 else ''
            # BUGUN173: yangi botga /start → Mijozlar.yangi_bot (fonda; 7:30 konkurs e'lonidan chetda qoladi)
            # 3176: + manba — /start parametri (konkurs posti, e'lon…); chek_<raqam> — buyurtma raqami, manba emas
            if message.get('chat', {}).get('type') == 'private':
                asyncio.create_task(mijoz_bot_qayd(user, 'yangi', manba='' if deep.startswith('chek_') else
                                                   'kirish' if deep.startswith('kirish_') else deep))
                if user.get('id'):
                    _fonda(_yetmagan_yubor, user['id'])   # 4895: endi yozsa bo'ladi — yetmagan xabar
            if deep.startswith('kirish_') and message.get('chat', {}).get('type') == 'private' and user.get('id'):
                # 4841: brauzerdagi saytda «Telegram orqali kirish» → kod shu akkauntga bog'lanadi, sayt /veb_kirish dan oladi
                ok = veb_kirish_bogla(deep[7:], user)
                ru = _chek_tel_til(user) == 'ru'
                if ok and not _admin_mi(user['id']) and not _mijoz_ol(user['id'])['tels'].get('akkaunt'):
                    # 4897: raqami yo'q — konkursdagi «Raqamni ulashish» tugmasi; raqam profilga tushadi, sayt o'zi oladi
                    sayt_kontakt_kut(user['id'], javob=True)
                    await blok(send_msg, chat_id,
                               '✅ Вы вошли — поделитесь номером и вернитесь на сайт' if ru else
                               '✅ Kirdingiz — raqamni ulashib, saytga qayting',
                               {'keyboard': [[{'text': '📱 Поделиться номером' if ru else '📱 Raqamni ulashish',
                                               'request_contact': True}]], 'resize_keyboard': True, 'one_time_keyboard': True})
                    return
                await blok(send_msg, chat_id, ('✅ Вы вошли — вернитесь на сайт' if ru else '✅ Kirdingiz — saytga qayting') if ok else
                           ('⌛ Ссылка устарела — нажмите «Войти» на сайте ещё раз' if ru else "⌛ Havola eskirgan — saytda «Kirish» ni qayta bosing"))
            elif deep.startswith('chek_') and message.get('chat', {}).get('type') == 'private' and user.get('id'):
                # BUGUN296: saytdagi «🧾 To'landim — chek yuborish» → ?start=chek_<buyurtma raqami> (konkurs / hub chiqmaydi)
                asyncio.create_task(chek_boshla(user['id'], user, deep[5:].upper()))
            elif deep in ('konkurs', 'konkurs_y'):
                if deep == 'konkurs_y' and user.get('id'):   # BUGUN147: saytda logo 3 marta — yashirin konkursga kalit
                    _kk_kalitli.add(user['id'])
                await start_konkurs_flow(chat_id, user)
            else:
                # BUGUN213: payload YO'Q + lichka → 3 yo'nalish; maxsus havolali (?start=<payload>) — eskicha, 3 yo'nalishsiz
                # BUGUN224: ?start=mobile | y_mobile (kanal havolasi) — o'sha yo'nalishni ochadigan bitta tugma
                if deep in YON_PAYLOAD and message.get('chat', {}).get('type') == 'private':
                    await blok(send_yon_tugma, chat_id, YON_PAYLOAD[deep])
                elif not deep and message.get('chat', {}).get('type') == 'private':
                    await blok(send_bot_hub, chat_id)
                else:
                    await blok(send_start, chat_id)
                # BUGUN147: aktiv va ochiq konkurs bo'lsa — konkurs xabari (fonda, /start kechikmasin)
                if message.get('chat', {}).get('type') == 'private':
                    asyncio.create_task(blok(konkurs_start_xabari, chat_id))

        elif text == '/konkurs':
            # ADMIN: sovrin rasmi yig'ish rejimi (hech narsa demay rasm kutadi).
            # Oddiy mijoz: konkursda qatnashish flow'i.
            if adm:
                user_states[chat_id] = {'step': 'konkurs_photo'}
                # Javob matni YO'Q — bot jimgina rasm kutadi (docx #9)
            else:
                await start_konkurs_flow(chat_id, user)

        elif text == '/ochiq' and adm:   # 4651: ochiq buyurtmalar ro'yxati — hozir
            asyncio.create_task(blok(_ochiq_yubor, chat_id))

        elif text == '/konkursyuborish' and adm:
            # ADMIN: aktiv konkurs anonsi — avval lichkaga, kanalga «✅» dan keyin (3319; fonda — T1)
            asyncio.create_task(konkurs_post_korsat(chat_id))

        elif text == '/konkurstimer' and adm:
            # Admin zaxira: aktiv konkurs taymerini qayta o'rnatadi + holatni ko'rsatadi
            # (taymer — faqat signal; tugatishda baribir jadvaldagi holat tekshiriladi — BUGUN108)
            _konkurs_cache['data'] = None
            _konkurs_cache['time'] = 0
            k = await blok(get_konkurs)
            r = konkurs_taymer_qoy(k)
            kid = html_escape(str((k or {}).get('id', '')))
            if r in ('qoyildi', 'bor'):
                end = _parse_end_time(k.get('end_time'))
                taymer = "o'rnatildi" if r == 'qoyildi' else "allaqachon bor"
                await blok(send_msg, chat_id,
                    f"✅ Aktiv konkurs: {kid}\n"
                    f"🎁 {html_escape(k.get('prize', ''))}\n"
                    f"⏰ Tugash: {_kk_vaqt(end)} (Toshkent)\n"
                    f"⏳ Taymer {taymer} — tugashdan {KONKURS_KORISH_S // 60} daqiqa oldin g'olib tanlanadi (qo'shilish "
                    f"yopiladi), natija sizga «✅ Ko'rdim» bilan; kanalga — tugash vaqtida o'zi. "
                    f"Sizga eslatma: 1 soat, 30 va 15 daqiqa qolganda.\n"
                    f"Holat: /konkursholat")
            elif r == 'kechikdi':
                await blok(send_msg, chat_id,
                    f"⚠️ Konkurs {kid}: tugash vaqti 6 soatdan ko'p o'tgan — o'zim tugatmayman.\n"
                    f"Tugatish: /konkurstugat {kid}\nBekor qilish: /konkursbekor {kid}")
            elif r == 'muddatsiz':
                await blok(send_msg, chat_id, "ℹ️ Aktiv konkursning tugash vaqti belgilanmagan.")
            else:
                await blok(send_msg, chat_id, "ℹ️ Hozircha aktiv konkurs yo'q.")

        elif contact and (_sk := sayt_kontakt_ol(user.get('id'))):
            # 4897: raqam saytdan (requestContact) yoki «kirish_» tugmasidan — konkurs javobi ketmaydi
            _tel = kontakt_ozi(contact, user.get('id'))
            if _tel:
                await blok(_mijoz_tel_qosh, user['id'], _tel, 'konkurs')
            if _sk['javob']:
                ru = _chek_tel_til(user) == 'ru'
                if _tel:
                    await blok(send_msg, chat_id, '✅ Готово — вернитесь на сайт' if ru else '✅ Tayyor — saytga qayting',
                               {'remove_keyboard': True})
                else:   # begona kontakt — o'ziniki kerak, tugma turaveradi
                    sayt_kontakt_kut(user['id'], javob=True)
                    await blok(send_msg, chat_id, '📱 Нужен ваш номер — нажмите кнопку ниже' if ru else
                               "📱 O'z raqamingiz kerak — pastdagi tugmani bosing")

        elif contact:
            # E3: bot qayta yonganda `user_states` yo'qoladi. Ilgari mijoz raqam
            # ulashsa bot JIM qolardi. Endi holat aktiv konkursdan tiklanadi.
            if chat_id not in user_states and not await tiklash_holati(chat_id, user):
                await blok(send_msg, chat_id,
                    "😕 Hozirda aktiv konkurs yo'q.\n"
                    "😕 Сейчас нет активного розыгрыша.")
                return
            await handle_phone(chat_id, contact.get('phone_number', ''), user)

        elif text and chat_id in user_states and user_states[chat_id].get('step') != 'konkurs_photo':
            # Admin konkurs rasm rejimida matn yozsa — telefon deb qabul qilmaymiz
            await handle_phone(chat_id, text, user)

        elif text and not text.startswith('/'):
            # F5: «№199» / «199» — e'lon kartasi
            elon_num = _elon_num_from_text(text)
            if elon_num:
                await blok(send_elon_card, chat_id, elon_num)
            elif _phone_ok(text) and await tiklash_holati(chat_id, user):
                # E3: mijoz raqamni QO'LDA yozgan (tugmasiz) va aktiv konkurs bor
                await handle_phone(chat_id, text, user)
            elif message.get('chat', {}).get('type') == 'private' and _eski_tugmami(text):
                # BUGUN226: eski reply-klaviatura tugmasi — yangi 3 tugmali /start xabari, eski klaviatura yopiladi
                await blok(eski_mijoz_javob, chat_id)
            elif not guruhdan:   # B33: guruhda (admin o'zi yozgan izoh) — jim
                # E4: noma'lum xabar — ilgari bot umuman javob bermasdi
                # BUGUN226: lichkada — eski klaviatura yopiladi, tugmalar — yangi 3 yo'nalish (web_app)
                lichka = message.get('chat', {}).get('type') == 'private'
                if lichka:
                    await blok(eski_klaviatura_olib_tashla, chat_id)
                await blok(send_msg, chat_id, NOMALUM_XABAR, BOT_HUB_KB if lichka else START_KB)
    except Exception as e:
        # 4816: qayerda buzilgani ko'rinsin — xato turi va oxirgi qator (to'liq traceback emas: unda token bo'lishi mumkin)
        tb = traceback.extract_tb(e.__traceback__)
        joy = f' @{tb[-1].lineno} {tb[-1].name}' if tb else ''
        logger.error(f'handle_update: {type(e).__name__}{joy}: {_maxfiy(e)[:300]}')


# E4: noma'lum xabarga javob. Mijoz botga yozsa hech narsa kelmasligi — eng
# yomon taassurot: «bot ishlamayapti» degani.
NOMALUM_XABAR = (
    "🇺🇿 Tushunmadim 🙂 Smartfonlarni ko'rish uchun pastdagi tugmani bosing.\n"
    "E'lon raqamini yozsangiz (masalan <b>199</b>) — o'sha e'lonni ko'rsataman.\n"
    "Konkurs uchun: /konkurs\n\n"
    "🇷🇺 Не понял 🙂 Нажмите кнопку ниже, чтобы посмотреть смартфоны.\n"
    "Напишите номер объявления (например <b>199</b>) — покажу его.\n"
    "Розыгрыш: /konkurs"
)


def _phone_ok(s):
    """Matn telefon raqamiga o'xshaydimi (E2).

    Ilgari `handle_phone` ISTALGAN matnni raqam deb qabul qilardi: «salom» ham
    Sheets'ga ishtirokchi telefoni bo'lib tushardi va g'olib aniqlashda o'sha
    qator chiqardi.
    """
    t = str(s or '').strip()
    if not t or len(t) > 25:
        return False
    if not re.fullmatch(r'\+?[\d\s\-()]{9,25}', t):
        return False
    return len(re.sub(r'\D', '', t)) >= 9


def _elon_num_from_text(s):
    """«199», «№199», «#199» → 199. Aks holda None (F5)."""
    m = re.fullmatch(r'\s*[№#]?\s*(\d{1,6})\s*', str(s or ''))
    return m.group(1) if m else None


async def tiklash_holati(chat_id, user):
    """E3: aktiv konkursdan `user_states` ni tiklaydi. Konkurs yo'q — False."""
    if chat_id in user_states:
        return True
    if _admin_mi(chat_id) or _admin_mi(user.get('id')):   # 4266: admin — konkurs raqami so'ralmaydi
        return False
    k = await blok(get_konkurs)
    if not k or not k.get('id') or not _kk_aktivmi(k) or not _kk_korsatsinmi(k, user.get('id', chat_id)):
        return False
    user_states[chat_id] = {
        'step': 'phone',
        'konkurs_id': k['id'],
        'prize': k.get('prize', ''),
        'user_id': user.get('id', chat_id),
        'username': user.get('username', ''),
    }
    return True

def fetch_elon_by_num(num):
    """Sheets'dan bitta elon + modellar ma'lumotini oladi."""
    try:
        r = req.get(f'{SHEET_URL}?action=getElon&num={num}', timeout=15).json()
        if r.get('ok'):
            return r.get('elon'), r.get('models_by_id', {})
    except Exception as e:
        logger.error(f'fetch_elon_by_num: {e}')
    return None, {}


def preview_elon_to_admin(num, admin_chat):
    """«Menga yuborish»: bot e'lonni FAQAT adminga (lichkaga) yuboradi:
      1) OLX matni — nusxalab OLX'ga joylash uchun
      2) Kanal eloni — rich (kanal posti bilan bir xil, narx — bullet) + premium emoji (kanalga qo'lda joylash uchun; 3199)

    Kanalga hech narsa yuborilmaydi. D2 qarori (2026-09-04): avtomatik kanal
    tizimi QAYTARILMADI — kanalni admin qo'lda boshqaradi, chunki bot edit
    qilganda kanaldagi premium emoji yo'qoladi. Shu sabab
    publish_elon_to_channel / update_channel_elon / save_channel_msg_id
    funksiyalari butunlay olib tashlandi (o'lik kod qoldirilmaydi).

    Funksiya SINXRON — `blok()` orqali alohida ipda chaqiriladi (E1).
    """
    elon, models = fetch_elon_by_num(num)
    if not elon:
        send_msg(admin_chat, f"❌ №{num} elon topilmadi.")
        return
    _, text, entities = build_elon(elon, models)   # premium emoji lichkaga chiqadi
    images = [belgili(t, j) for t, j in rasm_joylari(elon)]   # A26 (K2): OLX'ga ketadigan rasmlar — suv belgisi bilan

    # ── 1) OLX MATNI (avval — #5) ──
    _, olx_text = build_olx_text(elon, models)
    try:
        req.post(f'{TG_API}/sendMessage', json={
            'chat_id': admin_chat,
            'text': "🟢 OLX UCHUN MATN — nusxalab OLX'ga joylang 👇",
        }, timeout=8)
        req.post(f'{TG_API}/sendMessage', json={
            'chat_id': admin_chat,
            'text': olx_text,
        }, timeout=10)
    except Exception as e:
        logger.error(f'OLX send: {e}')

    # ── 2) KANAL ELONI (keyin — premium emoji bilan, forward/joylash uchun) ──
    # 3199 (Owner, 2026-10-26): kanal ko'rinishi — rich (kanal posti bilan bir xil; 3200 dan narx — bullet), premium emoji bilan: Telegram
    # custom emoji'ni lichka / guruhga ruxsat beradi (bot egasi Premium), kanalga — yo'q. 1-rasm: logo + «›››» belgisi.
    # Rich rad etilsa — eski caption + albom (quyida).
    send_msg(admin_chat, "📋 <b>KANAL ELONI</b> — Kanalga joylashingiz mumkin 👇")
    mid, xato = send_rich(admin_chat, build_rich_html(elon, models, premium=True, belgi=True))
    if mid:
        return
    logger.warning(f"preview №{num}: rich rad etildi ({xato}) — eski ko'rinish")
    res = send_elon_with_photos(admin_chat, text, entities, images)
    if not res:
        send_msg(admin_chat, "❌ Kanal elonini yuborishda xatolik.")


# F5: mijoz «199» yoki «№199» deb yozsa — o'sha e'lonning kartasi + tugma.
# Kanaldan kelgan mijoz uchun eng qisqa yo'l: raqamni ko'rdi → botga yozdi →
# rasm, narx va «Saytda ochish» tugmasi keldi.
def send_elon_card(chat_id, num):
    elon, models = fetch_elon_by_num(num)
    holat = elon_status(elon) if elon else 'deleted'
    if not elon or holat in ('deleted', 'waited'):
        send_msg(chat_id,
            f"🔍 №{num} e'lon topilmadi.\n"
            f"🔍 Объявление №{num} не найдено.",
            START_KB)
        return
    model = models.get(str(elon.get('specId', '')), {}) if isinstance(models, dict) else {}
    nom = html_escape(elon_nomi(elon, model, 'uz'))   # G12: e'lonning o'z nomi
    xotira = html_escape(elon_qavs(elon))   # BUGUN260-7: xotira + xususiyat
    rang = html_escape(clean_color(elon.get('color', '')))
    narx = str(elon.get('price', '') or '').replace('.0', '')
    cond_uz, cond_ru, cond_emoji = holati_matni(elon.get('condition', 'used'),
                                                str(elon.get('cycle', '') or '').replace('.0', ''))
    qatorlar = [f"📱 <b>{nom}</b>" + (f" ({xotira})" if xotira else '') + (f" {rang}" if rang else ''),
                f"№{num}",
                '']
    qatorlar.append(f"{cond_emoji} {cond_uz} / {cond_ru}")
    if holat == 'sold':
        qatorlar.append("❗️ <b>QOLMADI / НЕТ В НАЛИЧИИ</b>" if tugadi_matni(elon) == 'QOLMADI' else "❗️ <b>SOTILDI / ПРОДАНО</b>")
    else:
        qatorlar.append(f"💰 <b>{narx}$</b>")
        if soni_qatori(elon):
            qatorlar.append(soni_qatori(elon))   # B13: «📦 5 dona bor / 5 шт.»
    matn = "\n".join(qatorlar)

    images = images_of(elon)   # B36: suv belgisi joyi kesilgan toza manzil
    kb = {"inline_keyboard": [[{
        "text": "🛍 Saytda ochish / Открыть на сайте",
        "url": f"https://t.me/{BOT_USERNAME}?startapp=elon_{num}"
    }]]}
    rasm = images[0] if images else ''
    if rasm:
        try:
            r = req.post(f'{TG_API}/sendPhoto', json={
                'chat_id': chat_id, 'photo': rasm, 'caption': matn,
                'parse_mode': 'HTML', 'reply_markup': kb
            }, timeout=15)
            if r.status_code == 200 and r.json().get('ok'):
                return
        except Exception as e:
            logger.error(f'send_elon_card photo: {e}')
    send_msg(chat_id, matn, kb)


async def _json_tana(request):
    try:
        data = await request.json()
    except Exception:
        return None
    return data if isinstance(data, dict) else None


_KS_OXIRGI = [0.0]   # 4816: /konkurs_started oxirgi chaqiruv vaqti


async def konkurs_started_endpoint(request):
    """Sayt konkursni 'active' qilganda — bot tugash taymerini o'rnatadi. Tana kerak emas — signal yetarli:
    konkurs jadvaldan qayta o'qiladi (BUGUN108). 4816: tekshiruvsiz ochiq — tez-tez chaqirib jadvalni qiynamasin: 15 s da 1."""
    now = time.time()
    if now - _KS_OXIRGI[0] < 15:
        return web.json_response({'ok': True, 'taymer': None, 'kech': True})
    _KS_OXIRGI[0] = now
    try:
        _konkurs_cache['data'] = None
        _konkurs_cache['time'] = 0
        k = await blok(get_konkurs)
        return web.json_response({'ok': True, 'taymer': konkurs_taymer_qoy(k)})
    except Exception as e:
        logger.error(f'konkurs_started: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def notify_endpoint(request):
    """Sayt «konkurs tugadi» deydi. 🔴 BUGUN108: tanadagi g'oliblar / matnga ISHONILMAYDI (ilgari istalgan odam
    istalgan «g'olib» xabarini yubora olardi) — faqat konkurs id. Bot holatni jadvaldan oladi va navbatdagi
    xabarlarni yetkazadi; aktiv konkursni bu signal TUGATMAYDI, ikki marta kelsa — ikkinchi xabar ketmaydi."""
    data = await _json_tana(request)
    kid = str((data or {}).get('konkurs_id') or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', kid):
        return web.json_response({'error': 'konkurs_id'}, status=400)
    asyncio.create_task(konkurs_tugat_va_yetkaz(kid, tugat=False, sabab='sayt', manba='sayt'))
    return web.json_response({'ok': True})


_kk_reroll_korilgan = set()


async def sotuv_kanal_endpoint(request):
    """4817 (Owner 2026-12-01): Ombor saytida «Sotildi» → Store e'lonni sold / soni qildi (OmborBog.gs omborSotuvKeldi) → shu yerga:
    kanal posti ham «sotildi» (sotuv_kanal_yangila — faqat TAHRIR, yangi post yo'q). Ilgari Ombor sotuvi Store'ga ham, kanalga ham
    yetmasdi (№328 Ombor'da sotilgan, kanalda aktual turgan). 🔴 Faqat API_KEY (Store server) yoki admin initData. Tez 200, ish fonda."""
    data = await _json_tana(request)
    if data is None:
        return web.json_response({'error': 'tana'}, status=400)
    import hmac
    kalit = str(data.get('key') or '')
    admin = check_init_data(data.get('initData') or '') == ADMIN_ID or (
        bool(API_KEY) and bool(kalit) and hmac.compare_digest(kalit.encode(), API_KEY.encode()))
    if not admin:
        return web.json_response({'error': 'Faqat admin'}, status=401)
    nums = [str(n).strip() for n in (data.get('nums') or [])[:20] if str(n or '').strip().isdigit()]
    if not nums:
        return web.json_response({'ok': False, 'msg': 'nums'})
    _fonda(sotuv_kanal_yangila, nums)
    return web.json_response({'ok': True, 'nums': nums})


async def reroll_notify_endpoint(request):
    """Reroll qilinganda: eski g'olib (A), yangi g'olib (B), kanal (C) xabarlari.
    🔴 BUGUN108: faqat admin (Telegram initData yoki API_KEY) — ilgari ochiq edi (istalgan odamga bot nomidan xabar);
    bir xil reroll ikkinchi marta kelsa — xabar qayta ketmaydi."""
    data = await _json_tana(request)
    if data is None:
        return web.json_response({'error': 'tana'}, status=400)
    import hmac
    kalit = str(data.get('key') or '')
    admin = check_init_data(data.get('initData') or '') == ADMIN_ID or (
        bool(API_KEY) and bool(kalit) and hmac.compare_digest(kalit.encode(), API_KEY.encode()))
    if not admin:
        return web.json_response({'error': 'Faqat admin'}, status=401)
    yangi = data.get('new') if isinstance(data.get('new'), dict) else {}
    kalit_r = (str(data.get('konkurs_id') or data.get('konkurs_nomi') or ''), str(data.get('orin') or ''),
               str(yangi.get('user_id') or ''))
    if kalit_r in _kk_reroll_korilgan:
        return web.json_response({'ok': True, 'already': True})
    _kk_reroll_korilgan.add(kalit_r)
    asyncio.create_task(_kk_reroll(data))
    return web.json_response({'ok': True})


async def _kk_reroll(data):
    """3462: qayta tanlov — eski xabarlar, so'ng natija hali kanalda bo'lmasa: Owner'ga yangi natija + «Ko'rdim» + 2 daqiqa."""
    await blok(send_reroll_notify, data)
    kid = str(data.get('konkurs_id') or '').strip()
    if not kid:
        return
    try:
        e = await _kk_sorov('endKonkurs', timeout=60, id=kid, obuna='1')   # tugagan — saqlangan (yangi) g'oliblar
        if not e or not e.get('ok') or str(e.get('kanal_post') or '').split('|')[0] != 'navbatda':
            return
        prize = str(e.get('prize') or '')
        xv = _kk_xabar_vaqti(e)
        sinov_bosh = (html_escape(prize) + "\n") if _kk_sinovmi(prize) else ''
        await _kk_admin(f"{sinov_bosh}🔄 <b>G'olib qayta tanlandi — yangi natija</b> ({html_escape(kid)})\n"
                        f"🏆 G'oliblar:\n{_kk_goliblar_matni(e.get('winners') or [])}\n\n"
                        + _kk_tasdiq_matn(kid, xv, prize), None,
                        _kk_natija_tugmalar(kid, xabar=False, korish=True))
        _kk_tasdiq_boshla(kid, xv, prize)
    except Exception as x:
        logger.error(f'Konkurs {kid} reroll tasdiq: {x}')


def send_reroll_notify(data):
    """Reroll xabarlari (rasmsiz, HTML):
       old = {user_id, ism, username}, new = {user_id, ism, username},
       konkurs_nomi, orin, sovga, sabab_uz, sabab_ru, kanal_username."""
    old = data.get('old', {}) or {}
    new = data.get('new', {}) or {}
    kname = html_escape(data.get('konkurs_nomi', ''))
    orin = data.get('orin', '')
    sovga = html_escape(data.get('sovga', ''))
    sabab_uz = html_escape(data.get('sabab_uz', ''))
    sabab_ru = html_escape(data.get('sabab_ru', ''))
    old_ism = html_escape(old.get('ism', '') or 'mijoz')

    # BUGUN163: sinov belgisi — konkurs sovrini (konkurs_nomi) yoki g'olib sovrini «TEST…/🧪» (_kk_sinovmi).
    # Konkurs sovrini (konkurs_nomi) bo'sh/yo'q — haqiqiy ekani tasdiqlanmagan: xavfsiz tomon — sinov kabi (kanalga ketmaydi).
    nomi_xom = str(data.get('konkurs_nomi') or '').strip()
    sinov = _kk_sinovmi(nomi_xom) or _kk_sinovmi(data.get('sovga'))
    ishonchsiz = sinov or not nomi_xom
    admin_uid = str(ADMIN_ID)
    # 3452: xabarlar hali ketmagan — eski / yangi g'olibga alohida xabar YO'Q (navbat to'g'ri g'olibga o'zi yuboradi);
    # natija asosiy kanalga hali chiqmagan — «o'zgardi» posti TEST kanalga. Holat o'qilmasa — kanalga emas, adminga.
    kid_r = str(data.get('konkurs_id') or '').strip()
    kh = _kk_sheet('konkursHolat', id=kid_r) if kid_r else None
    kh_ok = bool(kh and kh.get('ok'))
    if kh_ok and str(kh.get('yetkazish') or '').split('|')[0] == 'navbatda':
        ishonchsiz = True
    korish_kanal = not kh_ok or str(kh.get('kanal_post') or '').split('|')[0] == 'navbatda'

    # ── (A) ESKI g'olibga — endi g'olib emas (kanal button) ──
    old_uid = str(old.get('user_id', '') or '')
    if old_uid and ishonchsiz and old_uid != admin_uid:
        logger.info(f'reroll old {old_uid}: sinov/ishonchsiz — mijozga yuborilmadi')
        old_uid = ''
    if old_uid:
        try:
            a_text = (
                f"🔄 Hurmatli {old_ism}!\n"
                f"Siz «{kname}» konkursida g'olib bo'lgan edingiz, ammo "
                f"{sabab_uz} sababli sovrin boshqa ishtirokchiga o'tkazildi.\n"
                f"Kelasi konkurslarda omad tilaymiz! 🍀\n"
                f"Kanalimizga obuna bo'lib qo'ying 👇\n\n"
                f"🔄 Уважаемый {old_ism}!\n"
                f"Вы были победителем конкурса, но приз передан другому "
                f"участнику по причине: {sabab_ru}.\n"
                f"Удачи в следующих конкурсах! 🍀\n"
                f"Подпишитесь на наш канал 👇"
            )
            req.post(f'{TG_API}/sendMessage', json={
                'chat_id': old_uid, 'text': a_text, 'parse_mode': 'HTML',
                'reply_markup': {"inline_keyboard": [[{
                    "text": "📢 Kanal / Канал", "url": CHANNEL_LINK}]]}
            }, timeout=8)
        except Exception as e:
            logger.error(f'reroll old {old_uid}: {e}')

    # ── (B) YANGI g'olibga — tabrik (admin button) ──
    new_uid = str(new.get('user_id', '') or '')
    if new_uid and ishonchsiz and new_uid != admin_uid:
        logger.info(f'reroll new {new_uid}: sinov/ishonchsiz — mijozga yuborilmadi')
        new_uid = ''
    if new_uid:
        try:
            b_text = (
                f"🎉 Tabriklaymiz! Siz «{kname}» konkursida qayta "
                f"aniqlash natijasida g'olib bo'ldingiz!\n"
                f"🏆 {orin}-o'rin — <b>{sovga}</b>\n"
                f"Sovg'ani olish uchun adminga yozing 👇\n\n"
                f"🎉 Поздравляем! Вы стали победителем по итогам "
                f"переопределения!\n"
                f"🏆 {orin}-место — <b>{sovga}</b>\n"
                f"Для получения приза напишите админу 👇"
            )
            req.post(f'{TG_API}/sendMessage', json={
                'chat_id': new_uid, 'text': b_text, 'parse_mode': 'HTML',
                'reply_markup': {"inline_keyboard": [[{
                    "text": "📩 Admin", "url": f"https://t.me/{ADMIN_USERNAME}"}]]}
            }, timeout=8)
        except Exception as e:
            logger.error(f'reroll new {new_uid}: {e}')

    # ── (C) KANALGA — natija o'zgardi (sayt button, rasmsiz) ──
    try:
        new_disp = winner_display(new)
        c_text = (
            f"🔄 Konkurs natijasi o'zgardi!\n"
            f"{orin}-o'rin sovrini (<b>{sovga}</b>) egasi {sabab_uz} sababli "
            f"g'olib qayta tanlandi.\n"
            f"🏆 Yangi g'olib: {new_disp}\n\n"
            f"🔄 Результат конкурса изменён!\n"
            f"Приз за {orin}-место (<b>{sovga}</b>) переразыгран "
            f"по причине: {sabab_ru}.\n"
            f"🏆 Новый победитель: {new_disp}"
        )
        # sinov — TEST kanal; haqiqiy (tasdiqlangan) — asosiy kanal; tasdiqlanmagan — faqat admin lichkasi
        if korish_kanal and not sinov:   # 3452
            c_chat = (kanal_tanla('konkurs_sinov') or ADMIN_ID) if kh_ok else ADMIN_ID
        elif sinov:
            c_chat = kanal_tanla('konkurs_sinov') or ADMIN_ID     # TEST kanal sozlanmagan bo'lsa — jimgina yo'qolmasin, adminga
        elif nomi_xom:
            c_chat = kanal_tanla('konkurs')
        else:
            c_chat = ADMIN_ID
        req.post(f'{TG_API}/sendMessage', json={
            'chat_id': c_chat, 'text': c_text, 'parse_mode': 'HTML',
            'reply_markup': {"inline_keyboard": [[{
                "text": "🛍 Do'kon / Магазин",
                "url": f"https://t.me/{BOT_USERNAME}?startapp"}]]}
        }, timeout=8)
        if korish_kanal and not sinov and str(c_chat) != str(ADMIN_ID):
            req.post(f'{TG_API}/sendMessage', json={'chat_id': c_chat, 'parse_mode': 'HTML', 'text':
                "🧪 <b>Oldindan ko'rish</b> — ish 3462: g'olib qayta tanlandi, asosiy kanalga hali chiqmagan.\n"
                "Tekshiring: yangi g'olib to'g'rimi. Natija posti (hozirgi g'oliblar bilan) tugash vaqtida "
                "asosiy kanalga o'zi chiqadi."}, timeout=8)
    except Exception as e:
        logger.error(f'reroll channel: {e}')


# 4816: /publish ochiq (sayt initData yubormaydi, brauzerda ham ishlaydi) — adminga spam bo'lmasin: bir raqam 60 s da bir
# marta, hammasi 10 daqiqada 10 ta. Admin initData bilan kelsa — cheklovsiz.
_PUBLISH_IZ = {'num': {}, 'hammasi': []}


def _publish_cheklov(num, now=None):
    """'' — o'tadi; aks holda sabab (javobga). Faqat xotirada, qayta ishga tushsa tozalanadi."""
    now = now or time.time()
    iz = _PUBLISH_IZ
    iz['hammasi'] = [t for t in iz['hammasi'] if now - t < 600]
    if now - iz['num'].get(num, 0) < 60:
        return "Shu e'lon hozirgina yuborildi — 1 daqiqadan keyin"
    if len(iz['hammasi']) >= 10:
        return "Juda ko'p — 10 daqiqadan keyin"
    iz['num'][num] = now
    iz['hammasi'].append(now)
    if len(iz['num']) > 500:
        iz['num'] = {k: v for k, v in iz['num'].items() if now - v < 60}
    return ''


async def publish_endpoint(request):
    """Sayt «Menga yuborish» bosganda — bot adminga OLX matni + kanal elonini yuboradi.
    E1: ish fonda ketadi, sayt javobni kutib turmaydi.
    Epaqa: num — faqat e'lon raqami (248; jadvaldan kelgan «248.0» ham). Ilgari istalgan matn qabul qilinib, Apps Script
    so'roviga (getElon&num=…) xom qo'yilardi — «1&action=…» kabi qo'shimcha parametr ham ketardi."""
    try:
        data = await request.json()
        num = str(data.get('num', '') or '').strip()
        if not num:
            return web.json_response({'error': 'No num'}, status=400)
        m = re.fullmatch(r'(\d{1,6})(?:\.0+)?', num)
        if not m:
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        num = m.group(1)
        if check_init_data(str(data.get('initData', '') or '')) != ADMIN_ID:
            sabab = _publish_cheklov(num)
            if sabab:
                return web.json_response({'error': sabab}, status=429)
        asyncio.get_event_loop().run_in_executor(
            None, preview_elon_to_admin, num, admin_joy('olx'))
        return web.json_response({'ok': True})
    except Exception as e:
        logger.error(f'publish_endpoint: {type(e).__name__}: {_maxfiy(e)[:200]}')
        return web.json_response({'error': 'xato'}, status=500)   # 4816: ichki xato matni tashqariga chiqmaydi

# (update_channel_endpoint olib tashlandi — D2 qarori: kanalga avto-yuborish
#  qaytarilmadi. Endpoint faqat 'skipped' qaytarardi, sayt esa uni endi
#  umuman chaqirmaydi.)


def check_init_data(init_data, max_age=86400):
    """Telegram Mini App initData imzosini tekshiradi (HMAC-SHA256).
    To'g'ri bo'lsa foydalanuvchi id'sini, aks holda None qaytaradi.
    4436: oddiy brauzerda Telegram orqali kirgan OWNER — initData o'rnida vebTok (imzo — bot tokenidan); faqat ADMIN_ID qabul
    qilinadi (mijoz vebTok'i bu yerda o'tmaydi — mijozga sorov_user), shunda admin yo'llari brauzerda ham ishlaydi."""
    try:
        if _VEB_TOK_RE.match(str(init_data or '')):
            u = veb_tok_tekshir(init_data)
            return ADMIN_ID if u and u['id'] == ADMIN_ID else None
        got = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
        h = got.pop('hash', '')
        if not h:
            return None
        check = '\n'.join(f'{k}={v}' for k, v in sorted(got.items()))
        # 3086: Mini App eski bot orqali ham ochiladi (eski kanal postlari, ulashilgan havolalar) - Telegram initData ni
        # o'sha botning tokeni bilan imzolaydi. Ikkalasi ham Owner'ning boti: yangi token, bo'lmasa ESKI_BOT_TOKEN.
        imzo_ok = False
        for tok in (BOT_TOKEN, ESKI_BOT_TOKEN):
            if not tok:
                continue
            secret = hmac.new(b'WebAppData', tok.encode(), hashlib.sha256).digest()
            calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(calc, h):
                imzo_ok = True
                break
        if not imzo_ok:
            return None
        if time.time() - int(got.get('auth_date', 0) or 0) > max_age:
            return None   # eskirgan
        return int(json.loads(got.get('user', '{}')).get('id', 0)) or None
    except Exception as e:
        logger.error(f'check_init_data: {e}')
        return None


def send_label_doc(chat_id, raw, name):
    """Yorliqni HUJJAT qilib yuboradi. sendPhoto EMAS — Telegram rasmni siqadi,
    qora-oq nozik grafika siqilsa chop etishda iflos chiqadi."""
    try:
        r = req.post(f'{TG_API}/sendDocument',
                     data={'chat_id': str(chat_id)},
                     files={'document': (name, raw, 'image/png')}, timeout=30)
        return bool(r.json().get('ok'))
    except Exception as e:
        logger.error(f'sendDocument: {e}')
        return False


async def label_endpoint(request):
    """Mini App yorliq PNG'ini yuboradi -> admin botda hujjat bo'lib oladi."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        if uid != ADMIN_ID:
            return web.json_response({'error': 'Ruxsat yoq'}, status=403)
        b64 = data.get('png_base64', '')
        if not b64:
            return web.json_response({'error': 'Rasm yoq'}, status=400)
        raw = base64.b64decode(b64)
        name = str(data.get('file_name') or 'yorliq.png')
        loop = asyncio.get_event_loop()
        ok = await loop.run_in_executor(None, send_label_doc, uid, raw, name)
        if not ok:
            return web.json_response({'error': 'Telegram yubormadi'}, status=502)
        return web.json_response({'ok': True})
    except Exception as e:
        logger.error(f'label: {e}')
        return web.json_response({'error': str(e)}, status=500)


# ══════════════════════════════════════════════════════════════════════════
#  G9.1 — ULASHISH: Mini App'dan tayyor RASMLI xabar
#
#  Muammo: sayt «Ulashish» bosilganda oddiy HAVOLA yuborardi. Do'stga quruq
#  havola (yoki butun ekranni egallagan katta preview) borardi va e'lonni
#  ochish UCH qadam edi: havola → sayt sahifasi → t.me sahifasi → ilova.
#
#  Yechim: Telegram'ning o'z yo'li — savePreparedInlineMessage. Bot xabarni
#  OLDINDAN tayyorlab qo'yadi, sayt esa Telegram.WebApp.shareMessage(id) bilan
#  «Kimga yuborish» oynasini ochadi. Do'stga ODDIY RASM keladi, ostida nom va
#  narx, tagida tugma — tugma e'lonni BIR qadamda Mini App'da ochadi.
# ══════════════════════════════════════════════════════════════════════════

def _share_result(num, elon, model):
    """Ulashish uchun tayyor inline natija (rasm + qisqa matn + tugma).

    build_elon ATAYLAB ishlatilmaydi: u kanal uchun uzun matn va PREMIUM emoji
    yasaydi. Premium emoji oddiy mijozning chatida ko'rinmaydi — do'stga
    buzilgan belgilar borardi. Shu sabab bu yerda qisqa, sof HTML matn.
    """
    images = images_of(elon)   # B36: suv belgisi joyi kesilgan toza manzil
    rasm = images[0] if images else ''
    if not rasm:
        return None       # type=photo uchun rasm SHART; rasmsiz e'lon ulashilmaydi

    # Telegram rasmni o'zi yuklab oladi — kichigi tezroq va ishonchliroq
    rasm = _ik_olcham(rasm, 'w-800,q-80')

    nom = elon_nomi(elon, model, 'uz')   # G12: e'lonning o'z nomi
    xotira = elon_qavs(elon)   # BUGUN260-7: xotira + xususiyat
    rang = clean_color(elon.get('color') or '')
    narx = str(elon.get('price', '')).replace('.0', '')
    cycle = str(elon.get('cycle', '') or '').replace('.0', '')
    cond_uz, _cond_ru, _emoji = holati_matni(elon.get('condition', 'used') or 'used', cycle)

    sarlavha = nom if toliq_nommi(elon) else nom + (f' ({xotira})' if xotira else '') + (f' {rang}' if rang else '')   # 4805
    narx_qatori = 'Sotildi' if elon_status(elon) == 'sold' else f'{narx}$'

    caption = (f'<b>{html_escape(sarlavha)}</b>\n'
               f'{html_escape(narx_qatori)} · {html_escape(cond_uz)}\n'
               f"E'lon №{num} · @{BOT_USERNAME}")

    return {
        'type': 'photo',
        'id': f'elon{num}',
        'photo_url': rasm,
        'thumbnail_url': rasm,
        'caption': caption,
        'parse_mode': 'HTML',
        'reply_markup': {'inline_keyboard': [[{
            'text': "Ko'rish / Открыть",
            'url': f'https://t.me/{BOT_USERNAME}?startapp=elon_{num}',
        }]]},
    }


def _init_data_eski_botdanmi(init_data):
    """4863 (Owner #3020 «Ulashish ishlamaydi»): Mini App eski bot orqali ochilgan bo'lsa (eski kanal postlari, eski havolalar),
    initData ESKI_BOT_TOKEN bilan imzolangan. Tayyor xabar (savePreparedInlineMessage) faqat O'SHA bot uchun amal qiladi —
    yangi bot nomidan saqlangan id'ni eski botning Mini App'idagi shareMessage topa olmaydi (oyna ochilmaydi)."""
    try:
        if not ESKI_BOT_TOKEN:
            return False
        got = dict(urllib.parse.parse_qsl(str(init_data or ''), keep_blank_values=True))
        h = got.pop('hash', '')
        if not h:
            return False
        check = '\n'.join(f'{k}={v}' for k, v in sorted(got.items()))
        secret = hmac.new(b'WebAppData', ESKI_BOT_TOKEN.encode(), hashlib.sha256).digest()
        return hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), h)
    except Exception:
        return False


def save_prepared_share(uid, num, eski_bot=False):
    """Telegram'da tayyor xabarni saqlaydi. (id, '') yoki (None, sabab) qaytaradi.
    4863: eski_bot — Mini App eski bot orqali ochilgan; xabar o'sha bot nomidan saqlanadi."""
    elon, models = elon_cache_get(num)         # G10.3: xotiradan (tez), yo'q bo'lsa Sheets
    if not elon:
        return None, 'topilmadi'
    if elon_status(elon) in ('deleted', 'waited'):
        return None, 'yopiq'
    karta = _share_result(num, elon, models.get(str(elon.get('specId', '') or ''), {}))
    if not karta:
        return None, 'rasmsiz'
    # 4703: rasmlari yuklangan faol e'lon — kanal rich posti (inline bilan bir xil); file_id shu botniki — eski bot karta
    rich = inline_natija(elon, models) if not eski_bot and elon_status(elon) == 'active' else None
    api = f'https://api.telegram.org/bot{ESKI_BOT_TOKEN}' if (eski_bot and ESKI_BOT_TOKEN) else TG_API
    for natija in ([rich] if rich else []) + [karta]:
        try:
            r = req.post(f'{api}/savePreparedInlineMessage', json={
                'user_id': uid,
                'result': natija,
                'allow_user_chats': True,
                'allow_group_chats': True,
                'allow_channel_chats': True,
            }, timeout=20).json()
        except Exception as e:
            logger.error(f'savePreparedInlineMessage tarmoq: {e}')
            return None, 'tarmoq'
        if r.get('ok') or natija is karta:
            break
        logger.error(f"savePreparedInlineMessage rich rad etildi: {r.get('description')} — karta bilan")
    if not r.get('ok'):
        # Eng ehtimolli sabab: BotFather'da inline rejim yoqilmagan
        logger.error(f"savePreparedInlineMessage: {r.get('description')}")
        return None, str(r.get('description') or 'telegram')
    return (r.get('result') or {}).get('id'), ''


async def share_endpoint(request):
    """Mini App «Ulashish» tugmasi shu yerga so'rov yuboradi.

    Bu yo'l ADMIN uchun emas, HAMMA mijoz uchun — shuning uchun label_endpoint
    dagi ADMIN_ID tekshiruvi bu yerda YO'Q. Himoya ikkita:
      1) initData imzosi — so'rov haqiqatan Mini App ichidan kelganini isbotlaydi
      2) num faqat raqam — begona qiymat Sheets so'roviga tushmaydi
    Xato bo'lsa sayt eski usulga (havola ulashish) o'zi tushadi.
    """
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        num = str(data.get('num', '') or '').strip()
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        if _nums_oqi(data, num) is None:   # BUGUN224: savat raqamlari — faqat tekshiruv (bu yerda ishlatilmaydi)
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        loop = asyncio.get_event_loop()
        eski = _init_data_eski_botdanmi(data.get('initData', ''))
        mid, sabab = await loop.run_in_executor(None, save_prepared_share, uid, num, eski)
        if not mid:
            return web.json_response({'error': sabab}, status=502)
        return web.json_response({'ok': True, 'id': mid})
    except Exception as e:
        logger.error(f'share_endpoint: {e}')
        return web.json_response({'error': str(e)}, status=500)


# BUGUN171: «Sotib olish» — mijoz manzilini kiritishi bilan adminga darhol xabar.
# Bot Sheets'ga YOZMAYDI (buyurtma ro'yxati yo'q — faqat xabar); takror yuborishdan
# himoya — xotirada (qayta ishga tushsa tozalanadi, zarari yo'q: eng ko'pi bitta takror xabar).
_BUYURTMA_KORILGAN = {}      # (uid, buyurtma_id) → vaqt
_BUYURTMA_SONI = {}           # uid → [vaqtlar]


# BUGUN208: yashirin bron. Mijoz to'liq to'ldirib «To'lovga o'tish» bosganda (shu /buyurtma) e'lon shu mijozga bron
# bo'ladi; boshqa mijoz «Sotib olish» ni bossa sayt /bron_tekshir dan so'raydi — javob FAQAT bron: true/false (kim ekani
# saytga qaytmaydi), admin esa xabar oladi. Saqlash: xotira + BRON_FAYL (Render qayta ishga tushsa / deploy bo'lsa diskdagi
# fayl ham o'chadi — bronlar yo'qoladi; doimiy saqlash Apps Script'ni talab qiladi, YAKUN'da yozilgan).
BRON_MUDDAT_S = int(os.environ.get('BRON_MUDDAT_S', '0') or 0)   # 0 = admin bekor qilmaguncha turadi
BRON_FAYL = os.environ.get('BRON_FAYL', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bron_holat.json'))
_BRON = {}              # e'lon raqami → {'uid', 'order', 'ts'}
_BRON_OGOH = {}         # (uid, num) → oxirgi ogohlantirish vaqti (takror xabar bo'lmasin)


def _bron_yuklash():
    try:
        with open(BRON_FAYL, encoding='utf-8') as f:
            d = json.load(f)
        for num, v in d.items():
            if isinstance(v, dict) and v.get('uid') and v.get('order'):
                _BRON[str(num)] = {'uid': int(v['uid']), 'order': str(v['order']), 'ts': float(v.get('ts', 0))}
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f'bron yuklash: {e}')


def _bron_saqlash():
    try:
        with open(BRON_FAYL, 'w', encoding='utf-8') as f:
            json.dump(_BRON, f)
    except Exception as e:
        logger.error(f'bron saqlash: {e}')


def _bron_olish(num):
    """E'lon bronini qaytaradi (muddati o'tgan bo'lsa o'chiradi); yo'q bo'lsa None."""
    b = _BRON.get(str(num))
    if b and BRON_MUDDAT_S and time.time() - b['ts'] > BRON_MUDDAT_S:
        _BRON.pop(str(num), None)
        _bron_saqlash()
        return None
    return b


# 4868: Render bepul rejasida doimiy disk yo'q — bron_holat.json har deploy / qayta yonishda o'chadi, ochiq buyurtmalar broni
# jim yo'qolardi. Endi bron OCHIQ buyurtmadan tiklanadi: «kutilmoqda» + BRON_TIKLA_S ichida (sukut 3 kun; 0 = o'chiq), raqam bo'sh
# bo'lsa. Tovar-tovar «Bronni bekor qilish» tugmasi olib tashlandi (Owner: №2020 adashib bosildi) — bekor qilish = butun buyurtma
# (bkb:), shuning uchun «bron bor ⇔ buyurtma kutilmoqda» doim to'g'ri. SSQCEP №2020 broni ham shu yo'l bilan qaytadi.
BRON_TIKLA_S = int(os.environ.get('BRON_TIKLA_S', str(3 * 86400)) or 0)


def _bron_tikla_ochiq():
    """Ochiq («kutilmoqda») buyurtmalar bronini tiklaydi. Qaytaradi — tiklangan (num, order) ro'yxati."""
    if not BRON_TIKLA_S:
        return []
    hozir, tiklandi = time.time(), []
    try:
        for uid, m in list(_MIJOZ.items()):
            if _admin_mi(int(uid)):
                continue
            for b in list((m or {}).get('buyurtma') or []):
                if (b.get('holat') or 'kutilmoqda') != 'kutilmoqda' or hozir - float(b.get('ts') or 0) > BRON_TIKLA_S:
                    continue
                for x in (b.get('tovar') or []):
                    n = str(x.get('num') or '')
                    if re.fullmatch(r'\d{1,6}', n) and not _bron_olish(n):
                        _BRON[n] = {'uid': int(uid), 'order': str(b.get('order')), 'ts': float(b.get('ts') or hozir)}
                        tiklandi.append((n, b.get('order')))
        if tiklandi:
            _bron_saqlash()
            logger.info(f'bron: ochiq buyurtmalardan {len(tiklandi)} ta tiklandi')
    except Exception as e:
        logger.error(f'bron tiklash: {type(e).__name__}')
    return tiklandi


def _bron_qoy(num, uid, order):
    if _admin_mi(uid):   # 3490: admin sinovi — tovar band qilinmaydi
        return
    _BRON[str(num)] = {'uid': uid, 'order': order, 'ts': time.time()}
    _bron_saqlash()


def _nums_oqi(data, num):
    """BUGUN224: savatdan — `nums` (hamma raqam, birinchisi = num). Ko'pi bilan 10 ta, faqat 1–6 xonali raqam, takrorsiz.
    Qaytaradi — num'dan boshqa raqamlar ro'yxati yoki None (buzuq → endpoint 400 qaytaradi).
    Epaqa: ilgari shu 12 qator 5 ta endpointda (/bron_tekshir, /share, /buyurtma, /elon_changed, /kanal_post) aynan takrorlangan edi."""
    xom = data.get('nums') or []
    if not isinstance(xom, list) or len(xom) > 10:
        return None
    qolgan = []
    for n in xom:
        n = str(n or '').strip()
        if not re.fullmatch(r'\d{1,6}', n):
            return None
        if n != num and n not in qolgan:
            qolgan.append(n)
    return qolgan


def _init_data_user(init_data):
    """Imzosi to'g'ri initData dan Telegram foydalanuvchi ma'lumoti (ism, username, id); aks holda None."""
    uid = check_init_data(init_data)
    if not uid:
        return None
    try:
        u = json.loads(dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True)).get('user', '{}'))
    except Exception:
        u = {}
    return {'id': uid, 'ism': ' '.join(x for x in (u.get('first_name'), u.get('last_name')) if x) or str(uid),
            'username': u.get('username') or ''}


# 4429: saytga ODDIY BRAUZERDA Telegram Login Widget orqali kirish («Sotib olish» → Telegram oynasi, request_access=write).
# Widget imzosi: secret = SHA256(bot_token); matn — hash dan boshqa maydonlar k=v, tartiblangan, \n bilan; HMAC-SHA256.
# (initData dan farqi — kalit «WebAppData» emas.) Kirgach sayt 'tok' oladi: «id.vaqt.username.imzo» (kalit — BOT_TOKEN dan,
# 30 kun) — keyingi /buyurtma, /bron_tekshir va Apps Script zaxirasi initData o'rniga shu bilan mijozni taniydi.
VEB_TOK_S = 30 * 86400
_VEB_TOK_RE = re.compile(r'^(\d{1,15})\.(\d{9,11})\.([A-Za-z0-9_]{0,40})\.([0-9a-f]{64})$')


def check_login_widget(d, max_age=86400):
    """Login Widget ma'lumoti imzosi to'g'rimi. Ha — {'id','ism','username'}; yo'q — None."""
    try:
        if not isinstance(d, dict):
            return None
        got = {str(k): str(v) for k, v in d.items() if v is not None and k in
               ('id', 'first_name', 'last_name', 'username', 'photo_url', 'auth_date', 'hash')}
        h = got.pop('hash', '')
        if not h or not got.get('id', '').isdigit():
            return None
        check = '\n'.join(f'{k}={v}' for k, v in sorted(got.items()))
        imzo_ok = False
        for tok in (BOT_TOKEN, ESKI_BOT_TOKEN):
            if not tok:
                continue
            calc = hmac.new(hashlib.sha256(tok.encode()).digest(), check.encode(), hashlib.sha256).hexdigest()
            if hmac.compare_digest(calc, h):
                imzo_ok = True
                break
        if not imzo_ok or time.time() - int(got.get('auth_date', 0) or 0) > max_age:
            return None
        ism = ' '.join(x for x in (got.get('first_name', ''), got.get('last_name', '')) if x).strip()
        return {'id': got['id'], 'ism': ism[:64], 'username': re.sub(r'[^A-Za-z0-9_]', '', got.get('username', ''))[:40]}
    except Exception as e:
        logger.error(f'check_login_widget: {type(e).__name__}')
        return None


def kontakt_tekshir(javob, uid, max_age=3600):
    """4897: Mini App requestContact javobi («contact={…}&auth_date=…&hash=…»). Imzo — initData bilan bir xil usul. To'g'ri,
    eskirmagan va kontakt AYNAN uid niki bo'lsa — raqam; aks holda ''."""
    try:
        got = dict(urllib.parse.parse_qsl(str(javob or '')[:4000], keep_blank_values=True))
        h = got.pop('hash', '')
        if not h or not uid:
            return ''
        check = '\n'.join(f'{k}={v}' for k, v in sorted(got.items()))
        for tok in (BOT_TOKEN, ESKI_BOT_TOKEN):
            if not tok:
                continue
            secret = hmac.new(b'WebAppData', tok.encode(), hashlib.sha256).digest()
            if hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), h):
                break
        else:
            return ''
        if time.time() - int(got.get('auth_date', 0) or 0) > max_age:
            return ''
        return kontakt_ozi(json.loads(got.get('contact') or '{}'), uid)
    except Exception as e:
        logger.error(f'kontakt_tekshir: {type(e).__name__}')
        return ''


def kontakt_ozi(c, uid):
    """Kontakt shu odamning o'ziniki bo'lsa — raqami ('+998 90 123 45 67' yoki '+<raqamlar>'); begona kontakt — ''."""
    if not uid or str((c or {}).get('user_id') or '') != str(uid):
        return ''
    return _tel_tg(c.get('phone_number'))


def _tel_tg(tel):
    """Telegram bergan raqam ('998901234567', '+7…') → saqlanadigan ko'rinish; raqam emas — ''."""
    r = re.sub(r'\D', '', str(tel or ''))
    if not 9 <= len(r) <= 15:
        return ''
    return _tel_uz(r) or '+' + r


# 4897: oddiy brauzerda «Log In With Telegram» (OpenID, oauth.telegram.org/js/telegram-login.js) — bitta tasdiqda ism, raqam va
# yozish ruxsati. Sayt id_token yuboradi; shu yerda tekshiriladi: RS256 imzo (Telegram ochiq kalitlari), iss, aud, exp, nonce.
# Client Secret kerak emas. nonce ni bot beradi (/tg_login_holat) va BIR MARTA qabul qiladi.
_OIDC_ISS = 'https://oauth.telegram.org'
_OIDC_JWKS = {'vaqt': 0, 'kalit': {}}
_OIDC_NONCE_S = 86400
_oidc_ishlatilgan = {}
_oidc_lock = threading.Lock()


def _b64u(x):
    x = str(x)
    return base64.urlsafe_b64decode(x + '=' * (-len(x) % 4))


def oidc_nonce_yasa():
    asos = f'{int(time.time())}.{os.urandom(12).hex()}'
    return asos + '.' + hmac.new(_veb_tok_kalit(), b'nonce' + asos.encode(), hashlib.sha256).hexdigest()[:32]


def oidc_nonce_ol(nonce):
    """nonce bizniki, eskirmagan va hali ishlatilmagan — True (shu bilan ishlatilgan bo'ladi)."""
    m = re.match(r'^(\d{9,11})\.([0-9a-f]{24})\.([0-9a-f]{32})$', str(nonce or ''))
    if not m or not BOT_TOKEN:
        return False
    asos, hozir = f'{m.group(1)}.{m.group(2)}', time.time()
    if not hmac.compare_digest(hmac.new(_veb_tok_kalit(), b'nonce' + asos.encode(), hashlib.sha256).hexdigest()[:32], m.group(3)):
        return False
    if not 0 <= hozir - int(m.group(1)) <= _OIDC_NONCE_S:
        return False
    with _oidc_lock:
        for k in [k for k, v in _oidc_ishlatilgan.items() if hozir - v > _OIDC_NONCE_S]:
            _oidc_ishlatilgan.pop(k, None)
        if asos in _oidc_ishlatilgan:
            return False
        _oidc_ishlatilgan[asos] = int(m.group(1))
    return True


def _oidc_kalit(kid):
    """kid bo'yicha RSA ochiq kalit (n, e) yoki None. 1 soat xotirada; notanish kid — daqiqada ko'pi bilan bir marta yangilanadi."""
    yosh = time.time() - _OIDC_JWKS['vaqt']
    if yosh > 3600 or (kid not in _OIDC_JWKS['kalit'] and yosh > 60):
        _OIDC_JWKS['vaqt'] = time.time()
        r = req.get(_OIDC_ISS + '/.well-known/jwks.json', timeout=8)
        kalit = {k['kid']: (int.from_bytes(_b64u(k['n']), 'big'), int.from_bytes(_b64u(k['e']), 'big'))
                 for k in r.json().get('keys', []) if k.get('kty') == 'RSA' and k.get('kid')}
        if kalit:
            _OIDC_JWKS['kalit'] = kalit
    return _OIDC_JWKS['kalit'].get(kid)


def _rs256_togri(matn, imzo, n, e):
    """PKCS#1 v1.5 + SHA-256: to'ldirish to'liq solishtiriladi (qisman tekshiruv — soxta imzoga yo'l)."""
    k = (n.bit_length() + 7) // 8
    if k < 256 or len(imzo) != k or int.from_bytes(imzo, 'big') >= n:
        return False
    t = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(matn).digest()
    kutilgan = b'\x00\x01' + b'\xff' * (k - len(t) - 3) + b'\x00' + t
    return hmac.compare_digest(pow(int.from_bytes(imzo, 'big'), e, n).to_bytes(k, 'big'), kutilgan)


def check_id_token(tok):
    """To'g'ri id_token → {'id','ism','username','tel'}; aks holda None. Sababi jurnalga faqat xato turi bo'lib tushadi."""
    try:
        bolak = str(tok or '').split('.')
        if len(bolak) != 3 or len(tok) > 8000 or not BOT_TOKEN:
            return None
        bosh, d = json.loads(_b64u(bolak[0])), json.loads(_b64u(bolak[1]))
        if bosh.get('alg') != 'RS256':
            return None
        kalit = _oidc_kalit(str(bosh.get('kid') or ''))
        if not kalit or not _rs256_togri(f'{bolak[0]}.{bolak[1]}'.encode(), _b64u(bolak[2]), *kalit):
            return None
        aud = d.get('aud')
        aud = [str(x) for x in aud] if isinstance(aud, list) else [str(aud)]
        hozir = time.time()
        if d.get('iss') != _OIDC_ISS or BOT_TOKEN.split(':')[0] not in aud:
            return None
        if float(d.get('exp') or 0) < hozir or float(d.get('iat') or 0) > hozir + 300:
            return None
        if not str(d.get('id') or '').isdigit() or not oidc_nonce_ol(d.get('nonce')):
            return None
        ism = d.get('name') or ' '.join(x for x in (d.get('given_name'), d.get('family_name')) if x)
        return {'id': str(d['id']), 'ism': str(ism or '').strip()[:64],
                'username': re.sub(r'[^A-Za-z0-9_]', '', str(d.get('preferred_username') or ''))[:40],
                'tel': '' if d.get('phone_number_verified') is False else _tel_tg(d.get('phone_number'))}
    except Exception as e:
        logger.error(f'check_id_token: {type(e).__name__}')
        return None


def _veb_tok_kalit():
    return hmac.new(b'VebTok4429', BOT_TOKEN.encode(), hashlib.sha256).digest()


def veb_tok_yasa(uid, username=''):
    if not BOT_TOKEN or not str(uid).isdigit():
        return ''
    asos = f"{uid}.{int(time.time())}.{re.sub(r'[^A-Za-z0-9_]', '', str(username or ''))[:40]}"
    return asos + '.' + hmac.new(_veb_tok_kalit(), asos.encode(), hashlib.sha256).hexdigest()


def veb_tok_tekshir(tok):
    """'tok' to'g'ri va eskirmagan bo'lsa — {'id': int, 'ism': '', 'username'}; aks holda None."""
    m = _VEB_TOK_RE.match(str(tok or ''))
    if not m or not BOT_TOKEN:
        return None
    asos = '.'.join(m.groups()[:3])
    if not hmac.compare_digest(hmac.new(_veb_tok_kalit(), asos.encode(), hashlib.sha256).hexdigest(), m.group(4)):
        return None
    if not (0 <= time.time() - int(m.group(2)) <= VEB_TOK_S):
        return None
    return {'id': int(m.group(1)), 'ism': '', 'username': m.group(3)}


def sorov_user(data):
    """So'rov kimdan: Mini App initData (bo'lsa) yoki brauzer vebTok (4429). {'id','ism','username'} yoki None."""
    data = data or {}
    if data.get('initData'):
        return _init_data_user(data.get('initData', ''))
    u = veb_tok_tekshir(data.get('vebTok'))
    if u:
        u['ism'] = str(u['id'])
    return u


def sorov_uid(data):
    u = sorov_user(data)
    return u['id'] if u else None


# 4897 (6-band «buyurtma to'silmaydi»): brauzerda Telegram'ga kirmagan, ism va raqamini qo'lda yozgan mijoz. Sayt tasodifiy raqam
# ('9' + 14 xona) yuboradi — Telegram ID'lari bunday katta emas, shuning uchun hech kimning (admin ham) nomidan bo'lmaydi.
# Faqat /buyurtma qabul qiladi: profil, vaucher, saqlangan raqam, bron, mijozga xabar — yo'q. Imzo YUBORILGAN-u noto'g'ri bo'lsa — 401.
_MEHMON_RE = re.compile(r'9[0-9]{14}')
_MEHMON_SONI = {}         # ip → [vaqt, …]; '' — hammasi birga
MEHMON_IP_MAX, MEHMON_JAMI_MAX = 10, 40   # 10 daqiqada: bitta tarmoqdan (mobil operatorda bitta IP ko'pchilikniki) · jami


def _mehmonmi(uid):
    return bool(_MEHMON_RE.fullmatch(str(uid or '')))


def mehmon_uid(data):
    data = data or {}
    m = data.get('mehmon')
    if data.get('initData') or data.get('vebTok') or not isinstance(m, str) or not _mehmonmi(m):
        return None
    return int(m)


def _mehmon_limit(ip, hozir):
    """True — mumkin (va hisobga olindi)."""
    for k in list(_MEHMON_SONI):
        _MEHMON_SONI[k] = [t for t in _MEHMON_SONI[k] if hozir - t < 600]
        if not _MEHMON_SONI[k]:
            del _MEHMON_SONI[k]
    if len(_MEHMON_SONI.get('', [])) >= MEHMON_JAMI_MAX or (ip and len(_MEHMON_SONI.get(ip, [])) >= MEHMON_IP_MAX):
        return False
    for k in {'', ip}:
        _MEHMON_SONI.setdefault(k, []).append(hozir)
    return True


def _bron_mijoz_matn(u):
    """Admin aloqaga chiqishi uchun: ism, @username yoki profil havolasi."""
    if u.get('username'):
        havola = '@' + html_escape(u['username'])
    else:
        havola = '<a href="tg://user?id=%s">profil</a>' % u['id']
    return f"{html_escape(u['ism'])} · {havola}"


def _bron_ogoh_yubor(num, ikkinchi, sabab):
    """Fon oqimida: adminga «e'lon bron, 2-mijoz keldi». ikkinchi — _init_data_user() natijasi.
    Bir mijoz bir e'lon uchun 10 daqiqada bir marta ogohlantiradi."""
    b = _BRON.get(str(num)) or {}
    hozir = time.time()
    if hozir - _BRON_OGOH.get((ikkinchi['id'], str(num)), 0) < 600:
        return
    _BRON_OGOH[(ikkinchi['id'], str(num))] = hozir
    matn = (f"⚠️ №{html_escape(num)} — 2-mijoz {sabab}, e'lon bron\n"
            f"1-buyurtma №{html_escape(b.get('order', '—'))}, soat {_kk_vaqt(b.get('ts', hozir))}\n\n"
            f"👤 2-mijoz: {_bron_mijoz_matn(ikkinchi)}\n"
            f"1-mijoz olmasa — shu odamga o'zingiz aloqaga chiqasiz.")
    klava = {'inline_keyboard': [
        [{'text': '2-mijozga yozish', 'url': f"tg://user?id={ikkinchi['id']}"}]]}
    if not (b and _bron_tolanganmi(b)):   # 3304: to'langan buyurtma broni — tugma yo'q
        klava['inline_keyboard'].append(
            [{'text': '🔓 Bronni bekor qilish', 'callback_data': f"bron_och:{num}:{b.get('order', '')}"}])
    try:
        r = req.post(f'{TG_API}/sendMessage', json={
            'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': klava}, timeout=10).json()
        if not r.get('ok'):
            logger.error(f"bron ogoh: {r.get('description')}")
    except Exception as e:
        logger.error(f'bron ogoh: {e}')


async def bron_tekshir_endpoint(request):
    """Sayt «Sotib olish» bosilganda: e'lon boshqa mijoz tomonidan bron qilinganmi. Javob — FAQAT {'bron': bool}.
    Bron bo'lsa admin 2-mijoz ma'lumoti bilan xabar oladi. Imzosiz / xato — xato qaytadi (sayt oynani baribir ochadi)."""
    try:
        data = await request.json()
        u = sorov_user(data)   # 4429: brauzerda — vebTok
        if not u:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        num = str(data.get('num', '') or '').strip()
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        qolgan = _nums_oqi(data, num)   # BUGUN224: savat raqamlari
        if qolgan is None:
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        asyncio.get_event_loop().run_in_executor(None, functools.partial(_chala_yoz, u, '', [num] + qolgan, sotib=True))   # 4825: «Sotib olish» bosdi — eslab qolinadi
        b = _bron_olish(num)
        if not b or b['uid'] == u['id']:
            return web.json_response({'bron': False})
        asyncio.get_event_loop().run_in_executor(None, _bron_ogoh_yubor, num, u, "«Sotib olish» ni bosdi")
        return web.json_response({'bron': True})
    except Exception as e:
        logger.error(f'bron_tekshir_endpoint: {e}')
        return web.json_response({'error': str(e)}, status=500)


def _bron_tolanganmi(b):
    """3304: bron egasi buyurtmasi to'langanmi (yoki to'lovni kutmay jo'natilgan) — _HOLAT_TASDIQ. Yozuv topilmasa — False (eskicha)."""
    with _MIJOZ_LOCK:
        x = next((x for x in _mijoz_ol(b.get('uid'))['buyurtma'] if x.get('order') == b.get('order')), None)
        return bool(x and x.get('holat') in _HOLAT_TASDIQ)


async def bron_bekor_tugma(chat_id, cq_data):
    """Admin «🔓 Bronni bekor qilish» tugmasi: bron_och:<num>:<order>. Bron boshqa buyurtmaga o'tgan bo'lsa tegmaydi.
    3304: buyurtma to'langan bo'lsa ham tegmaydi — eski xabarda (to'lovdan oldin chiqqan) tugma qolgan bo'lishi mumkin."""
    try:
        _, num, order = (cq_data.split(':', 2) + ['', ''])[:3]
        b = _BRON.get(num)
        if b and (not order or b['order'] == order) and await blok(_bron_tolanganmi, b):
            matn = f"ℹ️ To'langan buyurtma — bron bekor qilinmadi (№{num}, buyurtma №{b['order']})."
        elif b and (not order or b['order'] == order):
            _BRON.pop(num, None)
            _bron_saqlash()
            matn = f"🔓 №{num} — bron bekor qilindi, e'lon hammaga ochiq."
        elif b:
            matn = f"ℹ️ №{num} — bron boshqa buyurtmada (№{b['order']}); tegilmadi."
        else:
            matn = f"ℹ️ №{num} — bron allaqachon yo'q."
        await blok(send_msg, chat_id, matn)
    except Exception as e:
        logger.error(f'bron_bekor_tugma: {e}')


# 3316: 🏪 «O'zim olib ketaman» — mijoz do'kondan o'zi oladi (manzil / filial yo'q, yetkazish puli yo'q)
_BUYURTMA_TUR = {'yandex': ('🚕', 'Yandex Go'), 'ozim': ('🏪', "O'zim olib ketaman"), 'emu': ('📮', 'EMU'), 'bts': ('📦', 'BTS')}


def _yandex_havola(joy):
    """Yandex Go koordinatasi → Yandex xarita havolasi; yaroqsiz / yo'q — None (3500 tekshiruvi)."""
    try:
        lat, lon = float(joy.get('lat')), float(joy.get('lon'))
    except Exception:
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return f"https://yandex.uz/maps/?pt={round(lon, 6)},{round(lat, 6)}&z=17&l=map"


def _yandex_go_havola(joy):
    """3851: Yandex Go — mijoz nuqtasiga marshrut (AppMetrica umumiy havolasi: ilova bo'lsa ilovada, bo'lmasa veb). Yaroqsiz — None."""
    if not _yandex_havola(joy):
        return None
    lat, lon = round(float(joy.get('lat')), 6), round(float(joy.get('lon')), 6)
    return (f"https://3.redirect.appmetrica.yandex.com/route?end-lat={lat}&end-lon={lon}"
            "&level=econom&appmetrica_tracking_id=1178268795219780156")


def _buyurtma_uy(joy):
    """4807: mijozning GPS joyi (Store buyurtmadan oldin oladi, har turda — BTS ham) → (havola, aniqlik_m) | None."""
    uy = (joy or {}).get('uy')
    if not isinstance(uy, dict):
        return None
    h = _yandex_havola(uy)
    if not h:
        return None
    try:
        an = int(float(uy.get('aniq') or 0))
    except Exception:
        an = 0
    return h, (an if 0 < an <= 100000 else 0)


def _buyurtma_joy_tugma(joy):
    """3633: manzil tugmalari (Owner 2026-11-16: «mijozning adresini beradigan joy yo'q … Yandex mapni ochish chiqsin»).
    Yandex Go — «🗺 Yandex Maps» · «🚕 Yandex Go»; EMU / BTS — «📋 Filialni nusxalash» (copy_text — bir bosishda nusxa). Yo'q bo'lsa — [].
    4895 (Owner): «Havolani nusxalash» olib tashlandi; «Mijoz joyi» Yandex Go'da yo'q — manzilning o'zi mijoz joyi."""
    joy = joy or {}
    u = None if joy.get('tur') == 'yandex' else _buyurtma_uy(joy)
    return _buyurtma_joy_tugma0(joy) + ([[{'text': '🏠 Mijoz joyi', 'url': u[0]}]] if u else [])


def _buyurtma_joy_tugma0(joy):
    tur = joy.get('tur')
    if tur == 'yandex':
        h = _yandex_havola(joy)
        return [[{'text': '🗺 Yandex Maps', 'url': h}, {'text': '🚕 Yandex Go', 'url': _yandex_go_havola(joy)}]] if h else []   # 3851
    if tur in ('emu', 'bts'):
        m = str(joy.get('manzil') or '').strip()[:256]
        return [[{'text': f'📋 {_BUYURTMA_TUR[tur][1]} filialini nusxalash', 'copy_text': {'text': m}}]] if m else []
    return []


def _buyurtma_joy_matn(joy):
    """📍 qatori. Yandex Go — Yandex xarita havolasi (koordinatadan bot o'zi yasaydi); EMU / BTS — mijoz yozgan filial matni
    («📍 EMU: Samarqand, Qo'shko'pir filiali»; BUGUN207 — oldin Yandex havolasi edi); 3316: o'zi olib ketadi — «🏪 O'zim olib ketaman».
    joy = {'tur', 'lat', 'lon', 'manzil'}; turi yo'q (eski sayt) — erkin matn manzil.
    Havola yo'q (Yandex Go'da sayt kalitsiz ishlagan) — «joy belgilanmagan»: mijozdan telefon orqali so'raladi."""
    u = _buyurtma_uy(joy)
    if not u or (joy or {}).get('tur') == 'yandex':   # 4895: Yandex Go'da «Mijoz joyi» qatori ortiqcha
        return _buyurtma_joy_matn0(joy)
    km = _dokon_km((joy or {}).get('uy'))   # 4868: «±400 m» — masofa emas, aniqlik; masofa — do'kondan km
    return (_buyurtma_joy_matn0(joy) + f'\n🏠 <a href="{u[0]}">Mijoz joyi</a>' + (f' · {km} km' if km is not None else '')
            + (f' (joyi taxminan, ±{u[1]} m)' if u[1] else ''))


# 4868: masofa hisoblanadigan nuqta (do'kon). Sozlama — DOKON_LAT / DOKON_LON (Render env); asl qiymat — Store KONTAKT.lat/lon
try:
    DOKON_JOY = (float(os.environ.get('DOKON_LAT') or 41.297504), float(os.environ.get('DOKON_LON') or 69.098131))
except Exception:
    DOKON_JOY = (41.297504, 69.098131)


def _dokon_km(uy):
    """Mijoz nuqtasidan do'kongacha to'g'ri chiziq (km, 0.1 aniqlik). Yaroqsiz — None."""
    import math
    try:
        la, lo = float(uy.get('lat')), float(uy.get('lon'))
        if not (-90 <= la <= 90 and -180 <= lo <= 180):
            return None
        f1, f2 = math.radians(DOKON_JOY[0]), math.radians(la)
        df, dl = f2 - f1, math.radians(lo - DOKON_JOY[1])
        a = math.sin(df / 2) ** 2 + math.cos(f1) * math.cos(f2) * math.sin(dl / 2) ** 2
        return round(6371.0 * 2 * math.asin(math.sqrt(a)), 1)
    except Exception:
        return None


def _buyurtma_joy_matn0(joy):
    tur = joy.get('tur')
    if tur not in _BUYURTMA_TUR:
        return html_escape(joy.get('manzil') or '—')
    e, nom = _BUYURTMA_TUR[tur]
    if tur == 'ozim':
        return f'{e} {nom}'
    if tur == 'yandex':
        # 3500: koordinata bu yerda ham tekshiriladi — sayt zaxirasidan (Apps Script) kelgan yozuvda endpoint tekshiruvi
        # bo'lmagan: matn / chegaradan tashqari son havolaga tushardi. Yaroqsiz — «joy belgilanmagan» (mijozdan so'raladi)
        havola = _yandex_havola(joy)
        if not havola:
            return f'{e} {nom} — joy belgilanmagan'
        return f'{e} {nom} — <a href="{havola}">Yandex xaritada ochish</a>'
    return f"{nom}: <code>{html_escape(joy.get('manzil') or '—')}</code>"   # 3633: bosilsa nusxa


def elon_ranglar(elon):
    """BUGUN236 §8: e'lonning ranglari — `ranglar` ustuni (JSON [{uz, ru, soni, rasm}], sayt elonRanglar bilan bir xil). Bo'sh/buzuq → []."""
    v = (elon or {}).get('ranglar')
    if isinstance(v, str):
        if not v.strip():
            return []
        try:
            v = json.loads(v)
        except Exception:
            return []
    if not isinstance(v, list):
        return []
    res = []
    for r in v:
        if isinstance(r, dict) and str(r.get('uz') or '').strip():
            try:
                n = max(0, int(float(str(r.get('soni', 0)).strip() or 0)))
            except Exception:
                n = 0
            res.append({'uz': str(r['uz']).strip(), 'ru': str(r.get('ru') or '').strip(), 'soni': n})
    return res


def _buyurtma_ranglar(elon, ranglar):
    """BUGUN236 §8: mijoz tanlagan ranglar [(nom, dona)] — har rang o'z sonigacha (e'londa yo'q / qolmagan rang tushib qoladi).
    E'lon ranglari bot keshida hali yo'q bo'lsa (eski kesh) — rang nomi saqlanadi, dona umumiy chegarada (_buyurtma_soni)."""
    tanlov = (ranglar or {}).get(str(elon.get('num', ''))) or []
    if not tanlov:
        return []
    bor = {}
    for r in elon_ranglar(elon):
        bor.setdefault(r['uz'].casefold(), r)
        if r['ru']:
            bor.setdefault(r['ru'].casefold(), r)
    res = []
    for nom, d in tanlov:
        r = bor.get(nom.casefold())
        if bor and not r:
            continue
        if r:
            d = min(d, r['soni'])
            nom = r['uz']
        if d >= 1:
            res.append((nom, d))
    return res


def _buyurtma_sarlavha(elon, model, ranglar=None):
    nom = elon_nomi(elon, model, 'uz') or f"E'lon №{elon.get('num', '')}"
    xotira = elon_qavs(elon)   # BUGUN260-7: xotira + xususiyat
    rr = _buyurtma_ranglar(elon, ranglar)
    # 4868: to'liq nom «Anker Nano … — Pushti» — nomda bor rang qayta qo'shilmaydi («— Pushti — Pushti»)
    rr = [(r, d) for r, d in rr if not (d == 1 and len(rr) == 1 and _nomda_bor(nom, r))]
    if rr:   # BUGUN236 §8: «Powerbank — Oq × 1, Qora × 2» (e'lonning umumiy rangi o'rniga)
        rang = ', '.join(f'{r} × {d}' if (d > 1 or len(rr) > 1) else r for r, d in rr)
        return nom + (f' ({xotira})' if xotira else '') + f' — {rang}'
    rang = clean_color(elon.get('color') or '')
    if rang and _nomda_bor(nom, rang):
        rang = ''
    return nom + (f' ({xotira})' if xotira else '') + (f' {rang}' if rang else '')


def _nomda_bor(nom, soz):
    """4868: so'z nomda alohida so'z sifatida bormi (katta-kichik harf farqsiz) — sayt nomdaBor() bilan bir xil."""
    soz = str(soz or '').strip()
    if not soz:
        return False
    return re.search(r'(?<!\w)' + re.escape(soz) + r'(?!\w)', str(nom or ''), re.I) is not None


def _buyurtma_soni(elon, sonlar, ranglar=None):
    """BUGUN236: mijoz tanlagan dona soni — ko'p donali tovarda omborda borigacha, bitta tovarda — doim 1.
    §8: rang tanlangan bo'lsa — ranglar donasi yig'indisi (har rang o'z sonigacha)."""
    rr = _buyurtma_ranglar(elon, ranglar)
    try:
        n = sum(d for _, d in rr) if rr else int((sonlar or {}).get(str(elon.get('num', '')), 1))
    except Exception:
        n = 1
    if not kop_donali(elon):
        return 1
    return max(1, min(n, soni_val(elon) or 1, 99))


# ══ BUGUN287: kelishilgan narx — admin savatni ulashishdan oldin narxni tushirsa, narx FAQAT shu havolaga (Store'dagi
# SavatHavolalar.narxlar) yoziladi. Sayt botga faqat havola KODINI yuboradi (narx emas) — bot narxni Apps Script'dan o'zi oladi
# (API_KEY bilan). Haqiqiy narx = min(kelishilgan, Store'dagi hozirgi narx); chegirma = Store − haqiqiy (1 donaga).
def _savat_kel_narxlar(kodlar):
    """kodlar — havola kodlari (≤3). Qaytaradi ({num: kelishilgan $}, ogoh): ogoh — havola o'qilmadi / muddati o'tgan (narx
    Store'dagicha qoladi, admin xabarida ko'rinadi). 3301: kel['_tarkib'] — {num: [(rang, dona)]} havola tarkibi (_havola_tenglash);
    narx hamma tovarga olinadi — mijoz olib tashlagan tovar ham to'plamga qaytadi."""
    kel, ogoh, lim, tarkib = {}, False, {}, {}
    for k in kodlar:
        r = _kk_sheet('savatOl', timeout=20, kod=k)
        if not (r and r.get('ok')):
            ogoh = True
            continue
        for n, v in (r.get('narxlar') or {}).items():
            try:
                x = float((v or {}).get('narx'))
            except Exception:
                continue
            if x >= 0:   # 3295: 0 — 🎁 sovg'a
                kel[str(n)] = min(x, kel.get(str(n), x))
                try:   # 3740: havola yaratilgandagi Store narxidan katta — ustama (narx Store o'zgarsa ham o'sha)
                    if x > float((v or {}).get('asl')):
                        u = kel.setdefault('_ustama', [])   # ro'yxat (set emas) — JSON'ga yoziladi
                        if str(n) not in u:
                            u.append(str(n))
                except Exception:
                    pass
        if r.get('tur') == 'tanlov':   # 3637: tanlov — to'plam emas (tarkib majburlanmaydi), n tadan ortig'i — Store narxi
            try:
                tn = max(1, int(r.get('n') or 1))
            except Exception:
                tn = 1
            g = [str(x) for x in r.get('nums') or []]
            kel.setdefault('_tanlov', []).append((g, tn))
            for n in g:
                if kel.get(n) == 0:
                    lim[n] = max(lim.get(n, 0), 1)
            continue
        soni, qat = {}, {}
        for q in r.get('qatorlar') or []:
            try:
                n, d = str(q.get('num')), int(q.get('soni'))
            except Exception:
                continue
            soni[n] = soni.get(n, 0) + d
            qat.setdefault(n, []).append((str(q.get('rang') or ''), d))
        for n in r.get('nums') or []:   # BUGUN275 havolasi — dona / rangsiz, har tovar 1 ta (sayt ham shunday ochadi)
            qat.setdefault(str(n), [('', 1)])
        for n, d in soni.items():
            if kel.get(n) == 0:
                lim[n] = max(lim.get(n, 0), d)
        for n, q in qat.items():   # bir nechta kod (eski sayt) — ko'p donalisi
            if sum(d for _, d in q) > sum(d for _, d in tarkib.get(n, [])):
                tarkib[n] = q
    if lim:
        kel['_soni'] = lim   # 3295: sovg'a tovar — havolada admin bergan dona (_sovga_holat; raqam emas — narxlar bilan aralashmaydi)
    if tarkib:
        kel['_tarkib'] = tarkib
    return kel, ogoh


def _havola_tenglash(num, qolgan_nums, sonlar, ranglar, kel):
    """3301: havoladan kelgan buyurtma HAVOLADAGICHA yoziladi — butun havola bitta to'plam (Owner: «telefon olsa charger bonus qilsam,
    telefonni olib tashlab chargerni tekin oladi»). Dona / rang — havoladagi; olib tashlangan tovar qaytadi; havolada yo'q tovar — Store
    narxida qoladi (sovg'a avtomatik tasdiqlanmaydi). Rad etilmaydi (buyurtma hech qachon rad etilmaydi — _buyurtma_tayyorla); farq —
    kel['_farq'], adminga ⚠️. Havola o'qilmasa _tarkib yo'q — eski xulq, _sovga_holat ogohlantirishi zaxira.
    Qaytaradi (num, qolgan_nums, sonlar, ranglar). Fon oqimida (elon_cache_get)."""
    _tanlov_cheklash([str(num)] + [str(n) for n in qolgan_nums], sonlar, ranglar, kel)
    tarkib = (kel or {}).get('_tarkib')
    if not tarkib:
        return num, list(qolgan_nums), sonlar, ranglar
    nums = [str(num)] + [str(n) for n in qolgan_nums]
    son2, rang2 = dict(sonlar or {}), dict(ranglar or {})
    for n, q in tarkib.items():
        son2[n] = sum(d for _, d in q)
        rr = [x for x in q if x[0]]
        if rr:
            rang2[n] = rr
        else:
            rang2.pop(n, None)
    farq = []
    for n in tarkib:
        if n not in nums:
            farq.append(f"№{n} qaytarildi")
            continue
        e = elon_cache_get(n)[0] or {'num': n}
        a, b = _buyurtma_soni(e, sonlar, ranglar), _buyurtma_soni(e, son2, rang2)
        if a != b:
            farq.append(f"№{n}: {a} → {b} dona")
        elif n in (ranglar or {}) and sorted(_buyurtma_ranglar(e, ranglar)) != sorted(_buyurtma_ranglar(e, rang2)):
            farq.append(f"№{n}: rang")
    farq += [f"№{n} havolada yo'q — Store narxida" for n in nums if n not in tarkib]
    if farq:
        kel['_farq'] = list(kel.get('_farq') or []) + farq
    return num, list(qolgan_nums) + [n for n in tarkib if n not in nums], son2, rang2


def _tanlov_cheklash(nums, sonlar, ranglar, kel):
    """3637: tanlov havolasi — kelishilgan narx (🎁 ham) faqat birinchi n donaga (savat tartibida). Ortig'i — Store narxida, adminga
    ⚠️ (rad etilmaydi). Nega: mijoz sayt chegarasini aylanib o'tsa ham (eski sayt / qo'lda so'rov) n tadan ko'p arzon olmasin."""
    for guruh, tn in (kel or {}).get('_tanlov') or []:
        qoldi = tn
        for n in nums:
            if n not in guruh or n not in kel:
                continue
            d = _buyurtma_soni(elon_cache_get(n)[0] or {'num': n}, sonlar, ranglar)
            if d <= qoldi:
                qoldi -= d
                continue
            kel.pop(n, None)
            kel['_farq'] = list(kel.get('_farq') or []) + [f"№{n}: tanlovdan ortiq ({tn} ta) — Store narxida"]


# ══ 3637: vaucher — sayt faqat KODni yuboradi ('konkurs' yoki havola kodi); summa / tur / muddat / egasi — Apps Script'dan
# (vaucherIshlat, API_KEY). Chegirma = min(summa, mos tovarlar narxi × dona); tur 'telefon' — faqat smartfonlar.
_VAUCHER_SABAB = {'muddat': "muddati o'tgan", 'boshqa': "boshqa odamga bog'langan", 'ishlatilgan': 'allaqachon ishlatilgan',
                  'yoq': 'topilmadi', 'mos': "mos tovar yo'q"}


def _vkod_qoy(uid, order, joy, num, qolgan_nums, sonlar, ranglar, kel):
    """Fon oqimida. Qaytaradi yangi kel: '_vkod' {kod, summa, chegirma, tur} yoki '_vkod_ogoh' (sabab). Takror chaqirish xavfsiz
    (Apps Script bir buyurtmaga bir marta yozadi). Mos tovar umuman yo'q bo'lsa Apps Script chaqirilmaydi — vaucher yonmaydi."""
    kod = str((joy or {}).get('vaucher') or '')
    if not kod:
        return kel
    kel = dict(kel or {})
    asos = {'telefon': 0.0, 'hammasi': 0.0}
    for n in [str(num)] + [str(x) for x in qolgan_nums]:
        e, ms = elon_cache_get(n)
        if not e:
            continue
        narx, _ = _kel_narx(e, kel)
        if not narx:
            continue
        s = narx * _buyurtma_soni(e, sonlar, ranglar)
        asos['hammasi'] += s
        if elon_turi(e, ms or {}) == 'phone':
            asos['telefon'] += s
    if not asos['hammasi'] or (kod == 'konkurs' and not asos['telefon']):
        kel['_vkod_ogoh'] = 'mos'
        return kel
    if kod == 'konkurs' and _vaucher_ishlatganmi(uid):   # KONKURS10 (3638) bilan — konkurs vaucheri bir kishiga bir marta
        kel['_vkod_ogoh'] = 'ishlatilgan'
        return kel
    r = _kk_sheet('vaucherIshlat', timeout=20, user_id=str(uid), kod=kod, order=order)
    if not (r and r.get('ok')):
        kel['_vkod_ogoh'] = (r or {}).get('msg') or "o'qilmadi"
        return kel
    try:
        summa = max(0.0, min(500.0, float(r.get('summa') or 0)))
    except Exception:
        summa = 0.0
    tur = 'hammasi' if r.get('tur') == 'hammasi' else 'telefon'
    ch = round(min(summa, asos[tur]), 2)
    if ch > 0:
        kel['_vkod'] = {'kod': kod, 'summa': summa, 'chegirma': ch, 'tur': tur}
    else:
        kel['_vkod_ogoh'] = 'mos'
    return kel


def _vaucher_ch(kel):
    """3637: vaucher chegirmasi $ (yo'q — 0)."""
    try:
        return float(((kel or {}).get('_vkod') or {}).get('chegirma') or 0)
    except Exception:
        return 0.0


def _kel_narx(elon, kel):
    """(narx 1 dona, chegirma 1 dona) — kelishilgan narx bo'lsa va Store narxidan past bo'lsa — o'sha, aks holda Store narxi.
    3740: ustama havola (kel['_ustama'] — yaratilganda Store'dan yuqori edi) — narx o'sha, chegirma 0."""
    asl = _narx_son(elon)
    num = str(elon.get('num', ''))
    k = (kel or {}).get(num)
    if asl is not None and k is not None and k >= 0 and num in ((kel or {}).get('_ustama') or ()):
        return round(k, 2), max(0, round(asl - k, 2))
    if asl is None or k is None or not (0 <= k < asl):
        return asl, 0
    return round(k, 2), round(asl - k, 2)


# ══ 3295: kelishilgan narx 0 — 🎁 sovg'a. Hammasi sovg'a bo'lsa to'lov so'ralmaydi, buyurtma darhol «to'landi»; aralash savatda —
# faqat pullik qism (oddiy oqim). Qarorni FAQAT server hisobi beradi (narx — Apps Script havolasidan, sayt yuborgan jami emas).
def _sovga_holat(elonlar, sonlar, ranglar, kel, ogoh):
    """(sovga, tasdiq). sovga — hamma tovar havolada $0. tasdiq — o'zi «to'landi» bo'ladi: e'lon yopiq / topilmagan yoki mijoz
    havoladagidan ko'p dona so'ragan bo'lsa — yo'q (admin ko'rib o'zi tasdiqlaydi: Store'ga $0 sotuv ko'r-ko'rona yozilmasin)."""
    kn = [_kel_narx(e, kel) for e in elonlar]
    sovga = bool(kn) and all(n == 0 and c > 0 for n, c in kn) and not any(o == 'topilmadi' for _, o in ogoh)
    lim = (kel or {}).get('_soni') or {}
    kop = any(_buyurtma_soni(e, sonlar, ranglar) > lim.get(str(e.get('num', '')), 99) for e in elonlar)
    return sovga, sovga and not ogoh and not kop


# ══ 3638: konkurs vaucheri — bitta umumiy kod, bitta smartfonga −10$, har Telegram ID bir marta, 2026-11-17 20:00 Toshkent gacha.
# Narxni FAQAT bot hisoblaydi (sayt faqat kodni yuboradi). kel mexanizmi orqali — admin xabari, «Buyurtmalarim» jami, to'lov summasi.
VAUCHER_KOD = 'KONKURS10'
VAUCHER_USD = 10
VAUCHER_TUGASH = 1794927600   # 2026-11-17 15:00 UTC = 20:00 Toshkent
_VAUCHER_ISHLATGAN = set()


def _vaucher_ishlatganmi(uid):
    if str(uid) in _VAUCHER_ISHLATGAN:
        return True
    with _MIJOZ_LOCK:
        return any((b.get('vaucher') or b.get('vch_kod') == 'konkurs') and b.get('holat') != 'bekor'   # 3637: konkurs vaucheri ham
                   for b in (_mijoz_ol(uid).get('buyurtma') or []))


def _vaucher_qoy(uid, num, qolgan_nums, sonlar, ranglar, kel):
    """Shartlar to'g'ri bo'lsa — har bir smartfonga (kelishilgan narxsiz) kel[num] = narx − 10$; kel qaytadi."""
    kel = dict(kel or {})
    try:
        if time.time() >= VAUCHER_TUGASH or _vaucher_ishlatganmi(uid):
            return kel
        for n in [num] + list(qolgan_nums or []):
            n = str(n)
            if n in kel:
                continue
            e, models = elon_cache_get(n)
            if not e or not str(e.get('specId') or '').strip() or elon_turi(e, models) != 'phone':
                continue
            asl = _narx_son(e)
            if asl is None or asl <= VAUCHER_USD:
                continue
            kel[n] = round(asl - VAUCHER_USD, 2)   # Owner 2026-11-16 19:50: har bir smartfonga −10$ (har donaga)
            kel['_vaucher'] = round((kel.get('_vaucher') or 0) + VAUCHER_USD * max(1, _buyurtma_soni(e, sonlar, ranglar)), 2)
        return kel
    except Exception as ex:
        logger.error(f'vaucher_qoy: {ex}')
    return kel


_SINOV_BOSH = "🧪 <b>SINOV</b> — admin sinov xaridi (Sheets / Store / Ombor'ga yozilmaydi)\n"   # 3394


def _buyurtma_matn(uid, elon, model, order, ism, tel, joy, kurs, qolgan=(), sonlar=None, ranglar=None, kel=None, kel_ogoh=False,
                   ogoh=(), tel_ogoh=False):
    """Adminga boradigan xabar (HTML). Narx — SERVERDAGI e'londan (mijoz yuborganiga ishonilmaydi).
    BUGUN224: qolgan — savatdan sotib olishda qolgan tovarlar [(elon, model), …]; narx — hammasining jami.
    BUGUN236: sonlar — {num: dona}; narx × dona (dona ko'p donali tovarda omborda borigacha cheklanadi).
    §8: ranglar — {num: [(rang, dona)]}; sarlavhada «Oq × 1, Qora × 2», dona — ularning yig'indisi.
    BUGUN295: ogoh — [(num, 'yopiq' | 'topilmadi')] (buyurtma rad etilmaydi — admin ko'radi); tel_ogoh — saqlangan raqam topilmadi."""
    qatorlar = [(elon, model)] + list(qolgan)
    donalar = [_buyurtma_soni(e, sonlar, ranglar) for e, _ in qatorlar]
    kn = [_kel_narx(e, kel) for e, _ in qatorlar]   # BUGUN287: kelishilgan narx (havoladan, bot o'zi olgan)
    narxlar = [n for n, _ in kn]
    cheg = [c for _, c in kn]
    cheg_jami = round(sum(c * d for c, d in zip(cheg, donalar)), 2)
    _vch_c = float((kel or {}).get('_vaucher') or 0)   # 3638: vaucher jami — har smartfonga −10$
    sovga, tasdiq = _sovga_holat([e for e, _ in qatorlar], sonlar, ranglar, kel, ogoh)
    usd = None if any(n is None for n in narxlar) else sum(n * d for n, d in zip(narxlar, donalar))
    vch = _vaucher_ch(kel)   # 3637
    if usd is not None and vch:
        usd = round(max(0.0, usd - vch), 2)
    narx = f'{usd:g}$' if usd is not None else '—'
    # so'm — 1 000 gacha yaxlit (to'lov sahifasidagi summa bilan bir xil bo'lsin: mijoz ko'rgan = admin ko'rgan)
    som = (f"{int(round(usd * kurs / 1000.0)) * 1000:,}".replace(',', ' ') + " so'm") if (usd is not None and kurs) else '—'
    kurs_s = f'{kurs:,}'.replace(',', ' ')
    def _dona(n, d, c=0):   # «35$ × 2 = 70$» · bitta bo'lsa «35$» · BUGUN287: kelishilgan bo'lsa « 🎟 (Store 50$)»
        if n is None:
            return '—'
        if n == 0 and c > 0:   # 3295
            return "🎁 Sovg'a" + (f' × {d}' if d > 1 else '') + f' (Store {c:g}$)'
        s = f'{n:g}$ × {d} = {round(n * d, 2):g}$' if d > 1 else f'{n:g}$'
        return s + (f' 🎟 (Store {round(n + c, 2):g}$)' if c > 0 else '')
    def _nom(e, m):   # 2011: tovar nomi — Store'dagi kartaga havola (Owner: «qaysi tovar ekanini bilishim uchun»)
        t = html_escape(_buyurtma_sarlavha(e, m, ranglar))
        n = str(e.get('num', '')).strip()
        return f'<a href="https://t.me/{BOT_USERNAME}?startapp=elon_{html_escape(n)}">{t}</a>' if n.isdigit() else t
    if len(qatorlar) == 1:
        tovar = (f"📱 <b>{_nom(elon, model)}</b> · e'lon №{html_escape(elon.get('num', ''))}\n"
                 + (f"🔢 <b>{donalar[0]} dona</b> · {html_escape(_dona(narxlar[0], donalar[0], cheg[0]))}\n" if donalar[0] > 1 else ''))
    else:
        tovar = f"🧺 <b>Savatdan — {len(qatorlar)} ta tovar:</b>\n" + ''.join(
            f"{i}. <b>{_nom(e, m)}</b> · №{html_escape(e.get('num', ''))}"
            f" · {html_escape(_dona(n, d, c))}\n"
            for i, ((e, m), n, d, c) in enumerate(zip(qatorlar, narxlar, donalar, cheg), 1))
    jami_s = 'Jami ' if (len(qatorlar) > 1 or donalar[0] > 1) else ''
    ogoh_s = ''.join(f"⚠️ №{html_escape(n)}: {_BUYURTMA_OGOH.get(o, o)}\n" for n, o in ogoh)
    tel_s = html_escape(tel) if tel else _BUYURTMA_TEL_YOQ
    if tasdiq:   # 3295: «\n\n✅ To'landi» — _buyurtma_holat_matn keyingi bosqichlarni shu qatorga ulaydi
        holat_s = f"✅ <b>To'landi</b> · {_kk_vaqt(time.time())[-5:]} — 🎁 sovg'a, to'lov yo'q\n"
    elif sovga:
        # 3641: sovg'ada «To'lov» so'zi / tugmasi yo'q (Owner 2026-11-16: «0$lik zakazga … to'lov kutilyapti chiqyapti»)
        holat_s = ("⏳ <b>Sovg'a — tekshiring</b> (e'lon yopiq yoki dona havoladagidan ko'p). "
                   "To'g'ri bo'lsa «✅ Sovg'a — tasdiqlash» ni bosing.\n")
    elif (joy or {}).get('tolov') == 'naqd':   # 3420: naqd — chek so'ralmaydi, pul topshirishda olinadi
        holat_s = "⏳ <b>To'lov kutilmoqda</b> — 💵 naqd: topshirishda olinadi, chek so'ralmaydi.\n"
    else:
        holat_s = ("⏳ <b>To'lov kutilmoqda</b> — chek hali kelmagan. Mijoz chekni o'zi yuboradi; "
                   "kelmasa — telefon qiling.\n")
    return (("🎁 <b>Sovg'a — yangi buyurtma</b>" if sovga else "🛒 <b>Yangi buyurtma</b>") + f" №{html_escape(order)}\n\n"
            + tovar +
            ("💵 🎁 <b>Sovg'a — 0$</b>\n" if sovga else f"💵 {jami_s}{html_escape(narx)} ≈ {html_escape(som)} (kurs {kurs_s})\n")
            + (f"🎟 <b>Konkurs vaucheri −{_vch_c:g}$</b>\n" if _vch_c > 0 else '')
            + (f"🎟 <b>Admin chegirmasi: −{round(cheg_jami - _vch_c, 2):g}$</b> (kelishilgan narx, havoladan)\n"
               if cheg_jami - _vch_c > 0.001 else '')
            + (f"🎟 <b>Vaucher −{vch:g}$</b>" + (' (konkurs)' if (kel or {})['_vkod'].get('kod') == 'konkurs' else '') + "\n"
               if vch else '')
            + (f"⚠️ Vaucher qo'llanmadi — {html_escape(_VAUCHER_SABAB.get(kel['_vkod_ogoh'], kel['_vkod_ogoh']))}, "
               "narx vauchersiz.\n" if (kel or {}).get('_vkod_ogoh') else '')
            + ("⚠️ Mijoz ulashilgan havoladan keldi, lekin havola o'qilmadi / muddati o'tgan — narx Store'dagicha.\n"
               if kel_ogoh else '')
            + (f"⚠️ Mijoz savati havoladan farq qildi — havoladagicha yozildi: {html_escape('; '.join((kel or {}).get('_farq') or ()))}\n"
               if (kel or {}).get('_farq') else '') + ogoh_s +
            "\n"
            f"👤 {html_escape(ism)}\n"
            f"📞 {tel_s}\n"
            f"📍 {_buyurtma_joy_matn(joy)}\n"
            + ("💵 To'lov: <b>naqd</b> (topshirishda)\n" if (joy or {}).get('tolov') == 'naqd' else '') + "\n"
            + holat_s +
            f"🕒 {_kk_vaqt(time.time())}")


# ══ BUGUN227: buyurtma holati — adminning tugmalari (✅ To'lov keldi · 🚚 Yo'lda · 📦 Yetkazildi) ══
# Holat faqat ALGA siljiydi: kutilmoqda → tolandi → yolda → yetkazildi (bosqichni o'tkazib yuborish mumkin: to'lov chekini ko'rmay
# «Yo'lda» desa ham bo'ladi). «bekor» (mijoz bekor qilgan) — oxirgi holat: undan keyin tugmalar ish bermaydi. Holat Sheets'ga yoziladi
# (Buyurtmalar varag'i), mijozga botda qisqa xabar (uz + ru), saytdagi «Buyurtmalarim» shu holatni ko'rsatadi.
# 3288: «yopildi» — oxirgi bosqich (sharh qoldirildi yoki admin yopdi). «yetkazildi» = mijoz qo'liga tegdi («Qabul qilindi»).
_HOLAT_TARTIB = ('kutilmoqda', 'tolandi', 'yolda', 'yetkazildi', 'yopildi')
_HOLAT_ADMIN = {'tolandi': ('✅', "To'lov keldi"), 'yolda': ('🚚', "Yo'lda"), 'yetkazildi': ('📦', 'Yetkazildi'),
                'yopildi': ('🔕', "Baho so'ramay yopish")}
_HOLAT_TASDIQ = ('tolandi', 'yolda', 'yetkazildi', 'yopildi')   # BUGUN275: to'lov tasdiqlangan — Store'da «sotildi»
_HOLAT_ADMIN_NOM = {'kutilmoqda': "⏳ To'lov kutilmoqda", 'tolandi': "✅ To'lov keldi", 'yolda': "🚚 Yo'lda",
                    'yetkazildi': '📦 Yetkazildi', 'yopildi': '✅ Yakunlandi', 'bekor': '❌ Mijoz bekor qilgan'}
_HOLAT_MIJOZ = {   # mijozga xabar: (uz, ru) — {o} buyurtma raqami
    'tolandi': ("✅ <b>Buyurtma №{o}</b> — to'lovingiz qabul qilindi. Rahmat!",
                "✅ <b>Заказ №{o}</b> — оплата получена. Спасибо!"),
    'yolda': ("🚚 <b>Buyurtma №{o}</b> yo'lga chiqdi!\nQo'lingizga tekkach «✅ Qabul qilib oldim» ni bosing.",
              "🚚 <b>Заказ №{o}</b> уже в пути!\nКогда получите — нажмите «✅ Получил»."),
    'yetkazildi': ("📦 <b>Buyurtma №{o}</b> qabul qilindi. Xaridingiz uchun rahmat!\n⭐ Baho qoldiring — 1 daqiqa.",
                   "📦 <b>Заказ №{o}</b> получен. Спасибо за покупку!\n⭐ Оставьте отзыв — 1 минута."),
    'yopildi': ("✅ <b>Buyurtma №{o}</b> yakunlandi. Xaridingiz uchun rahmat!",
                "✅ <b>Заказ №{o}</b> завершён. Спасибо за покупку!"),
}
# 3420: «O'zim olib ketaman» — yo'l bosqichi yo'q: «Yo'lda» o'rniga «Tayyor — olib ketishingiz mumkin», «Yetkazildi» o'rniga «Topshirildi».
# Ichki holat nomlari o'sha (yolda / yetkazildi) — Sheets, sayt, sharh oqimi o'zgarmaydi; faqat matn va tugma nomi boshqa.
# NEGA: Owner 2026-11-10 — «o'zim olib ketaman dedi, olib ketdi — hali ham botda «yo'lga chiqdi», BTS / Yandex havola … skip qilish kerak».
_HOLAT_MIJOZ_OZIM = {
    'yolda': ("🏪 <b>Buyurtma №{o}</b> tayyor — do'kondan olib ketishingiz mumkin!\nOlgach «✅ Qabul qilib oldim» ni bosing.",
              "🏪 <b>Заказ №{o}</b> готов — можно забрать в магазине!\nКогда заберёте — нажмите «✅ Получил»."),
    'yetkazildi': ("🤝 <b>Buyurtma №{o}</b> topshirildi. Xaridingiz uchun rahmat!\n⭐ Baho qoldiring — 1 daqiqa.",
                   "🤝 <b>Заказ №{o}</b> выдан. Спасибо за покупку!\n⭐ Оставьте отзыв — 1 минута."),
}
_HOLAT_OZIM = {'yolda': ('🏪', 'Tayyor — olib ketishi mumkin', 'Tayyor'), 'yetkazildi': ('🤝', 'Topshirildi', 'Topshirildi')}


def _ozimmi(b):
    """3420: «O'zim olib ketaman» buyurtmasi."""
    b = b or {}
    return (b.get('tur') or (b.get('joy') or {}).get('tur')) == 'ozim'


def _naqdmi(b):
    """3420: «💵 Naqd beraman» — chek so'ralmaydi, pul topshirishda / kuryerga."""
    b = b or {}
    return b.get('tolov') == 'naqd' or (b.get('joy') or {}).get('tolov') == 'naqd'


def _tasdiqlangan(b):
    """Store'da «sotildi» bo'ladigan holat. Naqd — pul qo'lga tekkanda (topshirildi / yakunlandi), kartada — to'lov kelganda."""
    h = (b or {}).get('holat')
    return h in (('yetkazildi', 'yopildi') if _naqdmi(b) else _HOLAT_TASDIQ)


# ══ 4895: «Olganda to'laydi» — karta buyurtmasi to'lovsiz yo'lga chiqdi ══
# Belgi yozuvning `yetkaz` lug'atida (Sheets'ga JSON bo'lib boradi, bot qayta yonsa ham qoladi): olg — olganda to'laydi · tol_ts — to'lov
# keldi · tol_sor — «to'ladimi?» so'ralgan · tol_yoq — «Hali yo'q» · qe — oxirgi eslatma kuni. Holat zanjiri o'zgarmaydi: to'lov yo'lda
# yoki yetkazilgandan keyin kelsa holat orqaga qaytmaydi, faqat tol_ts yoziladi — Store'dagi sotuv ikki marta yozilmaydi.
def _olgandami(b):
    b = b or {}
    return bool((b.get('yetkaz') or {}).get('olg')) and not _naqdmi(b) and not b.get('sovga')


def _qarzmi(b):
    """Jo'natilgan, puli hali kelmagan."""
    return _olgandami(b) and not b['yetkaz'].get('tol_ts') and b.get('holat') in ('yolda', 'yetkazildi', 'yopildi')


def _tolov_kut(b):
    """To'lov (chek) qabul qilinadigan buyurtma."""
    return bool(b) and (b.get('holat') == 'kutilmoqda' or _qarzmi(b))


def _olg_belgi(b, y, eski, yangi):
    """To'lov kutilayotgan karta buyurtmasi to'g'ridan yo'lga chiqsa (topshirilsa) — y ga belgi. Yopish — qarz emas: admin eski
    buyurtmani shunday yig'ishtiradi."""
    if eski == 'kutilmoqda' and yangi in ('yolda', 'yetkazildi') and not _naqdmi(b) and not b.get('sovga'):
        y['olg'] = 1


def _holat_tugma(b, h):
    """Admin tugmasi matni: (emoji, nom). Olib ketishda — «Tayyor», «Topshirildi»; naqdda topshirish — «· 💵 naqd olindi»."""
    e, nom = _HOLAT_ADMIN[h]
    if _ozimmi(b) and h in _HOLAT_OZIM:
        e, nom = _HOLAT_OZIM[h][0], _HOLAT_OZIM[h][1]
    if h == 'yetkazildi' and _naqdmi(b):
        nom += ' · 💵 naqd olindi'
    return e, nom


def _holat_qator_nom(b, h):
    """Xabardagi holat zanjiri bo'g'ini: (emoji, nom)."""
    e, nom = _HOLAT_QATOR[h]
    if _ozimmi(b) and h in _HOLAT_OZIM:
        e, nom = _HOLAT_OZIM[h][0], _HOLAT_OZIM[h][2]
    if h == 'yetkazildi' and _naqdmi(b):
        nom += ' · 💵 naqd olindi'
    return e, nom
_HOLAT_MIJOZ_TUGMA = {   # 3288: xabar tagidagi tugma — sayt «Buyurtmalarim» (qabul / sharh shu yerda)
    'yolda': ("📦 Buyurtmalarim", "📦 Мои заказы"),
    'yetkazildi': ("⭐ Baho qoldirish", "⭐ Оставить отзыв"),
}


# BUGUN295: buyurtma xabaridagi holat qatori — admin tugma bosganda xabar MATNI ham o'zgaradi (ilgari faqat tugmalar o'zgarib,
# «⏳ To'lov kutilmoqda — chek hali kelmagan…» qolib ketardi). Bosqichlar ketma-ket: «✅ To'landi · 20:31 → 🚚 Yo'lda · 21:05».
_HOLAT_QATOR = {'tolandi': ('✅', "To'landi"), 'yolda': ('🚚', "Yo'lda"), 'yetkazildi': ('📦', 'Yetkazildi'),
                'yopildi': ('✅', 'Yakunlandi')}   # 3420: «🔒 Yopildi» o'rniga (eski xabarlarda qoladi — RE taniydi)
_HOLAT_QATOR_RE = re.compile("\n\n(?:⏳ To'lov kutilmoqda|⏳ Sovg'a|✅ To'landi|🚚 Yo'lda|📦 Yetkazildi|🔒 Yopildi|✅ Yakunlandi"
                             "|🏪 Tayyor|🤝 Topshirildi)")
_BUYURTMA_VAQT_RE = re.compile(r'🕒 (?:Buyurtma: )?(\d\d\.\d\d\.\d{4} \d\d:\d\d)')


def _u16(s):
    """Telegram entity offset / length — UTF-16 birligida."""
    return len(s.encode('utf-16-le')) // 2


def _buyurtma_holat_matn(text, entities, holat, ts, b=None):
    """Admin xabari (text + entities, Telegram'dan qaytgan) → (yangi text, entities): holat qatoridan pasti almashadi.
    Holat qatori topilmasa (boshqa xabar) yoki xabarda shu holat allaqachon yozilgan bo'lsa (3302) — None."""
    if holat not in _HOLAT_QATOR:
        return None
    m = None
    for m in _HOLAT_QATOR_RE.finditer(text or ''):
        pass
    if not m:
        return None
    bosh, dum = text[:m.start()], text[m.start() + 2:]
    v = _BUYURTMA_VAQT_RE.search(dum)
    eski = dum.split('\n', 1)[0]
    qarz = _qarzmi(b)
    if holat == 'yopildi' and qarz:   # 4895: puli kelmagan buyurtma «Yakunlandi» emas
        holat = 'yetkazildi'
    kut = ", to'lov kutilyapti"
    zanjir = [] if eski.startswith('⏳') else [x.replace(kut, '') for x in eski.split(' → ')]
    joriy = '{} {}'.format(*_holat_qator_nom(b, holat))   # 3420: olib ketish / naqd
    if not any(x.startswith(joriy) for x in zanjir):
        zanjir.append(f"{joriy} · {_kk_vaqt(ts)[-5:]}")
    tol = ((b or {}).get('yetkaz') or {}).get('tol_ts') if _olgandami(b) else None
    if tol and not any(x.startswith("✅ To'landi") for x in zanjir):
        oldin = tol <= float((b or {}).get('holat_ts') or 0)
        zanjir.insert(len(zanjir) - 1 if oldin else len(zanjir), f"✅ To'landi · {_kk_vaqt(tol)[-5:]}")
    if qarz and holat == 'yetkazildi':
        zanjir = [x.replace(joriy, joriy + kut, 1) if x.startswith(joriy) else x for x in zanjir]
    qator = ' → '.join(zanjir)
    if qator == eski and qarz == ("💵 To'lov: olganda" in dum):
        return None
    yangi = bosh + '\n\n' + qator + ("\n💵 To'lov: olganda" if qarz else '') + (f"\n🕒 Buyurtma: {v.group(1)}" if v else '')
    e, qolgan = zanjir[-1].split(' ', 1)
    nom = qolgan.rsplit(' · ', 1)[0]
    oldi = ''.join(x + ' → ' for x in zanjir[:-1])
    chek = _u16(bosh)
    ents = []
    for x in (entities or []):
        o, ln = int(x.get('offset', 0)), int(x.get('length', 0))
        if o >= chek:
            continue
        y = dict(x)
        y['length'] = min(ln, chek - o)
        ents.append(y)
    ents.append({'type': 'bold', 'offset': _u16(bosh + '\n\n' + oldi + e + ' '), 'length': _u16(nom)})
    return yangi, ents


# 3302: bir buyurtmaning admin xabarlari (buyurtma + chek nusxasi) — holat tugmasi qaysi birida bosilsa ham HAMMASIDA holat qatori
# yangilanadi. NEGA: Owner 2026-10-31 — chekdagi «To'landi» bosilgan, chek xabarida esa «⏳ To'lov kutilmoqda» qolgan: bot faqat bosilgan
# xabarni tahrirlardi, matnni ham faqat holat YANGI surilganda (boshqa xabarda allaqachon bosilgan bo'lsa — «eski», faqat tugmalar).
# Telegram'da xabar matnini o'qib bo'lmaydi — yozuvda `admin_xb`: har xabarning id si va joriy matni (text + entities). Render qayta
# yonsa yozuv Sheets'dan tiklanadi, `admin_xb` yo'q — o'shanda faqat bosilgan xabar (eskicha).
_ADMIN_XB_MAX = 6


def _html_b_ents(html):
    """Faqat <b> teglari bo'lgan HTML → (oddiy matn, entities). Chek nusxasi uchun: copyMessage caption'ni qaytarmaydi."""
    matn, ents, bosh = '', [], None
    for q in re.split(r'(</?b>)', html or ''):
        if q == '<b>':
            bosh = _u16(matn)
        elif q == '</b>':
            if bosh is not None and _u16(matn) > bosh:
                ents.append({'type': 'bold', 'offset': bosh, 'length': _u16(matn) - bosh})
            bosh = None
        else:
            matn += _html.unescape(q)
    return matn, ents


def _admin_xb_yoz(uid, order, mid, caption, text, ents):
    """Admin xabarining joriy matni yozuvga (shu id bo'lsa — almashadi)."""
    if not mid or not text:
        return
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return
        royxat = [x for x in (b.get('admin_xb') or []) if x.get('m') != mid]
        royxat.append({'m': int(mid), 'c': 1 if caption else 0, 't': text, 'e': list(ents or [])})
        b['admin_xb'] = royxat[-_ADMIN_XB_MAX:]
        _mijoz_saqlash()


async def _admin_xb_tahrir(chat_id, message_id, caption, yangi_m, klava, uid, order):
    """Holat qatori almashgan matn + tugmalar → Telegram; yetsa yangi matn yozuvga. Natija — _kk_tg niki."""
    if caption:
        natija, j = await blok(_kk_tg, 'editMessageCaption', {
            'chat_id': int(chat_id), 'message_id': message_id, 'caption': yangi_m[0],
            'caption_entities': yangi_m[1], 'reply_markup': klava}, urinish=2)
    else:
        natija, j = await blok(_kk_tg, 'editMessageText', {
            'chat_id': int(chat_id), 'message_id': message_id, 'text': yangi_m[0], 'entities': yangi_m[1],
            'reply_markup': klava, 'link_preview_options': {'is_disabled': True}}, urinish=2)
    if natija == 'yuborildi':
        r = (j or {}).get('result') or {}
        await blok(_admin_xb_yoz, uid, order, message_id, caption, r.get('caption' if caption else 'text') or yangi_m[0],
                   r.get('caption_entities' if caption else 'entities') or yangi_m[1])
    return natija


def _buyurtma_klava(uid, order, holat, bron_nums, b=None):
    """Adminga boradigan buyurtma xabarining tugmalari. Tartib doim bir xil (4895, Owner): keyingi qadam(lar) → manzil → raqam nusxasi →
    «Mijozga yozish» → «Buyurtmani bekor qilish» eng pastda. 3301: bajarilgan qadam tugma emas — xabar matnidagi holat qatorida.
    Bekor qilish — faqat to'lov kutilayotganda (3304): keyin bron ochilsa e'lon yana hammaga sotuvga chiqib qoladi."""
    b = b or {}
    qarz = _qarzmi(dict(b, holat=holat))

    def t(h, matn=None):
        return {'text': matn or '{} {}'.format(*_holat_tugma(b, h)), 'callback_data': f'bh:{h}:{uid}:{order}'}
    qator = []
    if holat == 'kutilmoqda':
        if _naqdmi(b):   # 3420: to'lov topshirishda; «To'lov keldi» bosqichi yo'q
            qator.append([t('yolda')])
        elif b.get('sovga'):   # 3641: tasdiqlanmagan sovg'a (e'lon yopiq / dona ko'p)
            qator.append([t('tolandi', "✅ Sovg'a — tasdiqlash")])
        else:
            qator.append([t('yolda', '🏪 Tayyor' if _ozimmi(b) else "Olganda to'laydi"), t('tolandi')])
    elif holat == 'tolandi':
        qator.append([t('yolda')])
    elif holat == 'yolda':
        qator.append([t('yetkazildi')] + ([t('tolandi')] if qarz else []))
        if not _ozimmi(b):   # 3761: yo'lga chiqqandan keyin ham chek / taksi havolasi (eskisi almashadi)
            qator.append([t('yolda', '🧾 Chek / havola yuborish')])
    elif holat in ('yetkazildi', 'yopildi'):
        if qarz:
            qator.append([t('tolandi')])
        elif holat == 'yetkazildi':   # 3420: yakunlangan, baho ixtiyoriy — xohlasa so'ramay yopadi
            qator.append([t('yopildi')])
    else:   # bekor — tugma emas, holat
        qator.append([{'text': '📍 ' + _HOLAT_ADMIN_NOM.get(holat, holat), 'callback_data': 'bh:-'}])
    if holat in ('kutilmoqda', 'tolandi', 'yolda'):   # 3633: manzil tugmalari — yetkazilguncha
        qator += _buyurtma_joy_tugma(b.get('joy'))
    if holat in ('kutilmoqda', 'tolandi', 'yolda') or qarz:
        tel = str(b.get('tel') or '').strip()[:40]
        if tel:   # 3851 (Owner: «raqam hama joyda bolsin»): matndagi raqam — bosilsa qo'ng'iroq, tugma — bir bosishda nusxa
            qator.append([{'text': f'📋 {tel} — nusxalash', 'copy_text': {'text': tel}}])
    qator.append([{'text': 'Mijozga yozish', 'url': f'tg://user?id={uid}'}])
    if holat == 'kutilmoqda':   # 4868 (Owner): bitta, tasdiq bilan (bkb:)
        qator.append(_bb_tugma(uid, order))
    return {'inline_keyboard': qator}


def _buyurtma_holat_qoy(uid, order, yangi):
    """Holatni oldinga suradi. Qaytaradi (kod, buyurtma): 'ok' · 'eski' (shu yoki oldingi holat) · 'bekor' · 'topilmadi'."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return 'topilmadi', None
        if b.get('holat') == 'bekor':
            return 'bekor', dict(b)
        eski = b.get('holat') if b.get('holat') in _HOLAT_TARTIB else 'kutilmoqda'
        if yangi == 'tolandi' and _qarzmi(b):   # 4895: pul yo'lda / yetkazilgandan keyin keldi — holat joyida qoladi
            b['yetkaz'] = dict(b['yetkaz'], tol_ts=time.time())
            _mijoz_saqlash()
            _mijoz_sync_belgila('b', uid, order)
            return 'ok', dict(b)
        if _HOLAT_TARTIB.index(yangi) <= _HOLAT_TARTIB.index(eski):
            return 'eski', dict(b)
        y = dict(b.get('yetkaz') or {})
        _olg_belgi(b, y, eski, yangi)
        if y:
            b['yetkaz'] = y
        if yangi == 'tolandi' and b.get('jonatildi'):   # 3312: tovar allaqachon yo'lda — «Yo'lda» qayta so'ralmaydi
            yangi = 'yolda'
        b['holat'] = yangi
        b['holat_ts'] = time.time()
        if yangi in ('yetkazildi', 'yopildi'):   # 3288: bot tugmasi — admin bosdi
            y = dict(b.get('yetkaz') or {})
            y.setdefault('qabul_kim' if yangi == 'yetkazildi' else 'yop_kim', 'admin')
            y.setdefault('qabul_ts' if yangi == 'yetkazildi' else 'yop_ts', b['holat_ts'])
            b['yetkaz'] = y
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        return 'ok', dict(b)


_HAVOLA_ALMASH = ("🔁 <b>Buyurtma №{o}</b> — taksi almashdi.\nYangi kuzatish havolasi pastda 👇 (eskisi endi kerak emas).",
                  "🔁 <b>Заказ №{o}</b> — такси заменено.\nНовая ссылка для отслеживания ниже 👇 (старая больше не нужна).")


def _mijoz_matn_klava(b, yangi, havola='', almash=False):
    """(matn, reply_markup | None) — mijozga holat xabari. Til — buyurtma berilganda Telegram'dan olingan; bilinmasa ikkalasi.
    3288: «yolda» / «yetkazildi» tagida sayt «Buyurtmalarim» tugmasi; havola — yetkazish isboti (Yandex …).
    3851: almash — yo'ldagi buyurtmada taksi havolasi almashdi: «🔁 taksi almashdi» matni (har doim YANGI alohida xabar — eski
    xabarni mijoz qaytib ko'rmaydi; Owner 2026-11-19: «yangi habar alohida kelsin, biladi»)."""
    uz, ru = (_HOLAT_MIJOZ_OZIM if _ozimmi(b) and yangi in _HOLAT_MIJOZ_OZIM else _HOLAT_MIJOZ)[yangi]
    if almash and havola and yangi == 'yolda':
        uz, ru = _HAVOLA_ALMASH
    if yangi == 'yolda' and _naqdmi(b):   # 3420
        uz, ru = (uz + "\n💵 To'lov — naqd, " + ("olib ketayotganda." if _ozimmi(b) else "kuryerga."),
                  ru + "\n💵 Оплата — наличными, " + ("при получении." if _ozimmi(b) else "курьеру."))
    o = html_escape(b.get('order', ''))
    til = b.get('til')
    matn = uz.format(o=o) if til == 'uz' else ru.format(o=o) if til == 'ru' else uz.format(o=o) + '\n\n' + ru.format(o=o)
    qator = []
    if havola:
        qator.append([{'text': "🔗 Yetkazishni kuzatish" if til == 'uz' else "🔗 Отследить доставку" if til == 'ru'
                       else "🔗 Kuzatish / Отследить", 'url': havola}])
    if yangi in _HOLAT_MIJOZ_TUGMA:
        tu, tr = _HOLAT_MIJOZ_TUGMA[yangi]
        qator.append([{'text': tu if til == 'uz' else tr if til == 'ru' else f'{tu} / {tr[2:]}',
                       'url': f'https://t.me/{BOT_USERNAME}?startapp=buyurtma'}])
    return matn, ({'inline_keyboard': qator} if qator else None)


_YUB_HOLAT = {'buyurtma': 'Buyurtma', 'sovga': "Sovg'a", 'tolandi': "To'landi", 'yolda': "Yo'lda",
              'yetkazildi': 'Yetkazildi', 'yopildi': 'Yopildi'}


def _yuborilgan_yoz(b, holat, turi, natija, javob=None):
    """3812 (Owner 2026-11-19): mijozga ketgan buyurtma xabari → jadval «Yuborilgan» varag'i (fonda, javob kutilmaydi):
    buyurtma № · holat · til (buyurtmadagi — Telegram ilovasi tili; bo'sh — ikkala tilda ketgan) · turi (matn / havola / rasm) ·
    natija. Nega: 3763 da 18-noyabr «Yo'lda» xabarlari nima bo'lib ketgani ko'rinmadi. 🔴 Ism, telefon, chat id — YOZILMAYDI."""
    try:
        b = b or {}
        nat = {'yuborildi': 'ketdi', 'bloklagan': 'bloklagan', 'noaniq': 'noaniq (tarmoq)'}.get(natija)
        if not nat:
            nat = 'xato: ' + str((javob or {}).get('description') or natija or '')[:80]
        if b.get('sinov'):
            nat += ' · sinov'
        _fonda(lambda: _kk_post('yuborilganYoz', timeout=20, buyurtma=str(b.get('order') or ''),
                                holat=_YUB_HOLAT.get(holat, holat or ''), til=b.get('til') or 'uz+ru', turi=turi, natija=nat))
    except Exception as e:
        logger.error(f'yuborilgan_yoz: {type(e).__name__}')


# ══ 4895: bot mijozga yoza oladimi ══  yetkaz.yoz = {'h': yetmagan oxirgi xabar holati, 's': sabab, 't': vaqt}. Yetgan zahoti o'chadi.
YETMAGAN_KUN = 14


def _yozuv_belgi(uid, b, h, natija, j=None):
    """Mijozga har urinishdan keyin. Sabab — Telegram javobidan: 'blok' (botni to'xtatgan) · 'yoq' (botni ochmagan) · '' (noma'lum)."""
    if natija not in ('yuborildi', 'bloklagan') or not (b or {}).get('order'):
        return
    d = str((j or {}).get('description') or '').lower()
    sabab = 'blok' if 'blocked' in d else 'yoq' if 'initiate' in d or 'chat not found' in d else ''
    with _MIJOZ_LOCK:
        x = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == b['order']), None)
        if not x or (natija == 'yuborildi' and not (x.get('yetkaz') or {}).get('yoz')):
            return
        y = dict(x.get('yetkaz') or {})
        y.pop('yoz', None)
        if natija == 'bloklagan':
            y['yoz'] = {'h': h, 's': sabab, 't': time.time()}
        x['yetkaz'] = y
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, b['order'])


def _yozolmadi_ogoh(chat_id, uid, order, natija, reply_id=None):
    """Owner'ga — har buyurtmaga bir marta, bitta qator + ishlaydigan yo'l: username bo'lsa chati, bo'lmasa raqam nusxasi."""
    blok_ = natija == 'bloklagan'
    kalit = 'yoz_ogoh' if blok_ else 'yoz_xato'
    with _MIJOZ_LOCK:
        x = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if x:
            y = dict(x.get('yetkaz') or {})
            if y.get(kalit):
                return
            y[kalit] = 1
            x['yetkaz'] = y
            _mijoz_saqlash()
            _mijoz_sync_belgila('b', uid, order)
        b = dict(x or {})
    sabab = {'yoq': "botni ochmagan", 'blok': "botni to'xtatgan"}.get(((b.get('yetkaz') or {}).get('yoz') or {}).get('s'))
    matn = (f"⚠️ №{order} — bot mijozga yozolmaydi" + (f": {sabab}" if sabab else '')) if blok_ else \
        f"⚠️ №{order} — mijozga xabar bormadi"
    nik, tel = str(b.get('nik') or '').lstrip('@'), str(b.get('tel') or '').strip()[:40]
    tugma = ({'text': 'Mijozga yozish', 'url': f'https://t.me/{nik}'} if re.fullmatch(r'[A-Za-z0-9_]{4,32}', nik) else
             {'text': f'📋 {tel} — nusxalash', 'copy_text': {'text': tel}} if tel else
             {'text': 'Mijozga yozish', 'url': f'tg://user?id={uid}'})
    _kk_tg('sendMessage', {'chat_id': int(chat_id), 'text': matn, 'reply_markup': {'inline_keyboard': [[tugma]]},
                           **({'reply_parameters': {'message_id': reply_id, 'allow_sending_without_reply': True}}
                              if reply_id else {})}, urinish=2)


def _yetmagan_yubor(uid):
    """Mijoz ruxsat berdi (/start yoki saytdagi oyna) — har buyurtmaning yetmagan OXIRGI xabari o'zi boradi. Belgi yuborishdan oldin
    olinadi (ikki marta ketmasin), yana yetmasa — qaytadi. Eskirgani (holat undan o'tib ketgan) yuborilmaydi."""
    ish, hozir = [], time.time()
    with _MIJOZ_LOCK:
        for x in (_MIJOZ.get(str(uid)) or {}).get('buyurtma') or []:
            z = (x.get('yetkaz') or {}).get('yoz')
            if not isinstance(z, dict):
                continue
            x['yetkaz'] = {k: v for k, v in x['yetkaz'].items() if k != 'yoz'}
            _mijoz_sync_belgila('b', uid, x.get('order'))
            h, joriy = z.get('h'), x.get('holat')
            eskirgan = (joriy == 'bekor' or hozir - float(z.get('t') or 0) > YETMAGAN_KUN * 86400 or
                        (h == 'buyurtma' and joriy != 'kutilmoqda') or (h == 'yolda' and joriy != 'yolda'))
            if not eskirgan:
                ish.append((h, dict(x)))
        if ish:
            _mijoz_saqlash()
    for h, b in ish:
        try:
            i = (b.get('yetkaz') or {}).get('isbot') or {}
            if h == 'sovga':
                _chek_yubor(uid, _chek_sovga_matn(b), None, b, h)
            elif h == 'buyurtma':
                _chek_yubor(uid, _chek_buyurtma_matn(b), _chek_buyurtma_klava(b), b, h)
            elif h == 'yolda' and i.get('fid') and i.get('tur') == 'rasm':
                _isbot_rasm_yubor(uid, b, i['fid'], i.get('url') or '')
            elif h in _HOLAT_MIJOZ:
                _buyurtma_mijozga_nusxa(uid, b, h, (i.get('url') or '') if h == 'yolda' else '')
        except Exception as e:
            logger.error(f"yetmagan_yubor: №{b.get('order')} — {type(e).__name__}")


def _havola_almashmi(b):
    """3851: buyurtma allaqachon yo'lda va oldin taksi havolasi yuborilgan — yangi havola «🔁 taksi almashdi» bo'lib ketadi."""
    b = b or {}
    return b.get('holat') == 'yolda' and ((b.get('yetkaz') or {}).get('isbot') or {}).get('tur') == 'havola'


def _buyurtma_mijozga(uid, b, yangi, havola='', almash=False):
    """Mijozga botda qisqa xabar. (natija) 'yuborildi' | boshqa. 3812: har urinish «Yuborilgan» jurnaliga.
    3851: almash — taksi havolasi almashdi (yangi alohida xabar, «🔁» matni)."""
    return _buyurtma_mijozga_nusxa(uid, b, yangi, havola, almash)[0]


def _tovar_rasm(b):
    """4266: buyurtmadagi birinchi tovar e'lonining 1-rasmi (suv belgili, saytdagi kabi) — '' (rasm yo'q / e'lon topilmadi)."""
    for x in (b or {}).get('tovar') or []:
        if not isinstance(x, dict) or not x.get('num'):
            continue
        try:
            e, _ = elon_cache_get(x['num'])
            im = images_of(e) if e else []
        except Exception as ex:
            logger.error(f'tovar rasm: {type(ex).__name__}')
            im = []
        if im:
            return belgili(im[0])
    return ''


def _havola_qator(havola):
    """4266: mijoz xabari izohida havolaning o'zi ham (tugmadan tashqari) — Owner: «rasm + №, yo'lda, havola»."""
    return f"\n\n🔗 {html_escape(havola)}" if havola else ''


def _nusxa_ol(natija, j):
    """Mijozga ketgan xabar (Telegram result) yoki {'_sabab': …} — Owner'ga ko'rsatish uchun."""
    r = (j or {}).get('result') if natija == 'yuborildi' else None
    return r if isinstance(r, dict) else {'_sabab': str((j or {}).get('description') or natija or '')}


def _buyurtma_mijozga_nusxa(uid, b, yangi, havola='', almash=False):
    """(natija, nusxa). 4266: havolali «yo'lda» xabari mijozga TOVAR RASMI bilan ketadi (rasm + izoh: №, yo'lda, havola + tugma);
    rasm topilmasa yoki Telegram rasmni olmasa — eskicha matn. nusxa — mijozga ketgan xabarning o'zi: Owner'ga aynan shu
    ko'rinish qaytariladi."""
    matn, klava = _mijoz_matn_klava(b, yangi, havola, almash)
    matn += _havola_qator(havola)
    natija, j, turi = 'xato', None, 'havola' if havola else 'matn'
    rasm = _tovar_rasm(b) if havola and yangi == 'yolda' else ''
    if rasm:
        natija, j = _kk_tg('sendPhoto', {'chat_id': uid, 'photo': rasm, 'caption': matn, 'parse_mode': 'HTML',
                                         **({'reply_markup': klava} if klava else {})}, timeout=40, urinish=2)
        if natija == 'xato':   # rasm manzili ochilmadi — matn bilan (mijoz havolasiz qolmasin)
            logger.warning(f"yolda rasm: №{b.get('order')} — {str((j or {}).get('description') or '')[:80]}")
        else:
            turi = 'havola+rasm'
    if not rasm or natija == 'xato':
        natija, j = _kk_tg('sendMessage', {'chat_id': uid, 'text': matn, 'parse_mode': 'HTML',
                                           **({'reply_markup': klava} if klava else {})}, urinish=2)
    _yuborilgan_yoz(b, yangi, turi, natija, j)
    _yozuv_belgi(uid, b, yangi, natija, j)
    return natija, _nusxa_ol(natija, j)


def _mijozga_ketgan_adminga(chat_id, uid, order, natija, nusxa, reply_id=None):
    """4266: Owner'ga — mijozga ketgan xabarning AYNAN nusxasi (rasm / izoh / tugmalar), yoki 4895: ⚠️ yozolmadi."""
    o = html_escape(order)
    rp = {'reply_parameters': {'message_id': reply_id, 'allow_sending_without_reply': True}} if reply_id else {}
    r = nusxa or {}
    if natija != 'yuborildi' or not r.get('message_id'):
        _yozolmadi_ogoh(chat_id, uid, order, natija, reply_id)
        return
    _kk_tg('sendMessage', {'chat_id': int(chat_id), 'parse_mode': 'HTML', **rp,
                           'text': f"✅ №{o} — mijozga yetdi. U ko'rgan xabar 👇"}, urinish=2)
    km = {'reply_markup': r['reply_markup']} if r.get('reply_markup') else {}
    if r.get('photo'):
        _kk_tg('sendPhoto', {'chat_id': int(chat_id), 'photo': r['photo'][-1].get('file_id'), 'caption': r.get('caption') or '',
                             **({'caption_entities': r['caption_entities']} if r.get('caption_entities') else {}), **km},
               timeout=40, urinish=2)
    else:
        _kk_tg('sendMessage', {'chat_id': int(chat_id), 'text': r.get('text') or '',
                               **({'entities': r['entities']} if r.get('entities') else {}), **km}, urinish=2)


def _sotuv_sheet_yoz(uid, b):
    """BUGUN275: tasdiqlangan buyurtma → Store (Sotuvlar varag'i + e'lon «sotildi»). Store'da (order, num) bo'yicha bir marta
    yoziladi — qayta chaqirish xavfsiz (admin tugmani qayta bossa shu qayta urinish). nik — buyurtma paytidagi username,
    yo'q bo'lsa Telegram getChat. Raqam/nik logga YOZILMAYDI. True — Store qabul qildi.
    3394: sinov (admin) buyurtmasi — Store'ga / Ombor'ga sotuv YOZILMAYDI (True — qayta urinish so'ralmasin)."""
    if (b or {}).get('sinov') or _admin_mi(uid):   # 3490: admin — hech qachon
        return True
    try:
        tovar = [{'num': x.get('num'), 'soni': x.get('soni') or 1, 'narx': x.get('narx'), 'chegirma': x.get('chegirma') or 0}
                 for x in (b.get('tovar') or []) if x.get('num')]   # BUGUN287: narx — haqiqiy (kelishilgan), chegirma — 1 donaga
        if not tovar:
            return True
        nik = str(b.get('nik') or '').lstrip('@')
        if not nik:
            n, j = _kk_tg('getChat', {'chat_id': uid}, urinish=1)
            if n == 'yuborildi':
                nik = str(((j or {}).get('result') or {}).get('username') or '')
        d = {'order': b.get('order'), 'user_id': uid, 'nik': nik, 'tel': b.get('tel') or '', 'tovar': tovar}
        data = json.dumps(d, ensure_ascii=False)
        r = _kk_sheet('sotuvYoz', timeout=40, data=data)
        if not (r and r.get('ok')):   # BUGUN295: №SP34PV — Store yozgan, javob kechikkan; 2-urinish xavfsiz (takror yozilmaydi)
            time.sleep(3)
            r = _kk_sheet('sotuvYoz', timeout=60, data=data)
        return bool(r and r.get('ok'))
    except Exception as e:
        logger.error(f'sotuv_sheet_yoz: {type(e).__name__}')
        return False


# ── 4896: to'lov sahifasi qadamlari («👣 …») ──
# NEGA: Owner (#3960) — mijoz pulni bankning Visa'siga emas, Humo kartaga tashlagan: qaysi karta nusxalangani, qaysi ilova bosilgani
# ko'rinmasdi. b['qadam'] = [[kod, ts], …]; karta raqami / ism / telefon yozilmaydi. Faqat BOSILGANI ko'rsatiladi («bosilmadi» yo'q).
_QADAM_KARTA = {'humo': 'Humo', 'uzcard': 'Uzcard', 'visa': 'Visa', 'mastercard': 'Mastercard'}
_QADAM_BANK = {'click': 'Click', 'uzum': 'Uzum Bank', 'payme': 'Payme', 'kapital': 'Kapitalbank', 'ipak': "Ipak Yo'li", 'nbu': 'Milliy'}
_QADAMLAR = frozenset(['ochildi', 'ketdi', 'qaytdi', 'chek_tanlandi', 'chek_ok', 'chek_xato']
                      + ['n_' + k for k in _QADAM_KARTA] + ['b_' + k for k in _QADAM_BANK]
                      + ['b_' + k + '_usd' for k in _QADAM_BANK] + ['y_' + k for k in _QADAM_BANK])
_QADAM_MAX = 24          # bitta buyurtmada saqlanadigan qadamlar (Sheets'da joy ≤ 2000 belgi)
_QADAM_SOROV_MAX = 200   # bitta buyurtmadan qabul qilinadigan so'rovlar (bot qayta yonguncha)
_QADAM_KORSAT = 6        # xabarda ko'pi bilan shuncha bosish (oxirgilari)
_QADAM_OCHILDI_S = 20    # ikonkadan keyin shu vaqt ichida sahifadan ketgan bo'lsa — «ochildi», aks holda «bosildi»
_QADAM_KECH_S = 120      # qadamdan keyin shuncha kutib, buyurtma xabaridagi qator jim yangilanadi (yangi xabar ketmaydi)
_QADAM_SON = {}          # order → qabul qilingan so'rovlar soni
_QADAM_KECH = {}         # order → kutayotgan yangilash (asyncio.Task)
_QADAM_QATOR_RE = re.compile(r'\n👣 [^\n]*\Z')


def _qadam_qator(b, chek=True):
    """Buyurtma → «👣 Humo nusxalandi 23:02 · Ipak Yo'li ochildi 23:03 · chek 23:09» | '' (sahifada qadam yo'q).
    Hech narsa bosilmagan bo'lsa — «👣 sahifa ochildi 23:02 · chiqib ketdi 23:03». chek=False — cheksiz «to'ladim» xabari."""
    q = [x for x in ((b or {}).get('qadam') or []) if isinstance(x, (list, tuple)) and len(x) == 2 and x[0] in _QADAMLAR]
    if not q:
        return ''
    chek_v = str((b or {}).get('chek') or '') if chek else ''
    chek_v = chek_v if re.fullmatch(r'\d\d:\d\d', chek_v) else ''
    band = []   # [kalit, matn, ts]
    for i, (kod, ts) in enumerate(q):
        tur, _, nom = kod.partition('_')
        if tur == 'n':
            x = [kod, _QADAM_KARTA[nom] + ' nusxalandi', ts]
        elif tur == 'b':
            bank, usd = nom.removesuffix('_usd'), nom.endswith('_usd')
            ochildi = any(k == 'ketdi' and 0 <= t - ts <= _QADAM_OCHILDI_S for k, t in q[i + 1:i + 3])
            x = [kod, _QADAM_BANK[bank] + (' ($)' if usd else '') + (' ochildi' if ochildi else ' bosildi'), ts]
        elif tur == 'y':
            if band and band[-1][0] in ('b_' + nom, 'b_' + nom + '_usd'):
                band.pop()
            x = [kod, _QADAM_BANK[nom] + ' topilmadi', ts]
        elif kod == 'chek_xato':
            x = [kod, 'chek yuborilmadi', ts]
        elif kod == 'chek_tanlandi' and not chek_v and not any(k in ('chek_ok', 'chek_xato') for k, _ in q[i + 1:]):
            x = [kod, 'chek tanlandi', ts]
        else:
            continue
        if band and band[-1][0] == x[0]:
            band.pop()   # ketma-ket bir xil — oxirgi vaqti
        band.append(x)
    if not band:
        band = [['ochildi', 'sahifa ochildi', q[0][1]]]
        oxir = [x for x in q if x[0] in ('ketdi', 'qaytdi')]
        if oxir and oxir[-1][0] == 'ketdi' and not chek_v:
            band.append(['ketdi', 'chiqib ketdi', oxir[-1][1]])
    qism = [f'{m} {_kk_vaqt(ts)[-5:]}' for _, m, ts in band]
    if len(qism) > _QADAM_KORSAT:
        qism = ['…'] + qism[-_QADAM_KORSAT:]
    if chek_v:
        qism.append('chek ' + chek_v)
    return '👣 ' + ' · '.join(qism)


def _qadam_matnga(text, entities, b):
    """Admin xabaridagi 👣 qatori (holat qatoridan oldin) → (yangi text, entities) | None (o'zgarmadi / holat qatori yo'q)."""
    qator = _qadam_qator(b, chek="(chek yo'q)" not in (text or ''))
    m = None
    for m in _HOLAT_QATOR_RE.finditer(text or '') if qator else ():
        pass
    if not m:
        return None
    bosh, dum = text[:m.start()], text[m.start():]
    toza = _QADAM_QATOR_RE.sub('', bosh)
    yangi = toza + '\n' + qator
    if yangi == bosh:
        return None
    chek, fark, ents = _u16(bosh), _u16(yangi) - _u16(bosh), []
    for x in (entities or []):
        y = dict(x)
        if int(y.get('offset', 0)) >= chek:
            y['offset'] = int(y['offset']) + fark
        ents.append(y)
    return yangi + dum, ents


def _qadam_yoz(uid, order, kod, ts):
    """Qadam yozuvga (fayl + Sheets navbati). To'lsa — eng eski ketdi / qaytdi chiqadi, u ham bo'lmasa yangisi yozilmaydi."""
    with _MIJOZ_LOCK:
        b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        if not b:
            return False
        q = [list(x) for x in (b.get('qadam') or [])]
        if q and q[-1][0] == kod:
            q[-1][1] = max(int(ts), int(q[-1][1]))
        else:
            if len(q) >= _QADAM_MAX:
                i = next((i for i, x in enumerate(q) if x[0] in ('ketdi', 'qaytdi')), None)
                if i is None:
                    return False
                q.pop(i)
            q.append([kod, int(ts)])
            q.sort(key=lambda x: x[1])   # so'rovlar tartibsiz yetib kelishi mumkin
        b['qadam'] = q
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        return True


def _qadam_ixcham(q):
    """[[kod, ts], …] → 'ts0|kod.0|kod.12' (Sheets joy JSON ichida `_qad`)."""
    if not q:
        return ''
    t0 = int(q[0][1])
    return '|'.join([str(t0)] + [f'{k}.{int(t) - t0}' for k, t in q])


def _qadam_yech(s):
    try:
        t0, *q = str(s).split('|')
        q = [x.rsplit('.', 1) for x in q[:_QADAM_MAX]]
        return [[k, int(t0) + int(t)] for k, t in q if k in _QADAMLAR]
    except ValueError:
        return []


async def _qadam_xabar_kech(uid, order):
    """To'lov kelmay qolgan buyurtma: qadam tingach buyurtma xabaridagi 👣 qatori jim tahrirlanadi."""
    try:
        await asyncio.sleep(_QADAM_KECH_S)
        _QADAM_KECH.pop(order, None)
        _, b = _chek_uid_top(order)
        if b and (b.get('holat') or 'kutilmoqda') == 'kutilmoqda':
            await _admin_xb_holat(uid, order, b)
    finally:
        _QADAM_KECH.pop(order, None)


def _holat_matn_b(text, entities, joriy, ts, b, rasm=False):
    """Holat qatori + 4896: 👣 qatori birga. rasm — caption (Telegram ≤ 1024): sig'masa 👣 siz."""
    q = _qadam_matnga(text, entities, b)
    if q:
        ym = _holat_matn_zanjir(q[0], q[1], joriy, ts, b) or q
        if not rasm or _u16(ym[0]) <= 1024:
            return ym
    return _holat_matn_zanjir(text, entities, joriy, ts, b)


def _holat_matn_zanjir(text, entities, joriy, ts, b):
    """3312: «📦 jo'natilgan» buyurtmada to'lov kelib holat to'g'ri «Yo'lda» ga o'tsa — zanjirda «✅ To'landi» ham qoladi."""
    if joriy == 'yolda' and (b or {}).get('jonatildi'):
        ym = _buyurtma_holat_matn(text, entities, 'tolandi', ts, b)
        if ym:
            return _buyurtma_holat_matn(ym[0], ym[1], 'yolda', ts, b) or ym
    return _buyurtma_holat_matn(text, entities, joriy, ts, b)


async def _buyurtma_xabar_yangila(chat_id, message_id, xabar, uid, order, b, joriy, kod):
    """Admin buyurtma xabari: tugmalar yangilanadi, xabardagi holat qatori joriy holatda bo'lmasa — u ham.
    3302: 'eski' da ham (holat boshqa xabarda surilgan); shu buyurtmaning boshqa admin xabarlari (`admin_xb`) ham yangilanadi."""
    bron_nums = [str(x.get('num')) for x in (b.get('tovar') or []) if x.get('num')]
    klava = _buyurtma_klava(uid, order, joriy, bron_nums, b)
    xb = xabar or {}
    rasmli = not xb.get('text') and bool(xb.get('caption'))   # BUGUN296: chek nusxasi — rasm, matni caption'da
    surildi = kod in ('ok', 'eski') and b
    ts = (b or {}).get('holat_ts') or time.time()
    yangi_m = _holat_matn_b(xb.get('caption') if rasmli else xb.get('text'),
                            xb.get('caption_entities') if rasmli else xb.get('entities'), joriy, ts, b, rasmli) if surildi else None
    natija = 'xato'
    if yangi_m:
        natija = await _admin_xb_tahrir(chat_id, message_id, rasmli, yangi_m, klava, uid, order)
    if natija != 'yuborildi':
        await blok(req.post, f'{TG_API}/editMessageReplyMarkup', json={
            'chat_id': int(chat_id), 'message_id': message_id, 'reply_markup': klava}, timeout=10)
    for x in (b.get('admin_xb') or []) if surildi else ():
        if x.get('m') == message_id:
            continue
        ym = _holat_matn_b(x.get('t'), x.get('e'), joriy, ts, b, x.get('c'))
        if ym:
            await _admin_xb_tahrir(ADMIN_ID, x['m'], x.get('c'), ym, klava, uid, order)


def sotuv_kanal_yangila(nums):
    """3421 (Owner 2026-11-08, №199): to'lov tasdig'idan keyin Store e'lonni «sotildi» qildi / sonini kamaytirdi — kanal posti
    ham o'shanga (matn + donalikda rasm muhri). Ilgari post faqat sayt saqlaganda tahrirlanardi (kanal_sinxron) — №199 sotilgan,
    kanalda «aktual» turgan. E'lon Store'dan QAYTA olinadi (xotirada eski holat). Post yo'q — hech narsa. Tahrir bo'lmasa —
    adminga bitta qator; yangi post YUBORILMAYDI (sotuv paytida kanalga yangi xabar chiqmasin). Fonda (_fonda) — sekin."""
    for num in dict.fromkeys(str(n).strip() for n in nums or [] if str(n or '').strip().isdigit()):
        # 5548: shu e'lon allaqachon yangilanyapti — «yana bir marta» belgisi qo'yiladi, ishlayotgan oqim tugagach
        # bir marta qayta o'tadi (3 ta tugma → ko'pi bilan 2 ta tahrir, ketma-ket).
        with _SOTUV_KANAL_L:
            if num in _SOTUV_KANAL_ISH:
                _SOTUV_KANAL_ISH[num] = True
                continue
            _SOTUV_KANAL_ISH[num] = False
        while True:
            _sotuv_kanal_bitta(num)
            with _SOTUV_KANAL_L:
                if not _SOTUV_KANAL_ISH.get(num):
                    _SOTUV_KANAL_ISH.pop(num, None)
                    break
                _SOTUV_KANAL_ISH[num] = False


_SOTUV_KANAL_ISH = {}   # num → «tugagach yana bir marta» (True/False); kalit bor — oqim ishlayapti
_SOTUV_KANAL_L = threading.Lock()


def _sotuv_kanal_bitta(num):
    """5548: sotuv_kanal_yangila'ning bitta e'loni (Store'dan qayta o'qish → kesh → kanal posti)."""
    try:
        yangi, _ = fetch_elon_by_num(num)
        if not yangi:
            logger.warning(f'sotuv_kanal_yangila №{num}: Store javob bermadi')
            return
        with _elon_cache_lock:
            eski = _ELON_CACHE['by_num'].get(num)
        yangi['num'] = num
        elon_cache_put(yangi)
        for g in {guruh_idsi(eski), guruh_idsi(yangi)} - {''}:
            guruh_yangila_keyin(g)
        if not kanal_msg_id(yangi):
            return
        ok, xato = kanal_tahrir(int(num))
        if not ok:
            send_msg(admin_joy('post'), f"⚠️ №{num} sotildi, lekin kanal posti yangilanmadi: <code>{html_escape(str(xato))}</code>")
    except Exception as e:
        logger.error(f'sotuv_kanal_yangila №{num}: {type(e).__name__}')


async def _admin_xb_holat(uid, order, b):
    """Epaqa: holat bot tugmasidan TASHQARIDA o'zgarganda (mijoz bekor qildi · saytdan isbot / qabul / yopish · mijoz qabul / sharh)
    shu buyurtmaning admin xabarlari (admin_xb: buyurtma + chek nusxasi) joriy holatga keltiriladi: holat qatori (zanjir) va
    tugmalar. Ilgari ular eski bosqichda qolardi — «✅ To'lov keldi», «🔓 Bronni bekor qilish» turardi, faqat bosilganda o'zini
    to'g'rilardi. «bekor» — matnda qator yo'q, faqat tugmalar («📍 ❌ Mijoz bekor qilgan»). admin_xb yo'q (bot qayta yongan) — hech
    narsa. Sayt javobini kutdirmaslik uchun fonda (asyncio.create_task) chaqiriladi; xato — faqat logda."""
    try:
        if not b or not b.get('admin_xb'):
            return
        joriy = b.get('holat') or 'kutilmoqda'
        klava = _buyurtma_klava(uid, order, joriy, [str(x.get('num')) for x in (b.get('tovar') or []) if x.get('num')], b)
        ts = b.get('holat_ts') or time.time()
        for x in list(b['admin_xb']):
            ym = _holat_matn_b(x.get('t'), x.get('e'), joriy, ts, b, x.get('c'))
            if ym:
                await _admin_xb_tahrir(ADMIN_ID, x['m'], x.get('c'), ym, klava, uid, order)
            else:
                await blok(_kk_tg, 'editMessageReplyMarkup', {'chat_id': ADMIN_ID, 'message_id': x['m'], 'reply_markup': klava},
                           urinish=1)
    except Exception as e:
        logger.error(f'admin_xb_holat: №{order} — {type(e).__name__}')


async def _buyurtma_holat_yakun(chat_id, uid, order, b, kod, natija):
    """Holat surilgach: mijozga yetmagan bo'lsa ⚠️ adminga; BUGUN275: tasdiqlangan (to'langan / yo'lda / yetkazilgan) buyurtma → Store'ga
    sotuv yozuvi, e'lonlar «sotildi». 'eski' ham — bir xil tugma qayta bosilsa Store'ga yozish qayta uriniladi (Store takror yozmaydi)."""
    if kod == 'ok' and natija != 'yuborildi':   # 5548: har buyurtmaga bir marta
        await blok(_yozolmadi_ogoh, chat_id, uid, order, natija)
    if kod in ('ok', 'eski') and b and _tasdiqlangan(b):
        if not await blok(_sotuv_sheet_yoz, uid, b):
            await blok(send_msg, chat_id, f"⚠️ №{html_escape(order)}: Store'ga sotuv yozuvi tushmadi — "
                                          f"tugmani qayta bosing (takror yozilmaydi).")
        else:   # 3421: kanal posti ham «sotildi» / soni kamaydi (fonda)
            _fonda(sotuv_kanal_yangila, [x.get('num') for x in (b.get('tovar') or [])])


async def buyurtma_holat_tugma(chat_id, message_id, cq_data, xabar=None):
    """Admin tugmasi: bh:<holat>:<uid>:<order>. Holat saqlanadi, tugmalar yangilanadi, mijozga xabar ketadi.
    BUGUN295: xabar — bosilgan xabarning o'zi (text + entities): holat o'zgarsa xabar matnidagi holat qatori ham almashadi."""
    try:
        p = cq_data.split(':')
        if len(p) != 4 or p[1] not in _HOLAT_ADMIN or not p[2].isdigit() or not re.fullmatch(r'[A-Z0-9]{4,12}', p[3]):
            return    # 'bh:-' (joriy holat belgisi) yoki buzuq — jim
        yangi, uid, order = p[1], int(p[2]), p[3]
        kod, b = await blok(_buyurtma_holat_qoy, uid, order, yangi)
        if kod == 'topilmadi':
            await blok(send_msg, chat_id, f"ℹ️ Buyurtma №{html_escape(order)} bot xotirasida topilmadi — holat o'zgarmadi.")
            return
        joriy = b.get('holat') if b else yangi
        if message_id:
            await _buyurtma_xabar_yangila(chat_id, message_id, xabar, uid, order, b, joriy, kod)
        natija = ''
        if kod == 'bekor':
            await blok(send_msg, chat_id, f"ℹ️ Buyurtma №{html_escape(order)} — mijoz bekor qilgan, holat o'zgarmadi.")
        elif kod == 'ok':
            natija = await blok(_buyurtma_mijozga, uid, b, yangi)
        await _buyurtma_holat_yakun(chat_id, uid, order, b, kod, natija)
        if kod == 'ok':
            await blok(_qarz_soroq, uid, order)
    except Exception as e:
        logger.error(f'buyurtma_holat_tugma: {e}')


# ══ 4895: «Mijoz to'ladimi?» — olganda to'laydigan buyurtma yetkazilganda ══
def _qarz_soroq(uid, order):
    """Yetkazilgan, puli kelmagan buyurtma — Owner'ga bitta savol (tol_sor — takrorlanmaydi)."""
    with _MIJOZ_LOCK:
        x = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not x or not _qarzmi(x) or x.get('holat') == 'yolda' or x['yetkaz'].get('tol_sor'):
            return
        x['yetkaz'] = dict(x['yetkaz'], tol_sor=time.time())
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
    natija, _ = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': f"💰 №{order} — mijoz to'ladimi?", 'reply_markup': {
        'inline_keyboard': [[{'text': "Hali yo'q", 'callback_data': f'bht:yoq:{uid}:{order}'},
                             {'text': "✅ To'ladi", 'callback_data': f'bht:ha:{uid}:{order}'}]]}}, urinish=3)
    if natija not in ('yuborildi', 'noaniq'):
        _qarz_belgi(uid, order, tol_sor=None)


def _qarz_belgi(uid, order, **maydon):
    with _MIJOZ_LOCK:
        x = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if x:
            x['yetkaz'] = dict(x.get('yetkaz') or {}, **maydon)
            _mijoz_saqlash()
            _mijoz_sync_belgila('b', uid, order)


async def qarz_tugma(chat_id, message_id, cq_data, xabar=None):
    """bht:ha|yoq|kun:<uid>:<order>. kun — kunlik eslatmadagi tugma: faqat o'zi ketadi, qolgan buyurtmalar turadi."""
    try:
        p = cq_data.split(':')
        if len(p) != 4 or p[1] not in ('ha', 'yoq', 'kun') or not p[2].isdigit() or not re.fullmatch(r'[A-Z0-9]{4,12}', p[3]):
            return
        amal, uid, order = p[1], int(p[2]), p[3]
        tahrir = {'chat_id': int(chat_id), 'message_id': message_id}
        if amal == 'yoq':
            b = await blok(_yolda_buyurtma, uid, order)
            if _qarzmi(b):
                await blok(_qarz_belgi, uid, order, tol_yoq=time.time())
                await blok(_kk_tg, 'editMessageText', dict(tahrir, text=f"⏳ №{order} — yetkazildi, to'lov kutilyapti", reply_markup={
                    'inline_keyboard': [[{'text': "✅ To'lov keldi", 'callback_data': f'bht:ha:{uid}:{order}'}]]}), urinish=2)
                return
            kod = 'eski' if b and b.get('holat') != 'bekor' else 'topilmadi'
        else:
            kod, b = await blok(_buyurtma_holat_qoy, uid, order, 'tolandi')
        if kod not in ('ok', 'eski'):
            await _yolda_soroq_yop(chat_id, message_id, f"ℹ️ №{order} — holat o'zgarmadi.")
            return
        qolgan = [q for q in (((xabar or {}).get('reply_markup') or {}).get('inline_keyboard') or [])
                  if not any(t.get('callback_data') == cq_data for t in q)] if amal == 'kun' else []
        if qolgan:
            await blok(_kk_tg, 'editMessageReplyMarkup', dict(tahrir, reply_markup={'inline_keyboard': qolgan}), urinish=2)
        else:
            await _yolda_soroq_yop(chat_id, message_id, f"✅ №{order} — to'landi")
        if kod == 'ok':
            await _admin_xb_holat(uid, order, b)
            natija = await blok(_buyurtma_mijozga, uid, b, 'tolandi')
            await _buyurtma_holat_yakun(chat_id, uid, order, b, kod, natija)
    except Exception as e:
        logger.error(f'qarz_tugma: {type(e).__name__}')


QARZ_ESLATMA_SOAT = (10, 20)   # Toshkent: shu oraliqda, kuniga bir marta


def _qarz_eslat(hozir=None):
    """Yetkazilgan, puli kelmagan hamma buyurtma — bitta qatorda (kuniga bir marta; bugun yetkazilgani ertadan)."""
    hozir = hozir or time.time()
    v = _kk_vaqt(hozir)
    kun = v[:10]
    if not QARZ_ESLATMA_SOAT[0] <= int(v[11:13]) < QARZ_ESLATMA_SOAT[1]:
        return False
    royxat = []
    with _MIJOZ_LOCK:
        for uid, m in _MIJOZ.items():
            for b in (m or {}).get('buyurtma') or []:
                if not _qarzmi(b) or b['holat'] == 'yolda' or b.get('sinov') or b.get('arxiv'):
                    continue
                y = b['yetkaz']
                if y.get('qe') == kun:
                    return False
                if _kk_vaqt(float(y.get('qabul_ts') or b.get('holat_ts') or hozir))[:10] != kun:
                    royxat.append((uid, dict(b)))
    if not royxat:
        return False
    nom = [f"№{b['order']}" + (f' ({usd:g}$)' if usd is not None else '') for _, b in royxat for usd in [_chek_summa(b)[0]]]
    natija, _ = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': "💰 To'lov kutilyapti: " + ', '.join(nom)[:3900], 'reply_markup': {
        'inline_keyboard': [[{'text': f"✅ №{b['order']} to'ladi", 'callback_data': f"bht:kun:{uid}:{b['order']}"}]
                            for uid, b in royxat[:50]]}}, urinish=2)
    if natija not in ('yuborildi', 'noaniq'):
        return False
    for uid, b in royxat:
        _qarz_belgi(uid, b['order'], qe=kun)
    return True


# ══ 3301: «🚚 Yo'lda» — bot admindan isbot so'raydi ══
# Owner 2026-10-31: «taksi linkni yoki BTS chekni qanday yuboraman? … bot orqali boradigan qilmoqchi edim». Tugma bosilganda holat DARHOL
# surilmaydi: savol chiqadi (buyurtma xabariga reply), javob — taksi havolasi yoki rasm → 3288 dagi `isbot` (saytdagi yuklash bilan bir
# xil: _buyurtma_yetkaz, _isbot_rasm_yubor) · «O'tkazib yuborish» — eski yo'l (buyurtma_holat_tugma) · «Bekor» — hech narsa o'zgarmaydi.
# Kutish xotirada (10 daqiqa; bot qayta yonsa yo'qoladi — tugmalar baribir ishlaydi, chunki asl xabar savolning reply'sida).
# Albom, buyruq (/…) va boshqa xabarga reply — kutishga kirmaydi: e'lon rasmi tasodifan mijozga ketmasin.
# 3761: kutish — HAR SAVOLGA alohida ((chat, savol id) → k). NEGA: Owner 2026-11-18 — «yo'lda tugmalari ishlamayapti, mijozlarga uchta
# chekni yuborishim kerak»: ilgari chatda bitta kutish edi — 3 buyurtmada ketma-ket «Yo'lda» bosilsa faqat oxirgisi qolar, oldingi savolga
# reply qilingan chek e'lon rasmiga aylanardi; bot qayta yonsa kutish yo'qolardi; yo'ldagi buyurtmaga chek yuborib bo'lmasdi. Endi:
# savolga reply — o'sha buyurtma (bot qayta yongan bo'lsa ham — savol tugmasidan o'qiladi); buyurtma xabarining o'ziga chek / havola
# reply qilinsa ham bo'ladi (eski xabarlar); reply'siz xabar — eng oxirgi savol; reply qilingan albom — birinchi rasmi, qolgani yutiladi.
_YOLDA_KUT = {}       # (chat_id, soroq id) → {'uid', 'order', 'asl' (buyurtma xabari), 'soroq' (savol xabari id), 't'}
_YOLDA_KUT_S = 600
_YOLDA_ALBOM = {}     # media_group_id → vaqt (isbotga olingan albomning qolgan rasmlari e'lon bo'lib ketmasin)
_YOLDA_YUT = {'yut': True}   # _yolda_javobmi: «olingan albom qoldig'i — jim yutiladi»
_YOLDA_CB_RE = re.compile(r'^bhy:skip:(\d+):([A-Z0-9]{4,12})$')
_BH_CB_RE = re.compile(r'^bh:[a-z]+:(\d+):([A-Z0-9]{4,12})$')


def _yolda_kut_ol(chat_id, soroq=None):
    """soroq berilsa — o'sha savol kutishi; aks holda chatdagi eng oxirgi (muddati o'tganlar o'chiriladi)."""
    hozir = time.time()
    for kl, x in list(_YOLDA_KUT.items()):
        if hozir - x['t'] > _YOLDA_KUT_S:
            _YOLDA_KUT.pop(kl, None)
    c = int(chat_id or 0)
    if soroq is not None:
        return _YOLDA_KUT.get((c, soroq))
    ks = [x for (ch, _), x in _YOLDA_KUT.items() if ch == c]
    return max(ks, key=lambda x: x['t']) if ks else None


def _yolda_kut_qoy(chat_id, k):
    """Bitta buyurtma — bitta kutish: shu buyurtmaning eski kutishi o'chadi, yangisi yoziladi."""
    c = int(chat_id)
    for kl, x in list(_YOLDA_KUT.items()):
        if kl[0] == c and x['order'] == k['order']:
            _YOLDA_KUT.pop(kl, None)
    _YOLDA_KUT[(c, k['soroq'])] = k


def _yolda_kut_ochir(chat_id, k):
    kl = (int(chat_id), k.get('soroq'))
    if _YOLDA_KUT.get(kl) is k:
        _YOLDA_KUT.pop(kl, None)


def _bot_xabarimi(r):
    kim = r.get('from') or {}
    return bool(kim.get('is_bot')) and str(kim.get('username') or '').lower() == str(BOT_USERNAME or '').lower()


def _cb_top(r, rx):
    """Xabar tugmalaridan (reply_markup) birinchi mos callback → (uid, order) | None."""
    for q in ((r.get('reply_markup') or {}).get('inline_keyboard') or []):
        for t in q or []:
            m = rx.match(str((t or {}).get('callback_data') or ''))
            if m:
                return int(m.group(1)), m.group(2)
    return None


def _yolda_reply_kut(chat_id, r, message):
    """Reply qilingan xabardan kutish: savol (bot qayta yongan bo'lsa ham) yoki buyurtma xabarining o'zi (faqat isbot bo'lsa)."""
    k = _yolda_kut_ol(chat_id, r.get('message_id'))
    if k or not _bot_xabarimi(r):
        return k
    t = _cb_top(r, _YOLDA_CB_RE)   # savol — hali yopilmagan («O'tkazib yuborish» tugmasi turibdi)
    if t:
        k = {'uid': t[0], 'order': t[1], 'asl': {}, 'soroq': r.get('message_id'), 't': time.time()}
        _yolda_kut_qoy(chat_id, k)
        return k
    t = _cb_top(r, _BH_CB_RE)      # buyurtma xabari — chek / havola to'g'ridan-to'g'ri unga reply qilingan
    if t and _yolda_isbot_oqi(message):
        return {'uid': t[0], 'order': t[1], 'asl': r, 'soroq': None, 't': time.time(), 'bevosita': True}
    return None


def _yolda_javobmi(chat_id, message, text):
    """Admin xabari kutilayotgan isbot javobimi (webhook'da, rasm-e'lon / istak javobidan OLDIN).
    Qaytaradi: k · _YOLDA_YUT (olingan albom qoldig'i — jim) · None (isbot emas, eski yo'l)."""
    if text.startswith('/'):
        return None
    mg = message.get('media_group_id')
    hozir = time.time()
    for g, t in list(_YOLDA_ALBOM.items()):
        if hozir - t > 120:
            _YOLDA_ALBOM.pop(g, None)
    if mg and mg in _YOLDA_ALBOM:
        return _YOLDA_YUT
    r = message.get('reply_to_message')
    if r:
        k = _yolda_reply_kut(chat_id, r, message)
    elif mg:   # reply'siz albom — e'lon rasmlari; isbot emas
        return None
    else:
        k = _yolda_kut_ol(chat_id)
    if not k:
        return None
    if _yolda_isbot_oqi(message) is None and chat_id in user_states:   # admin boshqa jarayonda (e'lon, konkurs) — xalaqit bermaymiz
        return None
    if mg:
        _YOLDA_ALBOM[mg] = hozir
    return k


def _yolda_isbot_oqi(message):
    """('rasm', file_id) · ('fayl', file_id — rasm-fayl) · ('havola', url) · None (isbot emas)."""
    ph = message.get('photo')
    if ph:
        return 'rasm', ph[-1].get('file_id') or ''
    d = message.get('document') or {}
    if str(d.get('mime_type') or '').startswith('image/'):
        return 'fayl', d.get('file_id') or ''
    m = _ISBOT_HAVOLA_RE.search(message.get('text') or message.get('caption') or '')
    return ('havola', m.group(0).rstrip('.,;:!?)')) if m else None


def _yolda_buyurtma(uid, order):
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        return dict(b) if b else None


async def _yolda_soroq_yop(chat_id, soroq_id, matn):
    """Savol xabari — natija matniga almashadi, tugmalari yo'qoladi (eski tugma qayta bosilmasin)."""
    await blok(_kk_tg, 'editMessageText', {'chat_id': int(chat_id), 'message_id': soroq_id, 'text': matn}, urinish=2)


async def buyurtma_yolda_soroq(chat_id, message_id, cq_data, xabar=None):
    """bh:yolda:<uid>:<order>. Hali jo'natilmagan buyurtma — savol; boshqa holat (bekor, eski, topilmadi) — eski yo'l aytib beradi."""
    try:
        p = cq_data.split(':')
        if len(p) != 4 or not p[2].isdigit() or not re.fullmatch(r'[A-Z0-9]{4,12}', p[3]):
            return
        uid, order = int(p[2]), p[3]
        b = await blok(_yolda_buyurtma, uid, order)
        if not b or b.get('holat') not in ('kutilmoqda', 'tolandi', 'yolda') or not message_id or _ozimmi(b):   # 3420: olib ketish — savolsiz
            await buyurtma_holat_tugma(chat_id, message_id, cq_data, xabar)
            return
        matn = f"🚚 <b>№{html_escape(order)}</b> — taksi havolasi yoki chek rasmini yuboring"   # 4895: bitta qator, faqat 2 tugma
        _yolda_kut_ol(chat_id)   # muddati o'tganlar o'chadi
        if any(c == int(chat_id or 0) and x['order'] != order for (c, _), x in _YOLDA_KUT.items()):
            matn += ' (shu xabarga javob qilib yuboring)'
        klava = [[{'text': "O'tkazib yuborish", 'callback_data': f'bhy:skip:{uid}:{order}'},
                  {'text': 'Bekor', 'callback_data': f'bhy:yoq:{uid}:{order}'}]]
        natija, j = await blok(_kk_tg, 'sendMessage', {
            'chat_id': chat_id, 'parse_mode': 'HTML', 'text': matn,
            'reply_parameters': {'message_id': message_id, 'allow_sending_without_reply': True},
            'reply_markup': {'inline_keyboard': klava}}, urinish=2)
        if natija != 'yuborildi':
            logger.error(f'yolda soroq: №{order} — {natija}')
            return
        _yolda_kut_qoy(chat_id, {'uid': uid, 'order': order, 'asl': xabar or {'message_id': message_id},
                                 'soroq': ((j or {}).get('result') or {}).get('message_id'), 't': time.time()})
    except Exception as e:
        logger.error(f'buyurtma_yolda_soroq: {type(e).__name__}')


async def buyurtma_yolda_tugma(chat_id, soroq_id, cq_data, soroq=None):
    """bhy:skip|yoq:<uid>:<order> — savol tagidagi tugmalar. Asl xabar — savolning reply'si (bot qayta yongan bo'lsa ham bor)."""
    try:
        p = cq_data.split(':')
        if len(p) != 4 or p[1] not in ('skip', 'yoq') or not p[2].isdigit() or not re.fullmatch(r'[A-Z0-9]{4,12}', p[3]):
            return
        amal, uid, order = p[1], int(p[2]), p[3]
        k = _yolda_kut_ol(chat_id, soroq_id)
        if k and k['order'] == order:
            _yolda_kut_ochir(chat_id, k)
        await _yolda_soroq_yop(chat_id, soroq_id, f"⏭ №{order} — isbotsiz." if amal == 'skip' else f"↩️ №{order} — holat o'zgarmadi.")
        if amal == 'skip':
            asl = (soroq or {}).get('reply_to_message') or (k or {}).get('asl') or {}
            await buyurtma_holat_tugma(chat_id, asl.get('message_id'), f'bh:yolda:{uid}:{order}', asl)
    except Exception as e:
        logger.error(f'buyurtma_yolda_tugma: {type(e).__name__}')


async def yolda_isbot_qabul(chat_id, message, k):
    """Admin isbot yubordi: mijozga «Yo'lga chiqdi» + rasm / havola, holat «yolda», isbot yozuvda (saytdagi yuklash bilan bir xil)."""
    uid, order = k['uid'], k['order']
    try:
        isb = _yolda_isbot_oqi(message)
        if not isb:
            await blok(send_msg, chat_id, f"🚕 №{html_escape(order)}: taksi havolasi (https://…) yoki chek rasmi kerak. "
                                          f"Isbot bo'lmasa — «O'tkazib yuborish» ni bosing.")
            return
        if not k.get('bevosita'):
            if _YOLDA_KUT.get((int(chat_id), k['soroq'])) is not k:   # ikkinchi xabar — birinchisi allaqachon ishlanmoqda
                return
            _yolda_kut_ochir(chat_id, k)
        b = await blok(_yolda_buyurtma, uid, order)
        if not b or b.get('holat') not in ('kutilmoqda', 'tolandi', 'yolda'):   # 3761: yo'lda — isbot almashadi
            if k['soroq']:
                await _yolda_soroq_yop(chat_id, k['soroq'], f"ℹ️ №{order} — holat allaqachon o'zgargan, isbot yozilmadi.")
            else:
                await blok(send_msg, chat_id, f"ℹ️ №{html_escape(order)} — holat allaqachon o'zgargan, isbot yozilmadi.")
            return
        if not (k['asl'] or {}).get('message_id') and b.get('admin_xb'):   # bot qayta yongan — buyurtma xabari yozuvdan
            x = b['admin_xb'][-1]
            c = bool(x.get('c'))
            k['asl'] = {'message_id': x.get('m'), ('caption' if c else 'text'): x.get('t'),
                        ('caption_entities' if c else 'entities'): x.get('e')}
        tur, q = isb
        natija, nusxa = '', None
        almash = _havola_almashmi(b)   # 3851
        eski = (b.get('yetkaz') or {}).get('isbot') or {}
        if tur == 'havola':
            isbot = {'tur': 'havola', 'url': q}
            if eski.get('tur') == 'rasm' and eski.get('fid'):   # 4266: avval chek rasmi kelgan — u yo'qolmasin
                isbot['fid'] = eski['fid']
        else:
            # 4266: chek rasmi + havola birga (izohda) — ikkalasi mijozga bitta xabarda; yolg'iz rasm — oldingi havola saqlanadi
            hv = _rasm_izoh_havola(message) or _eski_havola(b)
            rasm = q if tur == 'rasm' else await blok(_isbot_rasm_ol, q)
            if not rasm:
                if not k.get('bevosita'):
                    _yolda_kut_qoy(chat_id, k)
                await blok(send_msg, chat_id, f"⚠️ №{html_escape(order)}: fayl olinmadi — rasm sifatida yuboring.")
                return
            natija, fid, nusxa = await blok(_isbot_rasm_yubor, uid, b, rasm, hv, True)
            if not fid:
                if not k.get('bevosita'):
                    _yolda_kut_qoy(chat_id, k)
                await blok(send_msg, chat_id, f"⚠️ №{html_escape(order)}: rasm Telegram'ga yuklanmadi — qayta yuboring.")
                return
            isbot = dict({'tur': 'rasm', 'fid': fid}, **({'url': hv} if hv else {}))
        kod, b = await blok(_buyurtma_yetkaz, uid, order, 'isbot', 'admin', isbot=isbot)
        if kod == 'ok' and tur == 'havola':
            natija, nusxa = await blok(_buyurtma_mijozga_nusxa, uid, b, 'yolda', q, almash)
        if b and (k['asl'] or {}).get('message_id'):
            await _buyurtma_xabar_yangila(chat_id, k['asl']['message_id'], k['asl'], uid, order, b, b.get('holat'), kod)
        if k['soroq']:
            await _yolda_soroq_yop(chat_id, k['soroq'], f"✅ №{order} — isbot qabul qilindi." if kod == 'ok'
                                   else f"ℹ️ №{order} — holat o'zgarmadi.")
        if kod == 'ok':   # 4266: Owner mijozga NIMA ketganini ko'radi (yoki ketmaganini) — yakundagi umumiy ⚠️ takrorlanmaydi
            await blok(_mijozga_ketgan_adminga, chat_id, uid, order, natija, nusxa, message.get('message_id'))
            natija = 'yuborildi'
        await _buyurtma_holat_yakun(chat_id, uid, order, b, kod, natija)
    except Exception as e:
        logger.error(f'yolda_isbot_qabul: {type(e).__name__}')


# ══ BUGUN296: chek botga ══
# Mijoz to'laydi va chekni SHU BOTGA yuboradi (ilgari — @admin ga yozardi, chek buyurtmaga bog'lanmasdi). Oqim:
#  1) buyurtma tushganda mijozga botda xabar: tarkibi, jami, «💳 To'lash» va «🧾 To'landim — chek yuborish» (to'langan bo'lsa — tugmasiz);
#  2) «To'landim» (yoki saytdagi tugma → ?start=chek_<raqam>) — bot «chek rasmini yuboring — №…» deydi; «chek kutilmoqda» holati
#     buyurtma yozuvida (chek = 'kut') — Sheets'dagi «chek» ustuniga ham yoziladi, bot qayta yonsa ham yo'qolmaydi;
#  3) rasm yoki istalgan fayl (PDF, …) kelsa (3375: matn chek emas): holat bor — o'sha buyurtmaga; yo'q — oxirgi to'lanmagan buyurtmaga; bir nechta bo'lsa — tugma bilan so'raydi;
#  4) mijozga «✅ Chek yuborildi, admin tekshiryapti» (3375, 3386, 3397) + «✍️ Adminga yozish»; adminga chek nusxasi + «🧾 Chek keldi — №…» + «✅ To'lov keldi» (BUGUN295 oqimi).
# Bir xil rasm (file_unique_id) ikkinchi marta adminga bormaydi. Albom (bir nechta rasm) — bitta javob, hammasi adminga.
# 3420: to'lov sahifasi Store ichida (eski nuqta-tech-tolov.netlify.app shu yerga yo'naltiradi). Env eski manzilni bersa ham — Store'niki.
TOLOV_URL = os.environ.get('TOLOV_URL', '').strip()
# 3699: env'dagi vaqtinchalik nuqtatech-store.netlify.app ham eski — o'z domen (ikki sakrash bo'lmasin).
if not TOLOV_URL or 'nuqta-tech-tolov' in TOLOV_URL or 'nuqtatech-store.netlify.app' in TOLOV_URL:
    TOLOV_URL = 'https://nuqtatech.uz/tolov-sotib/'
_CHEK_QULF = threading.Lock()
_CHEK_ALBOM = {}      # (uid, media_group_id) → {'t', 'order' | None (so'ralmoqda), 'mid': [xabar id'lari]}
_CHEK_TANLASH = {}    # (uid, message_id) → {'t', 'fid', 'mgid'} — «qaysi buyurtma?» deb so'ralgan chek


def _chek_matn(til, uz, ru):
    return uz if til == 'uz' else ru if til == 'ru' else uz + '\n\n' + ru


def _chek_tugma_nomi(til, uz, ru):
    return uz if til == 'uz' else ru if til == 'ru' else f'{uz} / {ru}'


def _chek_tel_til(user, b=None):
    """Buyurtmada bo'lsa — o'sha til; yo'q bo'lsa Telegram til kodi (ru → ru, uz → uz), bilinmasa ''."""
    t = (b or {}).get('til')
    if t in ('uz', 'ru'):
        return t
    k = str((user or {}).get('language_code') or '').lower()
    return 'ru' if k.startswith('ru') else 'uz' if k.startswith('uz') else ''


def _chek_summa(b):
    """(usd, so'm | None, kurs | None). Buyurtmadagi jami $ va (bor bo'lsa) buyurtma paytidagi kurs — sayt bilan bir xil yaxlitlash."""
    try:
        usd = float(b.get('jami'))
    except Exception:
        return None, None, None
    if not usd > 0:
        return None, None, None
    try:
        kurs = int(float((b.get('joy') or {}).get('kurs') or 0))
    except Exception:
        kurs = 0
    if not 1000 <= kurs <= 100000:
        return usd, None, None
    # 4863 S8: sayt bilan BIR XIL — yuqoriga (Math.ceil): 11$ x 12 650 = 139 150 -> 140 000 (round 139 000 berardi)
    return usd, int(-(-(usd * kurs) // 1000)) * 1000, kurs


def _chek_summa_s(b):
    usd, som, _ = _chek_summa(b)
    if usd is None:
        return '—'
    return f'{usd:g}$' + (f" ≈ {som:,}".replace(',', ' ') + " so'm" if som else '')


def _chek_tolov_url(b):
    usd, som, kurs = _chek_summa(b)
    if not som:
        return ''
    q = {'o': b.get('order'), 's': som, 'u': f'{usd:g}', 'k': kurs}
    if b.get('yetkazish'):   # 3312: to'lov sahifasida alohida qator
        q['y'] = f"{b['yetkazish']:g}"
    if b.get('jonatildi'):
        q['j'] = 1
    q['c'] = _chek_imzo(b.get('order'))   # 3397: to'lov sahifasidan chek shu buyurtmaga
    return TOLOV_URL.rstrip('/') + '/?' + urllib.parse.urlencode(q)


def _chek_admin_tugma():
    return {'text': "✍️ Adminga yozish", 'url': f'https://t.me/{ADMIN_USERNAME}'}


def _chek_tovar_qator(b):
    qat = ''
    for i, x in enumerate(b.get('tovar') or [], 1):
        soni = x.get('soni') or 1
        narx = '' if x.get('narx') is None else ' · 🎁' if x['narx'] == 0 else f" · {round(x['narx'] * soni, 2):g}$"
        qat += f"{i}. {html_escape(x.get('nom') or '—')}{f' × {soni}' if soni > 1 else ''}{narx}\n"
    if b.get('yetkazish'):   # 3312
        qat += f"🚚 Yetkazish / Доставка · {b['yetkazish']:g}$\n"
    if b.get('vch'):   # 3637
        qat += f"🎟 Vaucher / Ваучер −{b['vch']:g}$\n"
    return qat


def _chek_sovga_matn(b):
    """3295: butun buyurtma sovg'a — to'lov tugmalari yo'q."""
    o = html_escape(b.get('order', ''))
    qat = _chek_tovar_qator(b)
    return _chek_matn(
        b.get('til'),
        f"🎁 <b>Buyurtma №{o}</b> — sovg'a, to'lov kerak emas.\n\n{qat}\nAdmin tez orada siz bilan bog'lanadi.",
        f"🎁 <b>Заказ №{o}</b> — подарок, оплата не нужна.\n\n{qat}\nАдмин скоро свяжется с вами.")


def _chek_buyurtma_matn(b):
    o = html_escape(b.get('order', ''))
    qat = _chek_tovar_qator(b)
    jami = html_escape(_chek_summa_s(b))
    if _naqdmi(b):   # 3420: naqd — to'lov sahifasi va chek yo'q
        uz_q, ru_q = (("olib ketayotganda", "при получении") if _ozimmi(b) else ("kuryerga", "курьеру"))
        return _chek_matn(
            b.get('til'),
            f"🛒 <b>Buyurtma №{o}</b>\n\n{qat}\n💵 Jami: <b>{jami}</b>\n\n"
            f"💵 To'lov — naqd, {uz_q}. Chek kerak emas — admin siz bilan bog'lanadi.",
            f"🛒 <b>Заказ №{o}</b>\n\n{qat}\n💵 Итого: <b>{jami}</b>\n\n"
            f"💵 Оплата — наличными, {ru_q}. Чек не нужен — админ свяжется с вами.")
    return _chek_matn(
        b.get('til'),
        f"🛒 <b>Buyurtma №{o}</b>\n\n{qat}\n💵 Jami: <b>{jami}</b>\n\n"
        f"To'lovni amalga oshiring, so'ng «🧾 To'landim» tugmasini bosib chekni yuboring.",
        f"🛒 <b>Заказ №{o}</b>\n\n{qat}\n💵 Итого: <b>{jami}</b>\n\n"
        f"Оплатите заказ, затем нажмите «🧾 Оплатил» и отправьте чек.")


def _chek_buyurtma_klava(b):
    """To'langan (yoki bekor) buyurtmada tugma yo'q; «To'lash» — summa va kurs ma'lum bo'lsa."""
    if b.get('holat') != 'kutilmoqda' or _naqdmi(b):   # 3420: naqd — tugma yo'q
        return None
    til = b.get('til')
    qator = []
    url = _chek_tolov_url(b)
    if url:   # 3420: Store ichida (Mini App) ochiladi — tashqi brauzerga chiqmaydi
        qator.append([{'text': _chek_tugma_nomi(til, "💳 To'lash", '💳 Оплатить'), 'web_app': {'url': url}}])
    qator.append([{'text': _chek_tugma_nomi(til, "🧾 To'landim — chek yuborish", '🧾 Оплатил — отправить чек'),
                   'callback_data': f"chk:{b.get('order')}"}])
    return {'inline_keyboard': qator}


def _chek_yubor(uid, matn, klava=None, b=None, holat=''):
    """b + holat berilsa (3812) — «Yuborilgan» jurnaliga ham (buyurtma tushgandagi xabar)."""
    p = {'chat_id': uid, 'text': matn, 'parse_mode': 'HTML', 'link_preview_options': {'is_disabled': True}}
    if klava:
        p['reply_markup'] = klava
    natija, j = _kk_tg('sendMessage', p, urinish=2)
    if b is not None:
        _yuborilgan_yoz(b, holat, 'matn', natija, j)
        _yozuv_belgi(uid, b, holat, natija, j)
    return natija


def _chek_buyurtmalar(uid):
    return _mijoz_ol(uid)['buyurtma']


def _chek_mijozga_xabar(uid, order):
    """Buyurtma tushganda mijozga bitta xabar (har buyurtmaga bir marta: mijoz_xabar). /start bosmagan bo'lsa Telegram yubormaydi —
    qayta urinilmaydi (saytdagi «To'landim» tugmasi botni ochadi va o'sha paytda xabar o'zi chiqadi).
    3295: sovg'a — to'lov tugmalarisiz xabar; tasdiqlangan bo'lsa shu yerda Store'ga $0 sotuv (mijoz xabari yetmasa ham)."""
    if _admin_mi(uid):   # 3490: admin sinovi — «buyurtma qabul qilindi / 💳 To'lash» xabari yo'q
        return
    with _MIJOZ_LOCK:
        b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        sovga = bool(b and b.get('sovga'))
        if not b or b.get('mijoz_xabar') or (b.get('holat') != 'kutilmoqda' and not sovga):
            return None
        b['mijoz_xabar'] = 1
        _mijoz_saqlash()
        b = dict(b)
    natija = None
    try:
        natija = (_chek_yubor(uid, _chek_sovga_matn(b), None, b, 'sovga') if sovga else
                  _chek_yubor(uid, _chek_buyurtma_matn(b), _chek_buyurtma_klava(b), b, 'buyurtma'))
    except Exception as e:
        logger.error(f'chek mijozga xabar: {type(e).__name__}')
    if sovga and _tasdiqlangan(b) and not _sotuv_sheet_yoz(uid, b):
        send_msg(ADMIN_ID, f"⚠️ №{html_escape(order)} (🎁 sovg'a): Store'ga sotuv yozuvi tushmadi — "
                           f"«🚚 Yo'lda» bosilganda qayta yoziladi (takror yozilmaydi).")
    return natija


def _chek_belgi(uid, order, **maydon):
    """Yozuvga maydonlar (chek, chek_fid) → fayl + Sheets navbati."""
    with _MIJOZ_LOCK:
        b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        if not b:
            return None
        b.update(maydon)
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        return dict(b)


def _chek_boshla(uid, order, user=None):
    """«To'landim» bosildi / ?start=chek_<raqam>. Holatni qo'yadi, mijozga javob. Qaytaradi — natija kodi (sinov uchun)."""
    with _MIJOZ_LOCK:
        m = _mijoz_ol(uid)
        b = next((x for x in m['buyurtma'] if x.get('order') == order), None)
        til = _chek_tel_til(user, b)
        if b and _tolov_kut(b):
            for x in m['buyurtma']:   # bir vaqtda bitta «chek kutilmoqda»
                if x is not b and x.get('chek') == 'kut':
                    x['chek'] = ''
                    _mijoz_sync_belgila('b', uid, x.get('order'))
            if b.get('chek') != 'kut' or not b.get('chek_ts'):
                b['chek_ts'] = int(time.time())   # BUGUN305: 1 soatlik eslatma shu paytdan hisoblanadi (qayta bosish uni uzaytirmaydi)
            b['chek'] = 'kut'
            _mijoz_saqlash()
            _mijoz_sync_belgila('b', uid, order)
        b = dict(b) if b else None
    o = html_escape(order)
    if not b:
        _chek_yubor(uid, _chek_matn(til, f"ℹ️ Buyurtma №{o} topilmadi. Savolingiz bo'lsa — adminga yozing.",
                                    f"ℹ️ Заказ №{o} не найден. Если есть вопрос — напишите админу."),
                    {'inline_keyboard': [[_chek_admin_tugma()]]})
        return 'topilmadi'
    if b.get('holat') == 'bekor':
        _chek_yubor(uid, _chek_matn(til, f"ℹ️ Buyurtma №{o} bekor qilingan.", f"ℹ️ Заказ №{o} отменён."),
                    {'inline_keyboard': [[_chek_admin_tugma()]]})
        return 'bekor'
    if not _tolov_kut(b):
        _chek_yubor(uid, _chek_matn(til, f"✅ Buyurtma №{o} — to'lov allaqachon qabul qilingan. Rahmat!",
                                    f"✅ Заказ №{o} — оплата уже принята. Спасибо!"))
        return 'tolangan'
    _chek_yubor(uid, _chek_matn(til, f"🧾 Chekni shu yerga yuboring — buyurtma №{o}\nRasm, skrinshot, fayl yoki shunchaki yozib yuboring — hammasi adminga boradi.",
                                f"🧾 Отправьте сюда чек — заказ №{o}\nФото, скриншот, файл или просто напишите — всё уйдёт админу."))
    return 'kutilmoqda'


def _chek_fayl(message):
    """Rasm yoki ISTALGAN fayl (3375: PDF, skrinshot, boshqa tur) → file_unique_id ('' bo'lishi mumkin), boshqasi — None.
    Rasm / fayl «chek kutilmoqda» siz ham chek (ochiq buyurtmaga). 3386: matn, ovoz, video… ham chek — lekin faqat «chek
    kutilmoqda» yoki qo'shimcha oynasida (_chek_oyna). Takror chek (dup) — faqat rasm / fayl bo'yicha."""
    ph = message.get('photo')
    if ph:
        return (ph[-1].get('file_unique_id') or ph[-1].get('file_id') or '')
    d = message.get('document')
    if isinstance(d, dict) and d:
        return d.get('file_unique_id') or d.get('file_id') or ''
    return None


# 3386: chek — mijoz nima yuborsa (3375 dagi «matn chek hisoblanmaydi» rad etishi olib tashlandi; Owner 2026-11-06: matn ham chek
# o'rnida kelishi mumkin — «kecha to'ladim», «naqd beraman»…)
_CHEK_MAZMUN = ('text', 'photo', 'document', 'video', 'animation', 'audio', 'voice', 'video_note', 'sticker', 'contact',
                'location', 'venue', 'poll', 'dice', 'story')
_CHEK_IZOHLI = ('photo', 'document', 'video', 'animation', 'audio', 'voice')   # copyMessage nusxasiga izoh (caption) qo'yiladi
_CHEK_IZOH_SIG = 800     # nusxa izohida mijoz so'zi shundan uzun bo'lsa — sarlavha alohida xabar (Telegram izohi ≤ 1024)
_CHEK_MATN_SIG = 3500    # sarlavha + mijoz matni bitta xabarda (Telegram ≤ 4096)
_CHEK_OYNA_S = 1800
_CHEK_OYNA = {}   # uid → {'order', 't'}: chek qabul qilingach 30 daqiqa keyingi xabarlar shu buyurtmaga «➕ qo'shimcha» (xotirada)


def _chek_mazmun(message):
    """Xabarda chek bo'la oladigan narsa bormi (xizmat xabari — yo'q)."""
    return any(message.get(k) for k in _CHEK_MAZMUN)


def _chek_tur(message):
    """'matn' — faqat matn (sarlavha bilan bitta xabar) · 'izohli' — rasm / fayl / video / ovoz… (nusxa izohi bilan) ·
    'boshqa' — stiker, dumaloq video, joylashuv… (izohsiz nusxa + sarlavha javob bo'lib). Mazmuni noma'lum — 'izohli'."""
    if any(message.get(k) for k in _CHEK_IZOHLI):
        return 'izohli'
    if any(message.get(k) for k in _CHEK_MAZMUN if k != 'text'):
        return 'boshqa'
    return 'matn' if 'text' in message else 'izohli'


def _chek_soz(message):
    """Mijoz yozgan so'z: matn yoki rasm / fayl izohi."""
    return str(message.get('text') or message.get('caption') or '').strip()


def _chek_qisqa(soz, sig):
    soz = str(soz or '').strip()
    return soz if len(soz) <= sig else soz[:sig - 1].rstrip() + '…'


def _chek_ochiq(lst):
    """5710: chek faqat karta buyurtmasiga — kartasi bor bo'lsa naqd (💵) buyurtmalar tanlovga chiqmaydi; kartasi umuman
    yo'q bo'lsa naqd ham qoladi (naqd tanlab, keyin karta bilan to'lagan bo'lishi mumkin)."""
    karta = [b for b in lst if not _naqdmi(b)]
    return karta or list(lst)


def _chek_tugma_nom(b, n=24):
    """5710: chek tanlash tugmasi — №, birinchi tovar nomi (qisqa, +N), summa."""
    tov = b.get('tovar') or []
    nom = re.sub(r'\s+', ' ', str((tov[0] or {}).get('nom') or '')).strip() if tov else ''
    if len(nom) > n:
        nom = nom[:n - 1].rstrip() + '…'
    if len(tov) > 1:
        nom += f' +{len(tov) - 1}'
    return f"№{b.get('order')}" + (f' · {nom}' if nom else '') + f' · {_chek_summa_s(b)}'


def _chek_oyna(uid, hozir=None):
    """3386: 'kut' — «To'landim» bosilgan, chek kutilmoqda · 'oyna' — chek qabul qilinganiga 30 daqiqa bo'lmagan va buyurtma hali
    to'lov kutmoqda (keyingi xabar — qo'shimcha) · None — chek holati yo'q (xabar o'z yo'lida)."""
    hozir = hozir or time.time()
    with _CHEK_QULF:
        oy = _CHEK_OYNA.get(uid)
        if oy and hozir - oy['t'] > _CHEK_OYNA_S:
            _CHEK_OYNA.pop(uid, None)
            oy = None
        oy = dict(oy) if oy else None
    with _MIJOZ_LOCK:
        ochiq = [b for b in _chek_buyurtmalar(uid) if _tolov_kut(b)]
        if any(b.get('chek') == 'kut' for b in ochiq):
            return 'kut'
        if oy and any(b.get('order') == oy['order'] for b in ochiq):
            return 'oyna'
    return None


def _chek_kutyapti(uid):
    """Mijozda «chek kutilmoqda» holati bormi (admin o'z lichkasida sinasa — rasm e'lon yasamasin)."""
    with _MIJOZ_LOCK:
        return any(b.get('chek') == 'kut' and _tolov_kut(b) for b in _chek_buyurtmalar(uid))


def _chek_admin_matn(b, davomi=False, soz='', yoq=False):
    """Admin'ga chek sarlavhasi. soz — mijoz yozgan so'z («💬»), holat qatoridan OLDIN (holat tugmasi pastini almashtiradi).
    davomi — 3386: birinchi chekdan keyingi xabar «➕ Qo'shimcha» (tugmasiz). yoq — saytdan hech narsasiz «Yuborish»."""
    o = html_escape(b.get('order', ''))
    izoh = f"\n💬 {html_escape(soz)}" if soz else ''
    sb = _SINOV_BOSH if b.get('sinov') else ''   # 3394: admin sinov xaridi
    if davomi:
        return f"{sb}➕ <b>Qo'shimcha</b> — №{o}{izoh}"
    nom = "Mijoz to'ladim dedi (chek yo'q)" if yoq else 'Chek keldi'
    qad = html_escape(_qadam_qator(dict(b, chek=_kk_vaqt(time.time())[-5:]), chek=not yoq))   # 4896
    qad = '\n' + qad if qad and len(soz) + len(qad) <= _CHEK_IZOH_SIG else ''   # rasm izohi ≤ 1024
    return (f"{sb}🧾 <b>{nom}</b> — №{o}\n💵 {html_escape(_chek_summa_s(b))}\n"
            f"👤 {html_escape(b.get('ism') or '—')}{izoh}{qad}\n\n"
            f"⏳ To'lov kutilmoqda\n🕒 {_kk_vaqt(time.time())}")


def _chek_adminga(uid, b, xabar, davomi=False):
    """Chek adminga, buyurtma sarlavhasi bilan (davomi bo'lmasa «✅ To'lov keldi» tugmasi). xabar — mijoz xabari (dict; eski
    chaqiruv — message_id). 3386: har qanday tur —
      rasm / fayl / video / ovoz — nusxa (copyMessage), izohida sarlavha + mijoz so'zi;
      matn — sarlavha + matnning o'zi bitta xabarda (message_id yo'q — saytdan izoh yoki hech narsa: «chek yo'q»);
      stiker, joylashuv… (izoh qo'yib bo'lmaydi) yoki juda uzun izoh — nusxa, sarlavha unga javob bo'lib alohida.
    Nusxa bo'lmasa — forward. Hech biri ketmasa — False."""
    if not isinstance(xabar, dict):
        xabar = {'message_id': xabar}
    order, mid = b.get('order'), xabar.get('message_id')
    tur, soz = _chek_tur(xabar), _chek_soz(xabar)
    yoz = [{'text': 'Mijozga yozish', 'url': f'tg://user?id={uid}'}]
    tolandi = _HOLAT_ADMIN['tolandi']
    klava = {'inline_keyboard': [yoz]} if davomi else {
        'inline_keyboard': [yoz, [{'text': f'{tolandi[0]} {tolandi[1]}', 'callback_data': f'bh:tolandi:{uid}:{order}'}]]}
    nusxa, soz_alohida = None, soz
    if mid and tur == 'izohli' and len(soz) <= _CHEK_IZOH_SIG:
        matn = _chek_admin_matn(b, davomi, soz)
        natija, j = _kk_tg('copyMessage', {'chat_id': ADMIN_ID, 'from_chat_id': uid, 'message_id': mid, 'caption': matn,
                                           'parse_mode': 'HTML', 'reply_markup': klava}, urinish=2)
        if natija in ('yuborildi', 'noaniq'):   # noaniq — ketgan bo'lishi mumkin: qayta yuborilmaydi (ikki nusxa bo'lmasin)
            if natija == 'yuborildi' and not davomi:   # 3302: holat tugmasi buyurtma xabarida bosilsa — chek nusxasi ham yangilansin
                _admin_xb_yoz(uid, order, ((j or {}).get('result') or {}).get('message_id'), True, *_html_b_ents(matn))
            return True
        nusxa = 'forward'
    elif mid and (tur != 'matn' or len(soz) > _CHEK_MATN_SIG):   # izohsiz nusxa (asl izoh / matn o'zida qoladi)
        natija, j = _kk_tg('copyMessage', {'chat_id': ADMIN_ID, 'from_chat_id': uid, 'message_id': mid}, urinish=2)
        nusxa = (((j or {}).get('result') or {}).get('message_id') or 'yoq') if natija in ('yuborildi', 'noaniq') else 'forward'
        if tur == 'matn':
            soz_alohida = ''
    if nusxa == 'forward':
        f, fj = _kk_tg('forwardMessage', {'chat_id': ADMIN_ID, 'from_chat_id': uid, 'message_id': mid}, urinish=2)
        if f != 'yuborildi':
            return False
        nusxa = ((fj or {}).get('result') or {}).get('message_id') or 'yoq'
        soz_alohida = '' if tur == 'matn' else soz_alohida
    matn = _chek_admin_matn(b, davomi, _chek_qisqa(soz_alohida, _CHEK_MATN_SIG),
                            yoq=not mid and not soz and not davomi)
    p = {'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': klava}
    if isinstance(nusxa, int):
        p['reply_parameters'] = {'message_id': nusxa, 'allow_sending_without_reply': True}
    natija, j = _kk_tg('sendMessage', p, urinish=2)
    if natija == 'yuborildi' and not davomi:
        r = (j or {}).get('result') or {}
        _admin_xb_yoz(uid, order, r.get('message_id'), False, r.get('text'), r.get('entities'))
    return natija in ('yuborildi', 'noaniq')


def _chek_topshir(uid, user, order, xabarlar, fid):
    """Chek aniq buyurtmaga biriktirildi: holat belgilanadi, adminga nusxa, mijozga «qabul qilindi». xabarlar[0] — asosiy xabar
    (3386: mijoz xabari dict — istalgan tur; eski chaqiruv — message_id), qolgani (albom) — «➕ qo'shimcha». Admin nusxasi
    yetmasa — holat qaytariladi va mijozga rost aytiladi (jimgina «qabul» demaydi). Qabul qilingach 30 daqiqa keyingi xabarlar
    shu buyurtmaga qo'shimcha (_CHEK_OYNA)."""
    mids = xabarlar
    with _MIJOZ_LOCK:
        b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        if not b:
            return 'topilmadi'
        eski = {'chek': b.get('chek') or '', 'chek_fid': list(b.get('chek_fid') or [])}
    til = _chek_tel_til(user, b)
    yangi_fid = ([fid] if fid else []) + eski['chek_fid']
    b = _chek_belgi(uid, order, chek=_kk_vaqt(time.time())[-5:], chek_fid=yangi_fid[:10])
    o = html_escape(order)
    if _chek_adminga(uid, b, mids[0]):
        for m in mids[1:]:
            _chek_adminga(uid, b, m, davomi=True)
        with _CHEK_QULF:
            _CHEK_OYNA[uid] = {'order': order, 't': time.time()}
        _mch_belgi(uid, order, next((m for m in mids if isinstance(m, dict) and (m.get('photo') or m.get('document'))), mids[0]))
        _chek_yubor(uid, _chek_matn(
            til, f"✅ <b>Chek yuborildi, admin tekshiryapti</b>\nBuyurtma №{o}. Tasdiqlangach shu yerga xabar keladi.",   # 3397: sayt / to'lov sahifasi bilan bir matn
            f"✅ <b>Чек отправлен, админ проверяет</b>\nЗаказ №{o}. После подтверждения придёт сообщение сюда."),
            {'inline_keyboard': [[_chek_admin_tugma()]]})
        return 'qabul'
    # 3375: yetmasa — chek shu buyurtmani kutib qoladi (qayta yuborilgan fayl o'sha buyurtmaga bog'lanadi); adminga lichka yo'li yo'q
    eski['chek'] = 'kut'
    if not b.get('chek_ts'):
        eski['chek_ts'] = int(time.time())
    _chek_belgi(uid, order, **eski)
    _chek_yubor(uid, _chek_matn(
        til, f"⚠️ Chekni hozir qabul qila olmadim (buyurtma №{o}). Bir daqiqadan so'ng chekni shu yerga qayta yuboring.",
        f"⚠️ Не удалось принять чек (заказ №{o}). Через минуту отправьте чек сюда ещё раз."))
    return 'adminga_yetmadi'


_CHEK_ILOVA_MAX = 10 * 1024 * 1024   # admin «isbot» rasmi ≤ 10 MB. 3386: chekda o'lcham cheklanmaydi — Telegram rad etsa «katta»
_CHEK_ILOVA_QULF = threading.Lock()
_CHEK_ILOVA_OXIRGI = {}   # uid → oxirgi yuklash vaqti (ketma-ket bosish ikki chek yubormasin)


def _chek_fayl_nomi(nom):
    """3375: yuklangan fayl nomi — yo'l, boshqaruv belgisi olib tashlanadi, ≤ 60 belgi; bo'sh bo'lsa «chek»."""
    nom = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', '_', str(nom or '').replace('\\', '/').split('/')[-1]).strip(' ._')
    if len(nom) > 60:
        nuqta = nom.rfind('.')
        kengaytma = nom[nuqta:][:10] if 0 < nuqta and len(nom) - nuqta <= 10 else ''
        nom = nom[:60 - len(kengaytma)] + kengaytma
    return nom or 'chek'


def _chek_tg_katta(j):
    """Telegram faylni o'lchami uchun rad etdimi (413 / «too big» / javob JSON emas)."""
    j = j if isinstance(j, dict) else {}
    t = str(j.get('description') or '').lower()
    return not j or j.get('error_code') == 413 or 'too big' in t or 'too large' in t


def _chek_ilovadan(uid, user, order, rasm=b'', nom='chek.jpg', mime='image/jpeg', izoh=''):
    """3259: chek saytdan («Buyurtmalarim»). 3375: rasm (JPEG — sendPhoto) yoki istalgan fayl (PDF… — sendDocument).
    3386: fayl ham, izoh ham ixtiyoriy. Fayl mijozning bot chatiga yuboriladi (o'zida ham qoladi), so'ng bot chatidagi chek
    bilan AYNAN bir xil yo'l — _chek_topshir (adminga nusxa + izoh + «✅ To'lov keldi», mijozga «✅ Chek yuborildi, admin tekshiryapti» — 3397).
    Faylsiz — adminga izoh matni, hech narsa bo'lmasa «Mijoz to'ladim dedi (chek yo'q)».
    Natija: 'qabul' · 'adminga_yetmadi' · 'topilmadi' · 'tolangan' · 'bekor' · 'bot_yoq' (yangi botda /start yo'q —
    sayt botni ochadi) · 'katta' (Telegram faylni olmadi — boshqasi) · 'xato'. Holat faqat 'kutilmoqda' bo'lsa qabul qilinadi."""
    soz = _chek_qisqa(izoh, _CHEK_MATN_SIG)
    with _MIJOZ_LOCK:
        b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        b = dict(b) if b else None
    if not b:
        return 'topilmadi'
    if b.get('holat') == 'bekor':
        return 'bekor'
    if not _tolov_kut(b):
        return 'tolangan'
    if not rasm:   # 3386: faylsiz — mijoz yozgan izoh yoki hech narsa (adminga «chek yo'q»)
        return _chek_topshir(uid, user, order, [{'message_id': None, 'text': soz}], '')
    o = html_escape(order)
    yozuv = _chek_matn(_chek_tel_til(user, b), f"🧾 Chek — buyurtma №{o} (ilovadan)", f"🧾 Чек — заказ №{o} (из приложения)")
    natija, j = 'xato', None
    if rasm[:3] == bytes((0xFF, 0xD8, 0xFF)) and len(rasm) <= 5 * 1024 * 1024:   # JPEG — rasm bo'lib chiqadi
        natija, j = _kk_tg('sendPhoto', {'chat_id': uid, 'caption': yozuv, 'parse_mode': 'HTML'},
                           files={'photo': (_chek_fayl_nomi(nom), rasm, 'image/jpeg')}, timeout=60, urinish=2)
    if natija == 'xato':   # rasm emas yoki Telegram rasmni olmadi (o'lchami) — fayl bo'lib
        natija, j = _kk_tg('sendDocument', {'chat_id': uid, 'caption': yozuv, 'parse_mode': 'HTML'},
                           files={'document': (_chek_fayl_nomi(nom), rasm, str(mime or 'application/octet-stream')[:100])},
                           timeout=180, urinish=2)
    if natija == 'bloklagan':
        return 'bot_yoq'
    if natija == 'xato' and _chek_tg_katta(j):
        return 'katta'
    r = (j or {}).get('result') or {}
    if natija != 'yuborildi' or not r.get('message_id'):
        return 'xato'
    fid = (((r.get('photo') or [{}])[-1]).get('file_unique_id') or (r.get('document') or {}).get('file_unique_id') or '')
    return _chek_topshir(uid, user, order, [dict(r, caption=soz)], fid)   # nusxa izohi — mijoz so'zi (botning yozuvi emas)


def _chek_qabul(uid, user, message):
    """Mijozdan chek keldi (fon oqimida): rasm / fayl, 3386 dan — har qanday xabar (matn, ovoz, video…; handler faqat «chek
    kutilmoqda» / qo'shimcha oynasida yuboradi). Qaytaradi — natija kodi:
    qabul · dup · tanla · yoq · davomi (albom) · qosh (qo'shimcha) · adminga_yetmadi."""
    mid, mgid, fid = message.get('message_id'), message.get('media_group_id'), (_chek_fayl(message) or '')
    hozir = time.time()
    nishon, ochiq, holat, order, davomi = None, [], '', None, False
    with _CHEK_QULF:
        for k in [k for k, v in _CHEK_ALBOM.items() if hozir - v['t'] > 600]:
            _CHEK_ALBOM.pop(k, None)
        for k in [k for k, v in _CHEK_TANLASH.items() if hozir - v['t'] > 3600]:
            _CHEK_TANLASH.pop(k, None)
        for k in [k for k, v in _CHEK_OYNA.items() if hozir - v['t'] > _CHEK_OYNA_S]:
            _CHEK_OYNA.pop(k, None)
        alb = _CHEK_ALBOM.get((uid, mgid)) if mgid else None
        if alb:   # albomning 2-, 3-… rasmi — qaror birinchisiniki
            alb['mid'].append(mid)
            alb.setdefault('xab', []).append(message)
            order, davomi = alb['order'], True
        else:
            oy = _CHEK_OYNA.get(uid)
            with _MIJOZ_LOCK:
                hammasi = [dict(b) for b in _chek_buyurtmalar(uid) if _tolov_kut(b)]
            takror = next((b for b in hammasi if fid and fid in (b.get('chek_fid') or [])), None)
            kut = next((b for b in hammasi if b.get('chek') == 'kut'), None)
            ochiq = _chek_ochiq(hammasi)   # 5710: karta buyurtmasi bor bo'lsa — naqdlar chetda
            # yangi FAYL va bir nechta ochiq buyurtma — boshqa buyurtmaniki bo'lishi mumkin: qo'shimcha emas, so'raladi
            qosh = (None if kut or (fid and len(ochiq) > 1)
                    else next((b for b in ochiq if oy and b.get('order') == oy['order']), None))
            nishon = takror or kut or qosh or (ochiq[0] if len(ochiq) == 1 else None)
            if takror:
                order, holat = takror.get('order'), 'dup'
            elif qosh is not None:   # chek qabul qilingach 30 daqiqa — keyingi xabar shu buyurtmaga «➕ qo'shimcha»
                order, holat = qosh.get('order'), 'qosh'
                _CHEK_OYNA[uid] = {'order': order, 't': hozir}
            elif nishon:
                order, holat = nishon.get('order'), 'bor'
            else:
                holat = 'yoq' if not ochiq else 'tanla'
            if mgid and holat in ('bor', 'tanla', 'qosh'):
                _CHEK_ALBOM[(uid, mgid)] = {'t': hozir, 'order': order, 'mid': [mid], 'xab': [message]}
            if holat == 'tanla':
                _CHEK_TANLASH[(uid, mid)] = {'t': hozir, 'fid': fid, 'mgid': mgid, 'xabar': message}
    if davomi:
        if order:   # order yo'q — so'ralmoqda: tanlangach hammasi birga ketadi
            with _MIJOZ_LOCK:
                b = next((dict(x) for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
            if b:
                _chek_adminga(uid, b, message, davomi=True)
                if fid:
                    _chek_belgi(uid, order, chek_fid=([fid] + list(b.get('chek_fid') or []))[:10])
                _mch_belgi(uid, order, message, qoshimcha=True)
        return 'davomi'
    til = _chek_tel_til(user, nishon)
    if holat == 'qosh':
        o = html_escape(order)
        if _chek_adminga(uid, nishon, message, davomi=True):
            if fid:
                _chek_belgi(uid, order, chek_fid=([fid] + list(nishon.get('chek_fid') or []))[:10])
            _mch_belgi(uid, order, message, qoshimcha=True)
            _chek_yubor(uid, _chek_matn(til, f"➕ Qo'shildi — buyurtma №{o}. Admin ko'radi.",
                                        f"➕ Добавлено — заказ №{o}. Админ увидит."))
            return 'qosh'
        _chek_yubor(uid, _chek_matn(
            til, f"⚠️ Xabarni hozir yetkaza olmadim (buyurtma №{o}). Bir daqiqadan so'ng shu yerga qayta yuboring.",
            f"⚠️ Не удалось передать сообщение (заказ №{o}). Через минуту отправьте сюда ещё раз."))
        return 'adminga_yetmadi'
    if holat == 'yoq':
        _chek_yubor(uid, _chek_matn(
            til, "ℹ️ Sizda to'lov kutayotgan buyurtma topilmadi. Savolingiz bo'lsa — adminga yozing.",
            "ℹ️ У вас нет заказа, ожидающего оплаты. Если есть вопрос — напишите админу."),
            {'inline_keyboard': [[_chek_admin_tugma()]]})
        return 'yoq'
    if holat == 'dup':
        o = html_escape(order)
        _chek_yubor(uid, _chek_matn(
            til, f"ℹ️ Bu chek allaqachon qabul qilingan — buyurtma №{o}. Admin siz bilan aloqaga chiqadi.",
            f"ℹ️ Этот чек уже принят — заказ №{o}. Админ свяжется с вами."), {'inline_keyboard': [[_chek_admin_tugma()]]})
        return 'dup'
    if holat == 'tanla':
        qator = [[{'text': _chek_tugma_nom(b), 'callback_data': f"chm:{b.get('order')}:{mid}"}]
                 for b in ochiq[:6]]
        _chek_yubor(uid, _chek_matn(til, "🧾 Bu chek qaysi buyurtma uchun?", "🧾 Для какого заказа этот чек?"),
                    {'inline_keyboard': qator})
        return 'tanla'
    return _chek_topshir(uid, user, order, [message], fid)


def _chek_tugma(uid, cq_data, user=None):
    """Mijoz tugmalari: chk:<order> — «To'landim» · chm:<order>:<message_id> — «shu buyurtma uchun» (chek allaqachon yuborilgan)."""
    p = cq_data.split(':')
    if len(p) < 2 or not re.fullmatch(r'[A-Z0-9]{4,12}', p[1]):
        return None
    order = p[1]
    if p[0] == 'chk' and len(p) == 2:
        return _chek_boshla(uid, order, user)
    if p[0] == 'chm' and len(p) == 3 and p[2].isdigit():
        mid = int(p[2])
        with _MIJOZ_LOCK:
            b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        if not _tolov_kut(b):
            return _chek_boshla(uid, order, user)   # holat bo'yicha tushuntiradi
        with _CHEK_QULF:
            t = _CHEK_TANLASH.pop((uid, mid), None)
            if t is None:   # bot qayta yongan yoki tugma ikki marta bosilgan — chek allaqachon ishlangan yoki xotira yo'q
                return _chek_boshla(uid, order, user)
            alb = _CHEK_ALBOM.get((uid, t.get('mgid'))) if t.get('mgid') else None
            xabarlar = (list(alb.get('xab') or [{'message_id': m} for m in alb['mid']]) if alb
                        else [t.get('xabar') or {'message_id': mid}])
            if alb:
                alb['order'] = order
        return _chek_topshir(uid, user, order, xabarlar, t.get('fid'))
    return None


async def chek_tugma(uid, cq_data, user=None):
    try:
        await blok(_chek_tugma, uid, cq_data, user)
    except Exception as e:
        logger.error(f'chek_tugma: {type(e).__name__}')


async def chek_qabul(uid, user, message):
    try:
        return await blok(_chek_qabul, uid, user, message)
    except Exception as e:
        logger.error(f'chek_qabul: {type(e).__name__}')


async def chek_boshla(uid, user, order):
    try:
        await blok(_chek_boshla, uid, order, user)
    except Exception as e:
        logger.error(f'chek_boshla: {type(e).__name__}')


# ══ BUGUN305: chek kelmasa — adminga eslatma ══
# Mijoz «To'landim» bosdi (chek = 'kut'), lekin 1 soat chek yubormadi → adminga BITTA eslatma (takror yo'q: chek_esl).
# Vaqt (chek_ts) va belgi (chek_esl) buyurtma yozuvida — Sheets'dagi «Buyurtmalar» varag'iga ham yoziladi, shuning uchun bot uxlab
# qolsa yoki Render qayta yonsa ham eslatma yo'qolmaydi: fon sikli har daqiqa tekshiradi, bot qayta yonsa Sheets'dan o'qigach davom etadi.
# 🌙 Tunda (Toshkent 23:00–08:00) yuborilmaydi — 08:00 dan keyin birinchi tekshiruvda ketadi. Chek kelsa (chek = 'HH:MM'),
# buyurtma to'langan / bekor bo'lsa — eslatma ketmaydi.
CHEK_ESLATMA_S = 3600
CHEK_ESLATMA_ORALIQ_S = 60


def _chek_tun(ts):
    """Toshkent vaqti bilan 23:00–08:00 (jim soatlar)."""
    soat = int(_kk_vaqt(ts)[11:13])
    return soat >= 23 or soat < 8


def _chek_eslatma_matn(b, hozir=None):
    o = html_escape(b.get('order', ''))
    bosilgan = _kk_vaqt(b.get('chek_ts') or time.time())[-5:]
    return (f"⏰ <b>Chek kelmadi</b> — №{o}\n💵 {html_escape(_chek_summa_s(b))}\n"
            f"🧾 «To'landim» bosilgan: {bosilgan}\n\n"
            f"⏳ To'lov kutilmoqda\n🕒 {_kk_vaqt(hozir or time.time())}")


def _chek_eslatma_yubor(uid, b, hozir=None):
    """Adminga: eslatma + «✅ To'lov keldi» + «✍️ Mijozga yozish». Natija — _kk_tg natijasi."""
    tolandi = _HOLAT_ADMIN['tolandi']
    klava = {'inline_keyboard': [
        [{'text': f'{tolandi[0]} {tolandi[1]}', 'callback_data': f"bh:tolandi:{uid}:{b.get('order')}"}],
        [{'text': '✍️ Mijozga yozish', 'url': f'tg://user?id={uid}'}]]}
    natija, _ = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': _chek_eslatma_matn(b, hozir), 'parse_mode': 'HTML',
                                       'reply_markup': klava, 'link_preview_options': {'is_disabled': True}}, urinish=2)
    return natija


def _chek_eslatma_ish(hozir=None):
    """Bir tekshiruv. Qaytaradi — yuborilgan eslatmalar soni. «kut» holatda vaqti yozilmagan eski buyurtma — hisob hozirdan boshlanadi."""
    hozir = int(hozir if hozir is not None else time.time())
    if _chek_tun(hozir):
        return 0
    nomzod = []
    with _MIJOZ_LOCK:
        for uid, m in list(_MIJOZ.items()):
            for b in m['buyurtma']:
                if b.get('chek') != 'kut' or b.get('holat') != 'kutilmoqda' or b.get('chek_esl'):
                    continue
                if not b.get('chek_ts'):
                    b['chek_ts'] = hozir
                    _mijoz_saqlash()
                    _mijoz_sync_belgila('b', uid, b.get('order'))
                elif hozir - int(b['chek_ts']) >= CHEK_ESLATMA_S:
                    nomzod.append((uid, b.get('order')))
    yuborildi = 0
    for uid, order in nomzod:
        with _MIJOZ_LOCK:   # yuborishdan oldin qayta tekshiramiz va band qilamiz (chek kelgan bo'lishi mumkin; ikki marta ketmasin)
            b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
            if not b or b.get('chek') != 'kut' or b.get('holat') != 'kutilmoqda' or b.get('chek_esl'):
                continue
            b['chek_esl'] = 'x'
            _mijoz_saqlash()
            b = dict(b)
        natija = _chek_eslatma_yubor(uid, b, hozir)
        # 'noaniq' — ketgan bo'lishi mumkin: qayta yuborilmaydi (ikki eslatma bo'lmasin); aniq rad etilsa — keyingi tekshiruvda qayta
        qiymat = _kk_vaqt(hozir)[-5:] if natija in ('yuborildi', 'noaniq') else ''
        _chek_belgi(uid, order, chek_esl=qiymat)
        if qiymat:
            yuborildi += 1
    return yuborildi


async def chek_eslatma_loop():
    """BUGUN305: har daqiqada — 1 soat chek kelmagan buyurtmalar uchun adminga eslatma."""
    await asyncio.sleep(120)   # ishga tushganda avval mijoz_sync_loop Sheets'dan yuklab olsin
    while True:
        try:
            n = await blok(_chek_eslatma_ish)
            if n:
                logger.info(f'chek: {n} ta eslatma adminga yuborildi')
            await blok(_chiqar_eslatma_ish)   # 5575
        except Exception as e:
            logger.error(f'chek_eslatma_loop: {type(e).__name__}')
        await asyncio.sleep(CHEK_ESLATMA_ORALIQ_S)


# ══ 5575: chek → Madina ══
# Owner (2026-12-22): «kartaga tushgan pulni chek bilan solishtirsin». Bot Madinaga o'zi yozmaydi — Madina har 30 soniyada /madina dan
# so'raydi (Madina o'chiq bo'lsa keyin oladi; mijoz ham, Owner xabari ham uni kutmaydi). Belgi — `yetkaz` lug'atida (Sheets'da qoladi):
# mch — {t: chek vaqti, f: file_id, k: 'photo'|'document', m: mime, n: nechanchi chek} · chq — {t: «Chiqarib yuborasizmi?» ketgan, e: eslatma}.
MADINA_KUN = 14        # yopilgan buyurtmalar shuncha kun ko'rinadi (taksi / to'lov bog'lash uchun)
CHIQAR_ESLATMA_S = 3600


def _madina_kalit():
    """Kalit bot tokenidan chiqariladi (yangi muhit o'zgaruvchisi kerak emas) — Madina shu qiymatni o'z sirlarida saqlaydi."""
    return hmac.new(BOT_TOKEN.encode(), b'madina-chek', hashlib.sha256).hexdigest()


def _mch_belgi(uid, order, xabar, qoshimcha=False):
    """Chek qabul qilindi — Madina uchun belgi. qoshimcha — keyingi xabar: faqat birinchisida fayl bo'lmagan bo'lsa. Xato chek oqimini to'xtatmaydi."""
    try:
        x = xabar if isinstance(xabar, dict) else {}
        if x.get('photo'):
            f, k, m = x['photo'][-1].get('file_id') or '', 'photo', 'image/jpeg'
        else:
            d = x.get('document') or {}
            f, k, m = d.get('file_id') or '', 'document', str(d.get('mime_type') or '')[:60]
        with _MIJOZ_LOCK:
            b = next((y for y in _mijoz_ol(uid)['buyurtma'] if y.get('order') == order), None)
            eski = ((b or {}).get('yetkaz') or {}).get('mch') or {}
        if not b or (qoshimcha and (not f or eski.get('f'))):
            return
        _qarz_belgi(uid, order, mch={'t': int(time.time()), 'f': f, 'k': k if f else '', 'm': m if f else '',
                                     'n': int(eski.get('n') or 0) + 1})
    except Exception as e:
        logger.error(f'mch_belgi: {type(e).__name__}')


def _madina_buyurtma(b):
    """Buyurtma — Madinaga kerakli maydonlar (telefon, manzil ketmaydi)."""
    usd, som, kurs = _chek_summa(b)
    yet = int(-(-(float(b.get('yetkazish') or 0) * kurs) // 1000)) * 1000 if kurs and b.get('yetkazish') else 0
    c = (b.get('yetkaz') or {}).get('mch') or {}
    return {'order': b.get('order'), 'ts': int(b.get('ts') or 0), 'holat': b.get('holat'), 'holat_ts': int(b.get('holat_ts') or 0),
            'ochiq': _tolov_kut(b), 'naqd': _naqdmi(b), 'ism': b.get('ism') or '', 'nik': b.get('nik') or '',
            'tovar': ', '.join(str(x.get('nom') or '') for x in (b.get('tovar') or []))[:200],
            'usd': usd, 'som': som, 'yetkazish': yet, 'tur': b.get('tur') or (b.get('joy') or {}).get('tur') or '',
            'chek': {'t': c.get('t'), 'n': c.get('n'), 'fayl': bool(c.get('f'))} if c else None}


def _madina_royxat():
    chegara = time.time() - MADINA_KUN * 86400
    with _MIJOZ_LOCK:
        hammasi = [dict(b) for m in _MIJOZ.values() for b in (m or {}).get('buyurtma') or []]
    return [_madina_buyurtma(b) for b in hammasi if b.get('order') and not b.get('sovga') and b.get('holat') != 'bekor' and (
        _tolov_kut(b) or max(float(b.get('ts') or 0), float(b.get('holat_ts') or 0)) >= chegara)]


def _madina_rasm(order):
    """(baytlar, mime) | None — chek fayli Telegram'dan."""
    _, b = _chek_uid_top(order)
    c = ((b or {}).get('yetkaz') or {}).get('mch') or {}
    url = tg_file_url(c['f']) if c.get('f') else ''
    if not url:
        return None
    try:
        r = req.get(url, timeout=30)
        return (r.content, c.get('m') or 'application/octet-stream') if r.ok and r.content else None
    except Exception as e:
        logger.error(f'madina_rasm: {_maxfiy(e)}')
        return None


def _chiqar_soroq(uid, order, eslatma=False):
    """To'landi — Owner'ga YANGI xabar (tahrirlangan xabar bildirishnoma bermaydi) + jo'natish tugmasi. Bir marta; eslatma — yana bir marta."""
    with _MIJOZ_LOCK:
        x = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        chq = dict(((x or {}).get('yetkaz') or {}).get('chq') or {})
        if not x or chq.get('e' if eslatma else 't'):
            return ''
        jonat = x.get('holat') == 'tolandi'
        if eslatma and not jonat:
            return ''
        _qarz_belgi(uid, order, chq=dict(chq, **{'e' if eslatma else 't': int(time.time())}))
        b = dict(x)
    p = {'chat_id': ADMIN_ID, 'text': f"✅ №{order} to'landi." if not eslatma else f"⏰ №{order} hali chiqarilmadi."}
    if jonat:
        if not eslatma:
            p['text'] += ' Tayyormi?' if _ozimmi(b) else ' Chiqarib yuborasizmi?'
        e, nom = _holat_tugma(b, 'yolda')
        p['reply_markup'] = {'inline_keyboard': [[{'text': f'{e} {nom}', 'callback_data': f'bh:yolda:{uid}:{order}'}]]}
    natija, _ = _kk_tg('sendMessage', p, urinish=3)
    if natija not in ('yuborildi', 'noaniq'):
        _qarz_belgi(uid, order, chq=chq or None)
    return natija


def _chiqar_eslatma_ish(hozir=None):
    """To'landi deb belgilangan, 1 soatdan beri chiqarilmagan buyurtma — bitta eslatma (kechasi emas, ertalab)."""
    hozir = int(hozir if hozir is not None else time.time())
    if _chek_tun(hozir):
        return 0
    with _MIJOZ_LOCK:
        nomzod = [(int(u), b.get('order')) for u, m in _MIJOZ.items() for b in m['buyurtma']
                  if b.get('holat') == 'tolandi' and ((b.get('yetkaz') or {}).get('chq') or {}).get('t')
                  and not b['yetkaz']['chq'].get('e') and hozir - int(b['yetkaz']['chq']['t']) >= CHIQAR_ESLATMA_S]
    return sum(1 for u, o in nomzod if _chiqar_soroq(u, o, eslatma=True) in ('yuborildi', 'noaniq'))


async def _madina_tolandi(order):
    """«✅ To'lov keldi» tugmasi bilan bir xil yo'l; keyin Owner'ga yangi xabar. Qayta chaqirilsa ('eski') mijozga takror ketmaydi."""
    uid, b = await blok(_chek_uid_top, order)
    if not b:
        return 'topilmadi'
    kod, b = await blok(_buyurtma_holat_qoy, uid, order, 'tolandi')
    if kod == 'ok':
        await _admin_xb_holat(uid, order, b)
        natija = await blok(_buyurtma_mijozga, uid, b, 'tolandi')
        await _buyurtma_holat_yakun(ADMIN_ID, uid, order, b, kod, natija)
    if kod in ('ok', 'eski'):
        await blok(_chiqar_soroq, uid, order)
    return kod


async def madina_endpoint(request):
    """5575: faqat Madina (X-Madina-Kalit). {amal: 'royxat', v} · {amal: 'rasm', order} → fayl · {amal: 'tolandi', order}."""
    if not hmac.compare_digest(str(request.headers.get('X-Madina-Kalit') or '').encode(), _madina_kalit().encode()):
        return web.json_response({'error': 'kalit'}, status=403)
    try:
        data = await request.json()
        if _mijoz_sync_yoqilgan() and not _MIJOZ_YUKLANDI.is_set():   # bot qayta yongan, buyurtmalar hali yuklanmagan
            return web.json_response({'ok': False, 'error': 'yuklanmoqda'}, status=503)
        amal = data.get('amal')
        if amal == 'royxat':
            r = await blok(_madina_royxat)
            v = hashlib.sha256(json.dumps(r, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
            return web.json_response({'ok': True, 'v': v} if data.get('v') == v else {'ok': True, 'v': v, 'buyurtma': r})
        order = str(data.get('order') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order):
            return web.json_response({'error': 'order'}, status=400)
        if amal == 'rasm':
            f = await blok(_madina_rasm, order)
            return web.Response(body=f[0], headers={'Content-Type': 'application/octet-stream', 'X-Mime': f[1]}) if f \
                else web.json_response({'ok': False}, status=404)
        if amal == 'tolandi':
            kod = await _madina_tolandi(order)
            return web.json_response({'ok': kod in ('ok', 'eski'), 'kod': kod})
        return web.json_response({'error': 'amal'}, status=400)
    except Exception as e:
        logger.error(f'madina_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


# ══ 4651: ochiq qolgan buyurtmalar — haftada 2 marta (4845: dushanba, payshanba) Owner'ga bitta ro'yxat ══
# Owner (2026-11-26): «ko'p buyurtma yuborilgan, lekin "kutilmoqda" da qolgan, Ombor'da sotuv yozilmagan (S3CZVC — bir oy).
# Logda turishi yetmaydi — yopilmaguncha eslatib tursin». 3 kundan eski kutilmoqda / tolandi / yolda buyurtmalar (14+ kun — 🔴, tepada)
# bo'lsa — bitta qisqa xabar «📋 Ochiq buyurtmalar: N ta» + web_app tugma → sayt ?p=buyurtma (4687; ilgari — ko'p qatorli ro'yxat
# va har biriga 📦 / ❌). Yopish endi saytda: /admin_buyurtma amal=ochiq_yop | ochiq_bekor → _ochiq_yop. Mijozga HECH NARSA ketmaydi:
#   ochiq_yop → holat «yopildi» (baho so'ralmaydi) → _buyurtma_holat_yakun dagi oqim: Store sotuvYoz (xaridor, telefon, narx) → Ombor
#        omborBuyurtmaSinx (soni kamayadi) → kanal posti. ochiq_bekor → holat «bekor» (mijoz bekor yo'li kabi: bron bo'shaydi,
#        sinx → Store sotuvBekor → Ombor'ga qaytadi).
# Ombor'dagi xaridorsiz sotuvlar — saytda «🛠 Tuzatishlar» bo'limida (39-tuzatish.js).
# Qo'lda: admin /ochiq — hozir. Yuborilgan kun — OCHIQ_FAYL (Render qayta yonsa shu kun ikkinchi marta ketmasin).
OCHIQ_KUN = 3                  # shundan eski buyurtma ro'yxatga kiradi
OCHIQ_HAFTA = (0, 3)           # 4845: ro'yxat kunlari — dushanba, payshanba (Owner 2026-12-03: «bir haftada ikki marta eslatib tursin»)
OCHIQ_QIZIL_KUN = 14
OCHIQ_SOAT = 10                # Toshkent — shu soatdan keyin
OCHIQ_MAX = 30                 # bitta xabarda tugmali buyurtma
OCHIQ_ORALIQ_S = 600
OCHIQ_HOLAT = ('kutilmoqda', 'tolandi', 'yolda')
OCHIQ_FAYL = os.environ.get('OCHIQ_FAYL', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ochiq_holat.json'))
_OCHIQ_CB_RE = re.compile(r'^bo:(y|b|bh|bq):(\d+):([A-Z0-9]{4,12})$')


def _ochiq_kun(ts):
    """Toshkent kun raqami (1970-01-01 dan)."""
    return int((ts + 5 * 3600) // 86400)


def _ochiq_faol(hozir=None, eng_kam=None):
    """4687: arxivga olinmagan ochiq buyurtmalar — saytdagi «Ochiq» bo'limi bilan bir xil."""
    return [x for x in _ochiq_royxat(hozir, eng_kam) if not x[2].get('arxiv')]


def _ochiq_royxat(hozir=None, eng_kam=None):
    """[(kun, uid, b nusxa)] — eng_kam (sukut OCHIQ_KUN) kundan eski, eng eskisi boshida. Sinov va admin buyurtmalari kirmaydi."""
    hozir = hozir if hozir is not None else time.time()
    r = []
    with _MIJOZ_LOCK:
        for uid, m in list(_MIJOZ.items()):
            if _admin_mi(uid):
                continue
            for b in m['buyurtma']:
                if (b.get('holat') or 'kutilmoqda') not in OCHIQ_HOLAT or b.get('sinov') or not b.get('order'):
                    continue
                kun = int((hozir - float(b.get('ts') or hozir)) // 86400)
                if kun >= (OCHIQ_KUN if eng_kam is None else eng_kam):
                    r.append((kun, uid, dict(b)))
    r.sort(key=lambda x: -x[0])
    return r


def _ochiq_qator(kun, b):
    usd, _, _ = _chek_summa(b)
    ism = str(b.get('ism') or b.get('nik') or '').strip()[:18]
    return ((('🔴 ' if kun >= OCHIQ_QIZIL_KUN else '') + f"№{html_escape(b.get('order', ''))} · {kun} kun · "
             f"{_HOLAT_ADMIN_NOM.get(b.get('holat') or 'kutilmoqda', '')}") + (f' · {usd:g}$' if usd is not None else '')
            + (f' · {html_escape(ism)}' if ism else ''))


def _ochiq_tugma(uid, order):
    return [{'text': f'📦 {order}', 'callback_data': f'bo:y:{uid}:{order}'},
            {'text': '❌ Bekor', 'callback_data': f'bo:b:{uid}:{order}'}]


def _ochiq_matn_klava(royxat, xaridorsiz):
    """(matn, reply_markup | None). royxat — _ochiq_royxat; xaridorsiz — Ombor qatorlari (raqam, nomi, sana, narx, qayerda)."""
    q = [f'📋 <b>Ochiq buyurtmalar — {len(royxat)}</b>']
    q += [_ochiq_qator(kun, b) for kun, _, b in royxat]
    if xaridorsiz:
        q.append(f'\n👤 <b>Xaridor yozilmagan — {len(xaridorsiz)}</b>')
        for x in xaridorsiz[:20]:
            s = str(x.get('sana') or '')
            q.append(f"№{html_escape(str(x.get('raqam') or '—'))} · {html_escape(str(x.get('nomi') or ''))[:40]} · "
                     f"{s[8:10]}.{s[5:7]} · {float(x.get('narx') or 0):g}$ · {html_escape(str(x.get('qayerda') or '—'))}")
        if len(xaridorsiz) > 20:
            q.append(f'+{len(xaridorsiz) - 20}')
    if len(royxat) > OCHIQ_MAX:
        q.append(f'+{len(royxat) - OCHIQ_MAX} — keyingi ro\'yxatda')
    klava = [_ochiq_tugma(uid, b['order']) for _, uid, b in royxat[:OCHIQ_MAX]]
    return '\n'.join(q)[:4000], ({'inline_keyboard': klava} if klava else None)


def _ochiq_xaridorsiz():
    """Ombor'dagi xaridorsiz sotuvlar (Store AS → Ombor). Javob bo'lmasa — [] (ro'yxat baribir ketadi)."""
    j = _kk_sheet('omborXaridorsiz', timeout=40)
    return [x for x in ((j or {}).get('rows') or []) if isinstance(x, dict)] if (j or {}).get('ok') else []


def _ochiq_yubor(chat_id=None, hozir=None):
    """Ro'yxatni yuboradi. Natija — _kk_tg natijasi; bo'sh (hech narsa yo'q) — 'bosh'."""
    # 4687: bitta qisqa xabar — son + Store'dagi ro'yxat (Owner #1214). Son — sahifadagi «Ochiq» bilan bir xil: yoshi qat'i nazar,
    # arxivsiz; o'zi (chat_id'siz) faqat OCHIQ_KUN dan eskisi bo'lsa yuboriladi. Xaridorsiz sotuvlar — sayt «🛠 Tuzatishlar»da.
    soni = len(_ochiq_faol(hozir, 0))
    if not soni or (not chat_id and not _ochiq_faol(hozir)):
        if chat_id:   # /ochiq — javobsiz qolmasin
            send_msg(chat_id, "✅ Ochiq buyurtma yo'q")
        return 'bosh'
    natija, _ = _kk_tg('sendMessage', {
        'chat_id': chat_id or ADMIN_ID, 'text': f'📋 Ochiq buyurtmalar: {soni} ta',
        'reply_markup': {'inline_keyboard': [[{'text': '📋 Ochish', 'web_app': {'url': SAYT_URL + '?p=buyurtma'}}]]}}, urinish=2)
    return natija


def _ochiq_oxirgi():
    try:
        with open(OCHIQ_FAYL, encoding='utf-8') as f:
            return int(json.load(f).get('kun') or 0)
    except Exception:
        return 0


def _ochiq_eslatma_ish(hozir=None):
    """Bir tekshiruv: bugun ro'yxat kuni, 10:00 dan keyin, tun emas, bugun hali yuborilmagan — yuboradi. True — yuborildi."""
    hozir = hozir if hozir is not None else time.time()
    kun = _ochiq_kun(hozir)
    if (kun + 3) % 7 not in OCHIQ_HAFTA or int(_kk_vaqt(hozir)[11:13]) < OCHIQ_SOAT or _chek_tun(hozir) or _ochiq_oxirgi() == kun:
        return False
    natija = _ochiq_yubor(hozir=hozir)
    if natija in ('yuborildi', 'noaniq', 'bosh'):   # noaniq — ketgan bo'lishi mumkin: ikki marta yuborilmasin
        try:
            with open(OCHIQ_FAYL, 'w', encoding='utf-8') as f:
                json.dump({'kun': kun}, f)
        except Exception as e:
            logger.error(f'ochiq saqlash: {type(e).__name__}')
    return natija == 'yuborildi'


def _ochiq_boss_matn():
    """5518: {ok, soni, matn} — oddiy matn (HTML yo'q), Boss navbatiga."""
    royxat, xs = _ochiq_royxat(), _ochiq_xaridorsiz()
    if not royxat and not xs:
        return {'ok': True, 'soni': 0, 'matn': ''}
    matn, _ = _ochiq_matn_klava(royxat, xs)
    return {'ok': True, 'soni': len(royxat) + len(xs), 'matn': _html.unescape(re.sub(r'<[^>]+>', '', matn))}


async def _ochiq_yop(uid, order, holat):
    """Ochiq buyurtmani yopadi / bekor qiladi — mijozga xabar YO'Q (📦 / ❌ tugmalari oqimi). Qaytaradi (kod, b)."""
    if holat == 'yopildi':
        kod, b = await blok(_buyurtma_holat_qoy, uid, order, 'yopildi')
        if kod == 'ok':
            await _buyurtma_holat_yakun(ADMIN_ID, uid, order, b, kod, 'yuborildi')
    else:
        kod, b = await blok(_ochiq_bekor_qoy, uid, order)
    if kod == 'ok':
        asyncio.create_task(_admin_xb_holat(uid, order, b))
    return kod, b


async def _ochiq_boss_yop(order, holat):
    """5518: {ok, natija} — holat 'yopildi' (Store + Ombor sotuvi) | 'bekor'. Mijozga xabar — tugmadagidek."""
    if holat not in ('yopildi', 'bekor') or not re.fullmatch(r'[A-Z0-9]{4,12}', order):
        return {'ok': False, 'xato': 'order / holat'}
    with _MIJOZ_LOCK:
        uid = next((u for u, m in _MIJOZ.items() if any(x.get('order') == order for x in m['buyurtma'])), None)
    if uid is None:
        return {'ok': False, 'xato': 'topilmadi'}
    kod, b = await _ochiq_yop(int(uid), order, holat)
    if kod == 'ok':
        return {'ok': True, 'natija': holat}
    return {'ok': False, 'xato': _HOLAT_ADMIN_NOM.get((b or {}).get('holat'), 'topilmadi')}


async def ochiq_eslatma_loop():
    """4651: har 10 daqiqada tekshiradi — dushanba / payshanba (4845) ochiq buyurtmalar ro'yxati adminga."""
    await asyncio.sleep(180)   # avval mijoz_sync_loop Sheets'dan yuklab olsin
    while True:
        try:
            if await blok(_ochiq_eslatma_ish):
                logger.info('ochiq: ro\'yxat adminga yuborildi')
        except Exception as e:
            logger.error(f'ochiq_eslatma_loop: {type(e).__name__}')
        await asyncio.sleep(OCHIQ_ORALIQ_S)


def _ochiq_bekor_qoy(uid, order):
    """Admin ❌ (tasdiqlangan): holat «bekor» — mijoz bekor yo'li kabi (bron bo'shaydi, sinx). Mijozga xabar YO'Q.
    Qaytaradi (kod, b nusxa): 'ok' · 'yopiq' (yopilgan / bekor) · 'topilmadi'."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return 'topilmadi', None
        if (b.get('holat') or 'kutilmoqda') not in OCHIQ_HOLAT:
            return 'yopiq', dict(b)
        b['holat'] = 'bekor'
        b['bekor_ts'] = b['holat_ts'] = time.time()
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        nusxa = dict(b)
    bosh = False
    for x in (nusxa.get('tovar') or []):
        n = str(x.get('num') or '')
        br = _BRON.get(n)
        if br and br.get('order') == order and br.get('uid') == uid:
            _BRON.pop(n, None)
            bosh = True
    if bosh:
        _bron_saqlash()
    return 'ok', nusxa


def _bb_tugma(uid, order):
    """4868: buyurtma xabaridagi bitta «❌ Buyurtmani bekor qilish» (Owner 2026-12-14: №2020 broni adashib bosildi)."""
    return [{'text': '❌ Buyurtmani bekor qilish', 'callback_data': f'bkb:s:{uid}:{order}'}]


_BB_CB_RE = re.compile(r'^bkb:(s|h|q):(\d+):([A-Z0-9]{4,12})$')


async def bkb_tugma(chat_id, xabar, cq_data):
    """bkb:s — «Rostdan bekor qilinsinmi? [Ha] [Yo'q]» · bkb:h — bekor (_ochiq_bekor_qoy: holat, bron, sinx) · bkb:q — qaytish.
    Faqat bkb: qatori almashadi (boshqa tugmalarga tegmaydi). Mijozga xabar YO'Q (ochiq ro'yxatdagi ❌ kabi)."""
    try:
        m = _BB_CB_RE.match(cq_data)
        if not m:
            return
        amal, uid, order = m.group(1), int(m.group(2)), m.group(3)
        mid, klava = (xabar or {}).get('message_id'), (xabar or {}).get('reply_markup') or {}
        if amal == 'h':
            kod, b = await blok(_ochiq_bekor_qoy, uid, order)
            if kod == 'ok':
                await _admin_xb_holat(uid, order, b)   # xabar «bekor» holatiga qayta chiziladi (tugmalar ham)
                await blok(send_msg, chat_id, html_escape(f'❌ №{order} — bekor qilindi'))
                return
            await blok(send_msg, chat_id, html_escape(f"ℹ️ №{order} — {_HOLAT_ADMIN_NOM.get((b or {}).get('holat'), 'topilmadi')}"))
            yangi = None
        elif amal == 's':
            yangi = [[{'text': 'Rostdan bekor qilinsinmi?', 'callback_data': 'bh:-'}],
                     [{'text': '✅ Ha', 'callback_data': f'bkb:h:{uid}:{order}'}, {'text': "↩ Yo'q", 'callback_data': f'bkb:q:{uid}:{order}'}]]
        else:
            yangi = [_bb_tugma(uid, order)]
        q, qoyildi = [], False
        for row in klava.get('inline_keyboard') or []:
            if any(str(t.get('callback_data', '')).startswith('bkb:') for t in row) or \
                    any(t.get('text') == 'Rostdan bekor qilinsinmi?' for t in row):
                if yangi and not qoyildi:
                    q += yangi
                    qoyildi = True
            else:
                q.append(row)
        if mid:
            await blok(_kk_tg, 'editMessageReplyMarkup', {'chat_id': chat_id, 'message_id': mid,
                                                          'reply_markup': {'inline_keyboard': q}}, urinish=1)
    except Exception as e:
        logger.error(f'bb_tugma: {type(e).__name__}')


def _ochiq_klava_almash(klava, order, yangi):
    """Xabar tugmalarida shu buyurtma qatorini almashtiradi (yangi — None: qator olib tashlanadi)."""
    q = []
    for row in (klava or {}).get('inline_keyboard') or []:
        if any(f':{order}' == str(t.get('callback_data', ''))[-len(order) - 1:] for t in row):
            if yangi:
                q.append(yangi)
        else:
            q.append(row)
    return {'inline_keyboard': q}


async def ochiq_tugma(chat_id, xabar, cq_data):
    """bo:y — 📦 yopildi · bo:b — ❌ tasdiq so'raydi · bo:bh — ❌ ha · bo:bq — ↩ qaytish. Mijozga hech narsa ketmaydi."""
    try:
        m = _OCHIQ_CB_RE.match(cq_data)
        if not m:
            return
        amal, uid, order = m.group(1), int(m.group(2)), m.group(3)
        mid, klava = (xabar or {}).get('message_id'), (xabar or {}).get('reply_markup')
        yangi, matn = None, ''
        if amal == 'b':
            yangi = [{'text': f'❌ {order} — bekor?', 'callback_data': f'bo:bh:{uid}:{order}'},
                     {'text': '↩', 'callback_data': f'bo:bq:{uid}:{order}'}]
        elif amal == 'bq':
            yangi = _ochiq_tugma(uid, order)
        elif amal == 'y':
            kod, b = await blok(_buyurtma_holat_qoy, uid, order, 'yopildi')
            if kod == 'ok':
                asyncio.create_task(_admin_xb_holat(uid, order, b))
                await _buyurtma_holat_yakun(chat_id, uid, order, b, kod, 'yuborildi')   # Store + Ombor sotuvi, kanal posti
                matn = f'✅ №{order} — yopildi'
            else:
                matn = f"ℹ️ №{order} — {_HOLAT_ADMIN_NOM.get((b or {}).get('holat'), 'topilmadi')}"
        else:   # bh
            kod, b = await blok(_ochiq_bekor_qoy, uid, order)
            if kod == 'ok':
                asyncio.create_task(_admin_xb_holat(uid, order, b))
                matn = f'❌ №{order} — bekor'
            else:
                matn = f"ℹ️ №{order} — {_HOLAT_ADMIN_NOM.get((b or {}).get('holat'), 'topilmadi')}"
        if mid:
            await blok(_kk_tg, 'editMessageReplyMarkup', {'chat_id': chat_id, 'message_id': mid,
                                                          'reply_markup': _ochiq_klava_almash(klava, order, yangi)}, urinish=1)
        if matn:
            await blok(send_msg, chat_id, html_escape(matn))
    except Exception as e:
        logger.error(f'ochiq_tugma: {type(e).__name__}')


# ══ 4825: havola ochib / «Sotib olish» bosib chala qolgan — Owner'ga «⏳ Chala qoldi» ══
# Owner (2026-12-01): «ulashilgan link yoki sotib olishni bosganlarni darhol eslab qolsin; qiziqib chala qolgan bo'lsa ogohlantirsin;
# "sotildimi" bossam kontakti bilan sotuvga yozilsin; raqam yashirin bo'lsa — so'rasin; savat — kuzatilsin, xabar shart emas».
# Allaqachon bor (tegilmadi): kirish — Store trackUser (Korishlar 'kirish' + Mijozlar oxirgi_manba), savatga qo'shish — Korishlar 'cart'.
# Bu yerda: sayt /havola_ochildi (elon_ / guruh_ / savat_ havolasi) va /bron_tekshir («Sotib olish» bosildi) → _CHALA[uid].
# 5716: Owner'ga «⏳ Chala qoldi» endi YUBORILMAYDI — «Sotib olish» bosib buyurtma bermaganlar CHALA_BOSS_KUN (3) kunda bir
# Boss navbatiga ro'yxat (/tashco/jasur amal 'chala' ← kompyuterdagi chala_boss.mjs). Savat eslatmasi — mijozga (_savat_*).
# «✅ Sotildi» → bot buyurtmasining sotuv yo'li (sotuvYoz: Sotuvlar + e'lon sold / soni −1 + Xaridorlar + Ombor; order — «Q…», bir
# marta) + kanal posti tahriri (sotuv_kanal_yangila); raqam yo'q — avval savol. Admin — yozilmaydi. Mijozga hech narsa ketmaydi.
# Saqlash: xotira + CHALA_FAYL (BRON_FAYL kabi — Render qayta yonsa yo'qolishi mumkin).
CHALA_S = CHEK_ESLATMA_S
CHALA_QAYTA_S = 24 * 3600     # ogohlantirilgan odam qayta kirsa — 1 kundan keyin yangi davr
CHALA_SAQLA_S = 7 * 24 * 3600   # 5716: Boss ro'yxati (3 kunda bir) uchun — 7 kun saqlanadi
CHALA_BOSS_KUN = float(os.environ.get('CHALA_BOSS_KUN', '3'))   # 5716: Boss ro'yxati — oxirgi necha kun
CHALA_FAYL = os.environ.get('CHALA_FAYL', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'chala_holat.json'))
_CHALA = {}                   # uid → {bosh, ts, ism, nik, param, nums, esl, esl_ts, mid, holat, order, tel}
_CHALA_LOCK = threading.Lock()
_CHALA_PARAM_RE = re.compile(r'^(elon_?(\d{1,6})|guruh_(\d{1,6})|savat_[a-z0-9]{6,12})$')
_CHALA_CB_RE = re.compile(r'^cs:(ok|yoq|bez|bek):(\d+)$')
_CHALA_TEL_KUT = {}           # raqam savoli xabari id → {'uid', 't'}
_CHALA_TEL_KUT_S = 1800


def _chala_saqla():
    try:
        with open(CHALA_FAYL, 'w', encoding='utf-8') as f:
            json.dump(_CHALA, f, ensure_ascii=False)
    except Exception as e:
        logger.error(f'chala saqlash: {type(e).__name__}')


def _chala_yukla():
    try:
        with open(CHALA_FAYL, encoding='utf-8') as f:
            d = json.load(f)
        with _CHALA_LOCK:
            _CHALA.update({str(k): v for k, v in d.items() if str(k).isdigit() and isinstance(v, dict)})
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f'chala yuklash: {type(e).__name__}')


def _chala_yoz(u, param='', nums=None, hozir=None, sotib=False):
    """Havola ochildi / «Sotib olish» bosildi → eslab qolinadi. True — yozildi."""
    uid = str((u or {}).get('id') or '')
    if not uid.isdigit() or _admin_mi(uid):
        return False
    hozir = float(hozir if hozir is not None else time.time())
    param = str(param or '').strip().lower()[:30]
    m = _CHALA_PARAM_RE.match(param)
    if not m:
        param = ''
    raqam = [str(n).strip() for n in (nums or []) if re.fullmatch(r'\d{1,6}', str(n).strip())][:10]
    if m and (m.group(2) or m.group(3)):
        raqam.insert(0, m.group(2) or m.group(3))
    if not param and not raqam:
        return False
    with _CHALA_LOCK:
        x = _CHALA.get(uid)
        if x and x.get('esl') and hozir - float(x.get('esl_ts') or 0) < CHALA_QAYTA_S:
            return False
        if not x or x.get('esl'):
            x = _CHALA[uid] = {'bosh': hozir, 'nums': [], 'param': ''}
        x['ts'] = hozir
        x['ism'] = str(u.get('ism') or '')[:60]
        x['nik'] = re.sub(r'[^\w.]', '', str(u.get('username') or ''))[:40]
        if param:
            x['param'] = param
        if sotib:   # 5716: «Sotib olish» bosgan — Boss ro'yxatiga
            x['sotib'] = 1
        for n in raqam:
            if n not in x['nums']:
                x['nums'].append(n)
        x['nums'] = x['nums'][-10:]
        _chala_saqla()
    return True


def _chala_buyurtma_bormi(uid, bosh):
    with _MIJOZ_LOCK:
        return any(float(b.get('ts') or 0) >= float(bosh) - 60 for b in _mijoz_ol(uid)['buyurtma'])


def _chala_tel(uid):
    with _MIJOZ_LOCK:
        t = _mijoz_ol(uid)['tels']
        return next((t[k] for k in _MIJOZ_TEL_TURLAR if t.get(k)), '')


def _chala_elon(num):
    with _elon_cache_lock:
        return dict(_ELON_CACHE['by_num'].get(str(num)) or {})


def _chala_narx(num, x=None):
    """5713: savat havolasida kelishilgan narx bo'lsa — o'sha, aks holda Store narxi."""
    try:
        return float(((x or {}).get('narxlar') or {})[str(num)])
    except Exception:
        pass
    try:
        return float(str(_chala_elon(num).get('price', '') or '').strip())
    except Exception:
        return None


def _chala_savat(x):
    """5713 (Owner: «⏳ Chala qoldi · savat_…» — foydasiz): savat havolasi kodi → tarkib (nums) va kelishilgan narxlar
    (Apps Script savatOl, API_KEY — bir martalik emas, faqat o'qish). → (nums, {num: narx}) | None (o'qilmadi / eskirgan)."""
    p = str((x or {}).get('param') or '')
    if not p.startswith('savat_'):
        return None
    r = _kk_sheet('savatOl', timeout=20, kod=p[6:])
    if not (r and r.get('ok')):
        return None
    nums = [str(n) for n in (r.get('nums') or []) if re.fullmatch(r'\d{1,6}', str(n))][:10]
    narx = {}
    for n, v in (r.get('narxlar') or {}).items():
        try:
            narx[str(n)] = float((v or {}).get('narx'))
        except Exception:
            pass
    return nums, narx


def _chala_matn(uid, x):
    ism = html_escape(x.get('ism') or str(uid))
    q = [f"⏳ <b>Chala qoldi</b>", f'👤 <a href="tg://user?id={uid}">{ism}</a>' + (f" @{html_escape(x['nik'])}" if x.get('nik') else '')]
    tel = x.get('tel') or _chala_tel(uid)
    if tel:
        q.append(f"📞 {html_escape(_tel_uz(tel) or tel)}")
    jami = 0.0
    for n in x.get('nums') or []:
        e = _chala_elon(n)
        nom = str(e.get('nameUz') or e.get('name') or '').strip()
        narx = _chala_narx(n, x)
        jami = None if jami is None or narx is None else jami + narx
        q.append(f"📦 №{n}" + (f" · {html_escape(nom[:60])}" if nom else '') + (f" · ${narx:g}" if narx is not None else ''))
    if len(x.get('nums') or []) > 1 and jami:   # 5713: savat — jami
        q.append(f"🛒 Jami: ${jami:g}")
    q.append(f"🕒 {_kk_vaqt(float(x.get('bosh') or time.time()))[-5:]}")
    return '\n'.join(q)


def _chala_klava(uid, x):
    q = [[{'text': '✅ Sotildi', 'callback_data': f'cs:ok:{uid}'}] if x.get('nums') else [],
         [{'text': "Yo'q", 'callback_data': f'cs:yoq:{uid}'}]]
    return {'inline_keyboard': [q[0] + q[1], [{'text': '✍️ Yozish', 'url': f'tg://user?id={uid}'}]]}


def _chala_ish(hozir=None):
    """Bir tekshiruv (fon sikli): eskilar va buyurtma berganlar o'chiriladi. 5716: Owner'ga «⏳ Chala qoldi» YUBORILMAYDI.
    Qaytaradi — o'chirilganlar soni."""
    hozir = float(hozir if hozir is not None else time.time())
    with _CHALA_LOCK:
        eski = [u for u, x in _CHALA.items() if hozir - float(x.get('ts') or 0) > CHALA_SAQLA_S]
        for u in eski:
            _CHALA.pop(u, None)
        qolgan = [(u, x, x.get('bosh')) for u, x in _CHALA.items()]
    olindi = [(u, x) for u, x, bosh in qolgan if bosh and _chala_buyurtma_bormi(u, bosh)]
    with _CHALA_LOCK:
        for u, x in olindi:
            if _CHALA.get(u) is x:
                _CHALA.pop(u, None)
        if eski or olindi:
            _chala_saqla()
    return len(eski) + len(olindi)


def _chala_boss_matn(kun=None, hozir=None):
    """5716: {ok, soni, matn} — oxirgi `kun` kunda «Sotib olish» bosib buyurtma bermaganlar (oddiy matn, Boss navbatiga)."""
    hozir = float(hozir if hozir is not None else time.time())
    try:
        kun = float(kun) if kun else CHALA_BOSS_KUN
    except (TypeError, ValueError):
        kun = CHALA_BOSS_KUN
    _chala_ish(hozir)
    with _CHALA_LOCK:
        royxat = sorted(((u, dict(x)) for u, x in _CHALA.items()
                         if x.get('sotib') and hozir - float(x.get('ts') or 0) <= kun * 86400),
                        key=lambda t: float(t[1].get('ts') or 0))
    if not royxat:
        return {'ok': True, 'soni': 0, 'matn': ''}
    q = [f"🛒 «Sotib olish» bosib, buyurtma bermaganlar — {len(royxat)} ta (oxirgi {kun:g} kun)"]
    for u, x in royxat:
        q.append('')
        q.append(f"👤 {x.get('ism') or u}" + (f" @{x['nik']}" if x.get('nik') else '') + f" · tg://user?id={u}")
        tel = x.get('tel') or _chala_tel(u)
        if tel:
            q.append(f"📞 {_tel_uz(tel) or tel}")
        for n in x.get('nums') or []:
            e = _chala_elon(n)
            nom = str(e.get('nameUz') or e.get('name') or '').strip()
            narx = _chala_narx(n, x)
            q.append(f"📦 №{n}" + (f" · {nom[:60]}" if nom else '') + (f" · ${narx:g}" if narx is not None else ''))
        q.append(f"🕒 {_kk_vaqt(float(x.get('ts') or hozir))[5:]}")
    return {'ok': True, 'soni': len(royxat), 'matn': '\n'.join(q)}


async def chala_loop():
    await asyncio.sleep(150)   # avval mijoz_sync_loop buyurtmalarni yuklab olsin
    while True:
        try:
            await blok(_chala_ish)   # 5716: faqat tozalash — Owner'ga xabar yo'q
        except Exception as e:
            logger.error(f'chala_loop: {type(e).__name__}')
        await asyncio.sleep(CHEK_ESLATMA_ORALIQ_S)


# ══ 5716: tashlab ketilgan savat — eslatma MIJOZGA (Store boti), Owner'ga emas ══
# Sayt savat o'zgarganda (va ochilganda) /savat_holat ga raqamlarni yuboradi → _SAVAT[uid]. Oxirgi o'zgarishdan
# SAVAT_ESLATMA_S (1 soat, 1 kun, 3 kun) o'tsa — bitta eslatma (rasm, nom, narx, «Savatga qaytish»), hammasi ketgach — to'xtaydi.
# To'xtaydi: buyurtma berdi / savat bo'shadi / botni bloklagan yoki /start bosmagan (Telegram 403) / hamma tovar sotildi.
# Sotilgan tovar eslatmaga qo'shilmaydi. Tunda (SAVAT_TUN, Toshkent 22:00–09:00) yuborilmaydi. Admin — yozilmaydi.
# Saqlash: xotira + SAVAT_FAYL (CHALA_FAYL kabi — Render qayta yonsa yo'qolishi mumkin).
SAVAT_ESLATMA_S = [int(x) for x in os.environ.get('SAVAT_ESLATMA_S', '3600,86400,259200').split(',')
                   if x.strip().isdigit() and int(x) > 0]   # '0' yoki bo'sh — o'chiq (unda eski 3184 ishlaydi)
SAVAT_TUN = tuple(int(x) for x in os.environ.get('SAVAT_TUN', '22,9').split(','))[:2]
SAVAT_QAYTA_S = 7 * 24 * 3600   # oxirgi eslatmadan 7 kun o'tib savat o'zgarsa — yangi davr (yana 1–3 eslatma)
SAVAT_XATO_MAX = 3              # Telegram aniq rad etdi ('xato') — shuncha urinishdan keyin to'xtaydi
SAVAT_FAYL = os.environ.get('SAVAT_FAYL', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'savat_holat.json'))
_SAVAT = {}                     # uid → {nums, ts, n, esl_ts, til, blok, xato}
_SAVAT_LOCK = threading.Lock()


def _savat_saqla():
    try:
        with open(SAVAT_FAYL, 'w', encoding='utf-8') as f:
            json.dump(_SAVAT, f, ensure_ascii=False)
    except Exception as e:
        logger.error(f'savat saqlash: {type(e).__name__}')


def _savat_yukla():
    try:
        with open(SAVAT_FAYL, encoding='utf-8') as f:
            d = json.load(f)
        with _SAVAT_LOCK:
            _SAVAT.update({str(k): v for k, v in d.items() if str(k).isdigit() and isinstance(v, dict)})
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f'savat yuklash: {type(e).__name__}')


def _savat_tun(ts):
    """Toshkent vaqti bilan SAVAT_TUN[0]:00 – SAVAT_TUN[1]:00 (sukut 22–09) — eslatma ketmaydi."""
    soat = int(_kk_vaqt(ts)[11:13])
    return soat >= SAVAT_TUN[0] or soat < SAVAT_TUN[1]


def _savat_yoz(u, nums, til='uz', hozir=None):
    """Sayt savati → eslab qolinadi. Qaytaradi: 'yozildi' | 'bir_xil' | 'tozalandi' | 'admin' | 'yoq'."""
    uid = str((u or {}).get('id') or '')
    if not uid.isdigit():
        return 'yoq'
    if _admin_mi(uid):
        return 'admin'
    hozir = float(hozir if hozir is not None else time.time())
    raqam = []
    for n in nums or []:
        n = str(n).strip()
        if re.fullmatch(r'\d{1,6}', n) and n not in raqam:
            raqam.append(n)
    raqam = raqam[:10]
    til = 'ru' if str(til or '').lower().startswith('ru') else 'uz'
    with _SAVAT_LOCK:
        x = _SAVAT.get(uid)
        if not raqam:   # savat bo'shadi — eslatma to'xtaydi
            if x is None:
                return 'bir_xil'
            _SAVAT.pop(uid, None)
            _savat_saqla()
            return 'tozalandi'
        if x is not None and sorted(x.get('nums') or []) == sorted(raqam):
            x['til'] = til   # sayt ochilganda qayta yuboradi — vaqt yangilanmaydi
            return 'bir_xil'
        if x is None or hozir - float(x.get('esl_ts') or x.get('ts') or 0) > SAVAT_QAYTA_S:
            x = _SAVAT[uid] = {'n': 0, 'esl_ts': 0}
        x.update(nums=raqam, ts=hozir, til=til, ism=str(u.get('ism') or '')[:60])
        _savat_saqla()
    return 'yozildi'


def _savat_tovarlar(nums):
    """Sotuvdagi tovarlar: [(num, e'lon)] — sotilgan / o'chirilgan / kutilayotgani tashlanadi."""
    q = []
    for n in nums:
        e = _chala_elon(n)
        if e and elon_status(e) == 'active' and tugadi_matni(e) is None:
            q.append((n, e))
    return q


def _savat_matn(tovarlar, til):
    ru = til == 'ru'
    n, e = tovarlar[0]
    nom = str((e.get('name') if ru else '') or e.get('nameUz') or e.get('name') or '').strip()
    narx = str(e.get('price', '') or '').replace('.0', '')
    q = ['🛒 <b>' + ('В вашей корзине остался товар' if ru else 'Savatingizda tovar qoldi') + '</b>',
         f"📦 {html_escape(nom[:80]) or '№' + n}" + (f" — ${html_escape(narx)}" if narx else '')]
    if len(tovarlar) > 1:
        q.append(f"+ {len(tovarlar) - 1} " + ('товар' if ru else 'ta tovar'))
    klava = {'inline_keyboard': [[{'text': '🛒 ' + ('Вернуться в корзину' if ru else 'Savatga qaytish'),
                                   'web_app': {'url': SAYT_URL + '?p=cart'}}]]}   # 3184 dagi kabi — Mini App ichida savat
    return '\n'.join(q), klava


def _savat_rasm(e):
    try:
        j = rasm_joylari(e)
        return [belgili(j[0][0], j[0][1])] if j else []
    except Exception:
        return []


def _savat_oraliq(n):
    """Ikki eslatma orasidagi eng kam vaqt (tunda kechikkan 1-eslatmadan keyin 2-si darrov ketmasin)."""
    if n <= 0:
        return 600
    return max(600, min(12 * 3600, (SAVAT_ESLATMA_S[n] - SAVAT_ESLATMA_S[n - 1]) // 2))


def _savat_ish(hozir=None):
    """Bir tekshiruv (fon sikli). Qaytaradi — yuborilgan eslatmalar soni."""
    hozir = float(hozir if hozir is not None else time.time())
    if _savat_tun(hozir) or not SAVAT_ESLATMA_S:
        return 0
    with _elon_cache_lock:
        if not _ELON_CACHE.get('by_num'):
            return 0   # e'lonlar hali yuklanmagan — sotilganini bilmaymiz
    with _SAVAT_LOCK:
        nomzod = [(u, x) for u, x in _SAVAT.items()
                  if not x.get('blok') and int(x.get('n') or 0) < len(SAVAT_ESLATMA_S)
                  and hozir - float(x.get('ts') or 0) >= SAVAT_ESLATMA_S[int(x.get('n') or 0)]
                  and hozir - float(x.get('esl_ts') or 0) >= _savat_oraliq(int(x.get('n') or 0))]
    yuborildi = 0
    for uid, x in nomzod:
        with _SAVAT_LOCK:
            if _SAVAT.get(uid) is not x:
                continue
            nums, ts, til, n = list(x.get('nums') or []), float(x.get('ts') or 0), x.get('til') or 'uz', int(x.get('n') or 0)
        if _chala_buyurtma_bormi(uid, ts):   # buyurtma berdi — eslatma kerak emas
            with _SAVAT_LOCK:
                if _SAVAT.get(uid) is x:
                    _SAVAT.pop(uid, None)
                    _savat_saqla()
            continue
        tovarlar = _savat_tovarlar(nums)
        if not tovarlar:   # hammasi sotildi — to'xtaydi
            with _SAVAT_LOCK:
                if _SAVAT.get(uid) is x:
                    x['blok'] = 'sotildi'
                    _savat_saqla()
            continue
        matn, klava = _savat_matn(tovarlar, til)
        natija = _kk_shaxsiy(int(uid), matn, klava, rasm=_savat_rasm(tovarlar[0][1]))
        with _SAVAT_LOCK:
            x['esl_ts'] = hozir
            if natija in ('yuborildi', 'noaniq'):   # 'noaniq' — ketgan bo'lishi mumkin: qayta yuborilmaydi
                x['n'] = n + 1
                yuborildi += 1
            elif natija == 'bloklagan':
                x['blok'] = 'bloklagan'
            else:
                x['xato'] = int(x.get('xato') or 0) + 1
                if x['xato'] >= SAVAT_XATO_MAX:
                    x['blok'] = 'xato'
            _savat_saqla()
    return yuborildi


async def savat_loop():
    if not SAVAT_ESLATMA_S:
        return
    await asyncio.sleep(160)   # avval e'lonlar va buyurtmalar yuklansin
    while True:
        try:
            n = await blok(_savat_ish)
            if n:
                logger.info(f'savat: {n} ta eslatma mijozga')
        except Exception as e:
            logger.error(f'savat_loop: {type(e).__name__}')
        await asyncio.sleep(CHEK_ESLATMA_ORALIQ_S)


async def savat_holat_endpoint(request):
    """5716: sayt savati — POST {initData | vebTok, nums: [..≤10], til}. Bo'sh ro'yxat — eslatma to'xtaydi."""
    try:
        data = await request.json()
        u = sorov_user(data)
        if not u:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        nums = data.get('nums') or []
        if not isinstance(nums, list) or len(nums) > 50:
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        return web.json_response({'ok': True, 'holat': await blok(_savat_yoz, u, nums, data.get('til'))})
    except Exception as e:
        logger.error(f'savat_holat_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


def _chala_order():
    return 'Q' + base64.b32encode(os.urandom(5)).decode()[:7]


def _chala_tugma_holat(chat_id, mid, matn):
    """Xabar tugmalari → bitta holat tugmasi (bosilsa «bajarilgan» toast — bh:-) + «✍️ Yozish»."""
    if not mid:
        return
    _kk_tg('editMessageReplyMarkup', {'chat_id': chat_id, 'message_id': mid, 'reply_markup': {'inline_keyboard': [
        [{'text': matn, 'callback_data': 'bh:-'}]]}}, urinish=1)


def _chala_sotuv(chat_id, uid, tel):
    """«✅ Sotildi» → sotuvYoz (bot buyurtmasi yo'li; order bo'yicha bir marta — qayta bosish xavfsiz). → 'ok' | 'takror' | 'xato'."""
    uid = str(uid)
    with _CHALA_LOCK:
        x = _CHALA.get(uid)
        if not x or not x.get('nums'):
            return 'xato'
        if x.get('holat') == 'sotildi':
            return 'takror'
        x['order'] = x.get('order') or _chala_order()
        x['tel'] = _tel_uz(tel) or str(tel or '')
        _chala_saqla()
        nusxa = dict(x)
    tovar = [{'num': n, 'soni': 1, 'narx': _chala_narx(n, nusxa), 'chegirma': 0} for n in nusxa['nums']]
    data = json.dumps({'order': nusxa['order'], 'user_id': uid, 'nik': nusxa.get('nik') or '', 'tel': nusxa['tel'],
                       'tovar': tovar}, ensure_ascii=False)
    r = _kk_sheet('sotuvYoz', timeout=40, data=data)
    if not (r and r.get('ok')):   # javob kechikkan bo'lishi mumkin — 2-urinish takror yozmaydi (order + num)
        time.sleep(3)
        r = _kk_sheet('sotuvYoz', timeout=60, data=data)
    if not (r and r.get('ok')):
        _kk_tg('sendMessage', {'chat_id': chat_id, 'text': f"⚠️ Store'ga yozilmadi — «✅ Sotildi» ni qayta bosing",
                               **({'reply_parameters': {'message_id': nusxa['mid'], 'allow_sending_without_reply': True}}
                                  if nusxa.get('mid') else {})}, urinish=2)
        return 'xato'
    with _CHALA_LOCK:
        x['holat'] = 'sotildi'
        _chala_saqla()
    _fonda(sotuv_kanal_yangila, nusxa['nums'])
    _chala_tugma_holat(chat_id, nusxa.get('mid'), '✅ Sotildi · ' + ', '.join('№' + n for n in nusxa['nums']))
    return 'ok'


def _chala_tugma_ish(chat_id, message_id, cq_data):
    """cs:ok|yoq|bez|bek:<uid>. → natija kodi (sinov uchun)."""
    m = _CHALA_CB_RE.match(cq_data or '')
    if not m:
        return 'yoq_tugma'
    amal, uid = m.group(1), m.group(2)
    with _CHALA_LOCK:
        x = _CHALA.get(uid)
        x = dict(x) if x else None
    if amal in ('bez', 'bek'):   # raqam savoli tagidagi tugmalar
        _CHALA_TEL_KUT.pop(message_id, None)
        _chala_tugma_holat(chat_id, message_id, '📵 Raqamsiz' if amal == 'bez' else '↩️ Bekor')
        return _chala_sotuv(chat_id, uid, '') if amal == 'bez' else 'bekor'
    if not x or x.get('holat'):
        _chala_tugma_holat(chat_id, message_id, '✅ Sotildi' if x and x.get('holat') == 'sotildi' else "✖️ Yo'q")
        return 'eski'
    if amal == 'yoq':
        with _CHALA_LOCK:
            if uid in _CHALA:
                _CHALA[uid]['holat'] = 'yoq'
                _chala_saqla()
        _chala_tugma_holat(chat_id, message_id, "✖️ Yo'q")
        return 'yoq'
    tel = x.get('tel') or _chala_tel(uid)
    if tel:
        return _chala_sotuv(chat_id, uid, tel)
    natija, j = _kk_tg('sendMessage', {
        'chat_id': chat_id, 'text': "📞 Raqam yo'q — raqamni yozasizmi yoki raqamsiz kiritaymi?",
        'reply_parameters': {'message_id': message_id, 'allow_sending_without_reply': True},
        'reply_markup': {'inline_keyboard': [[{'text': '📵 Raqamsiz kiritish', 'callback_data': f'cs:bez:{uid}'},
                                              {'text': '↩️ Bekor', 'callback_data': f'cs:bek:{uid}'}]]}}, urinish=2)
    sid = ((j or {}).get('result') or {}).get('message_id')
    if natija != 'yuborildi' or not sid:
        return 'xato'
    hozir = time.time()
    for k, v in list(_CHALA_TEL_KUT.items()):
        if hozir - v['t'] > _CHALA_TEL_KUT_S:
            _CHALA_TEL_KUT.pop(k, None)
    _CHALA_TEL_KUT[sid] = {'uid': uid, 't': hozir}
    return 'savol'


def _chala_tel_javobmi(message, text):
    """Admin xabari raqam savoliga javobmi: savolga reply, yoki reply'siz — yagona ochiq savol va matn raqam. → (savol id, k) | None."""
    if not text or text.startswith('/'):
        return None
    hozir = time.time()
    r = message.get('reply_to_message')
    if r:
        sid = r.get('message_id')
        k = _CHALA_TEL_KUT.get(sid)
        if not k and _bot_xabarimi(r):   # bot qayta yongan — savol tugmasidan
            m = next((_CHALA_CB_RE.match(str(t.get('callback_data') or '')) for q in
                      ((r.get('reply_markup') or {}).get('inline_keyboard') or []) for t in q or []
                      if _CHALA_CB_RE.match(str(t.get('callback_data') or '')) and str(t.get('callback_data')).startswith('cs:bez:')), None)
            k = {'uid': m.group(2), 't': hozir} if m else None
        return (sid, k) if k else None
    ochiq = [(s, k) for s, k in _CHALA_TEL_KUT.items() if hozir - k['t'] <= _CHALA_TEL_KUT_S]
    return ochiq[0] if len(ochiq) == 1 and _tel_uz(text) else None


def _chala_tel_qabul(chat_id, sid, k, text):
    tel = _tel_uz(text)
    if not tel:
        _kk_tg('sendMessage', {'chat_id': chat_id, 'text': "❌ Raqam noto'g'ri",
                               'reply_parameters': {'message_id': sid, 'allow_sending_without_reply': True}}, urinish=1)
        return 'notogri'
    _CHALA_TEL_KUT.pop(sid, None)
    _chala_tugma_holat(chat_id, sid, '📞 ' + tel)
    return _chala_sotuv(chat_id, k['uid'], tel)


async def havola_ochildi_endpoint(request):
    """4825: sayt — elon_ / guruh_ / savat_ havolasi bilan ochildi (savat — raqamlari kelgach yana). Javob darhol; yozish — fonda."""
    try:
        data = await request.json()
        u = _init_data_user(data.get('initData', ''))
        if not u:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        xom = data.get('nums') or []
        if not isinstance(xom, list) or len(xom) > 10:
            return web.json_response({'error': 'nums'}, status=400)
        asyncio.get_event_loop().run_in_executor(None, _chala_yoz, u, str(data.get('param') or ''), xom)
        return web.json_response({'ok': True})
    except Exception as e:
        logger.error(f'havola_ochildi: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


# ══ BUGUN295: buyurtma yo'qolmasin ══
# 2026-10-19 20:2x: mijoz to'lab chek yubordi, adminga xabar kelmadi. Sabab: №261 19:21 da Store'da (skript bilan) «waited → active»
# qilingan, bot xotirasida esa «waited» qolgan — bot buyurtmani «yopiq» deb 502 bilan rad etgan va HECH QAYERGA yozmagan.
# Endi: (1) sayt buyurtmani AVVAL Store'ga yozadi (Apps Script buyurtmaZaxira), keyin botga; (2) bot yopiq / topilmagan tovarni
# Store'dan qayta o'qiydi va baribir rad etmaydi (⚠️ bilan); (3) bot avval yozuvni saqlaydi (admin_xabar = 'kutilmoqda'), keyin
# adminga 3 urinish bilan yuboradi; (4) fon sikli (buyurtma_xabar_loop) xabari chiqmaganlarni — bot qayta ishga tushgan bo'lsa
# ham (Sheets'dan) — qayta yuboradi.
_BUYURTMA_YOPIQ = ('deleted', 'waited', 'sold')
_BUYURTMA_OGOH = {'yopiq': "Store'da yopiq (sotilgan / chala / o'chirilgan) — mijoz to'lagan bo'lishi mumkin, tekshiring",
                  'topilmadi': "Store'da topilmadi — tekshiring"}
_BUYURTMA_TEL_YOQ = "— (saqlangan raqam botda topilmadi — «Mijozga yozish» orqali so'rang)"
_BUYURTMA_JARAYON = set()     # (uid, order) — xabari hozir yuborilayotgan (sayt qayta urinsa / fon sikli — ikki marta emas)
_BUYURTMA_QAYTA = "♻️ <b>Qayta yuborildi</b> — birinchi xabar adminga yetmagan edi (sayt zaxirasidan / bot qayta ishga tushgan).\n\n"


def _buyurtma_elon(n):
    """(elon, models, ogoh). Xotirada yo'q yoki yopiq bo'lsa — Store'dan YANGIDAN o'qiladi (xotira eskirgan bo'lishi mumkin).
    ogoh: '' · 'yopiq' (Store'da ham yopiq) · 'topilmadi' (elon — {'num': n} o'rinbosar, narx '—')."""
    elon, models = elon_cache_get(n)
    if not elon or elon_status(elon) in _BUYURTMA_YOPIQ:
        yangi, md = fetch_elon_by_num(n)
        if yangi:
            elon_cache_put(dict(yangi))
            elon, models = yangi, (models or md or {})
    if not elon:
        return {'num': str(n)}, models or {}, 'topilmadi'
    return elon, models or {}, ('yopiq' if elon_status(elon) in _BUYURTMA_YOPIQ else '')


def _buyurtma_tayyorla(uid, num, order, ism, tel, joy, kurs, qolgan_nums=(), sonlar=None, ranglar=None, kel=None, kel_ogoh=False,
                       tel_ogoh=False):
    """Fon oqimida. Adminga xabar: {'matn', 'bron'} (bron — tugmalar va bron uchun raqamlar). Hech qachon rad etmaydi."""
    elon, models, o = _buyurtma_elon(num)
    model = models.get(str(elon.get('specId', '') or ''), {})
    ogoh = [(str(num), o)] if o else []
    qolgan, bron = [], [str(num)]
    for n in qolgan_nums:
        e, ms, o = _buyurtma_elon(n)
        if o:
            ogoh.append((str(n), o))
        if o == 'topilmadi':   # Store'da umuman yo'q — ro'yxatga ham, bronga ham kirmaydi (faqat ⚠️ qatori)
            continue
        qolgan.append((e, ms.get(str(e.get('specId', '') or ''), {})))
        bron.append(str(n))
    matn = _buyurtma_matn(uid, elon, model, order, ism, tel, joy, kurs, qolgan, sonlar, ranglar, kel, kel_ogoh, ogoh, tel_ogoh)
    t = {'matn': matn, 'bron': bron, 'b': {'tur': joy.get('tur') or '', 'tolov': joy.get('tolov') or '', 'joy': dict(joy), 'tel': tel}}   # 3420, 4895: tugmalar uchun
    sovga, tasdiq = _sovga_holat([elon] + [e for e, _ in qolgan], sonlar, ranglar, kel, ogoh)
    if sovga:   # 3295: yozuvga _buyurtma_sovga_qoy o'tkazadi
        t['b']['sovga'] = True   # 3641: tugmalar — sovg'a (to'lov tugmasi yo'q)
        t.update(sovga=True, holat='tolandi' if tasdiq else 'kutilmoqda',
                 tovar=_mijoz_tovarlar(num, qolgan_nums, sonlar, ranglar, kel))
    return t


def _buyurtma_sovga_qoy(uid, order, tayyor):
    """3295: server hisobida butun buyurtma sovg'a → yozuvga belgi, server tovari va jami 0 (sayt zaxirasidan kelgan yozuvda — mijoz
    yuborgan jami edi); tasdiq bo'lsa holat «to'landi». Takror chaqirish xavfsiz. Xabar yuborilishidan OLDIN — tugmalar shu holatda."""
    if not (tayyor or {}).get('sovga'):
        return
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b or b.get('sovga') or b.get('holat') != 'kutilmoqda':
            return
        b.update(sovga=True, jami=0, tovar=tayyor.get('tovar') or b.get('tovar'))
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
    if tayyor.get('holat') == 'tolandi':
        _buyurtma_holat_qoy(uid, order, 'tolandi')


# 3749: 'yetmadi' — Telegram xabarni ANIQ rad etdi (adminga ketmagani aniq). 'kutilmoqda' dan farqi: bot qayta yonsa ham (xotira
# Sheets'dan) fon sikli uni yoshi / holatidan qat'i nazar qayta yuboradi — 'kutilmoqda' esa noaniq (yetgan, belgi yangilanmagan
# bo'lishi mumkin, 3641), u uchun eski shartlar qoladi. NEGA: №S792WH (sovg'a, holat 'tolandi') qayta yonishdan keyin «admin
# ko'rgan» deb jim qoldi.
_BUYURTMA_KUTADI = ('kutilmoqda', 'yetmadi')


def _buyurtma_xabar_belgila(uid, order, qiymat):
    """Yozuvda admin_xabar = qiymat ('kutilmoqda' | 'yetmadi' | 'HH:MM' yuborilgan vaqt) → fayl + Sheets navbati."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return
        b['admin_xabar'] = qiymat
        if qiymat not in _BUYURTMA_KUTADI:
            b.pop('_xabar', None)
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)


def _buyurtma_xabar_yubor(uid, order, tayyor, kutish=(0, 2, 5)):
    """Adminga buyurtma xabari — 3 urinish. HTML rad etilsa (400) — oddiy matn bilan. Yuborilsa — admin_xabar = vaqt. True/False."""
    klava = _buyurtma_klava(uid, order, tayyor.get('holat') or 'kutilmoqda', tayyor.get('bron') or [], tayyor.get('b'))
    matn = tayyor['matn']
    natija = ''
    for k in kutish:
        if k:
            time.sleep(k)
        natija, j = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': klava,
                                           'link_preview_options': {'is_disabled': True}}, timeout=15, urinish=2)
        if natija == 'xato':   # HTML buzuq bo'lsa ham xabar yetsin
            oddiy = _html.unescape(re.sub(r'<[^>]+>', '', matn))
            klava = {'inline_keyboard': [r for r in klava['inline_keyboard'] if not any('copy_text' in t for t in r)]}   # 3633: zaxira
            natija, j = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': oddiy, 'reply_markup': klava}, timeout=15, urinish=2)
        if natija == 'yuborildi':
            _buyurtma_xabar_belgila(uid, order, _kk_vaqt(time.time())[-5:])
            r = (j or {}).get('result') or {}   # 3302: chekda bosilsa — shu xabar ham yangilansin
            _admin_xb_yoz(uid, order, r.get('message_id'), False, r.get('text'), r.get('entities'))
            return True
    logger.error(f'buyurtma xabari: №{order} adminga yetmadi — fon sikli qayta yuboradi')
    if natija == 'xato':   # 3749: Telegram aniq rad etdi — ketmagani aniq, qayta yonishdan keyin ham qayta yuboriladi
        _buyurtma_xabar_belgila(uid, order, 'yetmadi')
    return False


def _admin_sinov_xabar(matn, kutish=(0, 2, 5)):
    """3490: admin sinov xaridi — adminga oddiy xabar (tugmasiz: yozuv yo'q, bosadigan narsa yo'q). 3 urinish. True/False."""
    for k in kutish:
        if k:
            time.sleep(k)
        natija, _ = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML',
                                           'link_preview_options': {'is_disabled': True}}, timeout=15, urinish=2)
        if natija == 'xato':
            natija, _ = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': _html.unescape(re.sub(r'<[^>]+>', '', matn))},
                               timeout=15, urinish=2)
        if natija == 'yuborildi':
            return True
    logger.error('admin sinov xabari yetmadi')
    return False


def _buyurtma_tayyor_yozuvdan(uid, b):
    """Xabar matni saqlanmagan (bot qayta ishga tushgan / faqat sayt zaxirasi) — yozuvning o'zidan yasaladi."""
    joy = dict(b.get('joy') or {})
    joy['tur'] = b.get('tur') or joy.get('tur') or ''
    if _naqdmi(b):   # 3420
        joy['tolov'] = 'naqd'
    tovar = [x for x in (b.get('tovar') or []) if x.get('num')]
    nums = [str(x['num']) for x in tovar]
    if not nums:
        return None
    sonlar = {}
    for x in tovar:
        try:
            sonlar[str(x['num'])] = max(1, min(99, int(x.get('soni') or 1)))
        except Exception:
            pass
    # 3500: sayt zaxirasidagi ranglar — {num: [{r, n}]} bo'lishi kerak; ro'yxat / matn kelsa ilgari .items() xatosi bilan
    # butun yozuv yiqilardi (adminga xabar ketmasdi). Endi faqat to'g'ri qismi olinadi (endpoint chegaralari bilan)
    ranglar = {}
    rg = joy.get('ranglar')
    for k, v in (list(rg.items())[:10] if isinstance(rg, dict) else []):
        if not isinstance(v, list):
            continue
        qator = []
        for r in v[:10]:
            try:
                nom = re.sub(r'[\x00-\x1f\x7f\s]+', ' ', str(r.get('r') or '')).strip()
                n = int(r.get('n'))
            except Exception:
                continue
            if 1 <= len(nom) <= 40 and 1 <= n <= 99:
                qator.append((nom, n))
        if qator:
            ranglar[str(k)] = qator
    num, qolgan = nums[0], nums[1:]
    kel, kel_ogoh = ({}, False)
    if joy.get('savat'):
        kel, kel_ogoh = _savat_kel_narxlar([str(k) for k in joy['savat']][:3])
        num, qolgan, sonlar, ranglar = _havola_tenglash(num, qolgan, sonlar, ranglar, kel)
    if joy.get('vaucher'):   # 3637: sayt zaxirasidan / qayta yasash — vaucher ham (Apps Script shu buyurtmaga bir marta yozadi)
        kel = _vkod_qoy(uid, b.get('order'), joy, num, qolgan, sonlar, ranglar, kel)
    try:
        kurs = int(float(joy.get('kurs') or 0))
    except Exception:
        kurs = 0
    tel = b.get('tel') or ''
    if not tel and joy.get('tel_id') in _MIJOZ_TEL_TURLAR:
        tel = (_mijoz_ol(uid).get('tels') or {}).get(joy['tel_id'], '')
    if kel:   # 3301: sayt zaxirasidan kelgan yozuv — tarkib ham havoladagicha · 3499: havola narxi (kelishilgan) ham — jami serverdan
        _mijoz_buyurtma_yoz(uid, b.get('order'), num, qolgan, b.get('ism') or '', tel, joy, sonlar=sonlar, ranglar=ranglar, kel=kel)
    t = _buyurtma_tayyorla(uid, num, b.get('order'), b.get('ism') or '—', tel, joy, kurs if 1000 <= kurs <= 100000 else 0,
                           qolgan, sonlar, ranglar, kel, kel_ogoh, tel_ogoh=not tel)
    return t


def _zaxira_jami(tovar):
    """3499: sayt zaxirasidagi buyurtma jami $ — tovar narxi (Apps Script e'londan oladi) × soni. Saytdan kelgan 'jami' (mijoz
    yuborgan usd) ishlatilmaydi: ilgari mijoz 1$ yozsa «💳 To'lash» havolasi 13 000 so'm chiqardi. Narx noma'lum bo'lsa — None."""
    try:
        s = 0.0
        for x in tovar or []:
            n, k = float(x.get('narx')), int(x.get('soni') or 1)
            if not (0 <= n <= 1e6) or not (1 <= k <= 99):
                return None
            s += n * k
        return round(s, 2) if tovar else None
    except Exception:
        return None


def _buyurtma_zaxira_birlash(j):
    """Apps Script zaxiraOl → xotirada yo'q buyurtmalar qo'shiladi (sayt yozgan, bot olmagan). Qaytaradi — qo'shilganlar soni."""
    yangi = 0
    with _MIJOZ_LOCK:
        for z in (j.get('buyurtma') or []):
            uid, order = str(z.get('user_id') or ''), str(z.get('order') or '').upper()
            if not uid.isdigit() or not re.fullmatch(r'[A-Z0-9]{4,12}', order) or _admin_mi(uid):   # 3490: admin — olinmaydi
                continue
            m = _mijoz_ochiq(uid)
            if any(x.get('order') == order for x in m['buyurtma']):
                continue
            if any(k != uid and any(x.get('order') == order for x in (mm or {}).get('buyurtma') or [])
                   for k, mm in _MIJOZ.items()):   # 3499: raqam boshqa mijozda — olinmaydi (chek kaliti raqamdan)
                continue
            jy = {}
            _buyurtma_joy_ol(z, jy)   # 3641: joy ichidagi _sovga / _vch — alohida
            joy = jy.get('joy') or {}
            tel = z.get('tel') or ''
            if not tel and joy.get('tel_id') in _MIJOZ_TEL_TURLAR:
                tel = m['tels'].get(joy['tel_id'], '')
            tovar = [x for x in (z.get('tovar') or []) if isinstance(x, dict)]
            m['buyurtma'].insert(0, {
                'order': order, 'ts': float(z.get('ts') or time.time()), 'holat': z.get('holat') or 'kutilmoqda',
                'tovar': tovar, 'jami': _zaxira_jami(tovar), 'tur': z.get('tur') or '',   # 3499: jami — server narxidan
                'ism': z.get('ism') or '', 'tel': tel, 'til': z.get('til') if z.get('til') in ('uz', 'ru') else '',
                'nik': str(joy.get('nik') or ''), 'joy': joy, 'manba': 'sayt', 'admin_xabar': 'kutilmoqda',
                'tolov': 'naqd' if (z.get('tolov') == 'naqd' or joy.get('tolov') == 'naqd') else '',   # 3420
                **({'sovga': True} if jy.get('sovga') else {}), **({k: jy[k] for k in ('vch', 'vch_kod') if jy.get(k)})})
            m['buyurtma'].sort(key=lambda x: x.get('ts') or 0, reverse=True)
            del m['buyurtma'][MIJOZ_BUYURTMA_MAX:]
            _BUYURTMA_KORILGAN[(int(uid), order)] = time.time()
            for x in (z.get('tovar') or []):   # bron — /buyurtma dagi kabi (admin — yuqorida o'tkazib yuborilgan)
                if isinstance(x, dict) and x.get('num') and not _mehmonmi(uid) and not _bron_olish(x['num']):
                    _bron_qoy(str(x['num']), int(uid), order)
            yangi += 1
        if yangi:
            _mijoz_saqlash()
    return yangi


BUYURTMA_QAYTA_S = 150          # shuncha soniyadan keyin ham xabari chiqmagan buyurtma — fon sikli yuboradi
BUYURTMA_QAYTA_BOT_MAX_S = 15 * 60   # 3641: bot o'zi qabul qilgan (manba 'bot'), matni yo'qolgan buyurtma — faqat shu yoshgacha


def _buyurtma_qayta_shartmi(b, hozir):
    """3641: '' — qayta yuborish kerak; aks holda — nega kerak emas (logga). NEGA: 2026-11-16 18:36 sovg'a buyurtmasi adminga yetgan,
    18:51 deploy botni qayta yondirdi, xotira Sheets'dan tiklandi — u yerda belgi hali 'kutilmoqda' edi, manzil / sovg'a belgisi yo'q:
    18:53 da «♻️ Qayta yuborildi» 15$, «To'lov kutilmoqda», BTS'siz ketdi. Endi faqat haqiqatan yetmaganlar qayta yuboriladi:
    · `_xabar` bor — bot shu ishga tushishda o'zi yubora olmagan (har doim yuboriladi);
    · holat 'kutilmoqda' dan o'tgan / admin xabari bor — admin ko'rgan (tugma bosilgan);
    · bot o'zi qabul qilgan (manba 'bot') — faqat yangi (≤ 15 daq) va to'lanmagan bo'lsa; sayt zaxirasi ('sayt') — har doim."""
    if b.get('_xabar') or b.get('admin_xabar') == 'yetmadi':   # 3749: yetmagani aniq — holat / yoshidan qat'i nazar
        return ''
    if b.get('admin_xb'):
        return 'admin xabari bor'
    if b.get('holat') not in (None, '', 'kutilmoqda'):
        return f"holat {b.get('holat')} — admin ko'rgan"
    if b.get('manba') == 'bot' and hozir - (b.get('ts') or 0) > BUYURTMA_QAYTA_BOT_MAX_S:
        return "bot qabul qilgan, eski — Sheets belgisi yangilanmay qolgan"
    return ''


def _buyurtma_qayta_tayyor(uid, order, t):
    """3641: qayta yuboriladigan xabar — tugmalar YOZUVNING joriy holati va sovg'a belgisidan (ilgari — yasalgan matndan:
    sovg'a 'kutilmoqda' bo'lib, «To'lov keldi» chiqardi), bron — faqat to'lanmaganda."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None) or {}
        holat, sovga = b.get('holat') or 'kutilmoqda', bool(b.get('sovga') or t.get('sovga'))
    tb = dict(t.get('b') or {})
    if sovga:
        tb['sovga'] = True
    return dict(t, matn=_BUYURTMA_QAYTA + t['matn'], holat=holat if holat in _HOLAT_TARTIB else 'kutilmoqda', b=tb,
                bron=t.get('bron') if holat == 'kutilmoqda' else [])
BUYURTMA_XABAR_ORALIQ_S = 120
_BUYURTMA_BIR_MARTA = ('S792WH',)   # 3749: 2026-11-18 tugma xatosi bilan adminga yetmagan, keyin «admin ko'rgan» deb '-' bo'lgan


def _buyurtma_xabar_ish():
    """Fon sikli bir qadami: sayt zaxirasi → xotira; xabari chiqmaganlar → adminga. Qaytaradi — yuborilganlar soni."""
    if _mijoz_sync_yoqilgan():
        j = _kk_sheet('zaxiraOl', timeout=40)
        if j and j.get('ok'):
            _buyurtma_zaxira_birlash(j)
    hozir = time.time()
    ish = []
    with _MIJOZ_LOCK:
        for uid, m in _MIJOZ.items():
            for b in m['buyurtma']:
                if (str(b.get('order') or '').lstrip('№') in _BUYURTMA_BIR_MARTA and b.get('admin_xabar') == '-'
                        and not b.get('admin_xb')):   # 3749: yetmay jim qolgan — bir marta qayta (yetgach belgi HH:MM)
                    b['admin_xabar'] = 'yetmadi'
                if (b.get('admin_xabar') in _BUYURTMA_KUTADI and hozir - (b.get('ts') or 0) > BUYURTMA_QAYTA_S
                        and (int(uid), b.get('order')) not in _BUYURTMA_JARAYON):
                    ish.append((int(uid), dict(b)))
    yuborildi = 0
    for uid, b in ish:
        k = (uid, b.get('order'))
        if b.get('holat') == 'bekor':   # mijoz o'zi bekor qilgan — xabar shart emas
            _buyurtma_xabar_belgila(uid, b.get('order'), 'bekor')
            continue
        sabab = _buyurtma_qayta_shartmi(b, hozir)
        if sabab:   # 3641
            logger.warning(f"buyurtma №{b.get('order')}: qayta yuborilmadi — {sabab}")
            _buyurtma_xabar_belgila(uid, b.get('order'), '-')
            continue
        _BUYURTMA_JARAYON.add(k)
        try:
            t = b.get('_xabar') or _buyurtma_tayyor_yozuvdan(uid, b)
            if not t:
                _buyurtma_xabar_belgila(uid, b.get('order'), '-')
                continue
            _buyurtma_sovga_qoy(uid, b.get('order'), t)   # 3295: sayt zaxirasidan kelgan sovg'a ham
            t = _buyurtma_qayta_tayyor(uid, b.get('order'), t)
            if _buyurtma_xabar_yubor(uid, b.get('order'), t, kutish=(0, 3)):
                yuborildi += 1
                if b.get('manba') != 'bot':   # 3749: bot qabul qilgan buyurtmada mijoz xabari (sovg'ada $0 sotuv) o'shanda ketgan —
                    # qayta yonishdan keyin «bir marta» belgisi yo'qoladi, takror ketmasin
                    _chek_mijozga_xabar(uid, b.get('order'))   # BUGUN296: sayt zaxirasidan tiklangan — mijozga ham (bir marta)
        except Exception as e:
            logger.error(f'buyurtma xabar ish: {type(e).__name__}')
        finally:
            _BUYURTMA_JARAYON.discard(k)
    return yuborildi


async def buyurtma_xabar_loop():
    """BUGUN295: har ~2 daqiqada — adminga yetmagan buyurtma xabarlari (sayt zaxirasi ham).
    4266: ilgari 90 s kutib boshlardi — Sheets (mijozHammasi) sekin / bir urinishda javob bermasa, xotira bo'sh edi: sayt
    zaxirasidagi ESKI buyurtmalar «yangi» bo'lib qo'shilib, adminga «♻️ Qayta yuborildi» bo'lib qayta kelardi (Owner 2026-11-24).
    Endi Sheets'dan yuklangunicha (_MIJOZ_YUKLANDI) sikl hech narsa yubormaydi."""
    await asyncio.sleep(90)
    while _mijoz_sync_yoqilgan() and not _MIJOZ_YUKLANDI.is_set():
        await asyncio.sleep(15)
    while True:
        try:
            n = await blok(_buyurtma_xabar_ish)
            if n:
                logger.info(f'buyurtma: {n} ta xabar adminga qayta yuborildi')
        except Exception as e:
            logger.error(f'buyurtma_xabar_loop: {type(e).__name__}')
        await asyncio.sleep(BUYURTMA_XABAR_ORALIQ_S)


def _buyurtma_yubor(uid, num, order, ism, tel, joy, kurs, qolgan_nums=(), sonlar=None, ranglar=None, kel=None, kel_ogoh=False,
                    tel_ogoh=False, tayyor=None):
    """Fon oqimida. (ok, sabab). BUGUN295: hech qachon rad etmaydi (yopiq / topilmagan — ⚠️ bilan); 3 urinish; yetmasa
    sabab 'telegram' — yozuv admin_xabar = 'kutilmoqda' bo'lib qoladi, fon sikli qayta yuboradi."""
    if tayyor is None:
        tayyor = _buyurtma_tayyorla(uid, num, order, ism, tel, joy, kurs, qolgan_nums, sonlar, ranglar, kel, kel_ogoh, tel_ogoh)
    ok = _buyurtma_xabar_yubor(uid, order, tayyor)
    return ok, ('' if ok else 'telegram')


async def buyurtma_endpoint(request):
    """Sayt «Sotib olish» → manzil kiritilgach shu yerga yuboradi → admin botda xabar oladi.

    Bu yo'l HAMMA mijoz uchun (ADMIN_ID tekshiruvi yo'q). Himoya:
      1) initData imzosi — so'rov Mini App ichidan kelganini isbotlaydi (imzosiz — 401; 4897: kirmagan mijoz — mehmon_uid)
      2) num faqat raqam; narx/nom e'londan olinadi — mijoz yuborgan narxga ishonilmaydi
      3) maydon uzunligi cheklangan; bitta mijozga 10 daqiqada 5 ta buyurtma
      4) bir xil buyurtma raqami ikkinchi marta xabar yubormaydi
    Xato bo'lsa sayt baribir to'lov sahifasiga o'tadi (mijoz to'xtab qolmaydi) —
    xabar bormagan bo'lsa chek paneli orqali admin baribir biladi.
    """
    try:
        data = await request.json()
        uid = sorov_uid(data) or mehmon_uid(data)   # 4429: Mini App — initData; oddiy brauzer — Telegram login 'vebTok'
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        mehmon = _mehmonmi(uid)
        if mehmon:   # 4897
            data = {k: v for k, v in data.items() if k not in ('tel_id', 'vaucher')}
        # 3394 / 3490: ADMIN sinov xaridi — imzodan olingan ID bo'yicha (brauzer belgisi emas). Faqat adminga «🧪 SINOV» xabari;
        # «Buyurtmalarim», Sheets, bron, Store / Ombor, mijoz xabari — hech biri yo'q
        sinov = _admin_mi(uid)
        num = str(data.get('num', '') or '').strip()
        order = str(data.get('order', '') or '').strip().upper()
        ism = re.sub(r'\s+', ' ', str(data.get('name', '') or '')).strip()
        tel = re.sub(r'[^\d+ ()-]', '', str(data.get('phone', '') or '')).strip()
        # BUGUN225: mijoz profildagi saqlangan raqamni tanlasa sayt faqat 'tel_id' yuboradi (raqam saytda ochiq turmaydi)
        tel_id = str(data.get('tel_id', '') or '').strip()
        tel_ogoh = False
        if tel_id:
            tel = (_mijoz_ol(uid).get('tels') or {}).get(tel_id, '') if tel_id in _MIJOZ_TEL_TURLAR else ''
            tel_ogoh = not tel and tel_id in _MIJOZ_TEL_TURLAR   # BUGUN295: bot xotirasida yo'q (qayta ishga tushgan) — rad etilmaydi, adminga ⚠️
        tur = str(data.get('tur', '') or '').strip()
        joy = {'tur': tur if tur in _BUYURTMA_TUR else ''}
        if str(data.get('tolov') or '') == 'naqd' and joy['tur'] in ('ozim', 'yandex'):   # 3420: naqd — olib ketish / Yandex kuryer
            joy['tolov'] = 'naqd'
        if tur == 'yandex':
            # Koordinata (bo'lsa): faqat son, dunyo chegarasida — Yandex havolasini bot o'zi yasaydi (mijoz matni havolaga tushmaydi)
            if data.get('lat') is not None or data.get('lon') is not None:
                try:
                    lat, lon = float(data.get('lat')), float(data.get('lon'))
                except Exception:
                    return web.json_response({'error': 'Joy notogri'}, status=400)
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    return web.json_response({'error': 'Joy notogri'}, status=400)
                joy.update(lat=round(lat, 6), lon=round(lon, 6))
        elif tur in ('emu', 'bts'):
            # BUGUN207: mijoz filialni oddiy matn bilan yozadi («Samarqand, Qo'shko'pir filiali») — faqat uzunligi tekshiriladi
            manzil = re.sub(r'[\x00-\x1f\x7f\s]+', ' ', str(data.get('manzil', '') or '')).strip()
            if not (1 <= len(manzil) <= 150):
                return web.json_response({'error': 'Filial notogri'}, status=400)
            joy['manzil'] = manzil
        elif tur == 'ozim':
            pass   # 3316: do'kondan o'zi oladi — manzil kerak emas
        else:
            # eski sayt (tur yo'q) — erkin matn manzil
            manzil = re.sub(r'[ \t]+', ' ', str(data.get('address', '') or '')).strip()
            if not (1 <= len(manzil) <= 300):
                return web.json_response({'error': 'Maydon notogri'}, status=400)
            joy['manzil'] = manzil
        uy = data.get('uy')   # 4807: mijozning GPS joyi — har turda; yaroqsiz bo'lsa jim tashlanadi (buyurtma to'xtamaydi)
        if isinstance(uy, dict):
            try:
                ul, uo = float(uy.get('lat')), float(uy.get('lon'))
                if -90 <= ul <= 90 and -180 <= uo <= 180:
                    joy['uy'] = {'lat': round(ul, 6), 'lon': round(uo, 6)}
                    an = int(float(uy.get('aniq') or 0))
                    if 0 < an <= 100000:
                        joy['uy']['aniq'] = an
            except Exception:
                pass
        try:
            kurs = int(float(data.get('kurs', 0) or 0))
        except Exception:
            kurs = 0
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        qolgan_nums = _nums_oqi(data, num)   # BUGUN224: savatdan — qolgan raqamlar
        if qolgan_nums is None:
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        # BUGUN236: dona soni — {num: dona} (faqat shu buyurtmadagi raqamlar, 1..99; omborda borigacha — _buyurtma_soni)
        sonlar = {}
        sonlar_xom = data.get('sonlar') or {}
        if not isinstance(sonlar_xom, dict) or len(sonlar_xom) > 10:
            return web.json_response({'error': 'Soni notogri'}, status=400)
        for k, v in sonlar_xom.items():
            k = str(k or '').strip()
            try:
                v = int(v)
            except Exception:
                return web.json_response({'error': 'Soni notogri'}, status=400)
            if k not in [num] + qolgan_nums or not (1 <= v <= 99):
                return web.json_response({'error': 'Soni notogri'}, status=400)
            sonlar[k] = v
        # BUGUN236 §8: ranglar — {num: [{r: rang nomi, n: dona}]} (faqat shu buyurtmadagi raqamlar; rang e'londa bormi va
        # sonigacha — _buyurtma_ranglar). Ichki ko'rinishi {num: [(rang, dona)]}
        ranglar = {}
        ranglar_xom = data.get('ranglar') or {}
        if not isinstance(ranglar_xom, dict) or len(ranglar_xom) > 10:
            return web.json_response({'error': 'Rang notogri'}, status=400)
        for k, v in ranglar_xom.items():
            k = str(k or '').strip()
            if k not in [num] + qolgan_nums or not isinstance(v, list) or not (1 <= len(v) <= 10):
                return web.json_response({'error': 'Rang notogri'}, status=400)
            qator = []
            for x in v:
                try:
                    r = re.sub(r'[\x00-\x1f\x7f\s]+', ' ', str(x.get('r') or '')).strip()
                    n = int(x.get('n'))
                except Exception:
                    return web.json_response({'error': 'Rang notogri'}, status=400)
                if not (1 <= len(r) <= 40) or not (1 <= n <= 99):
                    return web.json_response({'error': 'Rang notogri'}, status=400)
                qator.append((r, n))
            ranglar[k] = qator
        # BUGUN287: ulashilgan savat havolasi kodlari (≤3) — kelishilgan narxni bot Apps Script'dan o'zi oladi (narx saytdan kelmaydi)
        vaucher = str(data.get('vaucher') or '').strip().upper()[:20]   # 3638
        savat_xom = data.get('savat') or []
        if not isinstance(savat_xom, list) or len(savat_xom) > 3:
            return web.json_response({'error': 'Savat notogri'}, status=400)
        savat_kodlar = []
        for k in savat_xom:
            k = str(k or '').strip().lower()
            if not re.fullmatch(r'[a-z0-9]{6,12}', k):
                return web.json_response({'error': 'Savat notogri'}, status=400)
            if k not in savat_kodlar:
                savat_kodlar.append(k)
        if savat_kodlar:   # 3641: yozuvda ham — qayta yasalgan xabar havola narxini (sovg'a 0$, chegirma) qayta oladi
            joy['savat'] = savat_kodlar
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order):
            return web.json_response({'error': 'Buyurtma raqami notogri'}, status=400)
        vkod = str(data.get('vaucher', '') or '').strip().lower()   # 3637: faqat kod — summa / egasi Apps Script'dan
        if re.fullmatch(r'[a-z0-9]{6,12}', vkod) and vkod.upper() != VAUCHER_KOD:   # KONKURS10 — 3638 yo'li
            joy['vaucher'] = vkod
        if not (1 <= len(ism) <= 60):
            return web.json_response({'error': 'Maydon notogri'}, status=400)
        if not tel_ogoh and (len(re.sub(r'\D', '', tel)) < 9 or len(tel) > 25):
            return web.json_response({'error': 'Telefon notogri'}, status=400)
        if not (1000 <= kurs <= 100000):
            return web.json_response({'error': 'Kurs notogri'}, status=400)
        joy['kurs'] = kurs   # BUGUN296: mijozga «💳 To'lash» havolasi (so'm = $ × shu kurs) — sayt bilan bir xil summa
        hozir = time.time()
        # 3500: 24 soatlik tozalash — eng boshida. Nega: ilgari oxirida edi, admin sinov tarmog'i undan oldin qaytib,
        # sinov yozuvlari hech tozalanmasdi
        for k in [k for k, v in _BUYURTMA_KORILGAN.items() if hozir - v > 86400]:
            _BUYURTMA_KORILGAN.pop(k, None)
        if (uid, order) in _BUYURTMA_KORILGAN or (uid, order) in _BUYURTMA_JARAYON:
            return web.json_response({'ok': True, 'takror': True, 'ck': _chek_imzo(order)})
        # 3499: raqam BOSHQA mijozniki — rad (409). Nega: chek kaliti (ck) faqat raqamdan yasaladi va _chek_uid_top birinchi
        # topilganini oladi — birovning raqami bilan buyurtma bergan odam uning to'lov sahifasi kalitini olib, chek yubora olardi
        egasi, _ = _chek_uid_top(order)
        if egasi and egasi != uid:
            return web.json_response({'error': 'Raqam band'}, status=409)
        # 3500: admin sinov xaridi — mijoz limitiga kirmaydi (sinov ketma-ket bir necha marta bosiladi)
        if not sinov:
            oxirgilar = [t for t in _BUYURTMA_SONI.get(uid, []) if hozir - t < 600]
            if len(oxirgilar) >= 5:
                return web.json_response({'error': 'Juda ko\'p'}, status=429)
            if mehmon and not _mehmon_limit(str(request.headers.get('CF-Connecting-IP') or request.remote or ''), hozir):
                return web.json_response({'error': 'Juda ko\'p'}, status=429)
            _BUYURTMA_SONI[uid] = oxirgilar + [hozir]
        loop = asyncio.get_event_loop()
        kel, kel_ogoh = ({}, False)
        # BUGUN295: avval yozuv (admin_xabar = 'kutilmoqda'), keyin xabar — 3 urinish; yetmasa fon sikli qayta yuboradi.
        # Ilgari xabar ketmasa (yopiq tovar / tarmoq) — 502 va hech narsa saqlanmasdi (20:2x buyurtmasi shunday yo'qolgan).
        # 3499: «jarayonda» belgisi tekshiruvdan KEYIN DARHOL (await dan oldin). Ilgari havola narxini kutish paytida (Apps Script,
        # bir necha soniya) sayt 7 s da qayta yuborgan so'rov ham o'tib ketardi — adminga bir buyurtma ikki marta keldi.
        _BUYURTMA_JARAYON.add((uid, order))
        try:
            if savat_kodlar:
                kel, kel_ogoh = await loop.run_in_executor(None, _savat_kel_narxlar, savat_kodlar)
                num, qolgan_nums, sonlar, ranglar = await loop.run_in_executor(None, _havola_tenglash, num, qolgan_nums, sonlar, ranglar, kel)
            if vaucher == VAUCHER_KOD:   # 3638: konkurs vaucheri — bot o'zi tekshiradi (muddat, bir marta, smartfon)
                kel = await loop.run_in_executor(None, _vaucher_qoy, uid, num, qolgan_nums, sonlar, ranglar, kel)
            elif joy.get('vaucher'):   # 3637: shaxsiy vaucher kodi (havola / konkurs ishtirokchisi) — Apps Script'dan
                kel = await loop.run_in_executor(None, _vkod_qoy, uid, order, joy, num, qolgan_nums, sonlar, ranglar, kel)
            tayyor = await loop.run_in_executor(None, _buyurtma_tayyorla, uid, num, order, ism, tel, joy, kurs, qolgan_nums,
                                                sonlar, ranglar, kel, kel_ogoh, tel_ogoh)
            if sinov:   # 3490: admin — faqat «🧪 SINOV» xabari (tugmasiz); yozuv / bron / mijoz xabari / Sheets — YO'Q
                _BUYURTMA_KORILGAN[(uid, order)] = hozir
                yetdi = await loop.run_in_executor(None, _admin_sinov_xabar, _SINOV_BOSH + tayyor['matn'])
                return web.json_response({'ok': True, 'sinov': True, 'xabar': yetdi})
            # BUGUN225: raqam profilga (akkaunt / yetkazish) + «Buyurtmalarim» yozuvi
            _iu = _init_data_user(data.get('initData', '')) or {}
            nik = (_iu.get('username') or '')   # BUGUN275: sotuv yozuvi uchun
            await loop.run_in_executor(None, _mijoz_buyurtma_yoz, uid, order, num, qolgan_nums, ism, tel, joy,
                                       _kk_init_til(data.get('initData', '')) or '', sonlar, ranglar, nik, kel, tayyor, sinov,
                                       _iu.get('photo_url') or '')   # 3851: admin «Buyurtmalar» kartasida mijoz rasmi
            await loop.run_in_executor(None, _buyurtma_sovga_qoy, uid, order, tayyor)
            _BUYURTMA_KORILGAN[(uid, order)] = hozir
            yetdi, _ = await loop.run_in_executor(
                None, functools.partial(_buyurtma_yubor, uid, num, order, ism, tel, joy, kurs, qolgan_nums, sonlar, ranglar, kel,
                                        kel_ogoh, tel_ogoh, tayyor=tayyor))
        finally:
            _BUYURTMA_JARAYON.discard((uid, order))
        # BUGUN296: mijozga botda buyurtma xabari (tarkib · jami · «💳 To'lash» · «🧾 To'landim») — fonda, javobni kutdirmaydi
        # 3295: sovg'ada — to'lov tugmalarisiz, Store'ga $0 sotuv ham shu yerda
        loop.run_in_executor(None, _chek_mijozga_xabar, uid, order)
        # BUGUN208: bron. Bo'sh e'lon — shu mijozga bron; allaqachon boshqa mijozda bo'lsa (poyga) — bron o'zgarmaydi,
        # adminga 2-buyurtma haqida ogohlantirish (1-mijoz olmasa 2-chisiga o'zi chiqadi).
        for bn in ([] if sinov else [num] + qolgan_nums):   # BUGUN224: savatdagi har tovarga · 3394: sinovda bron yo'q
            b = _bron_olish(bn)
            if not b or b['uid'] == uid:
                if not mehmon:   # 4897: kim ekani noma'lum — e'lonni boshqalardan yopmaydi
                    _bron_qoy(bn, uid, order)
            else:
                ikkinchi = {'id': uid, 'ism': ism,
                            'username': (sorov_user(data) or {}).get('username', '')}
                loop.run_in_executor(None, _bron_ogoh_yubor, bn, ikkinchi, f"buyurtma berdi (№{order})")
        # 4863 S7: yakuniy summa — SERVER yozuvidan (mijoz keshidagi narx emas); sayt to'lov havolasini shu bilan quradi
        def _yakun_summa():
            with _MIJOZ_LOCK:
                _yb = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
                return _chek_summa(dict(_yb)) if _yb else (None, None, None)
        try:
            _usd, _som, _ = await loop.run_in_executor(None, _yakun_summa)
        except Exception:
            _usd, _som = None, None
        _sm = {'usd': _usd, 'som': _som} if _usd is not None else {}
        return web.json_response({'ok': True, 'xabar': yetdi, 'ck': _chek_imzo(order), **_sm, **({'sinov': True} if sinov else {})})   # 3397: to'lov sahifasi kaliti
    except Exception as e:
        logger.error(f'buyurtma_endpoint: {e}')
        return web.json_response({'error': str(e)}, status=500)



# ══ BUGUN225: mijoz profili — 2 ta raqam (akkaunt · yetkazish) va «Buyurtmalarim» ══
# BUGUN271: /mijoz_holat imzosi tekshirilgan EGASIGA o'z raqamlarini to'liq qaytaradi (foydalanuvchi: «hech bir marketpleysda bunaqa
# yashirin turmaydi»); boshqa hech kimga — yo'q (imzo shart, uid imzodan). Sotib olishda sayt baribir 'tel_id' ('akkaunt' |
# 'dostavka') yuboradi, bot to'liq raqamni o'zi oladi. Yetkazish raqamini mijoz profildan o'zgartiradi — /mijoz_tel. Raqam qachon olinadi: konkursda (botda
# «Raqamni ulashish» — handle_phone) va «Sotib olish» bosilganda (/buyurtma). Saqlash: xotira + MIJOZ_FAYL (bron kabi: Render
# qayta ishga tushsa fayl o'chadi — doimiy saqlash Apps Script'ni talab qiladi; eng ko'pi bilan mijoz raqamini qayta yozadi).
MIJOZ_FAYL = os.environ.get('MIJOZ_FAYL', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mijoz_holat.json'))
_MIJOZ_TEL_TURLAR = ('akkaunt', 'dostavka')
_MIJOZ = {}             # str(uid) → {'tels': {'akkaunt': '+998…', 'dostavka': '…'}, 'buyurtma': [ {order, ts, holat, …} ]}
_MIJOZ_LOCK = threading.RLock()
MIJOZ_BUYURTMA_MAX = 30   # bitta mijozda saqlanadigan oxirgi buyurtmalar soni


def _mijoz_yuklash():
    try:
        with open(MIJOZ_FAYL, encoding='utf-8') as f:
            d = json.load(f)
        for k, v in d.items():
            if isinstance(v, dict):
                _MIJOZ[str(k)] = {'tels': dict(v.get('tels') or {}), 'buyurtma': list(v.get('buyurtma') or [])}
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.error(f'mijoz yuklash: {e}')
    if _admin_buyurtma_tozala():
        _mijoz_saqlash()


def _admin_buyurtma_tozala():
    """3490: ADMIN_ID ning HAMMA buyurtmasi xotiradan / fayldan O'CHADI (3466 da faqat «sinov» belgisi qo'yilardi — Owner
    «Buyurtmalarim»da baribir ko'rardi, 2026-11-13 04:05 sinovi oddiy buyurtma bo'lib tushdi). Profil raqamlari (tels) qoladi.
    Admin nomidagi bronlar ochiladi (tovar yana sotuvda), Sheets navbatidagi admin buyurtmalari tashlanadi. Qaytaradi — o'chgan soni.
    _MIJOZ_LOCK ostida yoki ishga tushishda chaqiriladi."""
    n = 0
    for a in ADMIN_SINOV_IDS:
        m = _MIJOZ.get(a)
        if (m or {}).get('buyurtma'):
            n += len(m['buyurtma'])
            m['buyurtma'] = []
    with _MIJOZ_SYNC_QULF:
        for k in [k for k in _MIJOZ_SYNC if k[0] != 't' and _admin_mi(k[1])]:
            _MIJOZ_SYNC.discard(k)
    bo = [k for k, v in _BRON.items() if _admin_mi(v.get('uid'))]
    for k in bo:
        _BRON.pop(k, None)
    if bo:
        _bron_saqlash()
    return n


def _mijoz_saqlash():
    try:
        with open(MIJOZ_FAYL, 'w', encoding='utf-8') as f:
            json.dump(_MIJOZ, f, ensure_ascii=False)
    except Exception as e:
        logger.error(f'mijoz saqlash: {e}')


# ── BUGUN227: doimiy saqlash (Google Sheets, Apps Script mijozTelYoz / buyurtmaYoz / mijozHammasi) ──────────────────────────
# Render qayta ishga tushsa (har deploy) MIJOZ_FAYL o'chadi — shuning uchun har o'zgarish Sheets'ga ham yoziladi, bot ishga
# tushganda esa Sheets'dan o'qib olinadi. Yozish fonda va navbat bilan: tarmoq / Apps Script yiqilsa — navbatda qoladi, 5 soniyada
# qayta uriniladi (webhook kutmaydi — T1). Raqamlar jadvalda: faqat egasi ko'radi, saytga hech qachon chiqmaydi.
# SHEET_URL yoki API_KEY yo'q (sinov, mahalliy ishga tushirish) — sinxronlash umuman yurmaydi, faqat fayl.
_MIJOZ_SYNC = set()           # navbat: ('t', uid) · ('b', uid, order)
_MIJOZ_SYNC_RAD = {}          # 3641: Apps Script rad etgan kalitlar (log bir marta)
# 5712: Apps Script eski koddan chiqib (buyurtmaYoz yo'q) navbat jim to'planib, Render qayta yonganda yo'qoldi (S2DBE5 «yopildi»,
# SMMWKZ). Navbat shuncha vaqt bo'shamasa — adminga bitta ogohlantirish (bo'shagach yana qurollanadi). 0 — o'chiq.
MIJOZ_SYNC_OGOH_S = int(os.environ.get('MIJOZ_SYNC_OGOH_S', '1800') or 0)
_MIJOZ_SYNC_HOL = {'oxirgi': time.time(), 'ogoh': False}
_MIJOZ_SYNC_QULF = threading.Lock()
MIJOZ_SYNC_ORALIQ_S = 5


def _mijoz_sync_yoqilgan():
    return bool(SHEET_URL and API_KEY)


def _mijoz_sync_belgila(*kalit):
    """O'zgargan yozuvni navbatga qo'yadi (fon sikli Sheets'ga yozadi)."""
    if _mijoz_sync_yoqilgan():
        with _MIJOZ_SYNC_QULF:
            _MIJOZ_SYNC.add(tuple(str(x) for x in kalit))


def _buyurtma_sheet_joy(b):
    """3641: Sheets'ga joy (manzil, savat havolasi, vaucher …) + sovg'a / vaucher summasi (joy JSON ichida `_sovga`, `_vch`) + manba.
    NEGA: bot qayta yonsa yozuv Sheets'dan tiklanadi — ilgari joy / sovg'a yo'qolardi, qayta yasalgan xabar 15$, kurs 0, BTS'siz chiqdi.
    manba: 'bot' — bot o'zi qabul qilgan (sayt zaxirasi qatori 'sayt' edi); 'sayt' — faqat zaxiradan kelgan."""
    joy = dict(b.get('joy') or {}) if isinstance(b.get('joy'), dict) else {}
    joy.pop('tel', None)   # raqam — alohida ustunda; joy ichida takrorlanmaydi
    if b.get('sovga'):
        joy['_sovga'] = 1
    if b.get('vch'):
        joy['_vch'] = b.get('vch')
    if b.get('vch_kod'):
        joy['_vk'] = str(b.get('vch_kod'))[:20]
    if b.get('arxiv'):
        joy['_arx'] = int(b['arxiv'])   # 4437: admin «Arxiv»ga olgan vaqt (Apps Script'ga yangi ustunsiz)
    if b.get('qadam'):   # 4896: Apps Script joy'ni 2000 belgida kesadi — sig'masa qadamlar tashlanadi (JSON buzilmasin)
        joy['_qad'] = _qadam_ixcham(b['qadam'])
        if _u16(json.dumps(joy, ensure_ascii=False)) > 1900:
            joy.pop('_qad')
    d = {'manba': 'sayt' if b.get('manba') == 'sayt' else 'bot'}
    if joy:
        d['joy'] = json.dumps(joy, ensure_ascii=False)
    return d


def _buyurtma_joy_ol(z, yozuv):
    """3641: Sheets / zaxira qatoridagi joy (dict yoki JSON matn) → yozuvga joy, sovga, vch. Buzuq — tegilmaydi."""
    j = z.get('joy')
    try:
        j = json.loads(j) if isinstance(j, str) and j else j
    except ValueError:
        j = None
    if not isinstance(j, dict) or not j:
        return
    j = dict(j)
    if j.pop('_sovga', None):
        yozuv['sovga'] = True
    v = j.pop('_vch', None)
    if v:
        yozuv['vch'] = v
    vk = j.pop('_vk', None)
    if vk:
        yozuv['vch_kod'] = vk
    ax = j.pop('_arx', None)
    if ax:
        yozuv['arxiv'] = int(ax) if str(ax).isdigit() else int(time.time())   # 4437
    qad = _qadam_yech(j.pop('_qad', None) or '')
    if qad:
        yozuv['qadam'] = qad   # 4896
    yozuv['joy'] = j


def _buyurtma_sheet_dict(uid, b):
    """Bitta buyurtma → Apps Script `buyurtmaYoz` ma'lumoti."""
    return {'order': b.get('order'), 'user_id': str(uid), 'ts': b.get('ts'), 'holat': b.get('holat'),
            'holat_ts': b.get('holat_ts'), 'bekor_ts': b.get('bekor_ts'), 'jami': b.get('jami'), 'tur': b.get('tur', ''),
            'til': b.get('til', ''), 'ism': b.get('ism', ''), 'tel': b.get('tel', ''), 'admin_xabar': b.get('admin_xabar') or None, 'chek': b.get('chek') or '',
            'chek_ts': b.get('chek_ts'), 'chek_esl': b.get('chek_esl') or '',   # BUGUN305
            'yetkaz': json.dumps(b['yetkaz'], ensure_ascii=False) if b.get('yetkaz') else '',   # 3288
            'yetkazish': b.get('yetkazish') or 0, 'jonatildi': bool(b.get('jonatildi')),   # 3312
            'tolov': 'naqd' if _naqdmi(b) else '',   # 3420
            **_buyurtma_sheet_joy(b),   # 3641
            'tovar': [{'num': x.get('num'), 'nom': x.get('nom'), 'narx': x.get('narx'), 'soni': x.get('soni') or 1,
                       **({'chegirma': x['chegirma']} if x.get('chegirma') else {})} for x in (b.get('tovar') or [])]}   # 3306


def _mijoz_sync_yubor():
    """Navbatdagilarni Sheets'ga yozadi (bloklaydi — faqat fon oqimida). Yozilmaganlar navbatda qoladi. Nechta yozilganini qaytaradi."""
    if not _mijoz_sync_yoqilgan():
        return 0
    with _MIJOZ_SYNC_QULF:
        ish = sorted(_MIJOZ_SYNC)
    yozildi = 0
    for k in ish:
        with _MIJOZ_LOCK:   # qiymatni qulf ostida nusxalaymiz (boshqa oqim o'zgartirayotgan bo'lishi mumkin)
            m = _MIJOZ.get(k[1])
            if k[0] == 't':
                par = {'user_id': k[1], 'akkaunt': (m or {}).get('tels', {}).get('akkaunt', ''),
                       'dostavka': (m or {}).get('tels', {}).get('dostavka', '')}
                if m and 'saq' in m:   # 4898
                    par['saqlangan'] = json.dumps(m['saq'], separators=(',', ':'))
                data = None
            else:
                b = None if _admin_mi(k[1]) else next((x for x in (m or {}).get('buyurtma', []) if x.get('order') == k[2]), None)
                if b and b.get('sinov'):
                    b = None   # 3394: admin sinov xaridi — Sheets'ga (Buyurtmalar / Sharhlar) yozilmaydi, navbatdan o'chadi
                d = (_sharh_sheet_dict if k[0] == 's' else _buyurtma_sheet_dict)(k[1], b) if b else None   # 3262: 's' — «Sharhlar»
                data = json.dumps(d, ensure_ascii=False) if d else None
                par = None
        if k[0] == 't':
            j = _kk_sheet('mijozTelYoz', timeout=40, **par)
        elif data is None:
            j = {'ok': True}   # yozuv endi yo'q (30 tadan oshib tushgan) — yuboradigan narsa yo'q
        else:
            j = _kk_sheet('sharhYoz' if k[0] == 's' else 'buyurtmaYoz', timeout=40, data=data)
        if j and j.get('ok'):
            with _MIJOZ_SYNC_QULF:
                _MIJOZ_SYNC.discard(k)
            _MIJOZ_SYNC_RAD.pop(k, None)
            yozildi += 1
        elif isinstance(j, dict):
            # 3641: Apps Script RAD etdi ({ok:false}) — ilgari jim edi va navbat shu yerda to'xtardi (keyingi yozuvlar ham Sheets'ga
            # yetmasdi). Endi logga (bir marta) va keyingisiga o'tiladi; o'zi navbatda qoladi (keyin yana urinadi).
            if k not in _MIJOZ_SYNC_RAD:
                logger.warning(f"mijoz sync: {k[0]} {k[2] if len(k) > 2 else ''} — Apps Script rad etdi: {str(j.get('msg') or '')[:60]}")
            _MIJOZ_SYNC_RAD[k] = time.time()
        else:
            break   # Apps Script javob bermadi — qolganini keyingi urinishga (tartib buzilmasin)
    return yozildi


def _mijoz_sheet_birlash(j):
    """Sheets'dan kelgan {tels, buyurtma} ni xotiraga qo'shadi. Navbatdagi (hali yozilmagan) mahalliy yozuv ustun;
    Sheets'da yo'q mahalliy yozuv navbatga qo'yiladi. Qaytaradi — (mijoz soni, buyurtma soni)."""
    sheet_tel, sheet_buy = set(), set()
    with _MIJOZ_LOCK:
        for t in (j.get('tels') or []):
            uid = str(t.get('user_id') or '')
            if not uid:
                continue
            sheet_tel.add(uid)
            m = _mijoz_ochiq(uid)
            if ('t', uid) in _MIJOZ_SYNC:
                continue
            for tur in _MIJOZ_TEL_TURLAR:
                if t.get(tur):
                    m['tels'][tur] = t[tur]
                else:
                    m['tels'].pop(tur, None)
            if t.get('saqlangan'):   # 4898 (eski Apps Script ustunni bermaydi — tegilmaydi)
                try:
                    m['saq'] = _saq_toza(json.loads(t['saqlangan']))
                except (ValueError, TypeError):
                    pass
        for b in (j.get('buyurtma') or []):
            uid, order = str(b.get('user_id') or ''), str(b.get('order') or '')
            if not uid or not order or _admin_mi(uid):   # 3490: Sheets'da qolgan admin qatori — xotiraga olinmaydi
                continue
            sheet_buy.add((uid, order))
            m = _mijoz_ochiq(uid)
            if ('b', uid, order) in _MIJOZ_SYNC:
                continue
            yozuv = {'order': order, 'ts': b.get('ts') or 0, 'holat': b.get('holat') or 'kutilmoqda', 'tovar': b.get('tovar') or [],
                     'jami': b.get('jami'), 'tur': b.get('tur') or '', 'ism': b.get('ism') or '', 'tel': b.get('tel') or '',
                     'til': b.get('til') or '', 'holat_ts': b.get('holat_ts'), 'bekor_ts': b.get('bekor_ts'),
                     'admin_xabar': b.get('admin_xabar') or ''}   # BUGUN295
            if 'chek' in b:   # BUGUN296: eski Apps Script ustunni bermaydi — shunda botdagi qiymat saqlanadi
                yozuv['chek'] = b.get('chek') or ''
            if 'tolov' in b:   # 3420: naqd belgisi
                yozuv['tolov'] = 'naqd' if b.get('tolov') == 'naqd' else ''
            if 'chek_ts' in b:   # BUGUN305: «To'landim» vaqti va eslatma belgisi — bot qayta yonsa ham qoladi
                yozuv['chek_ts'] = b.get('chek_ts')
                yozuv['chek_esl'] = b.get('chek_esl') or ''
            if 'yetkaz' in b:   # 3288: isbot / qabul / sharh (JSON matn yoki dict); buzuq — botdagi qiymat saqlanadi
                y = b.get('yetkaz') or {}
                try:
                    y = json.loads(y) if isinstance(y, str) and y else y
                except ValueError:
                    y = None
                if isinstance(y, dict):
                    yozuv['yetkaz'] = y
            if 'yetkazish' in b:   # 3312: eski Apps Script bermaydi — botdagi qiymat saqlanadi
                yozuv['yetkazish'] = b.get('yetkazish') or 0
                yozuv['jonatildi'] = bool(b.get('jonatildi'))
            if b.get('manba') in ('bot', 'sayt'):   # 3641
                yozuv['manba'] = b['manba']
            _buyurtma_joy_ol(b, yozuv)   # 3641: manzil / sovg'a / vaucher — qayta yonganda ham
            i = next((n for n, x in enumerate(m['buyurtma']) if x.get('order') == order), -1)
            if i >= 0:
                m['buyurtma'][i] = dict(m['buyurtma'][i], **yozuv)   # BUGUN295: faqat botdagi (nik, joy, _xabar) saqlanadi
            else:
                m['buyurtma'].append(yozuv)
        _admin_buyurtma_tozala()   # 3490: fayldan kelgan eski admin buyurtmalari ham — Sheets'ga qayta yozilmasin
        for uid, m in _MIJOZ.items():
            m['buyurtma'].sort(key=lambda x: x.get('ts') or 0, reverse=True)
            del m['buyurtma'][MIJOZ_BUYURTMA_MAX:]
            if uid not in sheet_tel and m['tels']:
                _mijoz_sync_belgila('t', uid)
            for x in m['buyurtma']:
                if (uid, x.get('order')) not in sheet_buy:
                    _mijoz_sync_belgila('b', uid, x.get('order'))
        _mijoz_saqlash()
        return len(_MIJOZ), sum(len(m['buyurtma']) for m in _MIJOZ.values())


_MIJOZ_YUKLANDI = threading.Event()   # 4266: Sheets → xotira muvaffaqiyatli bo'ldi (buyurtma_xabar_loop shuni kutadi)


def mijoz_sheet_yuklash(urinish=5):
    """Bot ishga tushganda (fon oqimida): Sheets → xotira. Apps Script uxlab turgan / eski bo'lsa — 5 marta urinadi."""
    if not _mijoz_sync_yoqilgan():
        return False
    for n in range(urinish):
        j = _kk_sheet('mijozHammasi', timeout=60)
        if j and j.get('ok'):
            mj, by = _mijoz_sheet_birlash(j)
            _MIJOZ_YUKLANDI.set()
            _bron_tikla_ochiq()   # 4868: deploydan keyin ochiq buyurtmalar broni qaytadi
            logger.info(f'mijoz: Sheets dan {mj} mijoz, {by} buyurtma yuklandi')
            return True
        time.sleep(10 * (n + 1))
    logger.error("mijoz: Sheets dan yuklab bo'lmadi (Apps Script mijozHammasi javob bermadi) — bo'sh xotira bilan davom etadi")
    return False


async def mijoz_sync_loop():
    """Bot ishga tushganda yuklaydi, keyin navbatni bo'shatib turadi."""
    await blok(mijoz_sheet_yuklash)
    keyingi = time.time() + 60
    while True:
        await asyncio.sleep(MIJOZ_SYNC_ORALIQ_S)
        if _mijoz_sync_yoqilgan() and not _MIJOZ_YUKLANDI.is_set() and time.time() > keyingi:   # 4266: yuklanmagan — qayta
            keyingi = time.time() + 60
            await blok(mijoz_sheet_yuklash, 1)
        if _MIJOZ_SYNC:
            try:
                if await blok(_mijoz_sync_yubor):
                    _MIJOZ_SYNC_HOL['oxirgi'] = time.time()
            except Exception as e:
                logger.error(f'mijoz sync: {type(e).__name__}')
        _mijoz_sync_ogoh()


def _mijoz_sync_ogoh():
    """5712: navbat MIJOZ_SYNC_OGOH_S dan beri bo'shamayapti — adminga bir marta (fonda)."""
    if not _MIJOZ_SYNC:
        _MIJOZ_SYNC_HOL['oxirgi'], _MIJOZ_SYNC_HOL['ogoh'] = time.time(), False
        return
    if not MIJOZ_SYNC_OGOH_S or _MIJOZ_SYNC_HOL['ogoh'] or time.time() - _MIJOZ_SYNC_HOL['oxirgi'] < MIJOZ_SYNC_OGOH_S:
        return
    _MIJOZ_SYNC_HOL['ogoh'] = True
    n = len(_MIJOZ_SYNC)
    logger.error(f'mijoz sync: {n} ta yozuv {MIJOZ_SYNC_OGOH_S // 60} daq Sheets\'ga yetmayapti')
    matn = f"⚠️ Sheets: {n} ta buyurtma yozuvi {MIJOZ_SYNC_OGOH_S // 60} daqiqadan beri yozilmayapti (Apps Script?)"
    asyncio.get_event_loop().run_in_executor(None, lambda: _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': matn}, urinish=2))


def _mijoz_ol(uid):
    return _MIJOZ.get(str(uid)) or {'tels': {}, 'buyurtma': []}


def _mijoz_ochiq(uid):
    m = _MIJOZ.get(str(uid))
    if m is None:
        m = _MIJOZ[str(uid)] = {'tels': {}, 'buyurtma': []}
    return m


def _tel_norm(tel):
    """Taqqoslash uchun: faqat raqamlar, oxirgi 9 tasi (+998 / 998 / 8 farqi yo'qoladi)."""
    r = re.sub(r'\D', '', str(tel or ''))
    return r[-9:] if len(r) >= 9 else r


def _tel_niqob(tel):
    """'+998 90 123 45 67' → '+998 ** *** 45 67' (oxirgi 4 raqam ochiq). Boshqa shakl — oxirgi 4 raqamdan boshqasi '*'."""
    r = re.sub(r'\D', '', str(tel or ''))
    if len(r) < 5:
        return '***'
    if len(r) == 12 and r.startswith('998'):
        return f'+998 ** *** {r[-4:-2]} {r[-2:]}'
    return '*' * (len(r) - 4) + ' ' + r[-4:]


def _tel_uz(tel):
    """BUGUN271: O'zbekiston raqami → '+998 90 123 45 67'; boshqa shakl — ''. Qabul: '+998901234567', '998 90 123-45-67', '901234567'."""
    r = re.sub(r'\D', '', str(tel or ''))
    if len(r) == 9:
        r = '998' + r
    if len(r) != 12 or not r.startswith('998') or r[3] == '0':
        return ''
    return f'+998 {r[3:5]} {r[5:8]} {r[8:10]} {r[10:]}'


def _mijoz_tels_javob(m):
    """Profil uchun raqamlar ro'yxati — faqat egasining o'ziga (imzo tekshirilgandan keyin) beriladi."""
    return [{'id': k, 'tel': m['tels'][k], 'niqob': _tel_niqob(m['tels'][k])} for k in _MIJOZ_TEL_TURLAR if m['tels'].get(k)]


def _mijoz_tel_qosh(uid, tel, manba):
    """Raqamni profilga yozadi. manba 'konkurs' — akkaunt raqami (Telegram'dan olingan, almashtiriladi);
    manba 'sotib' — akkaunt yo'q bo'lsa akkaunt; bo'lsa va boshqa raqam bo'lsa — yetkazish raqami (yangisi eskisini almashtiradi)."""
    tel = str(tel or '').strip()
    if len(re.sub(r'\D', '', tel)) < 9 or _mehmonmi(uid):   # 4897: mehmonda profil yo'q
        return
    with _MIJOZ_LOCK:
        t = _mijoz_ochiq(uid)['tels']
        if manba == 'konkurs':
            t['akkaunt'] = tel
            if _tel_norm(t.get('dostavka')) == _tel_norm(tel):
                t.pop('dostavka', None)
        elif not t.get('akkaunt'):
            t['akkaunt'] = tel
        elif _tel_norm(t['akkaunt']) != _tel_norm(tel):
            t['dostavka'] = tel
        _mijoz_saqlash()
        _mijoz_sync_belgila('t', uid)


def _mijoz_tovarlar(num, qolgan_nums, sonlar=None, ranglar=None, kel=None):
    """[{num, nom, narx, soni}] — e'lonlar serverdagi keshdan (mijoz yuborganiga ishonilmaydi). narx — 1 donasi (BUGUN236).
    BUGUN287: kelishilgan narx (havoladan) bo'lsa — narx o'sha, 'chegirma' — 1 donaga."""
    res = []
    for n in [num] + list(qolgan_nums):
        elon, models = elon_cache_get(n)
        if not elon:
            continue
        model = (models or {}).get(str(elon.get('specId', '') or ''), {})
        narx, cheg = _kel_narx(elon, kel)
        x = {'num': str(elon.get('num', n)), 'nom': _buyurtma_sarlavha(elon, model, ranglar), 'narx': narx,
             'soni': _buyurtma_soni(elon, sonlar, ranglar)}
        if cheg > 0:
            x['chegirma'] = cheg
        res.append(x)
    return res


_FOTO_RE = re.compile(r'https://([\w-]+\.)*(t\.me|telegram\.org)/\S+$')   # 3851: Telegram initData photo_url


def _mijoz_buyurtma_yoz(uid, order, num, qolgan_nums, ism, tel, joy, til='', sonlar=None, ranglar=None, nik='', kel=None, xabar=None,
                        sinov=False, foto=''):
    """/buyurtma (fon oqimida): raqam profilga + «Buyurtmalarim» yozuvi. BUGUN295: adminga xabar yuborilishidan OLDIN —
    admin_xabar 'kutilmoqda', _xabar — tayyor matn (yetmasa fon sikli shuni qayta yuboradi), joy — qayta yasash uchun.
    Sayt zaxirasidan (fon sikli) allaqachon qo'shilgan bo'lsa — matn qo'shiladi, xolos."""
    if sinov or _admin_mi(uid):   # 3490: admin — «Buyurtmalarim»ga ham, raqam profilga ham yozilmaydi
        return
    try:
        _mijoz_tel_qosh(uid, tel, 'sotib')
        tovar = _mijoz_tovarlar(num, qolgan_nums, sonlar, ranglar, kel)
        narxlar = [None if x['narx'] is None else x['narx'] * x['soni'] for x in tovar]
        vch = _vaucher_ch(kel)   # 3637
        if vch and narxlar:
            narxlar.append(-min(vch, sum(n for n in narxlar if n is not None)))
        with _MIJOZ_LOCK:
            m = _mijoz_ochiq(uid)
            bor = next((b for b in m['buyurtma'] if b.get('order') == order), None)
            if bor:
                if sinov and not bor.get('sinov'):   # 3394: zaxiradan oldin kelgan bo'lsa ham — sinov belgisi
                    bor['sinov'] = True
                    _mijoz_saqlash()
                if xabar and bor.get('admin_xabar') in _BUYURTMA_KUTADI:
                    bor['_xabar'] = xabar
                    _mijoz_saqlash()
                # 3301: zaxira — mijoz yuborgan tarkib edi · 3499: sayt zaxirasidan kelgan yozuv (manba 'sayt') — tarkib va jami
                # server hisobidan bir marta (zaxiradagi jami / havola narxi mijoz tomonidan kelgan bo'lishi mumkin edi)
                if (((kel or {}).get('_farq') or (bor.get('manba') == 'sayt' and not bor.get('jami_server'))
                     or (vch and not bor.get('vch')))
                        and bor.get('holat') == 'kutilmoqda' and not bor.get('sovga')):
                    bor.update(tovar=tovar, jami=None if (not narxlar or any(n is None for n in narxlar)) else round(sum(narxlar), 2),
                               jami_server=1, **({'vch': vch, 'vch_kod': kel['_vkod']['kod']} if vch else {}))
                    _mijoz_saqlash()
                    _mijoz_sync_belgila('b', uid, order)
                return
            if (kel or {}).get('_vaucher'):
                _VAUCHER_ISHLATGAN.add(str(uid))
            m['buyurtma'].insert(0, {
                'order': order, 'ts': time.time(), 'holat': 'kutilmoqda', 'tovar': tovar,
                'jami': None if (not narxlar or any(n is None for n in narxlar)) else round(sum(narxlar), 2),
                'tur': joy.get('tur') or '', 'ism': ism, 'tel': tel, 'til': til if til in ('uz', 'ru') else '',
                'nik': re.sub(r'[^\w.]', '', str(nik or ''))[:40], 'joy': dict(joy or {}),
                **({'foto': str(foto)[:300]} if _FOTO_RE.match(str(foto or '')) else {}),   # 3851
                'admin_xabar': 'kutilmoqda', **({'sinov': True} if sinov else {}),
                **({'vaucher': 1} if (kel or {}).get('_vaucher') else {}),   # 3638
                '_xabar': xabar, 'tolov': 'naqd' if (joy or {}).get('tolov') == 'naqd' else '',   # 3420
                **({'vch': vch, 'vch_kod': kel['_vkod']['kod']} if vch else {})})   # 3637: shaxsiy vaucher chegirmasi $ (jami ayirilgan)
            del m['buyurtma'][MIJOZ_BUYURTMA_MAX:]
            _mijoz_saqlash()
            _mijoz_sync_belgila('b', uid, order)
    except Exception as e:
        logger.error(f'mijoz_buyurtma_yoz: {e}')


async def mijoz_holat_endpoint(request):
    """BUGUN225: profil — raqamlar (akkaunt / yetkazish) va «Buyurtmalarim» ro'yxati. initData imzosi shart (401).
    BUGUN271: raqam to'liq ('tel') + eski 'niqob' (moslik); uid faqat imzodan — boshqa odamning raqami kelmaydi. Ism, joy YO'Q."""
    try:
        data = await request.json()
        uid = sorov_uid(data)   # 4863 (Owner #3000): brauzerda Telegram orqali kirgan mijoz — vebTok; o'z buyurtmalari saytda
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        with _MIJOZ_LOCK:
            m = _mijoz_ol(uid)
            tels = _mijoz_tels_javob(m)
            buyurtma = [{'order': b.get('order'), 'ts': b.get('ts'), 'holat': b.get('holat'), 'jami': b.get('jami'),
                         'tur': b.get('tur', ''), 'chek': b.get('chek') or '',   # 3259: chek holati (HH:MM · 'kut' · '')
                         'tolov': 'naqd' if _naqdmi(b) else '',   # 3420
                         'ck': _chek_imzo(b.get('order')),   # 3397: to'lov sahifasidan chek kaliti
                         'yetkaz': _yetkaz_javob(b),   # 3288: isbot · qabul · sharh
                         'yozolmaydi': bool((b.get('yetkaz') or {}).get('yoz')),   # 4895: bot mijozga yoza olmagan
                         'yetkazish': b.get('yetkazish') or 0, 'jonatildi': bool(b.get('jonatildi')),   # 3312
                         'tovar': [{'num': x.get('num'), 'nom': x.get('nom'), 'narx': x.get('narx'), 'soni': x.get('soni') or 1}
                                   for x in (b.get('tovar') or [])]}
                        for b in m['buyurtma']]
            saq = _saq_javob(m)
        return web.json_response({'ok': True, 'tels': tels, 'buyurtma': buyurtma, **saq})
    except Exception as e:
        logger.error(f'mijoz_holat_endpoint: {e}')
        return web.json_response({'error': 'xato'}, status=500)


SAQ_MAX = 300


def _saq_toza(a):
    """4898: e'lon raqamlari — takrorsiz, musbat, oxirgi SAQ_MAX tasi."""
    r = []
    for x in (a if isinstance(a, list) else []):
        if isinstance(x, bool) or not re.fullmatch(r'\d{1,8}', str(x)):
            continue
        n = int(x)
        if n > 0 and n not in r:
            r.append(n)
    return r[-SAQ_MAX:]


def _saq_tayyor():
    """Sheets hali o'qilmagan bo'lsa ro'yxat berilmaydi va olinmaydi: bo'sh ro'yxat mijoznikini o'chirib yubormasin."""
    return _MIJOZ_YUKLANDI.is_set() or not _mijoz_sync_yoqilgan()


def _saq_javob(m):
    """saq_yangi — bu akkauntda ro'yxat hali ochilmagan: sayt qurilmadagisini to'liq yuboradi."""
    if not _saq_tayyor():
        return {}
    return {'saqlangan': list(m.get('saq') or []), 'saq_yangi': 'saq' not in m}


async def saqlangan_endpoint(request):
    """4898: saqlangan e'lonlar akkauntda. {initData | vebTok, qosh: [raqam], ochir: [raqam]} → {ok, saqlangan}. uid faqat imzodan."""
    try:
        data = await request.json()
        uid = sorov_uid(data)
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        if not _saq_tayyor():
            return web.json_response({'error': 'band'}, status=503)
        qosh, ochir = _saq_toza(data.get('qosh')), set(_saq_toza(data.get('ochir')))
        with _MIJOZ_LOCK:
            m = _mijoz_ochiq(uid)
            yangi = _saq_toza([n for n in m.get('saq') or [] if n not in ochir] + qosh)
            if yangi != m.get('saq'):
                m['saq'] = yangi
                _mijoz_saqlash()
                _mijoz_sync_belgila('t', uid)
        return web.json_response({'ok': True, 'saqlangan': yangi})
    except Exception as e:
        logger.error(f'saqlangan_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def chek_yukla_endpoint(request):
    """3259: «Buyurtmalarim» dan chek. multipart: initData, order, fayl, izoh. 3386: fayl ham, izoh ham ixtiyoriy (hech narsasiz —
    adminga «chek yo'q»); fayl turi / o'lchami cheklanmaydi — Telegram olmasa natija 'katta' (forma > 60 MB — 413 'katta');
    rasmni sayt JPEG ga siqadi; eski sayt 'rasm' maydoni bilan ham ishlaydi.
    Imzo shart (401), uid faqat imzodan — boshqa odamning buyurtmasiga chek bo'lmaydi. Ketma-ket 15 soniyada bir marta (429).
    Javob: {'ok': natija == 'qabul', 'natija': …} (_chek_ilovadan). Holat / to'lovni bu yerda hech kim o'zgartirmaydi."""
    try:
        try:
            form = await request.post()
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({'error': 'katta'}, status=413)
        init = str(form.get('initData') or '')
        uid = check_init_data(init)
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        order = str(form.get('order') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order):
            return web.json_response({'error': 'order'}, status=400)
        f = form.get('fayl')
        if not hasattr(f, 'file'):
            f = form.get('rasm')
        rasm = f.file.read() if hasattr(f, 'file') else b''
        izoh = str(form.get('izoh') or '').strip()[:_CHEK_MATN_SIG]
        nom = getattr(f, 'filename', '') or 'chek'
        mime = getattr(f, 'content_type', '') or 'application/octet-stream'
        with _CHEK_ILOVA_QULF:
            hozir = time.time()
            if hozir - _CHEK_ILOVA_OXIRGI.get(uid, 0) < 15:
                return web.json_response({'error': 'band'}, status=429)
            _CHEK_ILOVA_OXIRGI[uid] = hozir
        try:
            user = json.loads(dict(urllib.parse.parse_qsl(init)).get('user') or '{}')
        except Exception:
            user = {}
        natija = await blok(_chek_tolovdan, uid, order, rasm, nom, mime, izoh, user if isinstance(user, dict) else {})   # 4895: bot yozolmasa ham chek adminga o'tadi
        if natija != 'qabul':
            with _CHEK_ILOVA_QULF:   # yetmagan chekni darhol qayta yuborsa bo'ladi
                _CHEK_ILOVA_OXIRGI.pop(uid, None)
        return web.json_response({'ok': natija == 'qabul', 'natija': natija})
    except Exception as e:
        logger.error(f'chek_yukla_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


# ═══ 3397: chek TO'LOV SAHIFASIDAN (nuqta-tech-tolov — tashqi sahifa, initData yo'q). Kalit — buyurtma raqamining HMAC'i
# (BOT_TOKEN dan): sayt /buyurtma va /mijoz_holat javobidan oladi, to'lov havolasiga &c= bo'lib qo'shadi. Kalitsiz birovning
# buyurtmasiga chek yuborib / holatini ko'rib bo'lmaydi. Yo'l — «Buyurtmalarim» dagi bilan AYNAN bir (_chek_ilovadan):
# mijoz bot chatiga fayl → adminga buyurtma sarlavhasi + «✅ To'lov keldi». Mijoz botni ochmagan bo'lsa (bot_yoq) — fayl
# to'g'ridan-to'g'ri adminga, xuddi shu sarlavha va tugmalar bilan; holat baribir «chek yuborildi».
def _chek_imzo(order):
    k = hashlib.sha256(b'chek-tolov:' + BOT_TOKEN.encode()).digest()
    return hmac.new(k, str(order or '').strip().upper().encode(), hashlib.sha256).hexdigest()[:16]


def _chek_kalit_togri(order, c):
    return bool(c) and hmac.compare_digest(_chek_imzo(order), str(c or '').strip().lower()[:16])


def _chek_uid_top(order):
    """Buyurtma raqami → (uid, yozuv nusxasi) | (None, None)."""
    with _MIJOZ_LOCK:
        for k, m in _MIJOZ.items():
            for b in (m or {}).get('buyurtma') or []:
                if b.get('order') == order:
                    try:
                        return int(k), dict(b)
                    except Exception:
                        return None, None
    return None, None


def _chek_tolovdan(uid, order, rasm=b'', nom='chek', mime='application/octet-stream', izoh='', user=None):
    """To'lov sahifasidan chek. Natija — _chek_ilovadan niki; 'bot_yoq' bo'lsa fayl adminga to'g'ridan-to'g'ri ('qabul')."""
    natija = _chek_ilovadan(uid, user or {}, order, rasm, nom, mime, izoh)
    if natija != 'bot_yoq':
        return natija
    with _MIJOZ_LOCK:
        b = next((x for x in _chek_buyurtmalar(uid) if x.get('order') == order), None)
        b = dict(b) if b else None
    if not b:
        return 'topilmadi'
    matn = _chek_admin_matn(b, soz=_chek_qisqa(izoh, _CHEK_IZOH_SIG))
    tolandi = _HOLAT_ADMIN['tolandi']
    klava = {'inline_keyboard': [[{'text': 'Mijozga yozish', 'url': f'tg://user?id={uid}'}],
                                 [{'text': f'{tolandi[0]} {tolandi[1]}', 'callback_data': f'bh:tolandi:{uid}:{order}'}]]}
    p = {'chat_id': ADMIN_ID, 'caption': matn, 'parse_mode': 'HTML', 'reply_markup': klava}
    j, r = None, 'xato'
    if rasm[:3] == bytes((0xFF, 0xD8, 0xFF)) and len(rasm) <= 5 * 1024 * 1024:
        r, j = _kk_tg('sendPhoto', p, files={'photo': (_chek_fayl_nomi(nom), rasm, 'image/jpeg')}, timeout=60, urinish=2)
    if r == 'xato':
        r, j = _kk_tg('sendDocument', p, files={'document': (_chek_fayl_nomi(nom), rasm,
                                                              str(mime or 'application/octet-stream')[:100])},
                      timeout=180, urinish=2)
    if r == 'xato' and _chek_tg_katta(j):
        return 'katta'
    if r not in ('yuborildi', 'noaniq'):
        return 'xato'
    x = (j or {}).get('result') or {}
    if r == 'yuborildi':
        _admin_xb_yoz(uid, order, x.get('message_id'), True, *_html_b_ents(matn))
    fid = (((x.get('photo') or [{}])[-1]).get('file_unique_id') or (x.get('document') or {}).get('file_unique_id') or '')
    _chek_belgi(uid, order, chek=_kk_vaqt(time.time())[-5:],
                chek_fid=(([fid] if fid else []) + list(b.get('chek_fid') or []))[:10])
    _mch_belgi(uid, order, x)
    return 'qabul'


def _chek_tolov_holat(b):
    """To'lov sahifasiga: '' (chek yo'q) · 'yuborildi' · 'tolandi' (admin tasdiqladi / yo'lda…) · 'bekor'."""
    h = b.get('holat')
    if h == 'bekor':
        return 'bekor'
    if not _tolov_kut(b):
        return 'tolandi'
    return 'yuborildi' if b.get('chek') and b.get('chek') != 'kut' else ''


async def chek_tolov_endpoint(request):
    """3397: to'lov sahifasidan chek. multipart: order, c (kalit), fayl, izoh — fayl ham, izoh ham ixtiyoriy (3386 kabi).
    Kalit noto'g'ri — 403; raqam topilmasa — 404; bir buyurtmaga 15 soniyada bir marta (429).
    Javob: {'ok': natija == 'qabul', 'natija': …, 'holat': …}."""
    try:
        try:
            form = await request.post()
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({'error': 'katta'}, status=413)
        order = str(form.get('order') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order):
            return web.json_response({'error': 'order'}, status=400)
        if not _chek_kalit_togri(order, form.get('c')):
            return web.json_response({'error': 'kalit'}, status=403)
        uid, _ = _chek_uid_top(order)
        if not uid:
            return web.json_response({'ok': False, 'natija': 'topilmadi'}, status=404)
        f = form.get('fayl')
        rasm = f.file.read() if hasattr(f, 'file') else b''
        izoh = str(form.get('izoh') or '').strip()[:_CHEK_MATN_SIG]
        nom = getattr(f, 'filename', '') or 'chek'
        mime = getattr(f, 'content_type', '') or 'application/octet-stream'
        kalit = ('tolov', order)
        with _CHEK_ILOVA_QULF:
            hozir = time.time()
            if hozir - _CHEK_ILOVA_OXIRGI.get(kalit, 0) < 15:
                return web.json_response({'error': 'band'}, status=429)
            _CHEK_ILOVA_OXIRGI[kalit] = hozir
        natija = await blok(_chek_tolovdan, uid, order, rasm, nom, mime, izoh)
        if natija != 'qabul':
            with _CHEK_ILOVA_QULF:
                _CHEK_ILOVA_OXIRGI.pop(kalit, None)
        _, b = _chek_uid_top(order)
        return web.json_response({'ok': natija == 'qabul', 'natija': natija, 'holat': _chek_tolov_holat(b or {})})
    except Exception as e:
        logger.error(f'chek_tolov_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def chek_holat_endpoint(request):
    """3397: to'lov sahifasi qayta ochilsa — chek holati. {order, c} → {'ok', 'holat'} (_chek_tolov_holat)."""
    try:
        data = await request.json()
        order = str(data.get('order') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order) or not _chek_kalit_togri(order, data.get('c')):
            return web.json_response({'error': 'kalit'}, status=403)
        _, b = _chek_uid_top(order)
        if not b:
            return web.json_response({'ok': False, 'holat': ''}, status=404)
        return web.json_response({'ok': True, 'holat': _chek_tolov_holat(b)})
    except Exception as e:
        logger.error(f'chek_holat_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def tolov_qadam_endpoint(request):
    """4896: to'lov sahifasidagi qadam (navigator.sendBeacon, text/plain JSON). {o, c, q: kod, t: ms} — c kaliti mos bo'lmasa 403,
    q ro'yxatda bo'lmasa 400, chek (_QADAM_SOROV_MAX) dan oshsa 429. Sahifa javobni kutmaydi. t — brauzer vaqti: 3 daqiqadan
    eski yoki kelajakdagi bo'lsa server vaqti olinadi (bot uyg'onguncha kechikkan so'rov to'g'ri vaqtda tursin)."""
    try:
        if (request.content_length or 0) > 1000:
            return web.json_response({'error': 'katta'}, status=413)
        data = await request.json()
        order = str(data.get('o') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order) or not _chek_kalit_togri(order, data.get('c')):
            return web.json_response({'error': 'kalit'}, status=403)
        kod = data.get('q')
        if not isinstance(kod, str) or kod not in _QADAMLAR:
            return web.json_response({'error': 'qadam'}, status=400)
        uid, b = _chek_uid_top(order)
        if not b:
            return web.json_response({'ok': False}, status=404)
        _QADAM_SON[order] = _QADAM_SON.get(order, 0) + 1
        if _QADAM_SON[order] > _QADAM_SOROV_MAX:
            return web.json_response({'error': 'kop'}, status=429)
        hozir, t = time.time(), data.get('t')
        ts = t / 1000 if isinstance(t, (int, float)) and hozir - 180 <= t / 1000 <= hozir + 5 else hozir
        ok = await blok(_qadam_yoz, uid, order, kod, int(ts))
        if ok and order not in _QADAM_KECH and (b.get('holat') or 'kutilmoqda') == 'kutilmoqda' and b.get('admin_xb'):
            _QADAM_KECH[order] = asyncio.create_task(_qadam_xabar_kech(uid, order))
        return web.json_response({'ok': bool(ok)})
    except Exception as e:
        logger.error(f'tolov_qadam_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def mijoz_tel_endpoint(request):
    """BUGUN271: profil — yetkazish raqamini o'zgartirish. {initData, tel}. Imzo shart (401), uid faqat imzodan; raqam
    +998 XX XXX XX XX bo'lmasa — 400. Akkaunt raqami bilan bir xil bo'lsa — alohida yetkazish raqami olib tashlanadi (akkaunt
    raqamining o'zi ishlatiladi). Akkaunt raqami (Telegram) bu yerda o'zgarmaydi. Javob — /mijoz_holat dagi 'tels'."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        tel = _tel_uz(data.get('tel', ''))
        if not tel:
            return web.json_response({'error': 'format'}, status=400)
        with _MIJOZ_LOCK:
            m = _mijoz_ochiq(uid)
            if m['tels'].get('akkaunt') and _tel_norm(m['tels']['akkaunt']) == _tel_norm(tel):
                m['tels'].pop('dostavka', None)
            else:
                m['tels']['dostavka'] = tel
            _mijoz_saqlash()
            _mijoz_sync_belgila('t', uid)
            tels = _mijoz_tels_javob(m)
        return web.json_response({'ok': True, 'tels': tels})
    except Exception as e:
        logger.error(f'mijoz_tel_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


def _bekor_adminga(uid, b, bosh_nums):
    """Fon oqimida: adminga «❌ mijoz bekor qildi»."""
    try:
        tovar = ''.join(f"{i}. {html_escape(x.get('nom') or '—')} · №{html_escape(x.get('num') or '')}\n"
                        for i, x in enumerate(b.get('tovar') or [], 1))
        matn = (f"❌ <b>Mijoz buyurtmani bekor qildi</b> №{html_escape(b.get('order', ''))}\n\n{tovar}\n"
                f"👤 {html_escape(b.get('ism', '') or '—')}\n📞 {html_escape(b.get('tel', '') or '—')}\n"
                f"🔓 Bron bekor: {', '.join('№' + html_escape(n) for n in bosh_nums) or '—'}\n"
                f"🕒 {_kk_vaqt(time.time())}")
        r = req.post(f'{TG_API}/sendMessage', json={
            'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML',
            'reply_markup': {'inline_keyboard': [[{'text': 'Mijozga yozish', 'url': f'tg://user?id={uid}'}]]},
        }, timeout=10).json()
        if not r.get('ok'):
            logger.error(f"bekor adminga: {r.get('description')}")
    except Exception as e:
        logger.error(f'bekor adminga: {e}')


def _buyurtma_bekor(uid, order, admin=False):
    """Faqat «kutilmoqda» buyurtma → «bekor»; shu buyurtmaning broni bo'shaydi. Ombor soni o'zgarmaydi — kutilmoqda buyurtma
    sotuv yozmagan (sotuv to'lov / topshirishda). 5710: admin=True — admin saytdan (adminga «mijoz bekor qildi» xabari ketmaydi).
    Event loop ichidan chaqiriladi. Qaytaradi (javob, http holat)."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return {'error': 'Topilmadi'}, 404
        if b.get('holat') == 'bekor':
            return {'ok': True, 'holat': 'bekor', 'takror': True}, 200
        if b.get('holat') != 'kutilmoqda':
            return {'error': 'Bekor qilib bolmaydi'}, 409
        b['holat'] = 'bekor'
        b['bekor_ts'] = b['holat_ts'] = time.time()
        if admin:
            b['bekor_kim'] = 'admin'
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        nusxa = dict(b)
    asyncio.create_task(_admin_xb_holat(uid, order, nusxa))   # epaqa: admin xabarlarida «✅ To'lov keldi» / bron qolmasin
    bosh = []
    for x in (b.get('tovar') or []):
        n = str(x.get('num') or '')
        br = _BRON.get(n)
        if br and br.get('order') == order and br.get('uid') == uid:
            _BRON.pop(n, None)
            bosh.append(n)
    if bosh:
        _bron_saqlash()
    if not admin:
        asyncio.get_event_loop().run_in_executor(None, _bekor_adminga, uid, b, bosh)
    return {'ok': True, 'holat': 'bekor', 'bron': bosh}, 200


async def buyurtma_bekor_endpoint(request):
    """BUGUN225: mijoz «Buyurtmalarim» da «Bekor qilish» bosdi. Faqat o'z buyurtmasi, faqat «kutilmoqda» holatida.
    Bron (shu buyurtmaniki) bekor bo'ladi, adminga «❌ mijoz bekor qildi». Takror bosish — zarari yo'q (ikkinchi xabar ketmaydi)."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        order = str(data.get('order', '') or '').strip().upper()
        if not re.fullmatch(r'[A-Z0-9]{4,12}', order):
            return web.json_response({'error': 'Buyurtma raqami notogri'}, status=400)
        j, st = _buyurtma_bekor(uid, order, admin=False)
        return web.json_response(j, status=st)
    except Exception as e:
        logger.error(f'buyurtma_bekor_endpoint: {e}')
        return web.json_response({'error': 'xato'}, status=500)


# ══ 3288: yetkazish — 🚚 Yo'lga chiqdi (isbot) → 📦 Qabul qilindi → ⭐ Sharh → 🔒 Yopildi ══
# Owner 2026-10-30: admin yetkazishga borgach chek rasmini yoki Yandex havolasini saytga yuklaydi → «Yo'lga chiqdi», mijozga
# boradi; mijoz «✅ Qabul qilib oldim» ni bosadi (unutsa — admin o'zi); so'ng sharh qoldiradi → buyurtma yopiladi (yoki admin
# yopadi). Yozuvda 'yetkaz' (dict): isbot {tur 'rasm' (fid — Telegram file_id) | 'havola' (url), ts} · qabul_kim 'mijoz' |
# 'admin' · qabul_ts · sharh {baho 1–5, matn, ts} · yop_kim · yop_ts. Sheets «yetkaz» ustuni — JSON. To'lov / chek mantiqi bu
# yerda o'zgarmaydi. 3262 (sharh / baho) shu /buyurtma_sharh ni ishlatadi.
_YETKAZ_AMAL = {'isbot': 'yolda', 'qabul': 'yetkazildi', 'yop': 'yopildi', 'sharh': 'yopildi'}
_SHARH_MATN_MAX = 500
# 3262: sharh / baho. Oqim: «📦 Yetkazildi» dan 3 kun o'tib bot bir marta so'raydi (yulduz tugmalari) → matn 30 daqiqagacha → adminga bitta
# xabar → «✅ Chiqarish» → saytda. Sayt «Buyurtmalarim» dan kelgan sharh ham shu yerga tushadi (faqat adminga darhol ketadi).
# yetkaz.sharh: baho · matn · ts · num · spec · model · ism (qisqa) · bot (botdan keldi) · mod_ts ·
# hol: yoz (admin xabari hali yo'q) · x (yuborilmoqda) · mod (admin qarorini kutadi) · chiqdi · rad. Hol yo'q — 3262 dan oldingi sharh.
# yetkaz.baho_sor: so'ralgan vaqt · 'blok' (mijoz botni to'xtatgan) — Render qayta yonsa ham ikki marta so'ralmaydi.
SHARH_SOR_S = 3 * 86400
SHARH_MATN_KUT_S = 1800
# 3262.1 (Owner: «hozircha sharhlar yo'q bo'lib tursin»): matnli sharh o'chiq — bot faqat 1–5 ⭐ so'raydi, matnga taklif yo'q, yulduz
# bosilgach adminga darhol; sayt /buyurtma_sharh matnni olmaydi. Yoqish: True + saytda sayt/js/06-detal.js SHARH_MATN=true.
SHARH_MATN = False
SHARH_ORALIQ_S = 600
SHARH_SOR_MAX = 20   # bir tekshiruvda nechta mijozga so'rov
SHARH_BOSHI = 1793451600   # 2026-10-31 18:00 Toshkent: bundan oldin yetkazilganlardan so'ralmaydi (eski mijozlarga birdan xabar ketmasin)
_SHARH_YOMON = re.compile(r"\b(jalab|qotoq|qo'taq|gandon|ahmoq|сука|бля|хуй|хуе|пизд|ебан|ёбан|мудак)", re.I)   # faqat belgi — qaror adminda
_ISBOT_HAVOLA_RE = re.compile(r'https://[^\s<>"\']{3,500}')
_ISBOT_RASM_MAX = 5 * 1024 * 1024
_ADMIN_BUYURTMA_MAX = 300   # admin ro'yxatida oxirgi buyurtmalar


def _yetkaz_javob(b):
    """Saytga: isbot (tur, url / rasm bor) · qabul_kim · qabul_ts · sharh · yop_kim. file_id tashqariga chiqmaydi."""
    y = b.get('yetkaz') or {}
    r = {}
    i = y.get('isbot') or {}
    if i.get('tur') == 'havola' and i.get('url'):
        r['isbot'] = {'tur': 'havola', 'url': i['url'], 'ts': i.get('ts')}
    elif i.get('tur') == 'rasm' and i.get('fid'):
        r['isbot'] = {'tur': 'rasm', 'ts': i.get('ts')}
    if y.get('qabul_kim'):
        r['qabul_kim'], r['qabul_ts'] = y['qabul_kim'], y.get('qabul_ts')
    if isinstance(y.get('sharh'), dict):
        s = y['sharh']
        r['sharh'] = {'baho': s.get('baho'), 'matn': s.get('matn') or '', 'ts': s.get('ts')}
    if y.get('yop_kim'):
        r['yop_kim'] = y['yop_kim']
    return r


def _buyurtma_yetkaz(uid, order, amal, kim, isbot=None, sharh=None):
    """Bitta qulf ostida bosqichni yozadi. amal: 'isbot' (→ yolda; qayta yuklansa — almashadi) · 'qabul' (→ yetkazildi) ·
    'yop' (→ yopildi) · 'sharh' (→ yopildi; admin yopgan bo'lsa ham sharh yoziladi). kim: 'mijoz' | 'admin'.
    Mijoz faqat «yolda» dan qabul qila oladi, sharh — qabul qilingandan keyin. Admin oldinga suradi (bot tugmalari kabi).
    Qaytaradi (kod, nusxa): 'ok' · 'eski' (allaqachon) · 'erta' (bosqich hali emas) · 'bekor' · 'topilmadi'."""
    yangi = _YETKAZ_AMAL[amal]
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return 'topilmadi', None
        if b.get('holat') == 'bekor':
            return 'bekor', dict(b)
        eski = b.get('holat') if b.get('holat') in _HOLAT_TARTIB else 'kutilmoqda'
        i, j = _HOLAT_TARTIB.index(eski), _HOLAT_TARTIB.index(yangi)
        y = dict(b.get('yetkaz') or {})
        hozir = time.time()
        if amal == 'isbot':
            if i > j:
                return 'eski', dict(b)
            y['isbot'] = dict(isbot, ts=hozir)
        elif amal == 'qabul':
            if i >= j:
                return 'eski', dict(b)
            if kim == 'mijoz' and eski != 'yolda':
                return 'erta', dict(b)
            y['qabul_kim'], y['qabul_ts'] = kim, hozir
        elif amal == 'sharh':
            if y.get('sharh'):
                return 'eski', dict(b)
            if i < _HOLAT_TARTIB.index('yetkazildi'):
                return 'erta', dict(b)
            y['sharh'] = dict(sharh, ts=hozir)
        else:
            if i >= j:
                return 'eski', dict(b)
            y['yop_kim'], y['yop_ts'] = kim, hozir
        _olg_belgi(b, y, eski, yangi)
        b['yetkaz'] = y
        if j > i:
            b['holat'], b['holat_ts'] = yangi, hozir
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        if amal == 'sharh':
            _mijoz_sync_belgila('s', uid, order)   # 3262: «Sharhlar» varag'i
        return 'ok', dict(b)


def _yetkaz_adminga(uid, b, amal):
    """Fon oqimida: mijoz qabul qildi — adminga qisqa xabar (sharh — _sharh_adminga)."""
    try:
        o = html_escape(b.get('order', ''))
        matn = f"📦 <b>Mijoz qabul qildi</b> №{o}\n👤 {html_escape(b.get('ism', '') or '—')}"
        _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': {
            'inline_keyboard': [[{'text': 'Mijozga yozish', 'url': f'tg://user?id={uid}'}]]}}, urinish=2)
    except Exception as e:
        logger.error(f'yetkaz adminga: {type(e).__name__}')


def _sharh_ism(ism):
    """«Abdurahmon Sobirov» → «Abdurahmon S.» (saytga shu chiqadi); to'liq ism, raqam — yo'q."""
    q = re.sub(r"[^\w'’ -]|\d|_", ' ', str(ism or '')).split()
    return (q[0][:20] + (f' {q[1][0].upper()}.' if len(q) > 1 else '')) if q else ''


def _sharh_tovar(b):
    """Buyurtmaning eng qimmat tovari → {num, spec, model}. Sekin bo'lishi mumkin (Sheets) — qulf ostida chaqirilmaydi.
    Nega spec: sharh modelga bog'lanadi — e'lon sotilsa ham shu modelning boshqa e'lonlarida ko'rinadi."""
    def narx(x):
        try:
            return float(x.get('narx') or 0)
        except (TypeError, ValueError):
            return 0
    t = max(b.get('tovar') or [{}], key=narx)
    num, spec, model = str(t.get('num') or ''), '', str(t.get('nom') or '')
    try:
        e, md = elon_cache_get(num) if num else (None, {})
        if e:
            spec = str(e.get('specId') or '')
            model = model_display_name((md or {}).get(spec), 'uz') or model
    except Exception as e:
        logger.error(f'sharh tovar: {type(e).__name__}')
    return {'num': num, 'spec': spec, 'model': model[:120]}


def _sharh_buyurtma(uid, order):
    """Qulf ostida chaqiriladi: (buyurtma, yetkaz.sharh) — yo'q bo'lsa (None, None)."""
    b = next((x for x in (_MIJOZ.get(str(uid)) or {}).get('buyurtma', []) if x.get('order') == order), None)
    return (b, (b.get('yetkaz') or {}).get('sharh')) if b else (None, None)


def _sharh_yoz(uid, order, baho, matn, bot=False):
    """Bot va sayt yo'li uchun bitta yozuv. Qaytaradi — _buyurtma_yetkaz natijasi (kod, nusxa). Bloklaydi (e'lon keshi)."""
    with _MIJOZ_LOCK:
        b, _ = _sharh_buyurtma(uid, order)
        b = dict(b) if b else {}
    sharh = dict(_sharh_tovar(b), baho=baho, matn=matn, ism=_sharh_ism(b.get('ism')), hol='yoz', **({'bot': 1} if bot else {}))
    return _buyurtma_yetkaz(uid, order, 'sharh', 'mijoz', sharh=sharh)


def _sharh_yangila(uid, order, shart=None, **maydon):
    """yetkaz.sharh maydonlarini o'zgartiradi (shart — faqat shu `hol` da). Qaytaradi — buyurtma nusxasi yoki None."""
    with _MIJOZ_LOCK:
        b, s = _sharh_buyurtma(uid, order)
        if not s or (shart and s.get('hol') != shart):
            return None
        s.update(maydon)
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        _mijoz_sync_belgila('s', uid, order)
        return dict(b)


def _sharh_sheet_dict(uid, b):
    """Bitta sharh → Apps Script `sharhYoz` ma'lumoti (3262 dan oldingi sharh — None)."""
    s = (b.get('yetkaz') or {}).get('sharh') or {}
    if not s.get('hol'):
        return None
    return {'order': b.get('order'), 'user_id': str(uid), 'num': s.get('num') or '', 'specId': s.get('spec') or '',
            'model': s.get('model') or '', 'baho': s.get('baho'), 'matn': s.get('matn') or '', 'ism': s.get('ism') or '',
            'til': b.get('til') or '', 'ts': s.get('ts'), 'mod_ts': s.get('mod_ts') or '',
            'holat': s['hol'] if s['hol'] in ('chiqdi', 'rad') else 'kutilmoqda'}


def _sharh_admin_klava(uid, order, hol):
    qator = []
    if hol != 'chiqdi':
        qator.append({'text': '✅ Chiqarish', 'callback_data': f'shm:ok:{uid}:{order}'})
    if hol == 'chiqdi':
        qator.append({'text': '🙈 Yashirish', 'callback_data': f'shm:rad:{uid}:{order}'})
    elif hol != 'rad':
        qator.append({'text': '❌ Chiqarmaslik', 'callback_data': f'shm:rad:{uid}:{order}'})
    return {'inline_keyboard': [qator, [{'text': '✍️ Mijozga yozish', 'url': f'tg://user?id={uid}'}]]}


def _sharh_admin_matn(b, s):
    baho, matn = int(s.get('baho') or 0), s.get('matn') or ''
    belgi = (["⚠️ Past baho"] if baho <= 2 else []) + (["⚠️ Yomon so'z bor"] if _SHARH_YOMON.search(matn) else [])
    model = f" · {html_escape(s['model'])}" if s.get('model') else ''
    return (''.join(f'{x}\n' for x in belgi) +
            f"⭐ <b>Yangi baho</b> — №{html_escape(b.get('order', ''))}{model} · {'★' * baho}{'☆' * (5 - baho)}\n" +
            (f"«{html_escape(matn)}»\n" if matn else "(matnsiz)\n") +
            f"👤 {html_escape(s.get('ism') or '—')}\n🔒 Buyurtma yopildi\n\nSaytga faqat «✅ Chiqarish» dan keyin chiqadi.")


def _sharh_adminga(uid, order, qayta=False):
    """Adminga moderatsiya xabari — BITTA. 'x' bilan band qilinadi; aniq rad etilsa — sikl keyin qayta yuboradi.
    qayta — sikl: yuborish orasida bot o'chib, 'x' da qolib ketgani ham olinadi. Natija: _kk_tg natijasi yoki ''."""
    with _MIJOZ_LOCK:
        b, s = _sharh_buyurtma(uid, order)
        if not s or s.get('hol') not in (('yoz', 'x') if qayta else ('yoz',)):
            return ''
        s['hol'] = 'x'
        _mijoz_saqlash()
        b, s = dict(b), dict(s)
    natija, _ = _kk_tg('sendMessage', {'chat_id': ADMIN_ID, 'text': _sharh_admin_matn(b, s), 'parse_mode': 'HTML',
                                       'reply_markup': _sharh_admin_klava(uid, order, 'mod')}, urinish=2)
    _sharh_yangila(uid, order, hol='mod' if natija in ('yuborildi', 'noaniq') else 'yoz')
    return natija


def _sharh_til(b, uz, ru):
    til = b.get('til')
    return uz if til == 'uz' else ru if til == 'ru' else f'{uz}\n\n{ru}'


def _sharh_sor_matn(b, model):
    o, m = html_escape(b.get('order', '')), f" — {html_escape(model)}" if model else ''
    return _sharh_til(b, f"📦 <b>Buyurtma №{o}</b>{m}\nXarid yoqdimi? 1 dan 5 gacha baholang — boshqa xaridorlarga yordam beradi.",
                      f"📦 <b>Заказ №{o}</b>{m}\nКак вам покупка? Оцените от 1 до 5 — это поможет другим покупателям.")


def _sharh_sor_klava(order):
    return {'inline_keyboard': [[{'text': f'{n}⭐', 'callback_data': f'bb:{n}:{order}'} for n in range(1, 6)]]}


def _sharh_sor_belgi(uid, order, qiymat):
    with _MIJOZ_LOCK:
        b, _ = _sharh_buyurtma(uid, order)
        if not b:
            return
        y = dict(b.get('yetkaz') or {})
        if qiymat:
            y['baho_sor'] = qiymat
        else:
            y.pop('baho_sor', None)
        b['yetkaz'] = y
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)


def _sharh_sor_kerak(b, hozir):
    y = b.get('yetkaz') or {}
    ts = float(b.get('holat_ts') or 0)
    return (b.get('holat') == 'yetkazildi' and not y.get('sharh') and not y.get('baho_sor') and ts >= SHARH_BOSHI
            and hozir - ts >= SHARH_SOR_S)


def _sharh_ish(hozir=None):
    """Bir tekshiruv: 30 daqiqa o'tgan sharhlar → adminga; 3 kun o'tgan buyurtmalar → mijozga (10:00–20:00). Qaytaradi — (admin, mijoz)."""
    hozir = int(hozir if hozir is not None else time.time())
    if _chek_tun(hozir):
        return 0, 0
    kunduz = 10 <= int(_kk_vaqt(hozir)[11:13]) < 20
    adm, sor = [], []
    with _MIJOZ_LOCK:
        for uid, m in list(_MIJOZ.items()):
            for b in m.get('buyurtma', []):
                s = (b.get('yetkaz') or {}).get('sharh') or {}
                yosh = hozir - float(s.get('ts') or 0)
                if (s.get('hol') == 'yoz' and yosh >= SHARH_MATN_KUT_S) or (s.get('hol') == 'x' and yosh >= 2 * SHARH_MATN_KUT_S):
                    adm.append((uid, b.get('order')))
                elif kunduz and _sharh_sor_kerak(b, hozir):
                    sor.append((uid, b.get('order')))
    n_adm = sum(1 for uid, order in adm if _sharh_adminga(uid, order, qayta=True) in ('yuborildi', 'noaniq'))
    n_sor = 0
    for uid, order in sor[:SHARH_SOR_MAX]:
        with _MIJOZ_LOCK:   # yuborishdan oldin qayta tekshiramiz va band qilamiz — ikki marta ketmasin
            b, _ = _sharh_buyurtma(uid, order)
            if not b or not _sharh_sor_kerak(b, hozir):
                continue
            b = dict(b)
        _sharh_sor_belgi(uid, order, hozir)
        natija, _ = _kk_tg('sendMessage', {'chat_id': uid, 'text': _sharh_sor_matn(b, _sharh_tovar(b)['model']), 'parse_mode': 'HTML',
                                           'reply_markup': _sharh_sor_klava(order)}, urinish=2)
        if natija == 'bloklagan':
            _sharh_sor_belgi(uid, order, 'blok')
        elif natija == 'xato':
            _sharh_sor_belgi(uid, order, '')   # aniq ketmadi — keyingi tekshiruvda qayta
        else:
            n_sor += 1
    return n_adm, n_sor


async def sharh_loop():
    """3262: har 10 daqiqada — baho so'rash va kechikkan sharhlarni adminga yuborish."""
    await asyncio.sleep(150)   # ishga tushganda avval mijoz_sync_loop Sheets'dan yuklab olsin
    while True:
        try:
            await blok(_sharh_ish)
        except Exception as e:
            logger.error(f'sharh_loop: {type(e).__name__}')
        try:
            await blok(_qarz_eslat)   # 4895
        except Exception as e:
            logger.error(f'qarz_eslat: {type(e).__name__}')
        await asyncio.sleep(SHARH_ORALIQ_S)


def _sharh_kutyapti(uid, hozir=None):
    """Mijozdan sharh matni kutilayotgan buyurtma ('' — yo'q). Xotira emas, yozuvning o'zi: bot qayta yonsa ham ishlaydi."""
    if not SHARH_MATN:
        return ''   # 3262.1: matn kutilmaydi — mijoz yozgani oddiy xabar bo'lib qoladi
    hozir = hozir if hozir is not None else time.time()
    with _MIJOZ_LOCK:
        for b in (_MIJOZ.get(str(uid)) or {}).get('buyurtma', []):
            s = (b.get('yetkaz') or {}).get('sharh') or {}
            if s.get('bot') and s.get('hol') == 'yoz' and hozir - float(s.get('ts') or 0) < SHARH_MATN_KUT_S:
                return b.get('order')
    return ''


def _sharh_rahmat(b):
    if not SHARH_MATN:
        return _sharh_til(b, "Rahmat, bahoingiz qabul qilindi.", "Спасибо, ваша оценка принята.")
    return _sharh_til(b, "Rahmat, fikringiz qabul qilindi — tekshiruvdan so'ng saytda chiqadi.",
                      "Спасибо, отзыв принят — после проверки он появится на сайте.")


def _sharh_tugma_ish(uid, chat, msg_id, data):
    """Mijoz: bb:<n>:<order> (yulduz) · bbn:<order> («Yozmayman») — xabar o'sha joyida o'zgaradi."""
    q = data.split(':')
    if q[0] == 'bb' and len(q) == 3 and q[1] in ('1', '2', '3', '4', '5'):
        kod, b = _sharh_yoz(uid, q[2], int(q[1]), '', bot=True)
        if kod == 'ok':
            n = int(q[1])
            yul = '★' * n + '☆' * (5 - n)
            if not SHARH_MATN:   # 3262.1: matn taklifi va «Yozmayman» yo'q — baho adminga darhol
                _sharh_adminga(uid, q[2])
                matn, klava = _sharh_til(b, f"Rahmat! {yul}\nBahoingiz qabul qilindi.", f"Спасибо! {yul}\nВаша оценка принята."), None
                _kk_tg('editMessageText', {'chat_id': chat, 'message_id': msg_id, 'text': matn, 'parse_mode': 'HTML'}, urinish=2)
                return
            matn = _sharh_til(b, f"Rahmat! {yul}\nXohlasangiz, bir-ikki gap yozing (nima yoqdi, nima yoqmadi). Yozmasangiz ham bo'ladi.",
                              f"Спасибо! {yul}\nЕсли хотите, напишите пару слов (что понравилось, что нет). Можно и без отзыва.")
            tu = 'Yozmayman' if b.get('til') == 'uz' else 'Пропустить' if b.get('til') == 'ru' else 'Yozmayman / Пропустить'
            klava = {'inline_keyboard': [[{'text': tu, 'callback_data': f'bbn:{q[2]}'}]]}
        elif kod == 'eski':
            matn, klava = _sharh_til(b, "Bu buyurtma allaqachon baholangan. Rahmat!", "Этот заказ уже оценён. Спасибо!"), None
        else:
            return
    elif q[0] == 'bbn' and len(q) == 2:
        with _MIJOZ_LOCK:
            b, s = _sharh_buyurtma(uid, q[1])
            b = dict(b) if s else None
        if not b:
            return
        _sharh_adminga(uid, q[1])
        matn, klava = _sharh_rahmat(b), None
    else:
        return
    _kk_tg('editMessageText', {'chat_id': chat, 'message_id': msg_id, 'text': matn, 'parse_mode': 'HTML',
                               **({'reply_markup': klava} if klava else {})}, urinish=2)


def _sharh_matn_qabul(uid, order, matn):
    """Mijoz yozgan matn → sharhga, keyin adminga. Muddat o'tib ketgan / allaqachon yuborilgan — jim."""
    b = _sharh_yangila(uid, order, shart='yoz', matn=re.sub(r'\s+', ' ', str(matn or '')).strip()[:_SHARH_MATN_MAX])
    if not b:
        return
    _sharh_adminga(uid, order)
    _kk_tg('sendMessage', {'chat_id': uid, 'text': _sharh_rahmat(b), 'parse_mode': 'HTML'}, urinish=2)


def _sharh_mod_ish(chat, msg_id, data):
    """Admin: shm:ok|rad:<uid>:<order>. Saytga «Sharhlar» varag'i orqali o'tadi (sharhYoz ro'yxat keshini tozalaydi)."""
    q = data.split(':')
    if len(q) != 4 or q[1] not in ('ok', 'rad'):
        return
    hol = 'chiqdi' if q[1] == 'ok' else 'rad'
    if _sharh_yangila(q[2], q[3], hol=hol, mod_ts=int(time.time())):
        _kk_tg('editMessageReplyMarkup', {'chat_id': chat, 'message_id': msg_id,
                                          'reply_markup': _sharh_admin_klava(q[2], q[3], hol)}, urinish=2)


def _isbot_rasm_yubor(uid, b, rasm, havola='', nusxa=False):
    """Isbot rasmi → mijozning bot chatiga (caption — «yo'lga chiqdi» + tugma). Mijozga bormasa (botni to'xtatgan) — adminning
    o'ziga: file_id baribir kerak (sayt rasmni shu orqali ko'rsatadi). Qaytaradi (mijozga natija, file_id | '').
    4266: havola — rasm bilan birga kelgan (izohdagi) yoki oldingi taksi havolasi: izohda + «Kuzatish» tugmasi;
    nusxa=True — (natija, file_id, mijozga ketgan xabar) — Owner'ga ko'rsatish uchun."""
    matn, klava = _mijoz_matn_klava(b, 'yolda', havola)
    matn += _havola_qator(havola)
    if isinstance(rasm, str):   # 3301: botga yuborilgan rasm — Telegram'da bor, file_id o'zi isbot
        natija, j = _kk_tg('sendPhoto', {'chat_id': uid, 'photo': rasm, 'caption': matn, 'parse_mode': 'HTML',
                                         **({'reply_markup': klava} if klava else {})}, timeout=40, urinish=2)
        _yuborilgan_yoz(b, 'yolda', 'rasm', natija, j)   # 3812
        _yozuv_belgi(uid, b, 'yolda', natija, j)
        return (natija, rasm, _nusxa_ol(natija, j)) if nusxa else (natija, rasm)
    natija, j = _kk_tg('sendPhoto', {'chat_id': uid, 'caption': matn, 'parse_mode': 'HTML',
                                     **({'reply_markup': klava} if klava else {})},
                       files={'photo': ('isbot.jpg', rasm, 'image/jpeg')}, timeout=40, urinish=2)
    _yuborilgan_yoz(b, 'yolda', 'rasm', natija, j)   # 3812
    _yozuv_belgi(uid, b, 'yolda', natija, j)
    if natija != 'yuborildi':
        _, j = _kk_tg('sendPhoto', {'chat_id': ADMIN_ID, 'caption': f"🚚 №{html_escape(b.get('order', ''))} — yetkazish "
                                    f"isboti (mijozga bormadi)"},
                      files={'photo': ('isbot.jpg', rasm, 'image/jpeg')}, timeout=40, urinish=2)
    r = (j or {}).get('result') or {}
    fid = ((r.get('photo') or [{}])[-1]).get('file_id') or ''
    if nusxa:
        return natija, fid, (r if natija == 'yuborildi' else {'_sabab': str((j or {}).get('description') or natija)})
    return natija, fid


def _rasm_izoh_havola(message):
    """4266: chek rasmining izohidagi havola (Owner rasm va havolani bitta xabarda yuborsa) — '' yo'q."""
    m = _ISBOT_HAVOLA_RE.search((message or {}).get('caption') or '')
    return m.group(0).rstrip('.,;:!?)') if m else ''


def _eski_havola(b):
    """4266: buyurtmada avval yozilgan taksi havolasi (havola isboti yoki rasm + havola) — chek rasmi keyin kelsa ham qoladi."""
    i = ((b or {}).get('yetkaz') or {}).get('isbot') or {}
    return str(i.get('url') or '') if i.get('tur') in ('havola', 'rasm') else ''


def _isbot_rasm_ol(fid):
    """Telegram'dan isbot rasmi baytlari ('' — olinmadi). URL'da token bor — u faqat shu yerda ishlatiladi."""
    url = tg_file_url(fid)
    if not url:
        return b''
    try:
        r = req.get(url, timeout=20)
    except Exception as e:
        logger.error(f'isbot rasm: {type(e).__name__}')
        return b''
    return r.content if r.status_code == 200 and 0 < len(r.content or b'') <= _ISBOT_RASM_MAX else b''


def _order_ol(x):
    o = str(x or '').strip().upper()
    return o if re.fullmatch(r'[A-Z0-9]{4,12}', o) else ''


async def buyurtma_qabul_endpoint(request):
    """3288: mijoz «✅ Qabul qilib oldim». {initData, order}. Faqat o'z buyurtmasi, faqat «yolda» holatida (409).
    Takror bosish — zarari yo'q. Adminga fonda «📦 Mijoz qabul qildi»."""
    try:
        data = await request.json()
        uid = sorov_uid(data)   # 4866: Mini App initData yoki brauzer vebTok (sayt «Xaridlar sizga yoqdimi?» oynasi)
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        order = _order_ol(data.get('order'))
        if not order:
            return web.json_response({'error': 'order'}, status=400)
        kod, b = _buyurtma_yetkaz(uid, order, 'qabul', 'mijoz')
        if kod == 'topilmadi':
            return web.json_response({'error': 'Topilmadi'}, status=404)
        if kod in ('bekor', 'erta'):
            return web.json_response({'error': kod, 'holat': b.get('holat')}, status=409)
        if kod == 'ok':
            asyncio.get_event_loop().run_in_executor(None, lambda: (_yetkaz_adminga(uid, b, 'qabul'), _qarz_soroq(uid, order)))
            asyncio.create_task(_admin_xb_holat(uid, order, b))   # epaqa: buyurtma xabarida «📦 Yetkazildi» tugmasi qolmasin
        return web.json_response({'ok': True, 'holat': b.get('holat'), 'takror': kod == 'eski', 'yetkaz': _yetkaz_javob(b)})
    except Exception as e:
        logger.error(f'buyurtma_qabul_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def buyurtma_sharh_endpoint(request):
    """3288: mijoz sharhi — {initData, order, baho 1–5, matn ≤ 500}. Qabul qilingandan keyin (409); buyurtma «yopildi» bo'ladi.
    Bitta buyurtmaga bitta sharh (takror — eskisi qoladi). Adminga fonda moderatsiya xabari (3262)."""
    try:
        data = await request.json()
        uid = sorov_uid(data)   # 4866: Mini App initData yoki brauzer vebTok (sayt «Xaridlar sizga yoqdimi?» oynasi)
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        order = _order_ol(data.get('order'))
        try:
            baho = int(data.get('baho'))
        except (TypeError, ValueError):
            baho = 0
        if not order or not 1 <= baho <= 5:
            return web.json_response({'error': 'order' if not order else 'baho'}, status=400)
        matn = re.sub(r'\s+', ' ', str(data.get('matn') or '')).strip()[:_SHARH_MATN_MAX] if SHARH_MATN else ''   # 3262.1
        kod, b = await blok(_sharh_yoz, uid, order, baho, matn)
        if kod == 'topilmadi':
            return web.json_response({'error': 'Topilmadi'}, status=404)
        if kod in ('bekor', 'erta'):
            return web.json_response({'error': kod, 'holat': b.get('holat')}, status=409)
        if kod == 'ok':
            asyncio.get_event_loop().run_in_executor(None, _sharh_adminga, uid, order)
            asyncio.create_task(_admin_xb_holat(uid, order, b))   # epaqa: «🔒 Yopildi» admin xabarlarida ham
        return web.json_response({'ok': True, 'holat': b.get('holat'), 'takror': kod == 'eski', 'yetkaz': _yetkaz_javob(b)})
    except Exception as e:
        logger.error(f'buyurtma_sharh_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def isbot_rasm_endpoint(request):
    """3288: isbot rasmi (JPEG baytlari) — faqat buyurtma egasiga yoki adminga. {initData, order[, uid — admin uchun]}.
    Rasm Telegram'dan shu yerda olinadi — token saytga chiqmaydi; sayt blob URL qilib ko'rsatadi."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        order = _order_ol(data.get('order'))
        if not order:
            return web.json_response({'error': 'order'}, status=400)
        if uid == ADMIN_ID and str(data.get('uid') or '').isdigit():
            uid = int(data['uid'])
        with _MIJOZ_LOCK:
            b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
            i = ((b or {}).get('yetkaz') or {}).get('isbot') or {}
            fid = i.get('fid') if i.get('tur') == 'rasm' else ''
        if not fid:
            return web.json_response({'error': 'Topilmadi'}, status=404)
        rasm = await blok(_isbot_rasm_ol, fid)
        if not rasm:
            return web.json_response({'error': 'telegram'}, status=502)
        return web.Response(body=rasm, content_type='image/jpeg', headers={'Cache-Control': 'private, max-age=3600'})
    except Exception as e:
        logger.error(f'isbot_rasm_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def admin_buyurtmalar_endpoint(request):
    """3288: admin — hamma mijozlarning buyurtmalari (yangisi tepada, ≤ 300): bosqich, ism / nik / tel, jami, tovar, yetkaz.
    {initData}; FAQAT ADMIN_ID (401)."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        with _MIJOZ_LOCK:
            # 3466: admin sinov xaridi ro'yxatga KIRMAYDI (Owner 2026-11-13: «faqat 🧪 sinov xabari botga»)
            r = [_admin_buyurtma_dict(u, b) for u, m in _MIJOZ.items() for b in m['buyurtma'] if not b.get('sinov')]
        r.sort(key=lambda x: x.get('ts') or 0, reverse=True)
        return web.json_response({'ok': True, 'buyurtma': r[:_ADMIN_BUYURTMA_MAX]})
    except Exception as e:
        logger.error(f'admin_buyurtmalar_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def admin_tikla_endpoint(request):
    """5713: yo'qolgan buyurtmani qayta yozish (Apps Script eski bo'lib Sheets'ga yetmagan, Render qayta yonganda xotiradan
    o'chgan — №SMMWKZ). POST JSON {initData (FAQAT ADMIN_ID), uid, order, nums[], holat, tolov?, tur?, ism?, nik?, tel?, ts?}.
    Mijozga ham, admin chatiga ham XABAR YO'Q. holat 'bekor' — bekor yozuvi (Ombor / e'lon soniga tegilmaydi);
    tasdiqlangan holat — Store sotuv yozuvi (sotuvYoz → Ombor bir marta; order bo'yicha takror yozilmaydi).
    Bor buyurtma qayta yozilmaydi (bor: true). Javob: {ok, bor, sotuv}."""
    try:
        d = await request.json()
        if check_init_data(str(d.get('initData') or '')) != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        mid, order, holat = str(d.get('uid') or '').strip(), _order_ol(d.get('order')), str(d.get('holat') or '')
        nums = [str(n) for n in (d.get('nums') or []) if str(n).isdigit()]
        if not mid.isdigit() or not order or not nums or holat not in ('bekor', 'kutilmoqda') + _HOLAT_TASDIQ:
            return web.json_response({'error': 'parametr'}, status=400)
        mid = int(mid)
        tovar = await blok(_mijoz_tovarlar, nums[0], nums[1:])
        if len(tovar) != len(nums):
            return web.json_response({'error': "e'lon topilmadi"}, status=404)
        jami = None if any(x['narx'] is None for x in tovar) else round(sum(x['narx'] * x['soni'] for x in tovar), 2)
        ts = float(d.get('ts') or time.time())
        with _MIJOZ_LOCK:
            m = _mijoz_ochiq(mid)
            b = next((x for x in m['buyurtma'] if x.get('order') == order), None)
            bor = bool(b)
            if not b:
                b = {'order': order, 'ts': ts, 'holat': holat, 'holat_ts': time.time(), 'tovar': tovar, 'jami': jami,
                     'tur': str(d.get('tur') or '') if d.get('tur') in _BUYURTMA_TUR else '',
                     'ism': str(d.get('ism') or '')[:60], 'tel': str(d.get('tel') or '')[:30], 'til': '',
                     'nik': re.sub(r'[^\w.]', '', str(d.get('nik') or ''))[:40], 'joy': {},
                     'admin_xabar': time.strftime('%H:%M'), 'tolov': 'naqd' if d.get('tolov') == 'naqd' else '', 'tikla': 1}
                if holat == 'bekor':
                    b['bekor_ts'] = b['holat_ts']
                m['buyurtma'].insert(0, b)
                m['buyurtma'].sort(key=lambda x: -(x.get('ts') or 0))
                del m['buyurtma'][MIJOZ_BUYURTMA_MAX:]
                _mijoz_saqlash()
                _mijoz_sync_belgila('b', mid, order)
            b = dict(b)
        sotuv = await blok(_sotuv_sheet_yoz, mid, b) if _tasdiqlangan(b) else None
        return web.json_response({'ok': True, 'bor': bor, 'holat': b.get('holat'), 'sotuv': sotuv})
    except Exception as e:
        logger.error(f'admin_tikla: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


async def admin_buyurtma_endpoint(request):
    """3288: admin saytdan bosqichni suradi. multipart: initData (FAQAT ADMIN_ID), uid, order, amal —
    'isbot' (rasm — JPEG ≤ 900 KB, yoki havola — https) → «yolda», mijozga rasm / havola bilan xabar ·
    'qabul' → «yetkazildi» (qabul_kim 'admin') · 'yop' → «yopildi» ·
    'ochiq_yop' / 'ochiq_bekor' (4687) → «yopildi» / «bekor», mijozga xabarsiz. Qolganida mijozga xabar ketadi; tasdiqlangan buyurtma — Store'ga
    sotuv yozuvi (fonda, takror yozilmaydi — bot tugmasi bilan bir xil). Javob: {ok, holat, mijozga, takror, yetkaz}."""
    try:
        try:
            form = await request.post()
        except web.HTTPRequestEntityTooLarge:
            return web.json_response({'error': 'katta'}, status=413)
        if check_init_data(str(form.get('initData') or '')) != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        mid, order, amal = str(form.get('uid') or '').strip(), _order_ol(form.get('order')), str(form.get('amal') or '')
        # 5712: jim=1 (faqat «yop») — mijozga xabar ham, Store sotuv yozuvi ham yo'q (allaqachon yopilgan buyurtmani qayta yopish)
        jim = amal == 'yop' and str(form.get('jim') or '') == '1'
        if not mid.isdigit() or not order or amal not in ('isbot', 'qabul', 'yop', 'arxiv', 'qaytar', 'bekor',
                                                                      'ochiq_yop', 'ochiq_bekor'):
            return web.json_response({'error': 'parametr'}, status=400)
        mid = int(mid)
        if amal == 'bekor':   # 5710: eski to'lanmagan buyurtma (masalan naqd + karta ikki marta) — faqat «kutilmoqda»
            j, st = _buyurtma_bekor(mid, order, admin=True)
            return web.json_response(j, status=st)
        if amal in ('ochiq_yop', 'ochiq_bekor'):   # 4687: saytdagi «✅ Bajarildi» / «❌ Bekor» — botdagi 📦 / ❌ bilan bir xil
            kod, b = await _ochiq_yop(mid, order, 'yopildi' if amal == 'ochiq_yop' else 'bekor')
            if kod == 'topilmadi':
                return web.json_response({'error': 'Topilmadi'}, status=404)
            if kod != 'ok':
                return web.json_response({'error': 'bekor' if (b or {}).get('holat') == 'bekor' else 'eski',
                                          'holat': (b or {}).get('holat')}, status=409)
            return web.json_response({'ok': True, 'holat': b.get('holat'), 'mijozga': False, 'yetkaz': _yetkaz_javob(b)})
        if amal in ('arxiv', 'qaytar'):   # 4437: ✕ — «Arxiv»ga; HECH QACHON o'chirilmaydi, holat / mijoz / Store'ga tegilmaydi
            j = _buyurtma_arxiv(mid, order, amal == 'arxiv')
            return web.json_response(j, status=200 if j.get('ok') else 404)
        natija = ''
        with _MIJOZ_LOCK:
            oldin = next((x.get('holat') for x in _mijoz_ol(mid)['buyurtma'] if x.get('order') == order), None)
        if amal == 'isbot':
            havola = str(form.get('havola') or '').strip()
            f = form.get('rasm')
            rasm = f.file.read(_CHEK_ILOVA_MAX + 1) if hasattr(f, 'file') else b''
            if rasm and (len(rasm) > _CHEK_ILOVA_MAX or rasm[:3] != bytes((0xFF, 0xD8, 0xFF))):
                return web.json_response({'error': 'katta' if len(rasm) > _CHEK_ILOVA_MAX else 'rasm'}, status=400)
            if not rasm and not _ISBOT_HAVOLA_RE.fullmatch(havola):
                return web.json_response({'error': 'havola'}, status=400)
            with _MIJOZ_LOCK:   # rasm Telegram'ga ketishidan oldin — bosqich to'g'rimi
                b = next((x for x in _mijoz_ol(mid)['buyurtma'] if x.get('order') == order), None)
                b = dict(b) if b else None
            if not b:
                return web.json_response({'error': 'Topilmadi'}, status=404)
            almash = _havola_almashmi(b)   # 3851
            if b.get('holat') == 'bekor' or b.get('holat') in ('yetkazildi', 'yopildi'):
                return web.json_response({'error': 'bekor' if b.get('holat') == 'bekor' else 'eski', 'holat': b.get('holat')},
                                         status=409)
            if rasm:
                natija, fid = await blok(_isbot_rasm_yubor, mid, b, rasm)
                if not fid:
                    return web.json_response({'error': 'telegram'}, status=502)
                isbot = {'tur': 'rasm', 'fid': fid}
            else:
                isbot = {'tur': 'havola', 'url': havola}
            kod, b = _buyurtma_yetkaz(mid, order, 'isbot', 'admin', isbot=isbot)
            if kod == 'ok' and not rasm:
                natija = await blok(_buyurtma_mijozga, mid, b, 'yolda', havola, almash)
        else:
            kod, b = _buyurtma_yetkaz(mid, order, amal, 'admin')
            if kod == 'ok' and not jim:
                natija = await blok(_buyurtma_mijozga, mid, b, b.get('holat'))
        if kod == 'topilmadi':
            return web.json_response({'error': 'Topilmadi'}, status=404)
        if kod in ('bekor', 'erta') or (kod == 'eski' and amal == 'isbot'):
            return web.json_response({'error': kod, 'holat': b.get('holat')}, status=409)
        if _tasdiqlangan(b) and not jim:
            asyncio.get_event_loop().run_in_executor(None, _sotuv_sheet_yoz, mid, b)
        if kod == 'ok' and b.get('holat') != oldin:   # epaqa: saytdan surilgan bosqich — Telegram'dagi admin xabarlarida ham
            asyncio.create_task(_admin_xb_holat(mid, order, b))
            if not jim:
                _fonda(_qarz_soroq, mid, order)   # 4895
        return web.json_response({'ok': True, 'holat': b.get('holat'), 'mijozga': natija == 'yuborildi',
                                  'takror': kod == 'eski', 'yetkaz': _yetkaz_javob(b)})
    except Exception as e:
        logger.error(f'admin_buyurtma_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


# ══ 3306: admin buyurtmani tahrirlaydi (fors-major) — tovar o'chirish / qo'shish (e'lon raqami), dona va narx. NEGA: Owner 2026-10-31
# 09:36 — №SFHCCZ'da tovarni almashtirish uchun bir martalik Apps Script kerak bo'ldi (3300). Yozuv (xotira) — asosiy; Store'da
# Buyurtmalar qatori, to'langan bo'lsa Sotuvlar va e'lon qoldig'i Apps Script `buyurtmaTahrir` da (yangi tarkibga tenglanadi —
# qayta chaqirish xavfsiz) + AdminJurnal. Admin xabarlari (`admin_xb`) — tovar qismi almashadi; yo'q bo'lsa yangi xabar. Mijozga
# HECH NARSA ketmaydi (Owner o'zi yozadi).
_TAHRIR_MAX = 10


def _admin_joy(b):
    """3851: admin oynasi uchun manzil — tur, matn (filial), Yandex nuqta (yaroqli bo'lsa). Faqat admin endpoint'iga chiqadi."""
    j = dict(b.get('joy') or {})
    tur = b.get('tur') or j.get('tur') or ''
    r = {'tur': tur, 'manzil': str(j.get('manzil') or '')[:300]}
    if tur == 'yandex' and _yandex_havola(j):
        r['lat'], r['lon'] = round(float(j['lat']), 6), round(float(j['lon']), 6)
    return r


def _buyurtma_arxiv(mid, order, arxiv):
    """4437: admin buyurtmani «Arxiv»ga oladi / qaytaradi — faqat `arxiv` belgisi (vaqt). Yozuv o'chmaydi; Sheets'ga joy ichida
    (_arx). Qaytaradi {ok, arxiv} yoki {error}."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(mid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return {'error': 'Topilmadi'}
        if arxiv:
            b['arxiv'] = b.get('arxiv') or int(time.time())
        else:
            b.pop('arxiv', None)
        v = int(b.get('arxiv') or 0)
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', mid, order)
    return {'ok': True, 'arxiv': v}


def _admin_buyurtma_dict(u, b):
    """Admin ro'yxatidagi bitta buyurtma (sayt «Buyurtmalar» bo'limi). 3306: tovarda chegirma (1 donaga) ham."""
    return {'uid': u, 'order': b.get('order'), 'ts': b.get('ts'), 'holat': b.get('holat'), 'holat_ts': b.get('holat_ts'),
            'jami': b.get('jami'), 'tur': b.get('tur', ''), 'ism': b.get('ism', ''), 'tel': b.get('tel', ''),
            'nik': b.get('nik', ''), 'chek': b.get('chek') or '', 'yetkaz': _yetkaz_javob(b), 'tahrir_ts': b.get('tahrir_ts'),
            'tolov': 'naqd' if _naqdmi(b) else '',   # 3420
            'yetkazish': b.get('yetkazish') or 0, 'jonatildi': bool(b.get('jonatildi')),   # 3312
            'arxiv': int(b.get('arxiv') or 0),   # 4437: admin «Arxiv»ga olgan vaqt (0 — yo'q)
            'sinov': bool(b.get('sinov')),   # 3394: 🧪 SINOV — saytda belgi, sanoqqa kirmaydi
            'joy': _admin_joy(b), 'foto': b.get('foto') or '',   # 3851: manzil (BTS / EMU matni, Yandex nuqta) · mijoz rasmi
            'tovar': [{'num': x.get('num'), 'nom': x.get('nom'), 'narx': x.get('narx'), 'soni': x.get('soni') or 1,
                       'chegirma': x.get('chegirma') or 0} for x in (b.get('tovar') or [])]}


def _tahrir_kirish(xom):
    """Saytdan kelgan tovar ro'yxati → [{num, soni, narx}] yoki None (buzuq). 1..10 ta, raqam takrorsiz, dona 1..99, narx 0..100000 $
    (0 — 🎁 sovg'a)."""
    if not isinstance(xom, list) or not 1 <= len(xom) <= _TAHRIR_MAX:
        return None
    res, kor = [], set()
    for x in xom:
        if not isinstance(x, dict):
            return None
        n = str(x.get('num') or '').strip()
        try:
            soni, narx = int(x.get('soni')), round(float(x.get('narx')), 2)
        except Exception:
            return None
        if not re.fullmatch(r'\d{1,6}', n) or n in kor or not 1 <= soni <= 99 or not 0 <= narx <= 100000:
            return None
        kor.add(n)
        res.append({'num': n, 'soni': soni, 'narx': narx})
    return res


def _tahrir_tovar(eski, kirish):
    """Fon oqimida. eski — yozuvdagi tovar, kirish — _tahrir_kirish natijasi. Qaytaradi (tovar, topilmagan raqamlar).
    Bor tovar — nomi saqlanadi, chegirma = (eski narx + eski chegirma) − yangi narx (Store narxiga nisbatan); yangisi — Store'dan
    (_buyurtma_elon), chegirma = Store narxi − admin narxi."""
    bor = {str(x.get('num')): x for x in eski or [] if x.get('num')}
    res, yoq = [], []
    for k in kirish:
        e = bor.get(k['num'])
        if e:
            try:
                asl = float(e.get('narx') or 0) + float(e.get('chegirma') or 0)
            except Exception:
                asl = k['narx']
            x = {**e, 'num': k['num'], 'nom': e.get('nom') or f"E'lon №{k['num']}"}   # boshqa maydonlar (bo'lsa) saqlanadi
            x.pop('chegirma', None)
        else:
            elon, models, o = _buyurtma_elon(k['num'])
            if o == 'topilmadi':
                yoq.append(k['num'])
                continue
            asl = _narx_son(elon)
            asl = k['narx'] if asl is None else asl
            x = {'num': k['num'], 'nom': _buyurtma_sarlavha(elon, (models or {}).get(str(elon.get('specId', '') or ''), {}))}
        x.update(narx=k['narx'], soni=k['soni'])
        if round(asl - k['narx'], 2) > 0:
            x['chegirma'] = round(asl - k['narx'], 2)
        res.append(x)
    return res, yoq


def _tahrir_yetkazish(data, b):
    """3312: (yetkazish $, jonatildi) — saytdan kelgani; kelmagan maydon — yozuvdagi. Buzuq summa — None."""
    y, j = b.get('yetkazish') or 0, bool(b.get('jonatildi'))
    if data.get('yetkazish') is not None:
        try:
            y = round(float(data.get('yetkazish')), 2)
        except Exception:
            return None
        if not 0 <= y <= 10000:
            return None
    if data.get('jonatildi') is not None:
        j = bool(data.get('jonatildi'))
    return (y if y else 0), j


def _tahrir_qoy(uid, order, nusxa, tovar, yetk=None):
    """Bitta qulf ostida yangi tarkib yoziladi. nusxa — o'qilgan paytdagi tovar (orada boshqa o'zgarish bo'lsa — 'band').
    3312: yetk — (yetkazish $, jonatildi): yetkazish jamiga qo'shiladi (e'lon emas — qoldiqqa tegmaydi).
    Qaytaradi (kod, buyurtma nusxasi): 'ok' · 'bekor' · 'band' · 'topilmadi'."""
    with _MIJOZ_LOCK:
        b = next((x for x in _mijoz_ol(uid)['buyurtma'] if x.get('order') == order), None)
        if not b:
            return 'topilmadi', None
        if b.get('holat') == 'bekor':
            return 'bekor', dict(b)
        if (b.get('tovar') or []) != nusxa:
            return 'band', dict(b)
        b['tovar'] = tovar
        y, j = yetk or (b.get('yetkazish') or 0, bool(b.get('jonatildi')))
        for k, v in (('yetkazish', y), ('jonatildi', j)):
            if v:
                b[k] = v
            else:
                b.pop(k, None)
        t = sum(x['narx'] * x['soni'] for x in tovar)
        b['jami'] = round(t - min(float(b.get('vch') or 0), t) + y, 2)   # 3637: vaucher tahrirdan keyin ham ayiriladi
        if tovar and b['jami'] == 0:   # 3633: admin narxni 0 qildi — sovg'a (🎁 sarlavha, mijozga to'lov tugmasiz chek)
            b['sovga'] = True
        elif b.get('sovga') and b['jami'] > 0:
            b.pop('sovga', None)
        b['tahrir_ts'] = time.time()
        _mijoz_saqlash()
        _mijoz_sync_belgila('b', uid, order)
        return 'ok', dict(b)


def _tahrir_bron(uid, order, eski, b):
    """Olib tashlangan tovar broni (shu buyurtmaniki bo'lsa) ochiladi; qo'shilgani bo'sh bo'lsa — bron (yetkazilmagan buyurtmada)."""
    yangi = {str(x.get('num')) for x in b.get('tovar') or []}
    ozgardi = False
    for x in eski or []:
        n = str(x.get('num'))
        br = _BRON.get(n)
        if n not in yangi and br and br.get('order') == order:
            _BRON.pop(n, None)
            ozgardi = True
    if ozgardi:
        _bron_saqlash()
    if b.get('holat') not in ('yetkazildi', 'yopildi'):
        for n in sorted(yangi):
            if not _bron_olish(n):
                _bron_qoy(n, uid, order)


def _tahrir_bolak(b):
    """Admin xabaridagi tovar qismi (yozuvdan): [(matn, bold, havola)] bo'laklari."""
    tovar = b.get('tovar') or []
    q = [("✏️ ", False, ''), ("O'zgartirildi", True, ''), (f" · {_kk_vaqt(b.get('tahrir_ts') or time.time())[-5:]} (admin)\n", False, ''),
         (f"🧺 {len(tovar)} ta tovar:", True, ''), ('\n', False, '')]
    if b.get('sovga'):   # 3633: admin narxni 0 qildi
        q[3:3] = [("🎁 Sovg'a — 0$", True, ''), ('\n', False, '')]
    cheg_jami = 0
    for i, x in enumerate(tovar, 1):
        n, d, c = x.get('narx') or 0, x.get('soni') or 1, x.get('chegirma') or 0
        cheg_jami += c * d
        if n == 0 and c > 0:
            s = "🎁 Sovg'a" + (f' × {d}' if d > 1 else '') + f' (Store {c:g}$)'
        else:
            s = (f'{n:g}$ × {d} = {round(n * d, 2):g}$' if d > 1 else f'{n:g}$') + (f' 🎟 (Store {round(n + c, 2):g}$)' if c > 0 else '')
        num = str(x.get('num') or '')
        q += [(f'{i}. ', False, ''), (str(x.get('nom') or '—'), True,
                                       f'https://t.me/{BOT_USERNAME}?startapp=elon_{num}' if num.isdigit() else ''),
              (f' · №{num} · {s}\n', False, '')]
    if b.get('yetkazish'):   # 3312
        q += [('🚚 ', False, ''), ('Yetkazish puli', True, ''), (f": {b['yetkazish']:g}$\n", False, '')]
    if b.get('jonatildi'):
        q += [("📦 Allaqachon jo'natilgan", True, ''), ('\n', False, '')]
    if b.get('vch'):   # 3637
        q += [(f"🎟 Vaucher −{float(b['vch']):g}$", True, ''), ('\n', False, '')]
    _, som, kurs = _chek_summa(b)
    q.append((f"💵 Jami {b.get('jami') or 0:g}$" + (f" ≈ {som:,} so'm (kurs {kurs:,})".replace(',', ' ') if som else ''), False, ''))
    if cheg_jami > 0:
        q += [('\n', False, ''), (f"🎟 Admin chegirmasi: −{round(cheg_jami, 2):g}$", True, '')]
    return q


def _bolak_ents(bolak, bosh=0):
    """Bo'laklar → (matn, entities); bosh — matn xabarning qayeridan boshlanadi (UTF-16)."""
    matn, ents = '', []
    for t, qalin, url in bolak:
        o, ln = bosh + _u16(matn), _u16(t)
        if qalin and ln:
            ents.append({'type': 'bold', 'offset': o, 'length': ln})
        if url and ln:
            ents.append({'type': 'text_link', 'offset': o, 'length': ln, 'url': url})
        matn += t
    return matn, ents


def _bolak_html(bolak):
    q = []
    for t, qalin, url in bolak:
        s = html_escape(t)
        s = f'<b>{s}</b>' if qalin else s
        q.append(f'<a href="{html_escape(url)}">{s}</a>' if url else s)
    return ''.join(q)


def _tahrir_almash(text, entities, b):
    """Admin xabari matni (Telegram'dagidek) → (yangi matn, entities) yoki None. Buyurtma xabari — sarlavhadan keyingi bo'limdan
    «👤» gacha tovar qismi almashadi; chek nusxasi — «💵» qatori (yangi summa). Qolgani (holat zanjiri, vaqt) — tegilmaydi."""
    text = text or ''
    i, j = text.find('\n\n'), text.find('\n\n👤')
    if 0 <= i < j:
        s, e = i + 2, j
        yangi_t, yangi_e = _bolak_ents(_tahrir_bolak(b), _u16(text[:s]))
    else:
        m = re.search(r'(?m)^💵 .*$', text)
        if not m:
            return None
        s, e = m.start(), m.end()
        yangi_t, yangi_e = f'💵 {_chek_summa_s(b)} ✏️', []
    s16, e16 = _u16(text[:s]), _u16(text[:e])
    farq = _u16(yangi_t) - (e16 - s16)
    ents = []
    for x in entities or []:
        o, ln = int(x.get('offset', 0)), int(x.get('length', 0))
        if o + ln <= s16:
            ents.append(dict(x))
        elif o >= e16:
            ents.append(dict(x, offset=o + farq))
        elif o < s16:
            ents.append(dict(x, length=s16 - o))
    return text[:s] + yangi_t + text[e:], ents + yangi_e


def _tahrir_holat_html(b):
    """Yangi admin xabari uchun holat qatori — _HOLAT_QATOR_RE taniydigan ko'rinishda (keyingi tugma zanjirni davom ettiradi)."""
    h = b.get('holat')
    if h in _HOLAT_QATOR:
        e, nom = _holat_qator_nom(b, h)
        return f"{e} <b>{nom}</b> · {_kk_vaqt(b.get('holat_ts') or time.time())[-5:]}"
    return "⏳ <b>To'lov kutilmoqda</b>"


async def _tahrir_xabarlar(uid, order, b):
    """Admin xabarlari yangilanadi. Birortasi ham yangilanmasa (yozuvda xabar yo'q — bot qayta yongan) — yangi xabar.
    Qaytaradi: 'tahrir' · 'yangi' · 'xato'."""
    bron_nums = [str(x.get('num')) for x in (b.get('tovar') or []) if x.get('num')]
    klava = _buyurtma_klava(uid, order, b.get('holat') or 'kutilmoqda', bron_nums, b)
    bor = False
    for x in list(b.get('admin_xb') or []):
        ym = _tahrir_almash(x.get('t'), x.get('e'), b)
        if ym and await _admin_xb_tahrir(ADMIN_ID, x['m'], x.get('c'), ym, klava, uid, order) == 'yuborildi':
            bor = True
    if bor:
        return 'tahrir'
    joy = dict(b.get('joy') or {})
    joy['tur'] = b.get('tur') or joy.get('tur') or ''
    matn = ((f"🎁 <b>Sovg'a — buyurtma o'zgartirildi</b>" if b.get('sovga') else "✏️ <b>Buyurtma o'zgartirildi</b>")
            + f" №{html_escape(order)}\n\n" +_bolak_html(_tahrir_bolak(b)) + "\n\n"
            f"👤 {html_escape(b.get('ism') or '—')}\n📞 {html_escape(b.get('tel') or '—')}\n📍 {_buyurtma_joy_matn(joy)}\n\n"
            + _tahrir_holat_html(b) + f"\n🕒 Buyurtma: {_kk_vaqt(b.get('ts') or time.time())}")
    natija, j = await blok(_kk_tg, 'sendMessage', {'chat_id': ADMIN_ID, 'text': matn, 'parse_mode': 'HTML', 'reply_markup': klava,
                                                   'link_preview_options': {'is_disabled': True}}, urinish=2)
    if natija != 'yuborildi':
        return 'xato'
    r = (j or {}).get('result') or {}
    await blok(_admin_xb_yoz, uid, order, r.get('message_id'), False, r.get('text'), r.get('entities'))
    return 'yangi'


def _tahrir_store(uid, eski, b):
    """Apps Script buyurtmaTahrir: Buyurtmalar qatori, to'langan bo'lsa Sotuvlar + qoldiq, AdminJurnal. True — Store qabul qildi."""
    if (b or {}).get('sinov'):
        return True   # 3394: admin sinov xaridi — Store'ga (Buyurtmalar / Sotuvlar / qoldiq) yozilmaydi
    d = {'order': b.get('order'), 'user_id': str(uid), 'holat': b.get('holat'), 'jami': b.get('jami'), 'kim': 'admin',
         'yetkazish': b.get('yetkazish') or 0, 'jonatildi': bool(b.get('jonatildi')),   # 3312
         'eski': [{'num': x.get('num'), 'narx': x.get('narx'), 'soni': x.get('soni') or 1} for x in eski or []],
         'tovar': [{'num': x.get('num'), 'nom': x.get('nom'), 'narx': x.get('narx'), 'soni': x.get('soni') or 1,
                    'chegirma': x.get('chegirma') or 0} for x in b.get('tovar') or []]}
    r = _kk_sheet('buyurtmaTahrir', timeout=60, data=json.dumps(d, ensure_ascii=False))
    return bool(r and r.get('ok'))


async def admin_buyurtma_tahrir_endpoint(request):
    """3306: admin saytdan buyurtma tarkibini o'zgartiradi. {initData (FAQAT ADMIN_ID), uid, order, tovar: [{num, soni, narx}],
    yetkazish ($, 0 — yo'q), jonatildi (3312; kelmasa — o'zgarmaydi)} —
    yangi to'liq tarkib (yo'q tovar — o'chiriladi, yangi raqam — Store'dan qo'shiladi). Bekor qilingan — 409. Mijozga xabar YO'Q.
    Tarkib o'zgarmagan bo'lsa ham Store'ga qayta yoziladi (oldingi saqlashda Apps Script javob bermagan bo'lsa — takror xavfsiz).
    Javob: {ok, store (Apps Script yozdimi), xabar ('tahrir' | 'yangi' | 'xato' | '-'), buyurtma}."""
    try:
        data = await request.json()
        if check_init_data(str(data.get('initData') or '')) != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        mid, order = str(data.get('uid') or '').strip(), _order_ol(data.get('order'))
        kirish = _tahrir_kirish(data.get('tovar'))
        if not mid.isdigit() or not order or kirish is None:
            return web.json_response({'error': 'parametr'}, status=400)
        mid = int(mid)
        with _MIJOZ_LOCK:
            b = next((x for x in _mijoz_ol(mid)['buyurtma'] if x.get('order') == order), None)
            nusxa = [dict(x) for x in (b.get('tovar') or [])] if b else None
            b = dict(b) if b else None
        if b is None:
            return web.json_response({'error': 'Topilmadi'}, status=404)
        if b.get('holat') == 'bekor':
            return web.json_response({'error': 'bekor', 'holat': 'bekor'}, status=409)
        yetk = _tahrir_yetkazish(data, b)
        if yetk is None:
            return web.json_response({'error': 'parametr'}, status=400)
        tovar, yoq = await blok(_tahrir_tovar, nusxa, kirish)
        if yoq:
            return web.json_response({'error': 'topilmadi', 'nums': yoq}, status=400)
        xabar = '-'
        if tovar != nusxa or yetk != (b.get('yetkazish') or 0, bool(b.get('jonatildi'))):
            kod, b = await blok(_tahrir_qoy, mid, order, nusxa, tovar, yetk)
            if kod == 'topilmadi':
                return web.json_response({'error': 'Topilmadi'}, status=404)
            if kod in ('bekor', 'band'):
                return web.json_response({'error': kod, 'holat': (b or {}).get('holat')}, status=409)
            await blok(_tahrir_bron, mid, order, nusxa, b)
            xabar = await _tahrir_xabarlar(mid, order, b)
        store = await blok(_tahrir_store, mid, nusxa, b)
        if store and _tasdiqlangan(b):   # 3421: to'langan buyurtma tarkibi o'zgardi — kanal ham
            _fonda(sotuv_kanal_yangila, [x.get('num') for x in (nusxa or []) + ((b or {}).get('tovar') or [])])
        return web.json_response({'ok': True, 'store': store, 'xabar': xabar, 'buyurtma': _admin_buyurtma_dict(mid, b)})
    except Exception as e:
        logger.error(f'admin_buyurtma_tahrir_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


# 4841: saytga brauzerda (Chrome, Yandex…) Telegram orqali kirish. Sayt tasodifiy kod yasaydi → t.me/<bot>?start=kirish_<kod> →
# mijoz Start bosadi → kod shu akkauntga bog'lanadi (xotirada, 10 daqiqa) → sayt /veb_kirish {kod} bilan BIR MARTA oladi.
# Kod — 32 belgi (128 bit), uni faqat o'sha brauzer biladi. Javobda faqat id, ism, username — sayt ko'rinish uchun ishlatadi
# (admin huquqi bermaydi). Bot qayta ishga tushsa kutilayotgan kodlar yo'qoladi — mijoz «Kirish» ni qayta bosadi.
VEB_KIRISH_S = 600
_veb_kirish = {}
_veb_kirish_lock = threading.Lock()
_VEB_KOD_RE = re.compile(r'^[0-9a-f]{32}$')


def veb_kirish_bogla(kod, user):
    kod = str(kod or '').strip().lower()
    if not _VEB_KOD_RE.match(kod) or not (user or {}).get('id'):
        return False
    ism = ' '.join(x for x in (user.get('first_name') or '', user.get('last_name') or '') if x).strip()
    hozir = time.time()
    with _veb_kirish_lock:
        for k in [k for k, v in _veb_kirish.items() if hozir - v['vaqt'] > VEB_KIRISH_S]:
            _veb_kirish.pop(k, None)
        if len(_veb_kirish) > 5000:
            return False
        _veb_kirish[kod] = {'vaqt': hozir, 'user': {'id': str(user['id']), 'ism': ism[:64],
                                                    'username': str(user.get('username') or '')[:64]}}
    return True


# 4897: bot'ga keladigan kontakt xabari saytnikimi yoki konkursnikimi. Sayt raqam oynasini ochishdan OLDIN (/kontakt {kut}) yoki
# «kirish_» tugmasi yuborilganda belgi qo'yiladi; kontakt kelganda bir marta olinadi. 'javob' — bot chatda javob yozadimi.
SAYT_KONTAKT_S = 600
_sayt_kontakt = {}


def sayt_kontakt_kut(uid, javob=False):
    hozir = time.time()
    with _veb_kirish_lock:
        for k in [k for k, v in _sayt_kontakt.items() if hozir - v['vaqt'] > SAYT_KONTAKT_S]:
            _sayt_kontakt.pop(k, None)
        if len(_sayt_kontakt) < 5000:
            _sayt_kontakt[str(uid)] = {'vaqt': hozir, 'javob': bool(javob)}


def sayt_kontakt_ol(uid):
    with _veb_kirish_lock:
        v = _sayt_kontakt.pop(str(uid), None)
    return v if v and time.time() - v['vaqt'] <= SAYT_KONTAKT_S else None


async def kontakt_endpoint(request):
    """4897: Mini App — raqam oynasi. {initData, kut: true} — oyna ochilyapti (kontakt xabari konkursga o'tmaydi);
    {initData, kontakt: '<requestContact response>'} — imzo to'g'ri va o'ziniki bo'lsa akkaunt raqami saqlanadi → {ok, tels}."""
    try:
        data = await request.json()
        uid = check_init_data(str((data or {}).get('initData') or ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        if data.get('kut'):
            sayt_kontakt_kut(uid)
            return web.json_response({'ok': True})
        if data.get('bekor'):   # oynani yopdi — keyingi kontakt yana odatdagi (konkurs) yo'lida
            sayt_kontakt_ol(uid)
            return web.json_response({'ok': True})
        tel = kontakt_tekshir(data.get('kontakt'), uid)
        if not tel:
            return web.json_response({'ok': False})
        await blok(_mijoz_tel_qosh, uid, tel, 'konkurs')
        return web.json_response({'ok': True, 'tels': _mijoz_tels_javob(_mijoz_ol(uid))})
    except Exception as e:
        logger.error(f'kontakt_endpoint: {type(e).__name__}')
        return web.json_response({'ok': False})


def veb_kirish_ol(kod):
    kod = str(kod or '').strip().lower()
    if not _VEB_KOD_RE.match(kod):
        return None
    with _veb_kirish_lock:
        v = _veb_kirish.pop(kod, None)
    return v['user'] if v and time.time() - v['vaqt'] <= VEB_KIRISH_S else None


async def veb_kirish_endpoint(request):
    """4841: brauzerdagi sayt — kod bog'landimi? Ha: {ok, user:{id, ism, username}} (bir marta); yo'q: {ok: false}."""
    try:
        data = await request.json()
        u = veb_kirish_ol((data or {}).get('kod'))
        # 4429: 'tok' — keyingi buyurtma shu akkauntga bog'lanadi (initData o'rniga)
        # 4897: 'tel' — akkaunt raqami bormi; yo'q bo'lsa bot tugma bergan, sayt raqamni /mijoz_holat dan ('tok' bilan) kutadi
        return web.json_response({'ok': True, 'user': u, 'tok': veb_tok_yasa(u['id'], u.get('username')),
                                  'tel': bool(_mijoz_ol(u['id'])['tels'].get('akkaunt'))} if u else {'ok': False})
    except Exception as e:
        logger.error(f'veb_kirish_endpoint: {type(e).__name__}')
        return web.json_response({'ok': False})


async def veb_admin_endpoint(request):
    """4436: brauzerdagi sayt — kirgan akkaunt (vebTok) Owner'mi. {ok, admin}. Tekshiruv faqat shu yerda (imzo + ADMIN_ID)."""
    try:
        data = await request.json()
        return web.json_response({'ok': True, 'admin': check_init_data(str((data or {}).get('vebTok') or '')) == ADMIN_ID})
    except Exception as e:
        logger.error(f'veb_admin_endpoint: {type(e).__name__}')
        return web.json_response({'ok': False, 'admin': False})


async def tg_login_endpoint(request):
    """4429: brauzerdagi sayt — Telegram Login Widget javobi {id, first_name, …, auth_date, hash}. Imzo to'g'ri —
    {ok, user:{id, ism, username}, tok}; aks holda {ok: false}. Admin huquqi bermaydi (sinov — _admin_mi bilan)."""
    try:
        data = await request.json()
        if (data or {}).get('id_token'):   # 4897: OpenID — ism + tasdiqlangan raqam
            u = await blok(check_id_token, data['id_token'])
            tel = u.pop('tel') if u else ''
            if tel:
                await blok(_mijoz_tel_qosh, u['id'], tel, 'konkurs')
        else:
            u = check_login_widget((data or {}).get('tg'))
        if not u:
            return web.json_response({'ok': False})
        return web.json_response({'ok': True, 'user': u, 'tok': veb_tok_yasa(u['id'], u['username'])})
    except Exception as e:
        logger.error(f'tg_login_endpoint: {type(e).__name__}')
        return web.json_response({'ok': False})


# 4429: Login Widget faqat BotFather /setdomain qilingan domenda ishlaydi. Sayt «Sotib olish» bosilishidan OLDIN shu yerdan
# so'raydi: domen tayyor bo'lsa — {ok, bot_id} (oyna bir bosishda ochiladi), bo'lmasa — {ok: false} (eski 4841 deep-link).
# Natija 10 daqiqa xotirada — /setdomain qilingach o'zi yoqiladi, deploy kerak emas.
_TG_LOGIN_HOLAT = {'vaqt': 0, 'ok': False}
_TG_LOGIN_ORIGIN = 'https://nuqtatech.uz'


def _tg_login_holat_ol():
    hozir = time.time()
    if hozir - _TG_LOGIN_HOLAT['vaqt'] < 600:
        return _TG_LOGIN_HOLAT['ok']
    ok = False
    try:
        r = req.get(f'https://oauth.telegram.org/embed/{BOT_USERNAME}',
                    params={'origin': _TG_LOGIN_ORIGIN, 'size': 'large', 'request_access': 'write'}, timeout=8)
        t = r.text or ''   # domen yo'q — faqat «Bot domain invalid» matni; bor — to'liq HTML sahifa
        ok = r.status_code == 200 and len(t) > 100 and 'domain invalid' not in t and 'username invalid' not in t
    except Exception as e:
        logger.error(f'tg_login_holat: {type(e).__name__}')
    _TG_LOGIN_HOLAT.update(vaqt=hozir, ok=ok)
    return ok


# 4897: OpenID BotFather'da yoqilganmi (bot → Login Widget → Allowed URLs). Kutubxona ochadigan manzilning o'zi so'raladi:
# yoqilmagan bo'lsa Telegram «origin required» / «… invalid» matnini beradi. 10 daqiqa xotirada — yoqilgach deploy kerak emas.
_OIDC_HOLAT = {'vaqt': 0, 'ok': False}


def _oidc_holat_ol():
    hozir = time.time()
    if hozir - _OIDC_HOLAT['vaqt'] < 600:
        return _OIDC_HOLAT['ok']
    ok = False
    try:
        r = req.get(_OIDC_ISS + '/auth', params={
            'response_type': 'post_message', 'client_id': BOT_TOKEN.split(':')[0], 'redirect_uri': _TG_LOGIN_ORIGIN + '/',
            'scope': 'openid profile phone telegram:bot_access', 'nonce': 'holat'}, timeout=8)
        t = (r.text or '').lower()
        ok = r.status_code == 200 and len(t) > 100 and 'origin required' not in t and 'domain invalid' not in t
    except Exception as e:
        logger.error(f'oidc_holat: {type(e).__name__}')
    _OIDC_HOLAT.update(vaqt=hozir, ok=ok)
    return ok


async def tg_login_holat_endpoint(request):
    try:
        if not BOT_TOKEN or not BOT_USERNAME:
            return web.json_response({'ok': False})
        ok, oidc = await asyncio.gather(blok(_tg_login_holat_ol), blok(_oidc_holat_ol))
        j = {'ok': bool(ok)}
        if ok or oidc:
            j['bot_id'] = int(BOT_TOKEN.split(':')[0])
        if oidc:
            j.update(oidc=True, nonce=oidc_nonce_yasa())
        return web.json_response(j)
    except Exception as e:
        logger.error(f'tg_login_holat_endpoint: {type(e).__name__}')
        return web.json_response({'ok': False})


async def yozish_ruxsat_endpoint(request):
    """4895: saytda Telegram yozish ruxsati berildi. {initData} → yetmagan xabar(lar) fonda ketadi. Imzosiz — 401."""
    try:
        uid = check_init_data((await request.json()).get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        _fonda(_yetmagan_yubor, uid)
        return web.json_response({'ok': True})
    except Exception as e:
        logger.error(f'yozish_ruxsat_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'xato'}, status=500)


# 4890: Apps Script sekin bo'lsa (get_konkurs 20 s × 2) sayt 36 s javobsiz qolardi. Endi: qatnashchi zaxirada ma'lum —
# darhol javob, ro'yxat fonda yangilanadi; noma'lum — ko'pi bilan KIRISH_HOLAT_KUT_S kutiladi, keyin {kirgan: false,
# kut: true} (o'qish fonda tugaydi, sayt bir marta qayta so'raydi). Bir odamga bir vaqtda bitta o'qish.
KIRISH_HOLAT_KUT_S = float(os.environ.get('KIRISH_HOLAT_KUT_S', '5') or 5)
_kirish_ishlar = {}   # uid -> task


def _kirish_zaxiradan(uid):
    """True — oxirgi olingan konkursning oxirgi olingan ro'yxatida bor (eskirgan bo'lsa ham); aks holda None."""
    kid = str((_konkurs_cache['data'] or _konkurs_zaxira['data'] or {}).get('id') or '')
    with _kk_ids_lock:
        return True if kid and _kk_ids['kid'] == kid and uid in _kk_ids['ids'] else None


def _kirish_oqi(uid):
    kid = str((get_konkurs() or {}).get('id') or '')
    return bool(kid and _kk_qatnashchimi(kid, uid))


async def _kirish_fonda(uid):
    try:
        return await blok(_kirish_oqi, uid)
    except Exception as e:
        logger.error(f'kirish_holat: {type(e).__name__}')
        return False
    finally:
        _kirish_ishlar.pop(uid, None)


async def kirish_holat_endpoint(request):
    """BUGUN224: sayt (bot ichida ochilganda) — shu Telegram akkaunt aktiv konkursda raqam yuborib qatnashganmi.
    Ha bo'lsa sayt profilni «kirgan» qiladi (qayta «Kirish» so'ralmaydi). Javobda raqam YO'Q — faqat {kirgan: bool}
    (4890: javob hali tayyor bo'lmasa + kut: true).
    Himoya: initData imzosi (imzosiz — 401); qatnashchilar ro'yxati — 5 daqiqalik keshdan (_kk_qatnashchimi)."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid:
            return web.json_response({'error': 'Imzo notogri'}, status=401)
        uid = str(uid)
        ish = _kirish_ishlar.get(uid)
        if not ish:
            ish = _kirish_ishlar[uid] = asyncio.create_task(_kirish_fonda(uid))
        if _kirish_zaxiradan(uid):
            return web.json_response({'kirgan': True})
        tayyor, _ = await asyncio.wait({ish}, timeout=KIRISH_HOLAT_KUT_S)
        if not tayyor:
            return web.json_response({'kirgan': False, 'kut': True})
        return web.json_response({'kirgan': bool(ish.result())})
    except Exception as e:
        logger.error(f'kirish_holat_endpoint: {type(e).__name__}')
        return web.json_response({'kirgan': False})


async def elon_changed_endpoint(request):
    """G10.3: sayt (admin) e'lonni saqlaganda shu yerga yuboradi — bot xotirasi yangilanadi.

    Himoya: initData imzosi + FAQAT ADMIN_ID. Oddiy mijoz bu yo'lga kira olmaydi
    (aks holda begona odam xotiradagi narxni buzib, ulashish xabarini o'zgartirardi).
    Kelgan e'lon Sheets'ga yozilgan payload'ning o'zi (sayt elonPayload) —
    images JSON matn, price/cycle matn; _share_result ikkalasini ham tushunadi.
    """
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        elon = data.get('elon')
        if not isinstance(elon, dict):
            return web.json_response({'error': 'Elon yoq'}, status=400)
        num = str(elon.get('num', '') or '').strip()
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        if _nums_oqi(data, num) is None:   # BUGUN224: savat raqamlari — faqat tekshiruv (bu yerda ishlatilmaydi)
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        elon['num'] = int(num)
        with _elon_cache_lock:
            eski = _ELON_CACHE['by_num'].get(num)
        # Sayt payload'ida channel_message_id YO'Q — xotiradagisi saqlanib qolsin (aks holda post «yo'qolardi»)
        if eski and not elon.get('channel_message_id'):
            elon['channel_message_id'] = eski.get('channel_message_id', '')
        elon_cache_put(elon)
        # G11.2: kanal posti — tahrir / o'chirish / avto-post (fonda)
        asyncio.get_event_loop().run_in_executor(None, kanal_sinxron, eski, elon)
        return web.json_response({'ok': True})
    except Exception as e:
        logger.error(f'elon_changed: {e}')
        return web.json_response({'error': str(e)}, status=500)


async def kanal_buyruq(chat_id, cmd, num):
    """/post N · /yana N · /postochir N — natija adminga."""
    if cmd == '/post':
        mid, xato = await blok(kanal_post, num)
        await blok(send_msg, chat_id, f"✅ №{num} kanalga chiqdi (id {mid}) — {elon_kanali(num)}" if mid else f"❌ №{num}: <code>{html_escape(xato)}</code>",
                   kollaj_tugma(mid) if mid else None)
        kollaj_nusxa_fonda(mid)
    elif cmd == '/yana':
        mid, xato = await blok(kanal_yana_keldi, num)
        await blok(send_msg, chat_id, f"🔄 №{num} qayta postlandi (yangi id {mid})" if mid else f"❌ №{num}: <code>{html_escape(xato)}</code>",
                   kollaj_tugma(mid) if mid else None)
        kollaj_nusxa_fonda(mid)
    else:
        ok, xato = await blok(kanal_ochir, num)
        await blok(send_msg, chat_id, f"🗑 №{num} posti o'chirildi" if ok else f"❌ №{num}: <code>{html_escape(xato)}</code>")


async def kanal_post_endpoint(request):
    """G11.2: saytdagi «📣 Kanalga» / «🔄 Yana keldi» tugmalari. Faqat admin (initData). Javob: {ok, mid}."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        num = str(data.get('num', '') or '').strip()
        if not re.fullmatch(r'\d{1,6}', num):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        if _nums_oqi(data, num) is None:   # BUGUN224: savat raqamlari — faqat tekshiruv (bu yerda ishlatilmaydi)
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        amal = str(data.get('amal', 'post'))
        yon = str(data.get('yonalish', '') or '')[:20]   # ALOQA: sayt yuborgan bo'lim (bo'lmasa — e'lonning yo'nalishi)
        if data.get('kor') is True:   # 4809: Proverka «Kanal» varag'i — post HTML'i, hech qayerga yuborilmaydi
            karta = [str(n) for n in (data.get('azo') or [])[:50] if re.fullmatch(r'\d{1,6}', str(n))]
            x = await blok(kanal_kor, num, yon, 'tc' if data.get('joy') == 'tc' else 'kanal',
                           data.get('shablon') if isinstance(data.get('shablon'), dict) else None, karta)
            return web.json_response({'ok': bool(x['html']), **x})
        if data.get('test') is True:   # 3346: «🧪 Test kanal» — test kanalga, id yozilmaydi, asl post o'chmaydi («yana» ham)
            mid, xato = await blok(kanal_sinov_post, num, yon)
            if not mid:
                return web.json_response({'ok': False, 'error': xato, 'test': True})
            kanal = kanal_tanla('sinov')
            izoh = str(data.get('izoh', '') or '').strip()[:300]   # 4809: test postining tagida — qaysi ish, nimani tekshirish
            if izoh:
                await blok(send_msg, kanal, '🧪 ' + html_escape(izoh))
            await blok(send_msg, admin_joy('post'), f"🧪 №{num} TEST kanalga (saytdan, id {mid}) — {kanal}")
            return web.json_response({'ok': True, 'mid': mid, 'kanal': kanal, 'test': True})
        if amal == 'yana':
            mid, xato = await blok(kanal_yana_keldi, num, yon)
        else:
            mid, xato = await blok(kanal_post, num, yon)
        if not mid:
            return web.json_response({'ok': False, 'error': xato})
        # B28: kollaj tugmasi admin lichkasiga (saytdan yuborilgan post uchun ham)
        kanal = elon_kanali(num)
        kanallar = [kanal_nomi(c) for c in elon_kanallari([num])] or [kanal_nomi(kanal)]   # 3403: «✅ Camera kanaliga chiqdi»
        await blok(send_msg, admin_joy('post'), f"📣 №{num} kanalga chiqdi (saytdan, id {mid}) — {', '.join(kanallar)}", kollaj_tugma(mid))
        kollaj_nusxa_fonda(mid)
        return web.json_response({'ok': True, 'mid': mid, 'kanal': kanal, 'kanallar': kanallar})
    except Exception as e:
        logger.error(f'kanal_post_endpoint: {e}')
        return web.json_response({'error': str(e)}, status=500)


async def konkurs_qayta_endpoint(request):
    """3668 (Owner 2026-11-17): sayt Mijozlar → konkurs qatnashchisi javob bermagan → «Qayta yozish».
    Faqat admin (initData). {initData, uid} → Apps Script konkursQaytaYoz (shu odamning oxirgi qatori qayta navbatga) →
    yetkazish fonda (faqat unga, /konkursdavom kabi). Javob {ok, id} yoki {ok: False, error}."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        kim = str(data.get('uid') or '').strip()
        if not re.fullmatch(r'\d{3,20}', kim):
            return web.json_response({'error': 'uid notogri'}, status=400)
        r = await _kk_sorov('konkursQaytaYoz', urinish=2, uid=kim)
        if r is None:
            return web.json_response({'ok': False, 'error': 'Apps Script javob bermadi'})
        if not r.get('ok'):
            m = r.get('msg') or 'xato'
            if m == 'band':
                m = f"bot hozir yubormoqda — {r.get('kut_s', '?')} s dan keyin"
            return web.json_response({'ok': False, 'error': m})
        kid = str(r.get('id') or '')
        _konkurs_cache['data'] = None
        _konkurs_cache['time'] = 0
        asyncio.create_task(konkurs_tugat_va_yetkaz(kid, False, 'admin: qayta yoz (sayt)', 'buyruq', ADMIN_ID))
        return web.json_response({'ok': True, 'id': kid})
    except Exception as e:
        logging.exception('konkurs_qayta')
        return web.json_response({'ok': False, 'error': 'Server xatosi'}, status=500)


async def kanal_toplam_endpoint(request):
    """B29 (BUGUN31): saytda uzoq bosib belgilangan e'lonlar → «📣 Yuborish» → bitta to'plam posti.
    Faqat admin (initData). {initData, nums: [248, 251, …]} → {ok, mid, kanal, kanallar, nums, otkazildi}.
    3403: kanal — birinchi kanal, kanallar — chiqqan kanallar nomi (["Camera", "PC"])."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        nums = data.get('nums')
        if not isinstance(nums, list) or not 1 <= len(nums) <= 50:
            return web.json_response({'error': "1–50 ta e'lon tanlang"}, status=400)
        nums = [str(n).strip() for n in nums]
        if not all(re.fullmatch(r'\d{1,6}', n) for n in nums):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        if data.get('test') is True:   # 3346: «🧪 Test kanal»
            mid, xato, yuborildi, otkazildi = await blok(kanal_sinov_toplam, nums)
            if not mid:
                return web.json_response({'ok': False, 'error': xato, 'otkazildi': otkazildi, 'test': True})
            kanal = kanal_tanla('sinov')
            await blok(send_msg, admin_joy('post'), f"🧪 Saytdan to'plam TEST kanalga: {len(yuborildi)} ta e'lon "
                                                     f"(№{', №'.join(str(n) for n in yuborildi)}, id {mid}) — {kanal}")
            return web.json_response({'ok': True, 'mid': mid, 'kanal': kanal, 'nums': yuborildi, 'otkazildi': otkazildi,
                                      'test': True})
        mid, xato, yuborildi, otkazildi = await blok(kanal_toplam, nums)
        if not mid:
            return web.json_response({'ok': False, 'error': xato, 'otkazildi': otkazildi})
        chatlar = elon_kanallari(yuborildi) or [kanal_tanla('toplam')]
        kanallar = [kanal_nomi(c) for c in chatlar]
        izoh = f"📣 Saytdan to'plam: {len(yuborildi)} ta e'lon (№{', №'.join(str(n) for n in yuborildi)}) kanalga chiqdi (id {mid}) — {', '.join(kanallar)}"
        if otkazildi:
            izoh += "\n⏭ O'tkazildi: " + ', '.join(f"№{o['num']} ({html_escape(o['sabab'])})" for o in otkazildi)
        await blok(send_msg, admin_joy('post'), izoh, kollaj_tugma(mid))
        kollaj_nusxa_fonda(mid)
        return web.json_response({'ok': True, 'mid': mid, 'kanal': chatlar[0], 'kanallar': kanallar, 'nums': yuborildi, 'otkazildi': otkazildi})
    except Exception as e:
        logger.error(f'kanal_toplam_endpoint: {e}')
        return web.json_response({'error': str(e)}, status=500)


async def kanal_karta_endpoint(request):
    """4894: «Telegramga chiqar» → `Kanal` varag'ida karta (yuborilmaydi). Faqat admin.
    {initData, nums: [248, …], guruh: bool, birga: bool} → {ok, natija: [{karta, num, bor | yangi, bosqich}], otkazildi}."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        nums = data.get('nums')
        if not isinstance(nums, list) or not 1 <= len(nums) <= 50:
            return web.json_response({'error': "1–50 ta e'lon tanlang"}, status=400)
        nums = [str(n).strip() for n in nums]
        if not all(re.fullmatch(r'[0-9]{1,6}', n) for n in nums):
            return web.json_response({'error': 'Nomer notogri'}, status=400)
        natija, xato, otkazildi = await blok(kanal_karta_och, nums, data.get('guruh') is True, data.get('birga') is True)
        return web.json_response({'ok': natija is not None, 'natija': natija or [], 'error': xato, 'otkazildi': otkazildi})
    except Exception as e:
        logger.error(f'kanal_karta_endpoint: {type(e).__name__}')
        return web.json_response({'error': 'Server xatosi'}, status=500)


async def sardor_endpoint(request):
    """4909: Sardor sayti (server tomoni) — navbat, TashComp sozlamasi, ko'rinish. Kalitsiz — 403."""
    try:
        data = await request.json()
    except Exception:
        data = None
    if not isinstance(data, dict) or not sardor_kalit_togri(data.get('kalit')):
        return web.json_response({'ok': False, 'xato': 'ruxsat'}, status=403)
    try:
        return web.json_response(await blok(sardor_amal, data))
    except Exception as e:
        logger.error(f'sardor_endpoint: {type(e).__name__}')
        return web.json_response({'ok': False, 'xato': 'server'}, status=500)


async def kanal_guruh_endpoint(request):
    """BUGUN251: saytdagi rang guruhi bloki — «📣 Kanalga» / «🔄 Qayta yuborish» / «🎨 Ranglarni alohida yuborish» va
    guruh o'zgargandan keyingi tahrir. Faqat admin (initData).
    {initData, id: 'g12', amal: 'yubor' | 'alohida' | 'tahrir', alohida: bool} →
    yubor: {ok, mid, havola, test} · alohida / tahrir: {ok, fonda: true} (natija adminga Telegram'da)."""
    try:
        data = await request.json()
        uid = check_init_data(data.get('initData', ''))
        if not uid or uid != ADMIN_ID:
            return web.json_response({'error': 'Faqat admin'}, status=401)
        gid = str(data.get('id', '') or '').strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,20}', gid):
            return web.json_response({'error': 'Guruh id notogri'}, status=400)
        amal = str(data.get('amal', 'yubor'))
        if data.get('test') is True and amal in ('yubor', 'alohida'):   # 3346: «🧪 Test kanal» — Guruhlar'ga yozilmaydi
            if amal == 'alohida':
                return web.json_response({'ok': False, 'error': "Test rejimida: «📣 Kanalga» → «Ha — har rang alohida»"})
            mid, xato, havola = await blok(guruh_sinov_yubor, gid, bool(data.get('alohida')))
            if not mid:
                return web.json_response({'ok': False, 'error': xato})
            return web.json_response({'ok': True, 'mid': mid, 'havola': havola, 'test': True, 'sinov': True,
                                      'alohida': bool(data.get('alohida'))})
        if amal == 'yubor':
            mid, xato, havola = await blok(guruh_yubor, gid, bool(data.get('alohida')))
            if not mid:
                return web.json_response({'ok': False, 'error': xato})
            return web.json_response({'ok': True, 'mid': mid, 'havola': havola, 'test': guruh_test_rejim(),
                                      'alohida': bool(data.get('alohida'))})
        if amal == 'alohida':
            with _elon_cache_lock:
                g = (_ELON_CACHE.get('guruhlar') or {}).get(gid)
            if g is not None and not guruh_kanal_oqi(g).get('m'):
                return web.json_response({'ok': False, 'error': "Guruh posti kanalda yo'q — avval «Kanalga»"})
            _fonda(guruh_ranglar_fon, gid)
            return web.json_response({'ok': True, 'fonda': True})
        if amal == 'tahrir':
            _fonda(guruh_tahrir_fon, gid)
            return web.json_response({'ok': True, 'fonda': True})
        return web.json_response({'error': "Noma'lum amal"}, status=400)
    except Exception as e:
        logger.error(f'kanal_guruh_endpoint: {e}')
        return web.json_response({'error': str(e)}, status=500)


async def qongiroq(request):
    """Owner #4083: «Qo'ng'iroq qilish» tugmasi. Telegram tugmasi `tel:` havolani olmaydi — sahifa terish oynasini o'zi ochadi."""
    tel = re.sub(r'[^\d+]', '', ALOQA_TEL)
    return web.Response(content_type='text/html', charset='utf-8', text=f'''<!doctype html><html lang="uz"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">
<title>Nuqta tech</title><style>
body{{margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:24px;font-family:Inter,system-ui,sans-serif;background:light-dark(#fff,#111);color:light-dark(#111,#fff)}}
b{{font-size:28px;white-space:nowrap}}a{{background:#1f9d55;color:#fff;text-decoration:none;font-size:20px;font-weight:600;padding:16px 32px;border-radius:16px}}
</style></head><body><b>{html_escape(ALOQA_TEL)}</b><a href="tel:{tel}">Qo'ng'iroq qilish</a>
<script>location.href="tel:{tel}"</script></body></html>''')

async def health(request):
    return web.json_response({'status': 'ok'})

async def keep_alive():
    """Har 10 daqiqada botning O'ZIGA `/health` so'rovi — servis uxlab qolmasin.

    🔴 2026-09-04: bu funksiya bir marta O'CHIRILGAN edi — «Render pullik
    tarifda doim yoniq» degan taxminga tayanib. Taxmin NOTO'G'RI edi va
    foydalanuvchidan so'ralmagan ham. Qaytarildi.
    🔴 BOSHQA HECH QACHON O'CHIRILMAYDI — avval foydalanuvchidan so'raladi.

    `RENDER_URL` env qo'yilmagan bo'lsa funksiya hech narsa qilmaydi.
    """
    render_url = os.environ.get('RENDER_URL', '')
    if not render_url:
        logger.warning('keep_alive: RENDER_URL yoq — bot uxlab qolishi mumkin')
        return
    while True:
        await asyncio.sleep(600)
        try:
            # blok() bilan: so'rov alohida ipda ketadi va event loop'ni to'xtatmaydi (T1)
            await blok(req.get, f'{render_url}/health', timeout=10)
        except Exception as e:
            logger.error(f'keep_alive: {e}')

@web.middleware
async def cors_middleware(request, handler):
    if request.method == 'OPTIONS':
        return web.Response(headers={
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type',
        })
    response = await handler(request)
    response.headers['Access-Control-Allow-Origin'] = '*'
    return response

_ESKI_UPD = {}   # eski bot update_id → vaqt (Telegram qayta yuborsa — bir marta javob)


def _eski_bot_javob(upd):
    """BUGUN145: eski botga yozgan / tugma bosgan odamga ESKI bot tokeni bilan yangi bot havolasi.
    Nega: eski bot webhook'i ham /webhook ga kelardi — javob yangi token bilan ketib, yangi botga kirmaganlarga
    yetmasdi (403), mijoz javobsiz qolardi (foydalanuvchi, 2026-10-12)."""
    cq = upd.get('callback_query') or {}
    msg = upd.get('message') or cq.get('message') or {}
    chat = msg.get('chat') or {}
    if chat.get('type') != 'private':
        return
    if cq.get('id'):
        _kk_tg('answerCallbackQuery', {'callback_query_id': cq['id']}, token=ESKI_BOT_TOKEN, urinish=1)
    havola = f'https://t.me/{BOT_USERNAME}'
    m = re.match(r'^/start\s+([A-Za-z0-9_-]{1,64})$', (upd.get('message') or {}).get('text') or '')
    if m:   # e'lon / konkurs havolasi — yangi botda o'sha joyga ochilsin
        havola += f'?start={m.group(1)}'
    matn = ('Assalomu alaykum! 👋\n\n'
            f'Botimiz yangi manzilga ko\'chdi — <b>Nuqta tech</b>: @{BOT_USERNAME}\n\n'
            'Pastdagi tugmani bosing va «Start» ni bosing — e\'lonlar, narxlar va savollar endi o\'sha yerda.')
    mk = {'inline_keyboard': [[{'text': '👉 Yangi botga o\'tish', 'url': havola}]]}
    _kk_tg('sendMessage', {'chat_id': chat.get('id'), 'text': matn, 'parse_mode': 'HTML', 'reply_markup': mk},
           token=ESKI_BOT_TOKEN)


async def eski_webhook(request):
    """BUGUN145: eski bot webhook'i — darhol 200 (T1), javob fonda."""
    if webhook_begona(request):
        logger.warning('eski webhook: maxfiy kalit mos emas — 403')
        return web.Response(status=403)
    try:
        data = await request.json()
    except Exception:
        return web.json_response({'ok': True})
    if isinstance(data, dict) and ESKI_BOT_TOKEN:
        uid = data.get('update_id')
        hozir = time.time()
        if uid not in _ESKI_UPD:
            _ESKI_UPD[uid] = hozir
            for k in [k for k, v in _ESKI_UPD.items() if hozir - v > 3600]:
                _ESKI_UPD.pop(k, None)
            asyncio.create_task(blok(_eski_bot_javob, data))
            # BUGUN173: eski botga yozgan — Mijozlar.eski_bot (fonda; javob bilan birga emas)
            kim = data.get('message') or data.get('callback_query') or {}
            chat = kim.get('chat') or (kim.get('message') or {}).get('chat') or {}
            if chat.get('type') == 'private':
                asyncio.create_task(mijoz_bot_qayd(kim.get('from'), 'eski'))
    return web.json_response({'ok': True})


def _webhook_ornat(render_url):
    """Ishga tushganda ikkala botning webhook'i: yangi bot → /webhook, eski bot → /webhook-eski (aralashtirilmaydi).
    Epaqa: yangi bot so'rovida timeout ham, try ham yo'q edi — Telegram javob bermasa main() osilib qolardi (fon sikllari:
    buyurtma xabari, chek eslatmasi, konkurs taymeri ishga tushmasdi), tarmoq xatosida esa bot butunlay yiqilardi.
    Endi xato — faqat logda (xato turi; URL'da token bor), bot ishlayveradi: Telegram oldingi webhook'ni saqlab turadi."""
    try:
        # BUGUN6 §2: allowed_updates — `chat_member` (kanal xush kelibsiz) sukut bo'yicha kelmaydi
        r = req.post(f'{TG_API}/setWebhook', json=webhook_sozlama(f'{render_url}/webhook', ALLOWED_UPDATES), timeout=20)
        logger.info(f'Webhook: {r.json()}')
    except Exception as e:
        logger.error(f'setWebhook: {type(e).__name__} — bot ishlayveradi (Telegram oldingi webhook bilan)')
    if ESKI_BOT_TOKEN and ESKI_BOT_TOKEN != BOT_TOKEN:
        # BUGUN145: eski bot o'z yo'liga — javobni eski token bilan beradi (yangi bot havolasi)
        try:
            r2 = req.post(f'https://api.telegram.org/bot{ESKI_BOT_TOKEN}/setWebhook', timeout=20,
                          json=webhook_sozlama(f'{render_url}/webhook-eski', ['message', 'callback_query']))
            logger.info(f'Eski bot webhook: {r2.json()}')
        except Exception as e:
            logger.error(f'eski bot webhook: {type(e).__name__}')


async def main():
    # 3322: blok() sukut ipxonasi (CPU×5, Render'da ~10) — 500 kishi birdan kirsa Telegram / Sheets so'rovlari navbatda qolardi
    asyncio.get_running_loop().set_default_executor(concurrent.futures.ThreadPoolExecutor(max_workers=64))
    _bron_yuklash()   # BUGUN208
    _chala_yukla()   # 4825
    _savat_yukla()   # 5716
    _mijoz_yuklash()  # BUGUN225
    _bron_tikla_ochiq()   # 4868: lokal fayldan (Render'da odatda bo'sh) — Sheets'dan keyin yana
    _kk_navbat_yuklash()   # 3322
    app = web.Application(middlewares=[cors_middleware], client_max_size=60 * 1024 * 1024)   # 3386: chek fayli — Telegram chegarasi (50 MB) + forma
    app.router.add_post('/webhook', webhook)
    app.router.add_post('/webhook-eski', eski_webhook)   # BUGUN145: eski bot → yangi bot havolasi
    app.router.add_post('/notify', notify_endpoint)
    app.router.add_post('/konkurs_started', konkurs_started_endpoint)
    app.router.add_post('/reroll_notify', reroll_notify_endpoint)
    app.router.add_post('/sotuv_kanal', sotuv_kanal_endpoint)   # 4817: Ombor sotuvi → kanal posti «sotildi» (API_KEY)
    app.router.add_post('/publish', publish_endpoint)
    app.router.add_post('/label', label_endpoint)
    app.router.add_post('/share', share_endpoint)   # G9.1: ulashish uchun tayyor rasmli xabar
    app.router.add_post('/havola_ochildi', havola_ochildi_endpoint)   # 4825: elon_ / guruh_ / savat_ havolasi ochildi
    app.router.add_post('/savat_holat', savat_holat_endpoint)   # 5716: sayt savati → mijozga eslatma (1 soat / 1 kun / 3 kun)
    app.router.add_post('/bron_tekshir', bron_tekshir_endpoint)   # BUGUN208: «Sotib olish» — e'lon bronmi (faqat true/false)
    app.router.add_post('/buyurtma', buyurtma_endpoint)
    app.router.add_post('/mijoz_holat', mijoz_holat_endpoint)   # BUGUN225: profil — raqamlar (BUGUN271: to'liq, faqat egasiga) + Buyurtmalarim
    app.router.add_post('/chek_tolov', chek_tolov_endpoint)   # 3397: to'lov sahifasidan chek (kalit — buyurtma HMAC)
    app.router.add_post('/madina', madina_endpoint)   # 5575: chek va buyurtma — faqat Madina
    app.router.add_post('/chek_holat', chek_holat_endpoint)   # 3397: to'lov sahifasi — chek holati
    app.router.add_post('/tolov_qadam', tolov_qadam_endpoint)   # 4896: to'lov sahifasi — mijoz qadamlari
    app.router.add_post('/chek_yukla', chek_yukla_endpoint)   # 3259: «Buyurtmalarim» dan chek rasmi → bot chati → adminga (bot yo'li bilan bir xil)
    app.router.add_post('/saqlangan', saqlangan_endpoint)       # 4898: saqlangan e'lonlar akkauntda
    app.router.add_post('/mijoz_tel', mijoz_tel_endpoint)       # BUGUN271: profil — yetkazish raqamini o'zgartirish
    app.router.add_post('/buyurtma_bekor', buyurtma_bekor_endpoint)   # BUGUN225: mijoz buyurtmani bekor qildi
    app.router.add_post('/buyurtma_qabul', buyurtma_qabul_endpoint)   # 3288: mijoz «✅ Qabul qilib oldim»
    app.router.add_post('/buyurtma_sharh', buyurtma_sharh_endpoint)   # 3288: sharh / baho → «yopildi» (3262 ham shu)
    app.router.add_post('/isbot_rasm', isbot_rasm_endpoint)           # 3288: yetkazish isboti rasmi (egasi / admin)
    app.router.add_post('/admin_buyurtmalar', admin_buyurtmalar_endpoint)   # 3288: admin — buyurtmalar ro'yxati
    app.router.add_post('/admin_buyurtma', admin_buyurtma_endpoint)   # 3288: admin — isbot · qabul · yopish
    app.router.add_post('/admin_tikla', admin_tikla_endpoint)         # 5713: yo'qolgan buyurtma — jim qayta yozish
    app.router.add_post('/admin_buyurtma_tahrir', admin_buyurtma_tahrir_endpoint)   # 3306: admin — tarkib / dona / narx
    app.router.add_post('/kontakt', kontakt_endpoint)   # 4897
    app.router.add_post('/veb_kirish', veb_kirish_endpoint)       # 4841: brauzerda Telegram orqali kirish
    app.router.add_post('/tg_login', tg_login_endpoint)           # 4429: brauzerda Telegram Login Widget (imzo → tok)
    app.router.add_post('/veb_admin', veb_admin_endpoint)           # 4436: brauzerda kirgan Owner — admin
    app.router.add_get('/tg_login_holat', tg_login_holat_endpoint)   # 4429: domen tayyormi (BotFather /setdomain)
    app.router.add_post('/yozish_ruxsat', yozish_ruxsat_endpoint)
    app.router.add_post('/kirish_holat', kirish_holat_endpoint)   # BUGUN224: konkurs qatnashchisi — saytda avto-kirish   # BUGUN171: «Sotib olish» — adminga darhol xabar
    app.router.add_post('/konkurs/captcha', konkurs_captcha_endpoint)   # BUGUN125: Mini App tekshiruvi
    app.router.add_post('/konkurs/qatnash', konkurs_qatnash_endpoint)
    app.router.add_post('/konkurs/boshla', konkurs_boshla_endpoint)     # BUGUN233: eski Telegram — ?start= siz
    app.router.add_post('/elon_changed', elon_changed_endpoint)   # G10.3: admin saqlaganda xotira yangilanadi + G11.2 kanal sinxron
    app.router.add_post('/kanal_post', kanal_post_endpoint)       # G11.2: saytdan «Kanalga» / «Yana keldi»
    app.router.add_post('/tashco/jasur', tashco_jasur_endpoint)   # 3428: Jasur skripti — ish olish / natija
    app.router.add_post('/tashco', tashco_endpoint)               # 3428: saytdan «🏷 TashComp'ga» — TashkentComp bo'limi
    app.router.add_post('/tashco_taxmin', tashco_taxmin_endpoint)   # 3828: «⭐ mos» bo'lim taxmini
    app.router.add_post('/tashco_toplam', tashco_toplam_endpoint)   # 4869: ko'p tanlab — fonda, 5 tadan
    app.router.add_post('/tashco_toplam_holat', tashco_toplam_holat_endpoint)
    app.router.add_post('/tashco_kor', tashco_kor_endpoint)       # 4806.3: Proverka — TashComp ko'rinishi (faqat o'qish)
    app.router.add_post('/tashco_namuna', tashco_namuna_endpoint) # 4815: namuna — TashComp'ga ketadiganning o'zi, faqat NUSXA guruhga
    app.router.add_post('/konkurs_qayta', konkurs_qayta_endpoint)   # 3668: Mijozlar → konkurs «Qayta yozish»
    app.router.add_post('/kanal_toplam', kanal_toplam_endpoint)   # B29: saytda belgilanganlar → bitta to'plam posti
    app.router.add_post('/kanal_karta', kanal_karta_endpoint)     # 4894: `Kanal` varag'ida karta (yuborilmaydi)
    app.router.add_post('/sardor', sardor_endpoint)     # 4909: Sardor sayti navbati
    app.router.add_post('/kanal_guruh', kanal_guruh_endpoint)     # BUGUN251: rang guruhi posti
    app.router.add_get('/health', health)
    app.router.add_get('/qongiroq', qongiroq)     # Owner #4083
    app.router.add_route('OPTIONS', '/{path_info:.*}', lambda r: web.Response())
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', PORT)
    await site.start()
    render_url = os.environ.get('RENDER_URL', '')
    if render_url:
        await blok(_webhook_ornat, render_url)
    # Servis uxlab qolmasin — har 10 daqiqada o'ziga so'rov
    asyncio.create_task(keep_alive())
    asyncio.create_task(mijoz_sync_loop())   # BUGUN227: Sheets dan yuklash + yozish navbati
    _fonda(eski_klaviatura_olib_tashla, ADMIN_ID, True)   # 4266: Owner chatida qolgan «📱 Raqamni ulashish» — jim olinadi
    asyncio.create_task(buyurtma_xabar_loop())   # BUGUN295: adminga yetmagan buyurtma xabarlari (sayt zaxirasi ham)
    asyncio.create_task(chek_eslatma_loop())   # BUGUN305: 1 soat chek kelmasa — adminga bitta eslatma
    # 5518: ochiq_eslatma_loop o'chirildi — ro'yxat Owner'ga emas, oyda bir Boss'ga (amal 'ochiq'); qo'lda — /ochiq
    asyncio.create_task(chala_loop())   # 4825/5716: chala yozuvlar (Owner'ga xabar yo'q — Boss ro'yxati)
    asyncio.create_task(savat_loop())   # 5716: tashlab ketilgan savat — mijozga eslatma
    asyncio.create_task(sharh_loop())   # 3262: 3 kundan keyin baho so'rash, sharh — adminga
    asyncio.create_task(mijoz_kop_loop())   # 3176: /start + kanal voqealari — to'plab, fonda (BUGUN232 navbati o'rniga)
    asyncio.create_task(savat_eslatma_loop())   # 3184: savatda qolgan tovar — eslatma (SAVAT_ESLATMA, sukut quruq)
    asyncio.create_task(mijoz_birlashtir_loop())   # 3184: takror Mijozlar qatorlari — kunda bir marta, 04:00
    # Bot ishga tushganda: aktiv konkursga taymer + yetkazilmay qolgan xabarlar davomi (holat jadvaldan — BUGUN108)
    asyncio.create_task(konkurs_tiklash())
    asyncio.create_task(kk_navbat_loop())   # 3322: konkurs qatnashish navbati (fayldan qolgani ham)
    _kk_navbat_uygot()
    try:   # 3322: Render deploy — SIGTERM; navbat yozib bo'linadi (Windows'da yo'q — o'tkaziladi)
        import signal
        asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, lambda: asyncio.create_task(_kk_navbat_tugat()))
    except (NotImplementedError, AttributeError, RuntimeError):
        pass
    asyncio.create_task(guruh_tiklash())   # 3110: /guruh mavzulari jadvaldan (qayta ishga tushsa ham qoladi)
    asyncio.create_task(tashco_tiklash())   # 3428: TashkentComp tarqatish sozlamasi jadvaldan
    asyncio.create_task(tashco_loop())      # 3428: vaqti kelsa — bitta e'lon (yoqilgan va sinov ko'rilgan bo'lsa)
    # Bot ishga tushganda: e'lon xotirasi (G10.3) + oxirgi elon raqami — BITTA yuklashdan
    try:
        if await blok(elon_cache_load) and _ELON_CACHE['by_num']:   # BUGUN232: alohida ipda — Sheets kechiksa webhook to'xtamaydi
            _last_sent['num'] = max(int(k) for k in _ELON_CACHE['by_num'].keys())
            logger.info(f"Last elon num: {_last_sent['num']}")
    except Exception as e:
        logger.error(f'init elon_cache: {e}')
    asyncio.create_task(elon_cache_loop())   # kuniga bir marta ehtiyot yuklash
    asyncio.create_task(ai_hisobot_loop())   # BUGUN244: «🤖 AI yordamchi» mavzusiga har 5 soatda hisobot
    if KANAL_TOMCHI_BOSHI:
        asyncio.create_task(tomchi_loop())   # 3184.5: 15 kunlik tomchi (env yo'q — o'chiq)
    # 3227: sozlama holati — faqat bor / yo'q (qiymat logga yozilmaydi)
    # 3403: env o'qilganini ko'rish uchun — faqat yo'nalish nomlari, kanal manzili logga yozilmaydi
    logger.info("sozlama: yo'nalish kanallari — %s", ', '.join(sorted(k for k in MAIN_KANALLAR if k != '*')) or 'alohida emas')
    logger.info('sozlama: asosiy kanal %s · tomchi %s · webhook kaliti %s', 'ulangan' if MAIN_KANALLAR else "yo'q",
                'yoqilgan' if KANAL_TOMCHI_BOSHI else "o'chiq", 'bor' if WEBHOOK_SECRET else "yo'q")
    await sozlama_ogohlantir()   # 4081: ilgari faqat logda edi — endi adminga ham (bir marta, ishga tushganda)
    logger.info(f'Started on port {PORT} · bot @{BOT_USERNAME}')
    while True:
        await asyncio.sleep(3600)

if __name__ == '__main__':
    asyncio.run(main())
