"""Regression checks for language switching and stable approval data."""
import ast
import json
import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from localize import LABELS, ROOT, english_flag, language, tr
from review import publish, revision


class LanguageTests(unittest.TestCase):
    def test_version_badges(self):
        for view in ROOT.glob('*.xaml'):
            markup=view.read_text(encoding='utf-8-sig')
            self.assertNotRegex(markup,r'(?i)\bVALCUT[\s/·-]*v?\d+\.\d+')
            if view.stem in ('Studio','Models','Director','Mixer'):
                badges=[n for n in ElementTree.parse(view).iter() if n.get('Name')=='appVersion']
                self.assertEqual(len(badges),1,view.name)
                self.assertIsNone(badges[0].get('Text'))

    def test_xaml_labels(self):
        for name in ('Studio.xaml', 'Models.xaml', 'Montage.xaml', 'Reference.xaml', 'Mixer.xaml', 'Director.xaml'):
            for node in ElementTree.parse(ROOT / name).iter():
                for value in [node.text, *node.attrib.values()]:
                    if value and re.search('[一-鿿]', value):
                        self.assertIn(value.strip(), LABELS)

    def test_python_templates(self):
        for file in ROOT.glob('*.py'):
            for expr in ast.walk(ast.parse(file.read_text(encoding='utf-8-sig'))):
                if isinstance(expr, ast.Call) and getattr(expr.func, 'id', None) == 'tr':
                    template = expr.args[0].value
                    self.assertIn(template, LABELS)
                    for text in (template, LABELS[template]):
                        self.assertEqual(text.count('{'), len(expr.args)-1)
                        text.format(*range(len(expr.args)-1))

    def test_language_precedence(self):
        with TemporaryDirectory() as tmp, patch('media.data_root', return_value=Path(tmp)), patch.dict(os.environ):
            os.environ.pop('VALCUT_LANG', None)
            Path(tmp, 'language.txt').write_text('zh', encoding='utf8')
            self.assertEqual(language(), 'zh')
            os.environ['VALCUT_LANG'] = 'en'
            self.assertEqual(language(), 'en')
            self.assertEqual(tr('已安装'), 'Installed')

    def test_flags(self):
        self.assertEqual(english_flag('疑似重复 K123456'), 'Possible duplicate of K123456')
        self.assertEqual(english_flag('新标签'), '新标签')

    def test_offline_report_does_not_translate_player_or_change_revision(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ):
            folder = Path(tmp)
            rows = [dict(id='K123456', player='三杀 <A>', flags=['开头可能缺失'], score='2-3',
                         source=str(folder/'三杀.mp4'), kills=3, ace=False, eligible=True, selected=True, first=2,
                         last=8, first_tc='00:02', last_tc='00:08', duration=12, confidence=.9,
                         thumbnail='thumb.jpg', evidence='proof.jpg')]
            rev = revision(rows)
            for code in ('en','zh'):
                os.environ['VALCUT_LANG'] = code
                publish(folder, rows)
                page = (folder/'index.html').read_text(encoding='utf8')
                self.assertIn('三杀 &lt;A&gt;', page)
                self.assertIn('Start may be missing', page)
                self.assertIn(rev, page)
                self.assertNotIn('@@', page)
                self.assertEqual(json.loads((folder/'candidates.json').read_text(encoding='utf-8-sig')), rows)
