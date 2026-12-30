"""4810 (4703 dan beri matn emas, rich post): xarakteristika — har qatori jadvalning alohida qatori (nom | qiymat), yopishmaydi.
python tests/b4810_tc_jadval.py → «OK»"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import bot  # noqa: E402

m = bot._rich_table('• Ekran: 6.8 dyum\n• Protsessor: Tensor G5', '• Экран: 6.8\n• Процессор: G5')
q = m.split('<tr>')[1:]
assert m.startswith('<table') and m.endswith('</table>') and m.count('<table') == 1, m
assert q[0] == '<td><b>Ekran</b></td><td>6.8 dyum</td></tr>' and q[1] == '<td><b>Protsessor</b></td><td>Tensor G5</td></tr>', q
assert q[2] == '<td colspan="2">\u00a0</td></tr>', q                   # uz / ru orasida bo'sh qator
assert q[3] == '<td><b>Экран</b></td><td>6.8</td></tr>' and q[4].startswith('<td><b>Процессор</b></td><td>G5</td></tr>') and len(q) == 5, q
print('OK')
