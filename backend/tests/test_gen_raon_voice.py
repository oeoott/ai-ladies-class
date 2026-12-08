"""라온이 녹음 일괄 생성 (scripts/gen_raon_voice.py): 키 없으면 멈춤, 바뀐 대사만, 덮어쓰기 전 백업."""
import json

import pytest

from scripts import gen_raon_voice as gen

ROWS = [
    {'text': '같은 문장이에요.', 'file': 'same.mp3', 'status': '있음', 'named': False, 'off': False},
    {'text': '새 문장이에요.', 'file': 'changed.mp3', 'status': '불일치', 'recorded_text': '옛 문장이에요.',
     'named': False, 'off': False},
    {'text': '처음 나온 문장이에요.', 'file': 'leo-new.mp3', 'status': '없음', 'named': False, 'off': False},
    {'text': '안 쓰는 문장이에요.', 'file': 'old.mp3', 'status': '안 쓰임', 'named': False, 'off': False},
    {'text': '꺼 둔 화면 문장이에요.', 'file': 'off.mp3', 'status': '없음', 'named': False, 'off': True},
]
MAP = '// Raon\nexport default {\n  "같은 문장이에요.": "same.mp3",\n  "옛 문장이에요.": "changed.mp3"\n}\n'


@pytest.fixture
def workspace(tmp_path):
    lines = tmp_path / 'raon_lines.json'
    lines.write_text(json.dumps(ROWS, ensure_ascii=False), encoding='utf-8')
    audio = tmp_path / 'raon'
    audio.mkdir()
    (audio / 'changed.mp3').write_bytes(b'old clip')
    (audio / 'same.mp3').write_bytes(b'same clip')
    map_file = tmp_path / 'raon-audio.js'
    map_file.write_text(MAP, encoding='utf-8')
    return tmp_path


def args(workspace, *extra):
    return gen.parser().parse_args([
        *extra, '--lines', str(workspace / 'raon_lines.json'), '--audio', str(workspace / 'raon'),
        '--backup', str(workspace / 'raon-old'), '--map', str(workspace / 'raon-audio.js')])


def test_without_a_key_nothing_runs(workspace, monkeypatch):
    calls = []
    for env in ({}, {'AZURE_SPEECH_KEY': 'k'}, {'AZURE_SPEECH_REGION': 'koreacentral'}):
        with pytest.raises(SystemExit):
            gen.run(args(workspace, '--changed'), env=env, synth=lambda *a: calls.append(a) or b'x')
    assert calls == []
    assert (workspace / 'raon' / 'changed.mp3').read_bytes() == b'old clip'


def test_changed_only_redoes_mismatched_and_missing_lines_and_backs_up_first(workspace):
    said = []
    env = {'AZURE_SPEECH_KEY': 'k', 'AZURE_SPEECH_REGION': 'KoreaCentral'}

    def synth(text, voice, key, region):
        said.append((text, voice['name'], region))
        return ('clip:' + text).encode()

    done = gen.run(args(workspace, '--changed', '--voice', 'ko-KR-TestNeural'), env=env, synth=synth)
    assert [r['file'] for r in done] == ['changed.mp3', 'leo-new.mp3']
    assert said[0] == ('새 문장이에요.', 'ko-KR-TestNeural', 'koreacentral')
    # the old clip and the old map were kept in raon-old/<time>/
    (stamp,) = list((workspace / 'raon-old').iterdir())
    assert (stamp / 'changed.mp3').read_bytes() == b'old clip'
    assert (stamp / 'raon-audio.js').read_text(encoding='utf-8') == MAP
    assert (workspace / 'raon' / 'changed.mp3').read_bytes() == 'clip:새 문장이에요.'.encode()
    assert (workspace / 'raon' / 'same.mp3').read_bytes() == b'same clip'
    new_map = (workspace / 'raon-audio.js').read_text(encoding='utf-8')
    assert '"새 문장이에요.": "changed.mp3",' in new_map
    assert '옛 문장이에요.' not in new_map
    assert '"처음 나온 문장이에요.": "leo-new.mp3"\n}' in new_map
    assert '"같은 문장이에요.": "same.mp3",' in new_map


def test_all_skips_unused_and_switched_off_lines(workspace):
    picked = gen.pick(ROWS, everything=True)
    assert [r['file'] for r in picked] == ['same.mp3', 'changed.mp3', 'leo-new.mp3']
    assert 'off.mp3' in [r['file'] for r in gen.pick(ROWS, everything=True, include_off=True)]


def test_voice_settings_go_into_the_ssml():
    text = gen.ssml('“안녕!” <좋아>', {**gen.VOICE, 'rate': '-10%', 'pitch': '+5%', 'style': 'cheerful'})
    assert 'rate="-10%"' in text and 'pitch="+5%"' in text
    assert 'style="cheerful"' in text
    assert '&lt;좋아&gt;' in text


def test_the_line_list_has_every_file_and_marks_named_lines():
    rows = json.loads(gen.LINES.read_text(encoding='utf-8'))
    assert rows and all(r['file'].endswith('.mp3') and r['status'] in ('있음', '불일치', '없음', '안 쓰임') for r in rows)
    assert any(r['named'] for r in rows)
    assert all(r['named'] for r in rows if '라온이' in r['text'])


def test_the_voice_is_the_one_the_app_reads_with(tmp_path):
    app = json.loads(gen.VOICES.read_text(encoding='utf-8'))['raon']
    assert (gen.VOICE['name'], gen.VOICE['rate'], gen.VOICE['pitch']) == (app['name'], app['rate'], app['pitch'])


def test_samples_go_to_their_own_folder_and_leave_the_app_files(workspace, tmp_path):
    rows = [{**ROWS[1], 'screens': ['기쁨 3 동화 · 상황']}, {**ROWS[2], 'screens': ['기쁨 3 동화 · 결과 1']},
            {**ROWS[0], 'screens': ['기쁨 1 감정 탐색 · 소개']}]
    (workspace / 'raon_lines.json').write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    out = tmp_path / 'voice-samples'
    said = []
    made = gen.run(args(workspace, '--samples', str(out), '--sample-voices', 'ko-KR-A, ko-KR-B', '--sample-count', '3'),
                   env={'AZURE_SPEECH_KEY': 'k', 'AZURE_SPEECH_REGION': 'r'},
                   synth=lambda text, voice, *_: said.append((voice['name'], text)) or b'clip')
    assert sorted(p.name for p in made) == ['ko-KR-A-1.mp3', 'ko-KR-A-2.mp3', 'ko-KR-B-1.mp3', 'ko-KR-B-2.mp3']
    assert all(text != '같은 문장이에요.' for _, text in said)  # 동화 대사만
    assert (workspace / 'raon' / 'changed.mp3').read_bytes() == b'old clip'
    assert (workspace / 'raon-audio.js').read_text(encoding='utf-8') == MAP


def test_samples_take_one_friend_reply_per_feeling_first(workspace, tmp_path):
    rows = [{**ROWS[1], 'text': '“기뻐.”', 'screens': ['기쁨 3 동화 · 친구 답 1']},
            {**ROWS[1], 'text': '“슬퍼.”', 'screens': ['슬픔 3 동화 · 친구 답 2']},
            {**ROWS[1], 'text': '“화나.”', 'screens': ['화남 3 동화 · 친구 답 1']},
            {**ROWS[2], 'screens': ['기쁨 3 동화 · 상황']}]
    (workspace / 'raon_lines.json').write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    said = []
    gen.run(args(workspace, '--samples', str(tmp_path / 's'), '--sample-voices', 'ko-KR-A', '--sample-count', '3'),
            env={'AZURE_SPEECH_KEY': 'k', 'AZURE_SPEECH_REGION': 'r'},
            synth=lambda text, voice, *_: said.append(text) or b'clip')
    assert said == ['기뻐.', '슬퍼.', '화나.']  # 따옴표 없이
