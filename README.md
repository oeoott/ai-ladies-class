# 두들 (DooDle)

자폐 스펙트럼 아동이 숲 친구와 함께 감정을 알아보고 얼굴과 말로 표현하는 연습을 하는 AI 학습 웹 앱입니다.

<img src="./docs/screenshots/01-entrance.png" alt="두들 간판 아래에 사자 라온이 서 있고 시작하기 버튼이 있는 첫 화면" width="100%" />

인공지능산업체특강 6팀 프로젝트 · 아이패드 가로 화면 기준 · 학습 기록은 연습 기록이며 의학적 진단용이 아닙니다.

## 화면 소개

'기쁨' 산책 하나를 처음부터 끝까지 진행한 화면입니다.

<table>
  <tr>
    <td width="33%" align="center"><img src="./docs/screenshots/02-emotion-quiz.png" alt="감정 탐색 퀴즈" width="100%" /><br />학습 1 · 감정 탐색 퀴즈</td>
    <td width="33%" align="center"><img src="./docs/screenshots/03-mirror.png" alt="표정 거울 따라 하기" width="100%" /><br />학습 2 · 표정 거울 따라 하기</td>
    <td width="33%" align="center"><img src="./docs/screenshots/04-castle-build.png" alt="블록 성 쌓기" width="100%" /><br />학습 3 · 친구와 블록 성 쌓기</td>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="./docs/screenshots/05-castle-voice.png" alt="말로 응원하기" width="100%" /><br />학습 3 · 말로 답하기</td>
    <td width="33%" align="center"><img src="./docs/screenshots/06-choices.png" alt="기뻤던 까닭 고르기" width="100%" /><br />학습 3 · 기뻤던 까닭 고르기</td>
    <td width="33%" align="center"><img src="./docs/screenshots/07-praise.png" alt="칭찬 스티커" width="100%" /><br />칭찬 스티커</td>
  </tr>
  <tr>
    <td width="33%" align="center"><img src="./docs/screenshots/08-stamps.png" alt="도장판" width="100%" /><br />도장판 (기쁨 도장)</td>
    <td width="33%" align="center"><img src="./docs/screenshots/09-dashboard.png" alt="보호자 학습 대시보드" width="100%" /><br />보호자 · 학습 대시보드</td>
    <td width="33%" align="center"><img src="./docs/screenshots/10-guardian-settings.png" alt="보호자 설정" width="100%" /><br />보호자 설정</td>
  </tr>
</table>

## 주요 기능

- **학습 1 · 감정 탐색**: 얼굴 사진의 눈, 눈썹, 입 모양 단서를 보고 알맞은 감정을 고릅니다. 다루는 감정은 기쁨, 슬픔, 놀람, 화남입니다.
- **학습 2 · 표정 거울**: 제시된 표정을 따라 합니다. 카메라를 켜면 브라우저 안에서 MediaPipe로 표정 유사도를 계산하고, 영상은 서버로 보내지 않습니다. 카메라 없이 터치로도 할 수 있습니다.
- **학습 3 · 동화 놀이**: 동화 속 상황에서 행동을 고르고 친구와 대화합니다. 말로 답하면 서버가 개인정보를 가리고(Azure AI Language) 안전 검사(Content Safety)를 한 뒤 Azure OpenAI가 답합니다. 실패하거나 늦으면 그림 보기로 돌아갑니다.
- **보상**: 단계마다 칭찬 스티커를 주고, 산책을 마치면 도장판에 그 감정의 도장이 찍힙니다.
- **보호자 메뉴**: 비밀번호로 잠긴 메뉴에서 학습 대시보드, 리포트(메일), 자가진단, 숲 친구 꾸미기, 카메라·음성 설정, 계정과 동의 관리를 합니다.
- **서버 없이 동작**: 서버가 없거나 응답하지 않으면 기기 안의 데이터로 학습을 끝까지 진행합니다.

## 기술 스택

React 19 · Vite 7 · MediaPipe · FastAPI · Azure OpenAI · Azure AI Language · Azure AI Content Safety · Azure AI Speech · Playwright · pytest

<details>
<summary><b>실행 방법</b></summary>

필요 버전: Node.js 20.19 이상 또는 22.12 이상, Python 3.12

```sh
# 백엔드
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   /  macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # 값은 직접 채움 (비워 두면 대본·로컬 규칙으로 동작)
uvicorn app.main:app --reload        # http://localhost:8000/docs

# 프론트엔드 (새 터미널)
cd frontend
cp .env.example .env.local           # VITE_API_URL=http://localhost:8000
npm ci
npm run dev                          # http://localhost:5173
```

`GET /health`에서 Azure 기능과 저장소 종류를 확인할 수 있습니다. 실제 iPad에서 카메라를 쓰려면 HTTPS로 접속해야 합니다.

</details>

<details>
<summary><b>환경 변수</b></summary>

값은 저장소에 넣지 않습니다. 자세한 설명은 `backend/.env.example`, `frontend/.env.example`에 있습니다.

| 이름 | 설명 |
| --- | --- |
| `CORS_ORIGINS` | 허용할 프론트 주소 |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY`, `AZURE_OPENAI_DEPLOYMENT` | 동화 대화 답 생성. 비우면 내장 대본 |
| `AZURE_LANGUAGE_ENDPOINT`, `AZURE_LANGUAGE_KEY` | 개인정보 가리기. 비우면 로컬 규칙 |
| `AZURE_CONTENT_SAFETY_ENDPOINT`, `AZURE_CONTENT_SAFETY_KEY` | 안전 검사. 비우면 통과 |
| `AI_SAFETY_REQUIRED` | 안전 서비스가 없거나 실패하면 모델을 부르지 않음 |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, `AZURE_SPEECH_VOICE` | 음성 인식·읽어 주기 |
| `STORE`, `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE` | 저장소 (`memory` 기본값 또는 `cosmos`) |
| `JWT_SECRET` | 보호자 로그인. 비우면 기기 기록으로만 동작 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | 인증·재설정·리포트 메일 |
| `EMAIL_VERIFICATION_REQUIRED`, `LEARNING_COMPLETION_REQUIRED`, `PLACEMENT_LEVEL_SYNC`, `PRIVACY_CONSENT_REQUIRED`, `AUTH_SHARED_RATE_LIMIT`, `CONTENT_DRAFTS` | 기능 켜기·끄기 |
| `VITE_API_URL` (프론트) | 백엔드 주소. 비우면 서버 없이 동작 |
| `VITE_CONTENT_DRAFTS` (프론트) | 1이면 감정 초안 미리보기 빌드 |

</details>

<details>
<summary><b>테스트</b></summary>

```sh
cd backend && pytest -q              # 외부 호출은 모두 가짜로 실행 (실제 키 불필요)
cd frontend && npm test              # 단위 테스트
cd frontend && npm run build         # 빌드 확인
cd frontend && npm run e2e           # Playwright
```

</details>

<details>
<summary><b>폴더 구조</b></summary>

```
frontend/   React + Vite 앱 (src 화면, tests 단위 테스트, e2e Playwright, public 그림·소리)
backend/    FastAPI 서버 (routers API, services 대화·안전·리포트, content 감정·동화 데이터)
ai/         AI 담당 도구 (사진 태그, 표정 기준값 측정, Colab)
docs/       동의서, 배포 절차, AI 인수인계, 스크린샷
```

디자인·문구 기준은 `DESIGN-SYSTEM.md`, `UX-WRITING.md`, 요구사항은 `PRD.md`, API 목록은 `backend/README.md`에 있습니다.

</details>

## 배포 상태

Azure 배포는 준비만 했고 아직 하지 않았습니다(App Service, Static Web Apps, GitHub Actions 초안). 절차는 [docs/deploy.md](./docs/deploy.md)에 있습니다.

## 팀원과 역할

임수정(팀장) Azure·AI 모델 · 고명주 프론트엔드·백엔드 · 구나은 프론트엔드·백엔드 · 김나린 프론트엔드·백엔드 · 김효정 프론트엔드·디자인
