"""4817: /sotuv_kanal — Ombor sotuvi → kanal posti (faqat API_KEY / admin; faqat raqamlar; ish fonda).
python tests/b4817_sotuv_kanal.py → «OK»"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402


class So:
    def __init__(self, d):
        self.d = d
        self.headers = {}

    async def json(self):
        return self.d


chaqirildi = []
bot._fonda = lambda fn, *a: chaqirildi.append((fn, a))
bot.API_KEY = 'sinov-kalit-4817'


async def chaqir(d):
    r = await bot.sotuv_kanal_endpoint(So(d))
    return r.status, json.loads(r.text)


async def sinov():
    s, j = await chaqir({'nums': ['328']})
    assert s == 401 and not chaqirildi, (s, j)                       # kalitsiz — yo'q
    s, j = await chaqir({'nums': ['328'], 'key': 'notogri'})
    assert s == 401 and not chaqirildi, (s, j)                       # noto'g'ri kalit — yo'q
    s, j = await chaqir({'nums': ['x', '1&a=b'], 'key': bot.API_KEY})
    assert s == 200 and j.get('ok') is False and not chaqirildi, (s, j)   # raqam emas — hech narsa
    s, j = await chaqir({'nums': ['328', 'x', 330], 'key': bot.API_KEY})
    assert s == 200 and j == {'ok': True, 'nums': ['328', '330']}, (s, j)
    assert chaqirildi == [(bot.sotuv_kanal_yangila, (['328', '330'],))], chaqirildi
    bot.API_KEY = ''
    s, j = await chaqir({'nums': ['328'], 'key': ''})
    assert s == 401, (s, j)                                          # kalit qo'yilmagan — yopiq


asyncio.run(sinov())
print('OK')
