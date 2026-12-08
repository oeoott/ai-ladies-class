"""라온이(사자 친구)가 읽는 대사 목록을 만든다.

입력
- frontend/src/raon-audio.js        : 지금 있는 라온이 녹음 (문장 → 파일)
- frontend/src/story-narrator-audio.js, backend/app/content/tales.json
                                     : 내레이터가 읽는 동화 문장 (라온이 대사에서 뺀다)
- --walk 폴더의 voice-*.json         : 화면을 끝까지 지나가며 실제로 재생한 것을 적은 기록
                                       (e2e zz-voice-diag.spec.js가 만든다. 녹음 파일 또는 기계 음성 문장)

출력
- backend/scripts/raon_lines.json   : gen_raon_voice.py가 읽는 목록
- --md 경로                          : 사람이 보는 표 (파일명, 화면, 대사, 녹음 상태, 이름 바뀜)

녹음 상태
- 있음     : 화면 문장과 글자가 같은 녹음이 있다
- 불일치   : 비슷한 문장의 녹음은 있지만 글자가 달라 재생되지 않는다 (기계 음성으로 읽는다)
- 없음     : 녹음이 없다 (기계 음성으로 읽는다)
- 안 쓰임  : 녹음은 있지만 지금 화면에 나오지 않는다 (문장이 바뀌었거나 빠진 대사)

이름 바뀜: 숲 친구 이름이 들어가는 대사. 녹음은 기본 이름(라온이)으로만 맞고, 아이가 지은 이름이면
기계 음성이 그 이름으로 읽는다.

    python backend/scripts/build_raon_lines.py --walk C:/dev/screenshots-final/merge-ai-voice/voice --md raon-lines.md
"""
from __future__ import annotations

import argparse
import difflib
import glob
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'frontend' / 'src'
OUT = Path(__file__).resolve().parent / 'raon_lines.json'
TOPIC = {'joy': '기쁨', 'sad': '슬픔', 'surprise': '놀람', 'anger': '화남'}
DEFAULT_NAMES = ('라온이', '라온')
# 꺼 둔 기능 (frontend/src/learningFeedback.js taleFeedbackOptions)
OFF_SCREENS = ('다른 상황',)
COMPOSED = [('안녕! 나는 라온이야. 나랑 같이 놀자!', '숲 친구의 인사')]


def load_map(path: Path) -> dict[str, str]:
    text = path.read_text(encoding='utf-8')
    return {m.group(1): m.group(2) for m in re.finditer(r'^\s*"(.*?)":\s*"(.*?)"', text, re.M)}


def file_for(text: str) -> str:
    """새 녹음 파일 이름. 지금 녹음과 같은 규칙 (leo- + 문장 sha256 앞 12자)."""
    return 'leo-' + hashlib.sha256(text.encode('utf-8')).hexdigest()[:12] + '.mp3'


def narrator_lines() -> set[str]:
    tales = json.loads((ROOT / 'backend' / 'app' / 'content' / 'tales.json').read_text(encoding='utf-8'))
    lines = set(load_map(SRC / 'story-narrator-audio.js'))
    for tale in tales.values():
        for line in [*tale['pages'], *(a['event'] for a in tale['actions']), *tale['talk']['ends']]:
            lines.add(line.replace('{친구}', '숲 친구'))
            for name in DEFAULT_NAMES:
                lines.add(line.replace('{친구}', name))
    return lines


def named(text: str) -> bool:
    return any(name in text for name in DEFAULT_NAMES) or '숲 친구' in text


def closest(text: str, recorded: dict[str, str]) -> tuple[str, float] | None:
    best = max(recorded, key=lambda key: difflib.SequenceMatcher(None, text, key).ratio(), default=None)
    if best is None:
        return None
    return best, difflib.SequenceMatcher(None, text, best).ratio()


def build(walk_dir: Path) -> list[dict]:
    raon = load_map(SRC / 'raon-audio.js')
    by_file = {file: text for text, file in raon.items()}
    narrated = narrator_lines()
    rows: list[dict] = []
    seen: dict[str, dict] = {}
    for path in sorted(glob.glob(str(walk_dir / 'voice-*.json'))):
        for screen in json.loads(Path(path).read_text(encoding='utf-8')):
            where = f"{TOPIC.get(screen['topic'], screen['topic'])} {screen['screen']}"
            for said in screen['said']:
                if 'file' in said:
                    kind, file = said['file'].split('/', 1)
                    if kind != 'raon':
                        continue
                    text = by_file.get(file)
                    if text is None:
                        continue
                    # 내레이터 녹음이 없는 동화 문장은 사자 친구일 때 라온이 녹음이 읽는다: 라온이 대사로 센다.
                else:
                    text = said['tts']
                    if text in narrated:
                        continue  # 내레이터 대사 (녹음이 없어 기계 음성)
                if text in seen:
                    seen[text]['screens'].append(where)
                    continue
                row = {'text': text, 'screens': [where], 'named': named(text),
                       'off': any(s in where for s in OFF_SCREENS)}
                seen[text] = row
                rows.append(row)

    # 화면 기록에 없는 고정 대사(첫 방문, 준비, 칭찬 화면 등): 녹음 목록에 있고 코드에 그대로 적힌 문장.
    sources = '\n'.join(p.read_text(encoding='utf-8') for p in [*SRC.glob('*.jsx'), *SRC.glob('*.js')]
                        if p.name not in ('raon-audio.js', 'story-narrator-audio.js'))
    sources += (ROOT / 'backend' / 'app' / 'content' / 'emotions.json').read_text(encoding='utf-8')
    # 이름을 이어 붙여 만드는 대사 (Panels.jsx 숲 친구의 인사): 기본 이름으로 적는다.
    for text, where in COMPOSED:
        if text not in seen:
            seen[text] = {'text': text, 'screens': [where], 'named': True, 'off': False}
            rows.append(seen[text])
    for text in raon:
        if text in seen:
            continue
        in_code = text in sources
        row = {'text': text, 'screens': ['고정 문구 (코드)'] if in_code else [], 'named': named(text),
               'off': False, 'unused': not in_code}
        seen[text] = row
        rows.append(row)

    for row in rows:
        text = row['text']
        if text in raon:
            row['file'] = raon[text]
            row['status'] = '안 쓰임' if row.get('unused') else '있음'
            continue
        match = closest(text, {k: v for k, v in raon.items() if k not in seen or seen[k].get('unused')})
        if match and match[1] >= 0.6:
            row['status'] = '불일치'
            row['recorded_text'] = match[0]
            row['file'] = raon[match[0]]
        else:
            row['status'] = '없음'
            row['file'] = file_for(text)
        row.pop('unused', None)
    for row in rows:
        row.pop('unused', None)
    # 불일치로 이어진 녹음은 '안 쓰임' 목록에서 뺀다 (같은 파일을 새 문장으로 다시 뽑는다).
    replaced = {row['recorded_text'] for row in rows if row['status'] == '불일치'}
    return [row for row in rows if not (row['status'] == '안 쓰임' and row['text'] in replaced)]


def markdown(rows: list[dict]) -> str:
    def table(items: list[dict]) -> list[str]:
        out = ['| # | 파일 | 화면 | 대사 | 녹음 | 녹음된 문장 (불일치일 때) |', '|---|---|---|---|---|---|']
        for i, row in enumerate(items, 1):
            screens = ', '.join(row['screens'][:3]) + (f" 외 {len(row['screens']) - 3}곳" if len(row['screens']) > 3 else '')
            if row['off']:
                screens += ' (꺼 둔 기능)'
            out.append(f"| {i} | {row['file']} | {screens or '-'} | {row['text']} | {row['status']} | {row.get('recorded_text', '')} |")
        return out

    count = {s: sum(r['status'] == s for r in rows) for s in ('있음', '불일치', '없음', '안 쓰임')}
    md = ['# 라온이가 읽는 대사 전체', '',
          '내레이터(동화 장면·결과·마무리)가 읽는 문장은 빼고, 라온이 목소리로 나오는 대사만 모았어요.',
          '화면 기록(기쁨·슬픔·놀람·화남 산책을 끝까지 지나가며 실제로 재생한 것)과 녹음 목록, 코드의 고정 문구를 합쳤어요.',
          '', f"녹음 있음 {count['있음']} · 불일치 {count['불일치']} · 없음 {count['없음']} · 안 쓰임 {count['안 쓰임']}", '',
          '- 있음: 화면 문장과 같은 녹음이 재생돼요.',
          '- 불일치: 비슷한 녹음은 있지만 글자가 달라 기계 음성으로 읽어요. 같은 파일 이름으로 다시 뽑아요.',
          '- 없음: 녹음이 없어 기계 음성으로 읽어요. 파일 이름은 새로 정한 것이에요.',
          '- 안 쓰임: 녹음은 있지만 지금 화면에 나오지 않아요.',
          '', '## 1. 이름이 바뀌는 대사', '',
          '숲 친구 이름이 들어가요. 녹음은 기본 이름(라온이)일 때만 맞고, 아이가 이름을 지었으면 기계 음성이 그 이름으로 읽어요.', '']
    md += table([r for r in rows if r['named']])
    md += ['', '## 2. 그 밖의 대사', '']
    md += table([r for r in rows if not r['named'] and r['status'] != '안 쓰임'])
    md += ['', '## 3. 안 쓰이는 녹음', '']
    md += table([r for r in rows if not r['named'] and r['status'] == '안 쓰임'])
    return '\n'.join(md) + '\n'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--walk', type=Path, required=True, help='voice-*.json 화면 기록 폴더')
    parser.add_argument('--md', type=Path, help='사람이 보는 표를 쓸 경로')
    args = parser.parse_args()
    rows = build(args.walk)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    if args.md:
        args.md.write_text(markdown(rows), encoding='utf-8')
    print(OUT, len(rows), {s: sum(r['status'] == s for r in rows) for s in ('있음', '불일치', '없음', '안 쓰임')})


if __name__ == '__main__':
    main()
