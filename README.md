# 서브컬쳐 재화 사수 캘린더 (Subculture Schedule Hub)

실버 팰리스, 원신, 명조, 젠레스 존 제로, 이환(아시아섭), 아주르 프로밀리아, 명일방주: 엔드필드, 무한대(예정)의 **이벤트·픽업·엔드컨텐츠·주간 숙제** 일정을 완전 자동으로 수집·정리하는 대시보드입니다.

## 핵심 특징

### 1. 4단계 자동 수집 파이프라인 (`collector/`)
각 게임마다 아래 순서대로 자동 폴백(Fallback)하며 일정을 수집합니다:
1. **1단계 — 한국어 구조화 API 수집**: HoYo 공지/HoYoLAB API, Kuro CDN JSON(`kr`), Elementa API(`ko-kr`), PerfectWorld `newsData(kr)`, Nexon Community API, Gryphline RSC(`ko-kr`)
2. **2단계 — 외국어 구조화 API 보완**: 한국어 API 누락 또는 실패 시 영어/일본어/중국어 API로 자동 확장
3. **3단계 — 공식 공지 API 본문 텍스트 파싱**: 본문 내 `UTC+8`, `UTC+9`, `서버 시간`, `KST`, `~` 기간 표현을 정규식으로 추출해 KST로 정규화
4. **4단계 — 공식 웹페이지 HTML 파싱**: 상위 API가 모두 실패할 경우 공식 뉴스 페이지 HTML 직접 파싱

여기에 더해 **고정 주기 계산기 (`collector/recurring.py`)** 가 나선 비경·환상극·역경의 탑·폐허·시유 방어전·강습전 및 주간 보스/숙제 리셋 일정을 자동으로 생성합니다.

### 2. 재화 손실 방지 UI (`docs/`)
- **72시간/48시간 마감 임박 경보**: 곧 끝나는 이벤트와 엔컨을 최상단에 모아 표시
- **완료 체크 (브라우저 로컬 저장)**: 내가 이미 챙긴 이벤트/주간숙제는 체크하여 목록에서 정리
- **카드 뷰 & 타임라인 뷰**: 마감일 순 정렬 및 30일 간트 타임라인 제공
- **파이프라인 투명성 모달**: 각 게임이 몇 단계(T1~T4)에서 몇 건을 수집했는지 확인 가능

## Vercel 서버리스 배포 (접속 시 자동 갱신 — 권장)

외부 크론 예약이 누락될 걱정 없이 **누군가 사이트에 접속하면 서버(`/api/schedules`)가 캐시를 확인해 자동으로 4단계 수집을 실행**하는 방식입니다.

1. [Vercel](https://vercel.com) 에 로그인 후 **Add New → Project**에서 `hyun213/subculture-schedule-hub` 저장소를 선택해 **Deploy** 합니다.
2. `vercel.json` 과 `api/schedules.py` 가 자동으로 인식되어 무료 서버리스 API가 활성화됩니다.
   - 접속 시 15~30분 캐시가 지났으면 백그라운드/즉시 자동 수집됩니다.
   - 화면 상단 **`🔄 즉시 갱신`** 버튼을 누르면 그 자리에서 바로 최신 공지를 다시 수집합니다.

## 로컬 실행 방법

```bash
# 1. 단위 테스트 실행
python -m unittest discover -s tests -v

# 2. 실시간 4단계 일정 수집 (docs/data/schedules.json 갱신)
python scripts/collect.py

# 3. 동적 로컬 서버 실행 (Vercel과 동일한 /api/schedules 지원)
python server.py
```

브라우저에서 `http://127.0.0.1:8000` 으로 접속하세요.

## GitHub Pages 정적 백업 배포

1. 이 폴더를 GitHub 저장소에 푸시합니다 (`main` 브랜치).
2. GitHub 저장소의 **Settings → Pages → Source** 를 **GitHub Actions** 로 설정합니다.
3. `.github/workflows/update-schedules.yml` 이 매일 2회(00:00 · 12:00 KST) 자동으로 `scripts/collect.py` 를 실행해 `docs/data/schedules.json` 을 갱신하고 GitHub Pages에 재배포합니다.
