# DooDle

인공지능산업체특강 6팀(인공지능숙녀특강) 프로젝트

**DooDle은 자폐 스펙트럼 아동이 감정을 알아보고 얼굴과 말로 표현하는 연습을 놀이처럼 반복하는 AI 기반 학습 웹 앱입니다.**

아이는 숲 친구(기본 친구는 사자 라온)와 함께 하루에 감정 하나를 골라 '감정 탐색 → 표정 거울 → 동화 놀이' 3단계로 연습합니다. 다루는 감정은 기쁨, 슬픔, 놀람, 화남입니다. 학습 점수와 리포트는 활동 참여와 연습 기록이며, 의학적 진단이나 임상 평가를 위한 것이 아닙니다.

<img src="./assets/images/maeum-forest-ipad.jpg" alt="숲 입구에 사자 라온이 서 있고 아래에 시작하기 버튼이 있는 첫 화면" width="100%" />

## 주요 기능

### 학습 1 · 감정 탐색
- 표정 카드에서 눈, 눈썹, 입 모양 단서를 살피고 알맞은 감정 낱말을 고릅니다. 기쁨은 사진 퀴즈로 진행합니다.
- 준비 산책 결과에 따라 기본 과제(낱말 두 개)와 확장 과제(비슷한 낱말 포함)로 나뉩니다.

### 학습 2 · 표정 거울
- 제시된 표정을 보고 따라 합니다. 카메라는 아이가 원할 때만 켭니다.
- 브라우저 안에서 MediaPipe Face Landmarker로 표정 유사도를 계산합니다. 기쁨과 놀람은 측정한 기준값을, 나머지 감정은 임시 기준값을 씁니다.
- 영상과 얼굴 특징은 서버로 보내지 않습니다. 서버에는 연습 결과 요약만 저장합니다.
- 카메라를 쓰지 않으면 터치로 연습하고 다음 단계로 넘어갑니다.

### 학습 3 · 동화 놀이
- 감정마다 동화가 하나씩 있습니다. 슬픔, 놀람, 화남 동화에서는 상황을 보고 행동을 고른 뒤 친구와 대화합니다. 기쁨 동화는 친구와 블록 성을 함께 쌓는 형식입니다.
- 대화는 보기 버튼을 누르거나 말로 답합니다. 말로 답하면 서버가 다음 순서로 처리합니다.
  1. Azure AI Language로 개인정보를 가립니다.
  2. Azure AI Content Safety로 검사합니다.
  3. Azure OpenAI가 답을 만듭니다.
- 응답이 실패하거나 늦으면(화면 8초, 서버 한 턴 7초) 그림 보기로 돌아갑니다.
- 대화 기록에는 개인정보를 가린 문장만 남깁니다. 아이 한 명이 하루에 쓸 수 있는 모델 호출은 30번으로 제한합니다.
- 안내와 친구 대사는 Azure Speech TTS로 읽습니다. 서버에 Speech 설정이 없으면 브라우저 음성으로 읽습니다.

### 보상
- 단계를 마칠 때마다 스티커를 줍니다. 산책을 끝내면 도장판에 그 감정의 도장이 찍힙니다.

### 보호자 메뉴
첫 화면의 방패 아이콘으로 열며, 보호자 비밀번호로 잠겨 있습니다.

| 메뉴 | 하는 일 |
| --- | --- |
| 학습 대시보드 | 서버 계정이 있을 때 학습 기록을 봅니다. |
| 학습 리포트 | 리포트를 보고, 서버에 메일 설정이 있으면 메일로 받습니다. |
| 도장판 | 모은 도장을 봅니다. |
| 자가진단테스트 | 사전 학습 체크(보호자 설문, 영역별 레벨)를 합니다. |
| 숲 친구 꾸미기 | 친구를 바꾸거나 꾸밉니다. |
| 카메라 및 음성 | 카메라와 음성 설정을 바꿉니다. |
| 보호자 계정 | 회원가입, 이메일 인증, 로그인, 비밀번호 재설정, 로그아웃, 계정과 기록 삭제를 합니다. |
| 개인정보·권한 | 동의 기록을 보고 아이별 카메라·마이크 동의를 철회합니다. |

### 서버 없이 동작
- `VITE_API_URL`이 비어 있거나 서버가 응답하지 않으면 기기 안의 데이터(localStorage)로 학습을 끝까지 진행합니다.

### 화면

아이패드 가로(1180×820) 기준입니다.

| | |
|---|---|
| ![첫 화면](docs/screenshots/01-entrance.png)<br>첫 화면 | ![감정 탐색](docs/screenshots/02-emotion.png)<br>학습 1 · 감정 탐색 |
| ![표정 거울](docs/screenshots/03-mirror.png)<br>학습 2 · 표정 거울 | ![동화 놀이 대화](docs/screenshots/04-tale-talk.png)<br>학습 3 · 동화 놀이 대화 |
| ![기쁨 블록 성](docs/screenshots/05-joy-castle.png)<br>학습 3 · 기쁨 블록 성 | ![칭찬 스티커](docs/screenshots/06-praise.png)<br>칭찬 스티커 |
| ![도장판](docs/screenshots/07-stamps.png)<br>도장판 | ![보호자 대시보드](docs/screenshots/08-dashboard.png)<br>보호자 · 학습 대시보드 |
| ![보호자 설정](docs/screenshots/09-guardian-settings.png)<br>보호자 설정 | |

## 기술 스택

| 영역 | 기술 |
| --- | --- |
| 프론트엔드 | React 19, Vite 7, CSS, MediaPipe Tasks Vision, Microsoft Speech SDK |
| 백엔드 | Python, FastAPI, Pydantic, httpx, PyJWT |
| 저장소 | 메모리 저장소(기본값), Azure Cosmos DB(코드 있음, `STORE=cosmos`일 때 사용) |
| Azure AI | Azure OpenAI, Azure AI Language(PII), Azure AI Content Safety, Azure AI Speech |
| 테스트 | Node test runner, Playwright, pytest |
| 배포(준비) | Azure App Service, Azure Static Web Apps, GitHub Actions |

## 폴더 구조

```
frontend/   React + Vite 앱 (src: 화면, e2e: Playwright, tests: 단위 테스트, public: 그림·소리)
backend/    FastAPI 서버 (app/routers: API, app/services: 대화·안전·리포트, app/content: 감정·동화 데이터, tests)
ai/         AI 담당 도구 (사진 태그, 표정 기준값 측정, Colab)
docs/       동의서(consent.md), 라온 목소리(voice-todo.md), 배포 절차(deploy.md), AI 인수인계(ai/)
assets/     README와 문서용 그림
```

디자인과 문구 기준은 `DESIGN-SYSTEM.md`, `UX-WRITING.md`, 제품 요구사항은 `PRD.md`, 백엔드 API와 담당별 할 일은 `backend/README.md`에 있습니다.

## 로컬 실행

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

`GET /health`에서 Azure 기능이 켜져 있는지(`openai`, `language`, `content_safety`)와 저장소 종류(`store`)를 확인할 수 있습니다. 실제 iPad에서 카메라를 쓰려면 HTTPS로 접속해야 합니다.

## 환경 변수

값은 저장소에 넣지 않습니다. 이름과 설명은 `backend/.env.example`, `frontend/.env.example` 기준입니다.

### 백엔드 (`backend/.env`)

| 이름 | 설명 |
| --- | --- |
| `CORS_ORIGINS` | 허용할 프론트 주소 (쉼표로 여러 개) |
| `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_KEY`, `AZURE_OPENAI_DEPLOYMENT` | 동화 대화 답 생성. 비우면 내장 대본 |
| `AZURE_LANGUAGE_ENDPOINT`, `AZURE_LANGUAGE_KEY` | 개인정보 가리기. 비우면 로컬 규칙 |
| `AZURE_CONTENT_SAFETY_ENDPOINT`, `AZURE_CONTENT_SAFETY_KEY` | 입력·출력 안전 검사. 비우면 통과 |
| `AI_SAFETY_REQUIRED` | true면 안전 서비스가 없거나 실패할 때 모델을 부르지 않고 그림 선택으로 |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION`, `AZURE_SPEECH_VOICE` | 음성 인식·읽어 주기. 브라우저는 10분짜리 토큰만 받음 |
| `STORE` | `memory`(기본값, 서버를 끄면 비워짐) 또는 `cosmos` |
| `COSMOS_ENDPOINT`, `COSMOS_KEY`, `COSMOS_DATABASE` | `STORE=cosmos`일 때 필요 |
| `JWT_SECRET` | 보호자 로그인 토큰 비밀키. 비우면 로그인 없이 기기 기록으로만 동작 |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | 인증 코드, 비밀번호 재설정, 리포트 메일 발송 |
| `EMAIL_VERIFICATION_REQUIRED` | 이메일 인증 필수 여부 |
| `LEARNING_COMPLETION_REQUIRED` | 산책 완료 때 서버 학습 기록 검증 여부 |
| `PLACEMENT_LEVEL_SYNC` | 서버 레벨 테스트 결과를 산책 난이도에 적용할지 |
| `PRIVACY_CONSENT_REQUIRED` | 개인정보 동의에 따라 학습 기록 수집을 제한할지 |
| `AUTH_SHARED_RATE_LIMIT` | 공유 저장소 기반 로그인 시도 제한 |
| `CONTENT_DRAFTS` | 검수 전 감정 초안(두려움·혐오·무표정) 합치기 (미리보기용) |

### 프론트엔드 (`frontend/.env.local`)

| 이름 | 설명 |
| --- | --- |
| `VITE_API_URL` | 백엔드 주소. 비우면 서버 없이 로컬 데이터로 동작 |
| `VITE_CONTENT_DRAFTS` | 1이면 감정 초안을 합친 미리보기 빌드 |

## 테스트

```sh
cd backend && pytest -q              # 외부 호출은 모두 가짜로 바꿔 실행 (실제 키 불필요)
cd frontend && npm test              # 단위 테스트
cd frontend && npm run build         # 빌드 확인
cd frontend && npm run e2e           # Playwright (가로·세로 화면, 서버 켬·끔, 동화 화면 크기별 배치 등)
```

## Azure 배포 상태

**배포 준비만 했고, 실제 배포는 아직 하지 않았습니다.**
- 준비한 것: App Service 시작 스크립트(`backend/startup.sh`), Static Web Apps 설정(`frontend/public/staticwebapp.config.json`), GitHub Actions 워크플로 초안 두 개(`.github/workflows/`)
- 절차는 [docs/deploy.md](./docs/deploy.md)에 있습니다.
- Cosmos DB 저장소 코드는 있지만 실제 Azure 계정에 연결해 확인한 기록은 없습니다.

## 팀원과 역할

수행계획서 기준입니다.

| 이름 | 역할 |
| --- | --- |
| 임수정 (팀장) | Azure·AI 모델 |
| 고명주 | 프론트엔드·백엔드 |
| 구나은 | 프론트엔드·백엔드 |
| 김나린 | 프론트엔드·백엔드 |
| 김효정 | 프론트엔드·디자인 |
