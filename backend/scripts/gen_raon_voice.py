"""라온이 대사를 Azure TTS로 한꺼번에 녹음한다.

대사 목록은 scripts/raon_lines.json (scripts/build_raon_lines.py가 만든다).
AZURE_SPEECH_KEY, AZURE_SPEECH_REGION이 없으면 아무것도 하지 않고 멈춘다 (환경 변수 또는 backend/.env).

    cd backend
    python scripts/gen_raon_voice.py --changed            # 문장이 바뀐 대사(불일치)와 녹음 없는 대사만
    python scripts/gen_raon_voice.py --all                # 쓰이는 대사 전부 다시
    python scripts/gen_raon_voice.py --changed --dry-run  # 무엇을 뽑을지 목록만 (Azure를 부르지 않음)

목소리 설정은 frontend/src/voices.json 의 raon (앱과 같은 값) 또는 명령 옵션(--voice, --rate, --pitch, --style, --style-degree).
목소리 고르기 견본: --samples <폴더> --sample-voices ko-KR-A,ko-KR-B (동화 대사 3개씩, 앱 파일은 그대로).

덮어쓰기 전에 지금 파일을 frontend/public/audio/raon-old/ 에 옮겨 둔다 (raon-audio.js 포함).
다 뽑으면 frontend/src/raon-audio.js 의 문장 → 파일 목록을 새 문장으로 고친다.
이름이 바뀌는 대사({친구})는 기본 이름(라온이)으로 녹음된다. 아이가 지은 이름이면 화면에서 기계 음성이 읽는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LINES = HERE / 'raon_lines.json'
AUDIO = ROOT / 'frontend' / 'public' / 'audio' / 'raon'
BACKUP = ROOT / 'frontend' / 'public' / 'audio' / 'raon-old'
MAP = ROOT / 'frontend' / 'src' / 'raon-audio.js'
ENV_FILE = ROOT / 'backend' / '.env'

# 목소리 설정: frontend/src/voices.json 의 raon (앱이 녹음 없는 대사를 읽을 때와 같은 값). 명령 옵션이 앞선다.
VOICES = ROOT / 'frontend' / 'src' / 'voices.json'


def load_voice(role: str = 'raon', path: Path = VOICES) -> dict:
    v = json.loads(path.read_text(encoding='utf-8'))[role]
    return {'name': v['name'], 'rate': v['rate'], 'pitch': v['pitch'], 'style': v.get('style', ''),
            'style_degree': str(v.get('styleDegree', '1'))}


VOICE = load_voice()
OUTPUT_FORMAT = 'audio-24khz-48kbitrate-mono-mp3'
TIMEOUT = 30
CHANGED = ('불일치', '없음')


class MissingKey(SystemExit):
    pass


def read_env(path: Path = ENV_FILE) -> dict[str, str]:
    env = {}
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            m = re.match(r'\s*([A-Z0-9_]+)\s*=\s*(.*)\s*$', line)
            if m and not line.lstrip().startswith('#'):
                env[m.group(1)] = m.group(2).strip().strip('"\'')
    return {**env, **{k: v for k, v in os.environ.items() if k.startswith('AZURE_SPEECH')}}


def require_key(env: dict[str, str]) -> tuple[str, str]:
    key, region = env.get('AZURE_SPEECH_KEY', ''), env.get('AZURE_SPEECH_REGION', '').lower()
    if not key or not region:
        raise MissingKey('AZURE_SPEECH_KEY와 AZURE_SPEECH_REGION이 없어 멈춰요. backend/.env 또는 환경 변수에 넣어 주세요.')
    return key, region


def pick(rows: list[dict], *, everything: bool, include_off: bool = False) -> list[dict]:
    """뽑을 대사. 안 쓰이는 녹음은 빼고, 꺼 둔 기능의 대사는 include_off일 때만."""
    rows = [r for r in rows if r['status'] != '안 쓰임' and (include_off or not r.get('off'))]
    return rows if everything else [r for r in rows if r['status'] in CHANGED]


def ssml(text: str, voice: dict) -> str:
    body = f"<prosody rate=\"{voice['rate']}\" pitch=\"{voice['pitch']}\">{escape(text)}</prosody>"
    if voice.get('style'):
        body = f"<mstts:express-as style=\"{voice['style']}\" styledegree=\"{voice['style_degree']}\">{body}</mstts:express-as>"
    return ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="ko-KR">'
            f"<voice name=\"{voice['name']}\">{body}</voice></speak>")


def synthesize(text: str, voice: dict, key: str, region: str) -> bytes:
    request = urllib.request.Request(
        f'https://{region}.tts.speech.microsoft.com/cognitiveservices/v1',
        data=ssml(text, voice).encode('utf-8'),
        headers={
            'Ocp-Apim-Subscription-Key': key,
            'Content-Type': 'application/ssml+xml',
            'X-Microsoft-OutputFormat': OUTPUT_FORMAT,
            'User-Agent': 'raon-voice-gen',
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def backup(path: Path, stamp: str, backup_dir: Path = BACKUP) -> Path | None:
    """덮어쓰기 전에 지금 파일을 raon-old/<시각>/ 으로 복사한다."""
    if not path.exists():
        return None
    target = backup_dir / stamp / path.name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)
    return target


def update_map(text: str, rows: list[dict]) -> str:
    """raon-audio.js 의 녹음된 문장을 화면 문장으로 고치고, 새 대사는 끝에 넣는다."""
    for row in rows:
        new_line = f"  {json.dumps(row['text'], ensure_ascii=False)}: {json.dumps(row['file'])},"
        if row['status'] == '불일치' and row.get('recorded_text'):
            old = f"{json.dumps(row['recorded_text'], ensure_ascii=False)}:"
            text = re.sub(r'^.*' + re.escape(old) + r'.*$', new_line, text, count=1, flags=re.M)
        elif row['status'] == '없음' and f"{json.dumps(row['text'], ensure_ascii=False)}:" not in text:
            text = re.sub(r'\n}\s*$', ',\n' + new_line.rstrip(',') + '\n}\n', text.rstrip() + '\n', count=1)
            text = text.replace(',,', ',')
    return text


def run(args: argparse.Namespace, env: dict[str, str] | None = None, synth=synthesize) -> list[dict]:
    env = read_env() if env is None else env
    key, region = require_key(env)
    voice = {**VOICE, **{k: v for k, v in {
        'name': args.voice, 'rate': args.rate, 'pitch': args.pitch,
        'style': args.style, 'style_degree': args.style_degree}.items() if v is not None}}
    rows = json.loads(Path(args.lines).read_text(encoding='utf-8'))
    if args.samples:
        return samples(rows, args, voice, key, region, synth)
    rows = pick(rows, everything=args.all, include_off=args.include_off)
    if args.dry_run:
        for row in rows:
            print(f"{row['status']}\t{row['file']}\t{row['text']}")
        print(f'{len(rows)}개 (뽑지 않음)')
        return rows
    audio, backup_dir, map_file = Path(args.audio), Path(args.backup), Path(args.map)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    done = []
    for row in rows:
        target = audio / row['file']
        clip = synth(row['text'], voice, key, region)
        if not clip:
            print('빈 응답, 건너뜀:', row['text'], file=sys.stderr)
            continue
        backup(target, stamp, backup_dir)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(clip)
        done.append(row)
        print('뽑음', row['file'], row['text'])
    if done and map_file.exists():
        backup(map_file, stamp, backup_dir)
        map_file.write_text(update_map(map_file.read_text(encoding='utf-8'), done), encoding='utf-8')
    print(f'{len(done)}/{len(rows)}개 뽑음. 이전 파일: {backup_dir / stamp}')
    return done


# 견본은 친구 대사에서: 먼저 감정마다 동화 친구 답 하나 (기쁨·슬픔·화남), 모자라면 화면마다 하나씩
# (동화 장면 문장은 내레이터 몫이라 빼고)
SAMPLE_FEELINGS = ('기쁨', '슬픔', '화남')
SAMPLE_SCREENS = ('3 동화 · 상황', '3 동화 · 결과', '3 동화 · 친구 답', '3 동화 · 질문')


def samples(rows: list[dict], args: argparse.Namespace, voice: dict, key: str, region: str, synth) -> list[Path]:
    """목소리 고르기용 견본: --sample-voices 마다 동화 대사 --sample-count 개를 --samples 폴더에 (앱 파일은 건드리지 않음)."""
    usable = [r for r in rows if r['status'] != '안 쓰임' and not r.get('off')]
    lines = []
    for feeling in SAMPLE_FEELINGS:
        found = next((r['text'] for r in usable if r['text'] not in lines
                      and any(where.startswith(feeling + ' 3 동화 · 친구 답') for where in r['screens'])), None)
        if found:
            lines.append(found)
    for screen in SAMPLE_SCREENS:
        found = next((r['text'] for r in usable if r['text'] not in lines
                      and any(where.endswith(screen) or screen + ' ' in where for where in r['screens'])), None)
        if found:
            lines.append(found)
    lines = lines[:args.sample_count]
    out = Path(args.samples)
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for name in (args.sample_voices.split(',') if args.sample_voices else [voice['name']]):
        name = name.strip()
        for i, text in enumerate(lines, 1):
            target = out / f"{name}-{i}.mp3"
            target.write_bytes(synth(text.strip('“”"'), {**voice, 'name': name}, key, region))
            made.append(target)
            print('견본', target.name, text)
    listing = ''.join(f'{i}. {t}' + chr(10) for i, t in enumerate(lines, 1))
    (out / 'lines.txt').write_text(listing, encoding='utf-8')
    return made


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = p.add_mutually_exclusive_group(required=True)
    which.add_argument('--samples', help='목소리 견본만 이 폴더에 (앱 녹음은 건드리지 않음)')
    which.add_argument('--changed', action='store_true', help='문장이 바뀐 대사(불일치)와 녹음 없는 대사만')
    which.add_argument('--all', action='store_true', help='쓰이는 대사 전부')
    p.add_argument('--include-off', action='store_true', help='꺼 둔 기능(다른 상황에서도 해 보기)의 대사도')
    p.add_argument('--dry-run', action='store_true', help='목록만 보여 주고 뽑지 않음')
    p.add_argument('--voice', help=f"목소리 이름 (기본 {VOICE['name']})")
    p.add_argument('--rate', help=f"빠르기 (기본 {VOICE['rate']})")
    p.add_argument('--pitch', help=f"높이 (기본 {VOICE['pitch']})")
    p.add_argument('--style', help='말투 (예: cheerful, gentle)')
    p.add_argument('--style-degree', help='말투 세기 0.01~2')
    p.add_argument('--sample-voices', help='견본 목소리 이름들, 쉼표로 (기본: 지금 설정 목소리)')
    p.add_argument('--sample-count', type=int, default=3, help='목소리마다 견본 대사 수')
    p.add_argument('--lines', default=str(LINES))
    p.add_argument('--audio', default=str(AUDIO))
    p.add_argument('--backup', default=str(BACKUP))
    p.add_argument('--map', default=str(MAP))
    return p


if __name__ == '__main__':
    run(parser().parse_args())
