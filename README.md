# STOCK RADAR v3.0 — 한국어 준실시간 미국 공시 레이더

## 1. 바로 체험하기
`site/index.html`을 더블클릭하세요. 가상 데이터로 검색, 분류, 금액·날짜 후보, 일정 목록, CSV 내보내기를 확인할 수 있습니다. 공개 웹사이트는 아직 생성하지 않았습니다.

## 2. 0원 목표 배포 — Cloudflare Workers + KV
사이트를 한 번 올리고 데이터만 바꾸므로 5분마다 재배포하지 않습니다. 기존 v2의 Pages 설정을 사용하지 않습니다. Cloudflare 무료 플랜과 GitHub 공개 저장소의 표준 실행기를 사용합니다.

### A. Cloudflare 설정 (브라우저에서 가능)
1. https://dash.cloudflare.com/sign-up 에서 가입합니다. Workers 무료 플랜을 선택하고 유료 플랜은 켜지 않습니다.
2. Workers & Pages → Create application → Worker 생성(Hello World 등 기본 템플릿). 이름은 `stock-radar` 등 사용 가능한 이름으로 선택합니다. Worker의 `workers.dev` 주소를 기록합니다.
3. 대시보드의 Storage & databases → KV에서 네임스페이스 `stock-radar-data`를 만듭니다.
4. 생성한 Worker의 Settings 또는 Bindings → Add binding → KV namespace를 선택합니다. 변수 이름은 `RADAR_KV`, 네임스페이스는 방금 만든 `stock-radar-data`로 지정합니다.
5. Worker Settings → Variables and Secrets → Add에서 Secret 유형으로 `RADAR_TOKEN`을 추가합니다. 32자 이상의 무작위 문자열을 직접 생성해 비밀로 저장하세요. 예: 비밀번호 관리자의 랜덤 생성기 사용. GitHub에도 동일한 값을 넣어야 합니다. 예시 문자열을 재사용하지 마세요.
6. Worker의 Edit code를 열고 기본 코드를 **프로젝트의 `cloudflare-worker.js` 전체 내용**으로 교체 후 Deploy합니다. 파일을 메모장 또는 VS Code로 열어 Ctrl+A, Ctrl+C로 복사하면 됩니다.
7. Worker 주소를 브라우저에서 열면 한국어 사이트가 표시됩니다. 아직 수집 전이므로 '실제 수집 대기 중'이 정상입니다. `/api/data`에서 빈 JSON을 확인할 수 있습니다. UI 명칭은 Cloudflare 업데이트에 따라 다를 수 있습니다.

### B. GitHub 설정
1. https://github.com/new 에서 공개 저장소 `stock-radar`를 만듭니다. ZIP을 풀고 내부 파일 전체를 저장소 루트에 올립니다. `.github/workflows/update.yml`이 반드시 있어야 합니다. 브라우저 업로드에서 숨김 폴더가 누락되면 GitHub의 Add file → Create new file에서 `.github/workflows/update.yml` 경로로 해당 파일 내용을 직접 복사해 저장하세요. 또는 GitHub Desktop으로 전체를 올리세요.
2. Settings → Secrets and variables → Actions → New repository secret에서 다음 세 개를 등록합니다.

| 이름 | 값 |
|---|---|
| SEC_USER_AGENT | StockRadar 실제 연락 가능한 본인 이메일 |
| RADAR_URL | A에서 생성한 Worker의 HTTPS 주소 (예: https://stock-radar.계정명.workers.dev) |
| RADAR_TOKEN | Cloudflare에 등록한 동일한 비밀 문자열 |

3. Actions → Update SEC filings → Run workflow를 클릭합니다. `Collect and publish without waiting for translation`이 성공하면 Worker 페이지를 다시 엽니다. `Translate and publish again`은 별도 단계이며 실패해도 영문 근거와 한국어 분류 설명은 유지됩니다.
4. 최초 실데이터 수집 이후 예약 실행으로 UTC 매시 02, 07, 12, ... 57분에 작업이 예약됩니다. GitHub 예약 실행은 보장되지 않으며 대기열, 수집·번역 시간, KV 캐시 등으로 지연됩니다. 마지막 갱신이 15분 이상 늦으면 사이트가 경고합니다. 반복 실패 시 Actions 로그를 확인합니다.

### C. 선택: 텔레그램 알림
BotFather로 봇을 만들고 대상 채팅에서 봇에 메시지를 보냅니다. 해당 채팅 ID를 확인한 후 GitHub Actions Secrets에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`를 추가합니다. 토큰을 공개하지 마세요. 첫 수집은 알림을 생략하며 다음 수집부터 새 공시 후보 최대 15건을 묶어서 보냅니다. 알림은 최선 노력 방식이며 누락될 수 있습니다.

## 3. 기능과 제한
- 대상: SEC 최근 공시 피드 8-K, 6-K, 424B5, 424B3, S-1, F-1, S-3, F-3 계열, SEC 티커 매핑 대상 기업. 회당 최대 60건 및 약 100초 본문 처리 예산, 최근 30일 후보 최대 500건 유지. 최근 피드 한도 및 작업 지연 때문에 누락 가능. 전체 과거 데이터 백필이 아님.
- ATM 발행 한도, 조달액, 주당 발행가, 병합 비율·일자, 워런트 행사가, 전환가, 상장 유지 기한 및 보호예수 해제일의 문구 후보를 정규식으로 추출합니다. 과거·가정·조건부 정보도 잡힐 수 있으며, 근거 문구가 반드시 실제 조건이나 확정 시행일을 의미하지는 않습니다. 복수 값이 서로 다르면 해당 항목을 표시하지 않습니다. 원문 확인 필수.
- 한국어 분류 안내는 즉시, Argos Translate 영어→한국어 번역은 후속 처리(회당 최대 20개). 모델 다운로드·라이브러리 설치 및 번역의 성공 여부는 실제 실행 로그를 확인하세요. 전체 공시는 외부 번역 링크 제공(작동 보장 없음).
- 사용자가 화면을 열고 있을 때 1분마다 데이터를 조회합니다. 실제 공시 수집이 1분마다 이루어지는 것은 아닙니다. 5분 예약도 실시간 SLA가 아닙니다.
- 실제 ATM 잔여한도, 발행가/실시간 주가 비교, 시가총액 대비 희석률, 상장 유지 실제 충족 여부, 공시 간 의미 연결은 미구현. 동일 티커 공시 검색 및 일정 후보 목록만 제공합니다.
- 수집 실패는 기존 데이터를 유지하며 마지막 갱신 시각으로 확인할 수 있습니다. 일부 오류는 화면에 표시됩니다.
- 무료 KV 1,000 쓰기/일, 100,000 읽기/일 기준, 하루 예약 288회 × 최대 2회 쓰기 = 576회(수동 실행 제외). 방문량이 많거나 한도 소진 시 응답이 제한될 수 있습니다. 무료 플랜을 유지하고 요금·한도 변화를 확인하세요.
- 광고는 자리만 있습니다. 실제 광고 승인은 별도 신청하고 독자적 콘텐츠, 운영자 연락처, 개인정보 및 필요한 동의 관리를 마련해야 합니다. 수익 보장 없음.
- 테스트: 정규식 샘플, Python 문법, JavaScript 문법, 가짜 KV 환경에서 Worker 인증/데이터 갱신을 확인. 외부 SEC 서버 접근, 번역 모델, 실제 예약·배포, 텔레그램 전송은 실제 계정 환경에서 확인해야 합니다.

## 공식 문서
- SEC: https://www.sec.gov/about/developer-resources
- GitHub Actions: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
- Cloudflare KV: https://developers.cloudflare.com/kv/platform/limits/
- Cloudflare Workers: https://developers.cloudflare.com/workers/
- Argos Translate: https://github.com/argosopentech/argos-translate
