# 라온이 목소리 남은 일

라온이(사자 친구) 대사 녹음을 새 목소리로 다시 뽑는 일의 현황과 방법.

## 파일 위치

| 무엇 | 위치 |
|---|---|
| 라온이 대사 목록 (생성 스크립트가 읽음) | `backend/scripts/raon_lines.json` |
| 대사 목록 만드는 스크립트 | `backend/scripts/build_raon_lines.py` |
| 녹음 생성 스크립트 | `backend/scripts/gen_raon_voice.py` |
| 지금 녹음 파일 | `frontend/public/audio/raon/` |
| 문장 → 녹음 파일 목록 (앱이 씀) | `frontend/src/raon-audio.js` |
| 목소리 설정 (앱과 스크립트가 같이 씀) | `frontend/src/voices.json` (`raon`: 라온이, `narrator`: 동화 내레이션) |
| 목소리 견본 | 저장소 밖, 로컬 폴더에 있음 (voice-samples) |

- `raon_lines.json`에는 대사 246개가 있다. 녹음 상태는 있음 161, 안 쓰임 73, 불일치 8, 없음 4다.
  - 불일치: 비슷한 녹음은 있지만 글자가 달라서 재생되지 않는다.
  - 없음: 녹음이 없다.
  - 불일치와 없음은 지금 기계 음성으로 읽는다.
- 이름이 들어가는 대사(`named: true`)는 14개, 꺼 둔 기능의 대사(`off: true`)는 12개다.
- 견본은 4개 목소리 × 3개 대사다.
  - 목소리: `ko-KR-SeoHyeonNeural`, `ko-KR-JiMinNeural`, `ko-KR-InJoonNeural`, `ko-KR-HyunsuNeural`
  - 대사는 '3 동화 · 친구 답'에서 기쁨·슬픔·화남 하나씩이다.
    1. 좋아! 다음 비행기는 우리 함께 접자.
    2. 응. 그 등대는 내가 처음 만든 거였어.
    3. 고마워. 말하고 나니 화가 풀렸어.
- 지금 `voices.json`의 `raon`은 `ko-KR-SeoHyeonNeural`, rate `-5%`, pitch `+0%`다.

## gen_raon_voice.py 쓰는 법

필요한 값은 `AZURE_SPEECH_KEY`와 `AZURE_SPEECH_REGION`이다. `backend/.env`에 넣거나 환경 변수로 준다. 둘 중 하나라도 없으면 아무것도 하지 않고 멈춘다.

```sh
cd backend
python scripts/gen_raon_voice.py --changed --dry-run  # 무엇을 뽑을지 목록만 (Azure를 부르지 않음)
python scripts/gen_raon_voice.py --changed            # 문장이 바뀐 대사(불일치)와 녹음 없는 대사만
python scripts/gen_raon_voice.py --all                # 쓰이는 대사 전부 다시
```

- **목소리:** 기본값은 `frontend/src/voices.json`의 `raon`이다. 명령 옵션 `--voice`, `--rate`, `--pitch`, `--style`, `--style-degree`가 그보다 앞선다.
  - 목소리를 바꿀 때는 `voices.json`의 `raon`을 고치는 게 좋다. 녹음 없는 대사를 앱이 읽을 때도 같은 값을 쓰기 때문이다.
- **꺼 둔 기능의 대사:** `--include-off`를 붙이면 '다른 상황에서도 해 보기' 대사도 뽑는다.
- **견본만 뽑기:** `--samples <폴더> --sample-voices ko-KR-A,ko-KR-B --sample-count 3`. 앱 녹음 파일은 건드리지 않는다.
- **백업:** 덮어쓰기 전에 지금 파일을 `frontend/public/audio/raon-old/<시각>/`으로 옮겨 둔다. `raon-audio.js`도 같이 옮긴다.
- **다 뽑은 뒤:** `frontend/src/raon-audio.js`의 문장 → 파일 목록을 새 문장으로 고친다.
- **대사 목록 다시 만들기:** `python backend/scripts/build_raon_lines.py --walk <폴더> --md <경로>`.
  - `--walk` 폴더에는 화면 기록(`voice-*.json`)이 있어야 한다. 이 기록을 만든다고 적힌 e2e `zz-voice-diag.spec.js`는 저장소에 없다.

## 이름이 들어가는 대사 ({친구})

숲 친구 이름이 들어가는 대사는 아이가 지은 이름에 따라 글자가 바뀐다. 그래서 녹음 파일 대신 TTS로 읽는다.

- 스크립트는 이 대사를 기본 이름(라온이)으로 녹음한다. 녹음은 기본 이름일 때만 글자가 맞는다.
- 아이가 지은 이름이면 화면에서 그 이름을 넣어 TTS로 읽는다.
- 서버에 Azure 음성이 있으면 `voices.json`의 `raon` 설정(같은 목소리)으로 Azure TTS가 읽는다. 없으면 브라우저 음성이 읽는다.

## 남은 일

1. 견본을 듣고 라온이 목소리 하나를 고른다. 고른 값을 `frontend/src/voices.json`의 `raon`에 적는다.
2. 전체 생성: `python scripts/gen_raon_voice.py --all`. 먼저 `--dry-run`으로 목록을 확인한다.
3. 라온이 목소리 검사 테스트를 추가한다. 학습 1·2·3을 자동으로 돌면서, 라온이 대사가 라온이 목소리가 아닌 곳이 0개인지 확인하는 e2e다.
