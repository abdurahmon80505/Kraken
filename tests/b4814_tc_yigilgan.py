"""4814 (4703 dan beri rich post): TashComp postida xarakteristika va izoh kanal postidagidek yig'ilgan blokda (<details>),
sarlavhasi ko'rinib turadi; jadval blok ichida, izoh — o'z bloki.
python tests/b4814_tc_yigilgan.py → «OK»"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402

E = {'num': 223, 'specId': 'm1', 'status': 'active', 'price': '500', 'condition': 'used', 'images': '', 'izoh': 'Ekran singan'}
M = {'m1': {'specUz': '• Ekran: 6.8 dyum\n• Protsessor: Tensor G5', 'specRu': '• Экран: 6.8\n• Процессор: G5'}}
for joy in ('tc', 'kanal'):
    m = bot.build_rich_html(E, M, premium=False, joy=joy)
    assert m.count('<details>') == m.count('</details>') == 2 and '<details open' not in m, m
    oldin, spec, izoh = m.split('<details>')
    spec, orada = spec.split('</details>')
    izoh, keyin = izoh.split('</details>')
    assert spec == ('<summary>📋 Texnik xarakteristika / Характеристики</summary>'
                    + bot._rich_table(M['m1']['specUz'], M['m1']['specRu'])), spec
    assert orada == '' and izoh.startswith('<summary>📝 Izoh') and 'Ekran singan' in izoh, m   # izoh — o'z bloki
    assert 'Protsessor' not in oldin + keyin and 'Ekran singan' not in oldin + keyin, m      # blok tashqarisida emas
    assert 'Holati' in oldin and 'Sotib olish' in keyin, m
print('OK')
