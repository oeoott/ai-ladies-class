import ast
from io import BytesIO
import json
from pathlib import Path
import sys
import unicodedata

import pytest
pytest.importorskip('ipywidgets')
Image=pytest.importorskip('PIL.Image')
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tagging'),str(ROOT/'colab')]
import photo_tagging as pt
import photo_review as ui


def png():
    image=Image.new('RGB',(120,120),'#c3e4e2')
    out=BytesIO();image.save(out,format='PNG');return out.getvalue()


def page(tmp_path,detect=None):
    calls=[]
    def classify(_):
        calls.append(True)
        return [{'label':e,'score':.9 if e=='happy' else .1/6} for e in pt.MODEL_LABELS]
    app=ui.PhotoReviewPage(detect or (lambda _: [(5,5,90,90)]),classify,pt.ReviewConfig(),
                          {'id':'test-model'},folder=tmp_path,download=lambda _:None)
    return app,calls


def test_upload_analysis_does_not_auto_confirm_and_manual_review_exports(tmp_path):
    app,calls=page(tmp_path)
    app.add_files([('p01_joy.png',png()),('p02_sad.png',png())])
    app.analyze.click()
    assert len(calls)==2 and app.analyze.disabled is True
    assert all(r['confirmedTag'] is None for r in app.records.values())
    assert not app.save_review()  # reviewer required
    app.reviewer.value='검수자'
    assert not app.save_review()  # an explicit label required
    app.label.value='joy';app.note.value='확인했어요'
    assert app.save_review()
    assert app.records['p01_joy.png']['confirmedBy']=='검수자'
    assert app.current=='p02_sad.png'
    path=app.export_json();doc=json.loads(path.read_text())
    assert doc['format']=='photo-tags-v1'
    assert doc['records'][0]['confirmedTag']=='joy' and doc['records'][1]['confirmedTag'] is None
    assert 'data:image' not in path.read_text()


def test_new_photos_preserve_reviews_and_only_new_files_are_analyzed(tmp_path):
    app,calls=page(tmp_path)
    app.add_files([('p01_joy.png',png())]);app.analyze_pending()
    app.reviewer.value='A';app.label.value='joy';app.save_review()
    prior=dict(app.records['p01_joy.png'])
    app.add_files([('p01_joy.png',b'invalid duplicate'),('p02_joy.png',png())]);app.analyze_pending()
    assert len(calls)==2
    assert app.records['p01_joy.png']==prior


def test_navigation_keeps_drafts_without_confirming_them(tmp_path):
    app,_=page(tmp_path)
    app.add_files([('a_joy.png',png()),('b_joy.png',png())]);app.analyze_pending()
    app.label.value='sad';app.note.value='나중에 다시 확인'
    app.move(1);app.move(-1)
    assert (app.label.value,app.note.value)==('sad','나중에 다시 확인')
    assert app.records['a_joy.png']['confirmedTag'] is None


def test_rejection_filters_and_no_face_have_explicit_states(tmp_path):
    app,calls=page(tmp_path,detect=lambda _: [])
    app.add_files([('a_joy.png',png())]);app.analyze_pending()
    assert calls==[] and app.records['a_joy.png']['error']=='noFace'
    assert '얼굴을 찾지 못했어요' in app.result.value
    app.reviewer.value='A';app.label.value='reject';assert app.save_review()
    app.filters.value='unreviewed';assert app.current is None
    app.filters.value='rejected';assert app.current=='a_joy.png'
    assert app.records['a_joy.png']['aiTag'] is None


def test_upload_rejects_paths_and_broken_files(tmp_path):
    app,_=page(tmp_path)
    app.add_files([('../escape.png',png()),('broken.png',b'not an image'),('x.txt',png())])
    assert not app.paths
    assert not (tmp_path.parent/'escape.png').exists()


def test_widget_upload8_memoryview_and_korean_names_render_as_html(tmp_path):
    app,_=page(tmp_path)
    name=unicodedata.normalize('NFD','기쁨_joy.png')
    app._uploaded({'new':({'name':name,'content':memoryview(png())},)})
    app.analyze_pending()
    assert name in app.paths
    assert unicodedata.normalize('NFC',name) in app.photo.value
    assert '<img' in app.photo.value and 'matplotlib' not in app.photo.value
    assert ui.text('<img onerror="x">')=='&lt;img onerror=&quot;x&quot;&gt;'


def test_review_code_is_bundled_in_notebook_and_no_matplotlib_font_dependency():
    nb=json.loads((ROOT/'colab/photo_tagging.ipynb').read_text())
    cells=[''.join(c['source']) for c in nb['cells'] if c['cell_type']=='code']
    source=next(c for c in cells if 'UI_SOURCE = ' in c)
    bundled=next(ast.literal_eval(n.value) for n in ast.parse(source).body if isinstance(n,ast.Assign)
                 and any(isinstance(t,ast.Name) and t.id=='UI_SOURCE' for t in n.targets))
    assert bundled==(ROOT/'colab/photo_review.py').read_text()
    assert 'matplotlib.pyplot' not in '\n'.join(cells)
