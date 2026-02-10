# Travel Mate - Project Instructions

## 프로젝트 개요
여행 일정 자동 생성 API 서버. 헥사고날 아키텍처 + MSA.

## 아키텍처
- **패턴**: Hexagonal Architecture (Ports & Adapters)
- **서비스 구조**: Microservice Architecture (8개 서비스 + 2 배치)
- **상세 문서**: `docs/architecture.md`, `docs/tech-stack.md`, `docs/api-specification.md`

## 기술 스택
- Python 3.14, FastAPI (REST), grpcio (gRPC), Pydantic v2
- SQLAlchemy ORM (async) + Alembic
- PostgreSQL, Elasticsearch (장소 검색 CQRS), Redis, Apache Kafka
- Kong Ingress Controller (API Gateway)
- Keycloak (Google/Kakao/Naver OAuth)
- AWS EKS (Kubernetes), Istio (Service Mesh), Docker
- Buf (Proto 관리)
- Temporal (Workflow Engine, Durable Timer) — 배치 파이프라인 및 알림 스케줄링
- tenacity (retry) + pybreaker (circuit breaker) — 외부 API resilience
- Google APIs (Places, Directions, Calendar), OpenAI GPT, Firebase Cloud Messaging (FCM)
- dependency-injector (DI 컨테이너) — 서비스 모듈에서만 사용, 배치는 plain imports

## 통신 규칙
- **외부 (Client → Gateway)**: REST over HTTPS
- **내부 (Service ↔ Service)**: gRPC
- **비동기 이벤트**: Kafka (이벤트 소싱 패턴)
- **서비스 디스커버리**: K8s 내장 DNS (`{service}.{namespace}.svc.cluster.local`)

---

## 코딩 컨벤션

### Python 스타일
- **포매터**: `black` (line-length: 100)
- **린터**: `ruff` (PEP 8 기반)
- **타입 체커**: `mypy` (strict mode)
- **import 정렬**: `ruff` (isort 호환)

### 네이밍 규칙
| 대상 | 규칙 | 예시 |
|------|------|------|
| 파일/모듈 | snake_case | `trip_repository.py` |
| 클래스 | PascalCase | `TripRepository` |
| 함수/메서드 | snake_case | `find_by_id()` |
| 변수 | snake_case | `trip_count` |
| 상수 | UPPER_SNAKE_CASE | `MAX_RETRY_COUNT` |
| Enum 멤버 | UPPER_SNAKE_CASE | `TripStatus.PLANNED` |
| 타입 변수 | PascalCase | `T = TypeVar("T")` |
| 프라이빗 | _prefix | `_validate_dates()` |
| REST URL | kebab-case | `/api/v1/day-plans` |
| Proto 패키지 | dot.separated | `travel_mate.trip.v1` |
| Proto 메시지 | PascalCase | `CreateTripRequest` |
| Proto 필드 | snake_case | `trip_id` |
| Proto RPC | PascalCase | `GenerateItinerary` |
| Kafka 토픽 | dot.separated | `trip.events` |
| Kafka 이벤트 | PascalCase | `ItineraryGeneratedEvent` |

### 코드 구조 규칙
1. **모든 함수/메서드에 타입 힌트 필수**
2. **docstring**: Google 스타일 (public API에만)
3. **한 파일 최대 300줄** (초과 시 분리)
4. **함수 최대 50줄** (초과 시 분리)
5. **import 순서**: stdlib → third-party → proto generated → local (빈 줄로 구분)

### 헥사고날 아키텍처 규칙
```
domain/     → 외부 import 금지. 순수 Python만. Proto 생성 코드도 금지.
application/→ domain만 import 가능.
adapters/   → domain의 Port 인터페이스를 구현. 외부 라이브러리 사용 가능.
infrastructure/ → 프레임워크 설정. 어댑터 조립.
```

- **domain 레이어에서 절대 금지**: SQLAlchemy, FastAPI, grpcio, redis, kafka 등 외부 패키지 import
- **Port 인터페이스**: `abc.ABC` + `@abstractmethod`로 정의
- **도메인 모델 ≠ ORM 엔티티 ≠ Proto 메시지**: 반드시 Mapper로 변환
- **도메인 이벤트**: `domain/events/`에 순수 dataclass로 정의. Kafka 직렬화는 어댑터에서 처리.

### gRPC 규칙
- **Proto 정의**: `proto/travel_mate/{service}/v1/` 디렉토리에 관리
- **Buf로 관리**: `buf lint`, `buf breaking`, `buf generate`
- **Servicer**: `adapters/inbound/grpc/servicer.py`에 구현
- **Client**: `adapters/outbound/grpc_clients/`에 구현
- **Interceptor**: 인증, 로깅, 에러 핸들링은 interceptor로 처리
- **Proto → Domain 변환**: 반드시 Mapper 클래스 사용
- **Deadline/Timeout**: 모든 gRPC 호출에 timeout 필수 (기본 30초)

### Kafka 규칙
- **이벤트 엔벨로프**: 모든 이벤트는 `EventEnvelope`로 래핑
- **키**: aggregate_id를 키로 사용 (파티션 보장)
- **직렬화**: Protobuf 직렬화
- **멱등성**: Consumer는 event_id로 중복 처리 방지
- **DLQ**: 실패한 이벤트는 `.dlq` 토픽으로 전달
- **Consumer Group**: `{service-name}-group`

### 비동기 규칙
- **모든 I/O 함수는 async** (DB, gRPC, Kafka, 외부 API)
- 동기 블로킹 호출 금지 (`requests`, `time.sleep` 등)
- gRPC는 `grpc.aio` 사용 (async)

### SQLAlchemy 규칙
- **ORM 엔티티**: `adapters/outbound/persistence/orm_models.py`에 정의
- **Mapped 어노테이션 사용** (legacy Column 스타일 금지)
- **쿼리**: 단순 CRUD → Repository 메서드, 복잡한 쿼리 → QueryBuilder 클래스
- **N+1 방지**: `selectinload()` 또는 `joinedload()` 명시
- **트랜잭션**: Use Case 단위. `async with session.begin()` 패턴.

### 테스트 규칙
- **프레임워크**: `pytest` + `pytest-asyncio`
- **네이밍**: `test_{기능}_{시나리오}_{기대결과}`
- **단위 테스트**: domain, application 레이어 (mock으로 외부 격리)
- **통합 테스트**: adapters 레이어 (testcontainers 사용)
- **gRPC 테스트**: `grpc_testing` 라이브러리 사용
- **최소 커버리지**: domain 90%, application 80%, adapters 70%

### Git 규칙
- **브랜치**: `feature/{서비스명}/{기능}`, `fix/{서비스명}/{이슈번호}`
- **커밋 메시지**: Conventional Commits
  ```
  feat(trip-service): add itinerary generation gRPC endpoint
  fix(place-service): handle empty search results
  refactor(ai-service): extract prompt template
  proto(trip): add sync-calendar RPC definition
  infra(k8s): add trip-service deployment manifest
  ```
- **PR**: 서비스 단위로 분리. Proto 변경은 별도 PR로.

### 환경 변수
- `.env`는 git에 커밋하지 않음
- `.env.example`에 키 목록만 유지
- `pydantic-settings`의 `BaseSettings`로 관리
- K8s 환경에서는 Secret/ConfigMap 사용

---

## 멀티 모듈 구조

> **중요:** 모듈이 추가/삭제/변경될 때마다 이 섹션을 반드시 함께 업데이트해야 합니다.
> 이 문서는 AI 어시스턴트와 개발자 모두의 프로젝트 이해 기준점이므로, 실제 코드와 항상 동기화를 유지하세요.

```
travel-mate/
├── proto/                    # Proto 정의 (Buf)
├── libs/                     # ─── 공유 라이브러리 ───
│   ├── tm-proto/             # [LIB] Proto 생성 코드
│   ├── tm-common/            # [LIB] gRPC/Kafka/DB/Cache 공통 유틸
│   ├── user-domain/          # [DOMAIN] User 도메인 코어
│   ├── trip-domain/          # [DOMAIN] Trip 도메인 코어
│   ├── place-domain/         # [DOMAIN] Place 도메인 코어
│   ├── ai-domain/            # [DOMAIN] AI 도메인 코어
│   ├── calendar-domain/      # [DOMAIN] Calendar 도메인 코어
│   ├── route-domain/         # [DOMAIN] Route 도메인 코어
│   └── notification-domain/  # [DOMAIN] Notification 도메인 코어
├── services/                 # ─── API 서버 (gRPC + REST) ───
│   ├── user-service/         # [SERVER] User API
│   ├── trip-service/         # [SERVER] Trip API (오케스트레이터)
│   ├── place-service/        # [SERVER] Place API
│   ├── ai-service/           # [SERVER] AI API
│   ├── calendar-service/     # [SERVER] Calendar API
│   ├── route-service/        # [SERVER] Route API
│   └── notification-service/ # [SERVER] Notification API
├── batch/                    # ─── 배치 워커 (별도 배포) ───
│   ├── place-batch/          # [BATCH] Place 데이터 수집
│   └── notification-batch/   # [BATCH] 알림 스케줄링/발송
├── k8s/                      # K8s 매니페스트
├── docker-compose.yml
└── docker-compose.temporal.yml
```

### 모듈별 상세 설명

#### 공유 라이브러리 (`libs/`)

| 모듈 | 패키지명 | 의존성 | 담당 기능 |
|------|---------|--------|-----------|
| `tm-proto` | `tm_proto` | protobuf | Buf로 생성된 gRPC/Proto Python 코드. 모든 서비스/배치가 참조하는 Proto 메시지 및 Stub 제공. |
| `tm-common` | `tm_common` | tm-proto, sqlalchemy, aiokafka, redis 등 | 전 모듈 공통 인프라 유틸리티. gRPC 인터셉터, Kafka Producer/Consumer 베이스, AsyncSession 팩토리, Redis 래퍼, 공통 예외, EventEnvelope 직렬화 등. |
| `user-domain` | `user_domain` | 없음 (순수 Python) | 사용자 프로필, 여행 선호 설정, 장소 즐겨찾기의 도메인 모델/포트/이벤트. Keycloak 이벤트를 통한 자동 프로필 생성 로직 포함. |
| `trip-domain` | `trip_domain` | 없음 (순수 Python) | 여행 일정(Trip), 일자별 계획(DayPlan), 활동(Activity)의 도메인 모델/포트/이벤트. 여행 생성→AI 일정 생성→캘린더 연동 오케스트레이션 로직. |
| `place-domain` | `place_domain` | 없음 (순수 Python) | 장소(Place), 도시(City), 리뷰(Review), 배치 작업의 도메인 모델/포트/이벤트. 멀티소스 장소 병합(Merger), 중복 제거(Deduplicator), 스코어링(Scorer) 로직. `place_search_port`로 검색 엔진 추상화 (ES 어댑터). |
| `ai-domain` | `ai_domain` | 없음 (순수 Python) | AI 기반 여행 일정 생성의 도메인 모델/포트. 프롬프트 구성, 일정 생성 결과 파싱 등 AI 비즈니스 로직. |
| `calendar-domain` | `calendar_domain` | 없음 (순수 Python) | Google Calendar 연동의 도메인 모델/포트. 캘린더 이벤트 매핑, 동기화 상태 관리. |
| `route-domain` | `route_domain` | 없음 (순수 Python) | 경로 계산, 웨이포인트 최적화의 도메인 모델/포트. 거리/시간 계산 로직, 이동 수단별 경로 모델. |
| `notification-domain` | `notification_domain` | 없음 (순수 Python) | 디바이스 토큰, 알림 설정, 예약 알림, 알림 이력의 도메인 모델/포트/이벤트. 알림 스케줄링 로직 및 방해금지 시간 판단. |

#### API 서버 (`services/`)

| 모듈 | gRPC 포트 | REST 포트 | 의존 도메인 | 담당 기능 |
|------|-----------|-----------|-----------|-----------|
| `user-service` | 50050 | 8000 | user-domain | 사용자 프로필 CRUD, 여행 선호 설정 관리, 장소 즐겨찾기 관리. Keycloak 이벤트(Kafka) 소비하여 첫 로그인 시 프로필 자동 생성. |
| `trip-service` | 50051 | 8001 | trip-domain | **오케스트레이터 역할.** 여행 일정 CRUD, AI 일정 생성 요청, 캘린더 연동 트리거. Place/AI/Route/Calendar 서비스를 gRPC로 호출하고, Kafka로 이벤트 발행. |
| `place-service` | 50052 | 8002 | place-domain | **CQRS Read.** Elasticsearch에서 장소 검색(키워드/카테고리/주변/자동완성), 장소 상세 조회. Redis 캐시 활용. PostgreSQL 직접 접근 없음. 온디맨드 수집 시 Temporal Client로 Place Batch Workflow 트리거. |
| `ai-service` | 50053 | 8003 | ai-domain | OpenAI GPT API를 호출하여 AI 기반 여행 일정 생성, 특정 일자 재생성, 대안 장소 추천. Trip Service에서만 gRPC로 호출 (외부 직접 접근 불가). |
| `calendar-service` | 50054 | 8004 | calendar-domain | Google Calendar API 연동. 여행 일정을 캘린더 이벤트로 생성/수정/삭제. OAuth 토큰 관리 (AES-256 암호화 저장). |
| `route-service` | 50055 | 8005 | route-domain | Google Directions API를 호출하여 경로 계산, 웨이포인트 최적화, 거리 행렬 조회. Redis 캐시 활용. |
| `notification-service` | 50056 | 8006 | notification-domain | FCM 디바이스 토큰 등록/삭제, 알림 설정(방해금지 등) 관리, 알림 이력 조회/읽음 처리. trip.events 소비하여 여행 생성 시 Temporal Client로 알림 스케줄 Workflow 트리거. |

#### 배치 워커 (`batch/`)

| 모듈 | Task Queue | 의존 도메인 | 담당 기능 |
|------|-----------|-----------|-----------|
| `place-batch` | `place-batch-queue` | place-domain | **CQRS Write.** Temporal Worker로 도시별 장소 데이터 수집. OSM → Google Places → Foursquare → 병합/스코어링 4단계 파이프라인. 결과를 PostgreSQL(원본)에 저장 후 Elasticsearch 인덱스에 동기화. DailySyncWorkflow(매일), CityCollectionWorkflow(도시별), OnDemandCollectionWorkflow(요청시), WeeklyFullSyncWorkflow(주간). |
| `notification-batch` | `notification-batch-queue` | notification-domain | Temporal Worker로 알림 스케줄링 및 FCM 발송. TripReminderWorkflow(D-1 여행 리마인더), DailyBriefingWorkflow(당일 일정 브리핑), ActivityReminderWorkflow(활동 시작 전 알림), EventNotificationWorkflow(즉시 알림: AI 완료, 즐겨찾기 변경). Temporal Durable Timer로 정확한 시간에 발송. |

### 모듈 규칙
- **domain 모듈** (`libs/*-domain`): 외부 의존성 없음. 순수 Python만. 서버와 배치가 공유.
- **서버 모듈** (`services/*`): gRPC Servicer + FastAPI. `temporalio` 의존 금지.
- **배치 모듈** (`batch/*`): Temporal Worker. `fastapi` 의존 금지. `tm-proto`는 Kafka 이벤트 직렬화를 위해 의존 허용하되, gRPC Servicer/Stub 직접 사용은 금지.
- **공통 모듈** (`libs/tm-common`): DB/Kafka/Cache 유틸. 서버/배치 모두 사용.
- 각 모듈은 독립적인 `pyproject.toml` 보유. `pip install -e` 로 로컬 개발.

### 모듈 변경 시 이 문서 업데이트 체크리스트

모듈이 추가/삭제/변경될 때 **반드시** 아래 항목을 이 파일(`CLAUDE.md`)에 반영할 것:

1. 디렉토리 트리 구조 업데이트
2. 모듈별 상세 설명 테이블에 행 추가/수정/삭제
3. `프로젝트 개요` > 서비스 수 갱신 (현재: 8개 서비스 + 2 배치)
4. `기술 스택` 섹션 갱신 (새 외부 API/라이브러리 추가 시)
5. `자주 사용하는 명령어` 섹션에 새 모듈 실행/테스트/빌드 명령어 추가
6. 관련 상세 문서(`docs/architecture.md`, `docs/api-specification.md`, `docs/batch-pipeline.md`)도 동시 업데이트

### 서비스 디렉토리 구조

```
services/{service-name}/       # API 서버
├── pyproject.toml             # 모듈 의존성 정의
├── Dockerfile
├── main.py                    # gRPC + FastAPI 동시 기동
├── src/{service_name}/
│   ├── application/
│   │   ├── use_cases/         # Use Case 구현체
│   │   ├── dto/               # DTO
│   │   └── event_handlers/    # Kafka 이벤트 핸들러
│   ├── adapters/
│   │   ├── inbound/
│   │   │   ├── grpc/          # gRPC Servicer
│   │   │   └── rest/          # FastAPI 라우터 (헬스체크/관리)
│   │   └── outbound/
│   │       ├── persistence/   # ORM + Repository 구현
│   │       ├── grpc_clients/  # 타 서비스 gRPC 클라이언트
│   │       ├── kafka/         # Kafka Producer/Consumer
│   │       └── external/      # 외부 API 클라이언트
│   └── infrastructure/
│       ├── config.py          # BaseSettings
│       ├── database.py
│       └── container.py       # DI 컨테이너
├── alembic/
└── tests/
```

```
batch/{batch-name}/            # 배치 워커
├── pyproject.toml
├── Dockerfile
├── worker.py                  # Temporal Worker 엔트리포인트
├── src/{batch_name}/
│   ├── workflows/             # Temporal Workflow
│   ├── activities/            # Temporal Activity
│   ├── adapters/              # Port 구현 (external, persistence, kafka)
│   ├── infrastructure/
│   └── schedules.py           # Temporal Schedule 등록
└── tests/
```

---

## 자주 사용하는 명령어

```bash
# ─── Proto ───
cd proto && buf generate                  # Proto 코드 생성
buf lint                                  # Proto 린트
buf breaking --against '.git#branch=main' # 호환성 체크

# ─── 공유 라이브러리 설치 (개발용) ───
make install-libs                         # 모든 libs/ 모듈 editable 설치

# ─── API 서버 실행 ───
make run-trip                             # Trip Service 실행
make run-place                            # Place Service 실행

# ─── 배치 워커 실행 ───
make run-place-batch                      # Place Batch Worker 실행
make run-notification                     # Notification Service 실행
make run-notification-batch               # Notification Batch Worker 실행

# ─── DB 마이그레이션 (서비스별) ───
cd services/trip-service && alembic upgrade head
cd services/trip-service && alembic revision --autogenerate -m "description"

# ─── 테스트 ───
make test-all                             # 전체 테스트
make test-domain                          # 도메인 라이브러리 테스트
make test-service-trip                    # Trip Service 테스트
make test-batch-place                     # Place Batch 테스트

# ─── 린트 & 포맷 ───
make lint                                 # ruff check libs/ services/ batch/
make format                               # black libs/ services/ batch/
make typecheck                            # mypy libs/ services/ batch/

# ─── Docker ───
make docker-up                            # 전체 서비스 + Temporal 기동
make docker-build-service-trip            # Trip Service 이미지 빌드
make docker-build-batch-place             # Place Batch 이미지 빌드

# ─── K8s 배포 ───
kubectl apply -k k8s/overlays/dev/
kubectl apply -k k8s/overlays/prod/
```
