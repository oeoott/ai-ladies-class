"""Installation decisions only; never downloads packages during pytest."""
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('maeum_opencv_setup', ROOT / 'colab/opencv_setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


def fake_install(monkeypatch, probes, loaded=None):
    calls = []
    good = SimpleNamespace(__version__='4.11.0')
    monkeypatch.delitem(sys.modules, 'cv2', raising=False)
    if loaded is not None:
        monkeypatch.setitem(sys.modules, 'cv2', loaded)
    answers = iter(probes)
    monkeypatch.setattr(setup, '_probe', lambda: next(answers))
    monkeypatch.setattr(setup, '_ready', lambda cv: cv is good)
    monkeypatch.setattr(setup.subprocess, 'check_call', lambda argv: calls.append(argv))
    monkeypatch.setattr(setup.importlib, 'import_module', lambda name: good)
    return good, calls


def test_working_loaded_cv2_is_reused_without_uninstall_or_probe(monkeypatch):
    good, calls = fake_install(monkeypatch, [])
    monkeypatch.setitem(sys.modules, 'cv2', good)
    assert setup.ensure_opencv() is good
    assert calls == []


def test_working_disk_install_is_imported_without_reinstall(monkeypatch):
    good, calls = fake_install(monkeypatch, [(True, '4.11.0')])
    assert setup.ensure_opencv() is good
    assert calls == []


def test_missing_or_incompatible_install_repairs_to_exact_4_version(monkeypatch):
    good, calls = fake_install(monkeypatch, [(False, 'OpenCV 5.1.0'), (True, '4.11.0')])
    assert setup.ensure_opencv() is good
    assert len(calls) == 2
    assert set(setup.OPENCV_PACKAGES).issubset(calls[0])
    assert calls[1][-1] == 'opencv-python-headless==4.11.0.86'


def test_stale_cached_cv2_requests_one_restart_without_reinstalling_good_disk(monkeypatch):
    good, calls = fake_install(monkeypatch, [(True, '4.11.0'), (True, '4.11.0')],
                               loaded=SimpleNamespace(__version__='5.1.0'))
    with pytest.raises(RuntimeError, match='메모리에 이전 cv2'):
        setup.ensure_opencv()
    assert calls == []
    monkeypatch.delitem(sys.modules, 'cv2')  # simulate a fresh kernel
    assert setup.ensure_opencv() is good
    assert calls == []


def test_failed_repair_shows_actual_probe_details(monkeypatch):
    _, calls = fake_install(monkeypatch, [(False, 'missing'), (False, 'wheel import error')])
    with pytest.raises(RuntimeError, match='wheel import error'):
        setup.ensure_opencv()
    assert len(calls) == 2


def test_notebook_embeds_current_setup_and_has_no_restart_loop_message():
    notebook = json.loads((ROOT / 'colab/photo_tagging.ipynb').read_text())
    cells = [''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'code']
    setup_cell = next(c for c in cells if 'def ensure_opencv()' in c)
    assert (ROOT / 'colab/opencv_setup.py').read_text() in setup_cell
    assert 'cv2를 이미 불러온 세션이에요' not in setup_cell
