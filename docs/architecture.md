# Travel Mate - Architecture Document

## 1. 프로젝트 개요

**Travel Mate**는 사용자가 여행할 국가 또는 컨셉을 선택하면, AI가 노선/시간을 고려한 최적의 여행 일정을 생성하고 Google Calendar에 연동해주는 서비스이다.

### 핵심 기능
- 국가/도시별 관광지 및 맛집 정보 검색
- AI 기반 맞춤형 여행 일정 생성 (컨셉, 동선, 시간 최적화)
- 경로/이동시간을 고려한 코스 자동 설계
- Google Calendar 자동 연동

### 기술 스택
| 구분 | 기술 |
|------|------|
| Language | Python 3.14 |
| Framework | FastAPI (REST), grpcio (gRPC) |
| Architecture | Hexagonal (Ports & Adapters) |
| Service Pattern | Microservice Architecture (MSA, 8개 서비스 + 2 배치) |
| External API (Client→Gateway) | REST over HTTPS |
| Internal Communication (Service↔Service) | gRPC |
| Async Messaging | Apache Kafka (이벤트 소싱) |
| API Gateway | Kong Ingress Controller |
| Auth | Keycloak (Google/Kakao/Naver OAuth) |
| Database | PostgreSQL (서비스별 독립 DB) |
| Search Engine | Elasticsearch (장소 검색 전용, CQRS Read) |
| Cache | Redis |
| Container Orchestration | AWS EKS (Kubernetes) |
| Service Mesh | Istio (gRPC Circuit Breaker, mTLS, 트래픽 관리) |
| Resilience (외부 API) | tenacity (retry) + pybreaker (circuit breaker) |
| Proto Management | Buf |
| CI/CD | GitHub Actions + ArgoCD |
| External APIs | Google Places, Google Directions, Google Calendar, OpenAI GPT |

---

## 2. 시스템 아키텍처

### 2.1 전체 구성도

```
                       ┌──────────────────┐
                       │     Client       │
                       │  (Web/Mobile)    │ ◀── Push (FCM)
                       └────────┬─────────┘
                                │ HTTPS (REST)
                       ┌────────▼─────────┐
                       │  Kong Ingress    │──── Keycloak (OIDC)
                       │  Controller      │     - Google OAuth
                       │  (API Gateway)   │     - Kakao OAuth
                       └────────┬─────────┘     - Naver OAuth
                                │ gRPC (cluster 내부)
    ┌──────────┬────────────────┼─────────────────┐
    │          │                │                  │
┌───▼─────┐ ┌─▼────────┐ ┌────▼───────┐ ┌───────▼────────┐
│  Trip   │ │  User    │ │Notification│ │   Calendar     │
│ Service │ │ Service  │ │  Service   │ │   Service      │
│[PgSQL]  │ │[PgSQL]   │ │[PgSQL]     │ │ [PostgreSQL]   │
└─┬───┬───┘ └─────────┘ └─────┬──────┘ └────────────────┘
  │   │  gRPC                  │ Temporal Client
  │   └──────────┐             │ (알림 스케줄링)
┌─▼──┐ ┌▼─────┐ ┌▼────────┐   │
│ AI │ │Route │ │ Place   │   │
│Svc │ │ Svc  │ │ Service │   │
│[R] │ │[Red] │ │[ES][R]  │   │
└────┘ └──────┘ └────┬────┘   │
  │       │           │        │
  └──┬────┘      Temporal      │
     │           Client        │
┌────▼──────┐ ┌──▼─────────────▼──────────────────────┐
│  Apache   │ │         Temporal Server                 │
│  Kafka    │ └──┬─────────────────────┬───────────────┘
│(Evt Store)│    │                     │
└─────┬─────┘ ┌──▼──────────────┐  ┌──▼───────────────────┐
   ▲  │       │ Place Batch     │  │ Notification Batch    │
   ├──┤       │ Worker          │  │ Worker                │
   └──┤       │ [OSM,Google,FSQ]│  │ [FCM]                 │
      │       └────────┬────────┘  └───────────────────────┘
      │                │ 별도 배포 단위      ↑ 별도 배포 단위
      │                │
      │  ┌─────────────▼──────────────┐
      │  │     Elasticsearch          │
      └──│  (장소 검색 인덱스, CQRS)    │ ◀── Place Service (Read)
         │  [place-index]              │
         └─────────────────────────────┘
              ↑ Kafka place.batch.events로 동기화
```

### 2.2 서비스 및 배포 단위 목록

#### API 서버 (Services)

| 서비스 | gRPC 포트 | REST 포트 (헬스체크) | 역할 | 외부 의존 |
|--------|-----------|---------------------|------|-----------|
| **Kong Ingress** | - | 80/443 | REST→gRPC 변환, 인증, Rate Limiting | Keycloak |
| **User Service** | 50050 | 8000 | 사용자 프로필, 선호 설정, 즐겨찾기 | Keycloak (이벤트) |
| **Trip Service** | 50051 | 8001 | 여행 일정 CRUD, 오케스트레이션 | - |
| **Place Service** | 50052 | 8002 | 관광지/맛집 검색, 장소 상세 (API 전용, CQRS Read) | Elasticsearch |
| **AI Service** | 50053 | 8003 | AI 기반 일정 생성, 코스 추천 | OpenAI GPT API |
| **Calendar Service** | 50054 | 8004 | Google Calendar 이벤트 CRUD | Google Calendar API |
| **Route Service** | 50055 | 8005 | 경로 계산, 동선 최적화 | Google Directions API |
| **Notification Service** | 50056 | 8006 | 디바이스 토큰 관리, 알림 설정, 알림 이력 | Temporal (스케줄 트리거) |
| **Keycloak** | - | 8080 | 인증/인가, OAuth 브로커 | Google/Kakao/Naver |

#### 배치 워커 (Batch Workers)

| 배치 모듈 | Task Queue | 역할 | 외부 의존 |
|-----------|-----------|------|-----------|
| **Place Batch Worker** | `place-batch-queue` | 도시별 장소 데이터 수집, 리뷰 싱크, 스코어링 | Google Places, Foursquare, OSM, Temporal |
| **Notification Batch Worker** | `notification-batch-queue` | 알림 스케줄링, FCM 푸시 발송, 데일리 브리핑 | FCM, Temporal |

> **서버/배치 분리 원칙:**
> - **API Service**: 클라이언트 요청 처리, Temporal Workflow 트리거만 수행
> - **Batch Worker**: Temporal Worker로 실제 데이터 수집/알림 발송 수행
> - 동일한 **도메인 라이브러리**를 공유하되, 각각 독립 배포 단위

---

## 3. 멀티 모듈 + 헥사고날 아키텍처

### 3.1 멀티 모듈 설계 원칙

서버(API)와 배치(Worker)를 **별도 배포 단위**로 분리하되, 동일한 도메인 로직을 **공유 라이브러리**로 추출한다.

```
┌──────────────────────────────────────────────────────┐
│  멀티 모듈 의존성 그래프                                │
│                                                       │
│  services/place-service ──┐                           │
│  (API 서버: gRPC + REST)   ├─→ libs/place-domain      │
│                            │   (도메인 코어)            │
│  batch/place-batch ───────┘                           │
│  (Temporal Worker)         ├─→ libs/tm-common          │
│                            │   (공통 인프라)            │
│  services/trip-service ────┤                           │
│  (API 서버)                ├─→ libs/tm-proto            │
│                            │   (Proto 생성 코드)        │
│  services/ai-service ──────┘                           │
│  services/route-service ──────→ libs/route-domain      │
│  services/calendar-service ───→ libs/calendar-domain   │
└──────────────────────────────────────────────────────┘
```

**모듈 분류:**

| 분류 | 모듈 경로 | 역할 | Python 패키지명 |
|------|----------|------|----------------|
| **공유 라이브러리** | `libs/tm-proto` | Buf 생성 Proto 코드 | `tm_proto` |
| | `libs/tm-common` | gRPC/Kafka/DB/Cache 공통 유틸 | `tm_common` |
| | `libs/user-domain` | User 도메인 코어 | `user_domain` |
| | `libs/trip-domain` | Trip 도메인 코어 | `trip_domain` |
| | `libs/place-domain` | Place 도메인 코어 | `place_domain` |
| | `libs/ai-domain` | AI 도메인 코어 | `ai_domain` |
| | `libs/calendar-domain` | Calendar 도메인 코어 | `calendar_domain` |
| | `libs/route-domain` | Route 도메인 코어 | `route_domain` |
| | `libs/notification-domain` | Notification 도메인 코어 | `notification_domain` |
| **API 서버** | `services/user-service` | User API (gRPC + REST) | `user_service` |
| | `services/trip-service` | Trip API (gRPC + REST) | `trip_service` |
| | `services/place-service` | Place API (gRPC + REST, 배치 제외) | `place_service` |
| | `services/ai-service` | AI API (gRPC) | `ai_service` |
| | `services/calendar-service` | Calendar API (gRPC + REST) | `calendar_service` |
| | `services/route-service` | Route API (gRPC) | `route_service` |
| | `services/notification-service` | Notification API (gRPC + REST) | `notification_service` |
| **배치 워커** | `batch/place-batch` | Place 데이터 수집 (Temporal Worker) | `place_batch` |
| | `batch/notification-batch` | 알림 스케줄링/발송 (Temporal Worker) | `notification_batch` |

### 3.2 모듈별 의존성

```toml
# 예시: services/place-service/pyproject.toml
[project]
name = "place-service"
dependencies = []

[tool.hatch.envs.default]
dependencies = [
    "place-domain @ {root:uri}/../libs/place-domain",
    "tm-common @ {root:uri}/../libs/tm-common",
    "tm-proto @ {root:uri}/../libs/tm-proto",
    "grpcio", "grpcio-tools",
    "fastapi", "uvicorn",
    "elasticsearch[async]",            # 장소 검색 (CQRS Read)
    "aiokafka", "redis",
]
```

```toml
# 예시: batch/place-batch/pyproject.toml
[project]
name = "place-batch"
dependencies = []

[tool.hatch.envs.default]
dependencies = [
    "place-domain @ {root:uri}/../libs/place-domain",
    "tm-common @ {root:uri}/../libs/tm-common",
    "tm-proto @ {root:uri}/../libs/tm-proto",
    "temporalio",                      # 배치 전용 의존성
    "httpx",                           # 외부 API 호출
    "sqlalchemy[asyncio]", "asyncpg",
    "aiokafka",
]
```

> **핵심:** API 서버는 `temporalio` 의존성이 없고, 배치 워커는 `grpcio`/`fastapi` 의존성이 없다.
> 각 모듈은 필요한 의존성만 가져간다.

### 3.3 공유 라이브러리 구조

#### libs/tm-common (공통 인프라)

```
libs/tm-common/
├── pyproject.toml
└── src/tm_common/
    ├── __init__.py
    ├── grpc/
    │   ├── interceptors.py        # Auth/Logging 인터셉터
    │   └── utils.py               # gRPC 유틸
    ├── kafka/
    │   ├── producer.py            # Kafka Producer 베이스
    │   ├── consumer.py            # Kafka Consumer 베이스
    │   └── event_envelope.py      # EventEnvelope 직렬화/역직렬화
    ├── database/
    │   ├── session.py             # AsyncSession 팩토리
    │   ├── base_repository.py     # 베이스 Repository
    │   └── base_entity.py         # SQLAlchemy 베이스 엔티티 (id, created_at, ...)
    ├── cache/
    │   └── redis_client.py        # Redis 클라이언트 래퍼
    ├── config.py                  # 공통 Settings 베이스
    └── exceptions.py              # 공통 예외 (NotFoundError, ConflictError, ...)
```

#### libs/{service}-domain (도메인 코어)

```
libs/place-domain/                     # 예시: Place 도메인
├── pyproject.toml                     # 외부 의존성 없음 (순수 Python)
└── src/place_domain/
    ├── __init__.py
    ├── models/                        # 도메인 엔티티, Value Object
    │   ├── place.py
    │   ├── city.py
    │   ├── review.py
    │   └── batch_job.py
    ├── ports/                         # 포트 인터페이스
    │   ├── inbound/                   # Driving Ports (Use Case)
    │   │   ├── place_search_use_case.py
    │   │   └── batch_use_case.py
    │   └── outbound/                  # Driven Ports (Repository/External)
    │       ├── place_repository_port.py
    │       ├── city_repository_port.py
    │       ├── osm_port.py
    │       ├── google_places_port.py
    │       ├── foursquare_port.py
    │       └── place_cache_port.py
    ├── services/                      # 도메인 서비스 (비즈니스 로직)
    │   ├── place_merger.py
    │   ├── place_deduplicator.py
    │   └── place_scorer.py
    ├── events/                        # 도메인 이벤트
    │   └── place_events.py
    └── exceptions.py                  # 도메인 예외
```

### 3.4 API 서버 패키지 구조

```
services/place-service/                # 예시: Place API 서버
├── pyproject.toml
├── Dockerfile
├── main.py                            # gRPC + FastAPI 동시 기동
├── src/place_service/
│   ├── __init__.py
│   ├── application/                   # Use Case 구현
│   │   ├── use_cases/
│   │   │   ├── search_places.py
│   │   │   └── trigger_collection.py  # Temporal Client로 Workflow 트리거
│   │   ├── dto/
│   │   │   └── *.py
│   │   └── event_handlers/            # Kafka Consumer 핸들러
│   │       └── *.py
│   ├── adapters/
│   │   ├── inbound/
│   │   │   ├── grpc/                  # gRPC Servicer
│   │   │   │   ├── servicer.py
│   │   │   │   └── interceptors.py
│   │   │   └── rest/                  # FastAPI 라우터 (헬스체크/관리)
│   │   │       ├── routes.py
│   │   │       └── schemas.py
│   │   └── outbound/
│   │       ├── persistence/           # DB 어댑터 (ORM → Port 구현)
│   │       │   ├── repository.py
│   │       │   └── orm_models.py
│   │       ├── cache/                 # Redis 어댑터
│   │       │   └── place_cache.py
│   │       ├── kafka/                 # Kafka Producer
│   │       │   └── producer.py
│   │       └── temporal_trigger/      # Temporal Client (트리거 전용)
│   │           └── workflow_trigger.py
│   └── infrastructure/
│       ├── config.py                  # Place Service 전용 설정
│       ├── database.py
│       └── container.py               # DI 컨테이너
├── alembic/                           # DB 마이그레이션
│   └── versions/
└── tests/
    ├── unit/
    │   ├── domain/                    # libs/place-domain 테스트
    │   └── application/
    ├── integration/
    │   └── adapters/
    └── conftest.py
```

### 3.5 배치 워커 패키지 구조

```
batch/place-batch/                     # Place 데이터 수집 배치
├── pyproject.toml
├── Dockerfile
├── worker.py                          # Temporal Worker 엔트리포인트
├── src/place_batch/
│   ├── __init__.py
│   ├── workflows/                     # Temporal Workflow 정의
│   │   ├── daily_sync.py              # DailySyncWorkflow
│   │   ├── city_collection.py         # CityCollectionWorkflow
│   │   ├── on_demand.py               # OnDemandCollectionWorkflow
│   │   └── weekly_full_sync.py        # WeeklyFullSyncWorkflow
│   ├── activities/                    # Temporal Activity 정의
│   │   ├── osm_collector.py           # OSM Overpass 수집
│   │   ├── google_enricher.py         # Google Places 보강
│   │   ├── foursquare_enricher.py     # Foursquare 보강
│   │   ├── merger.py                  # 병합 + 스코어링
│   │   └── event_publisher.py         # Kafka 이벤트 발행
│   ├── adapters/                      # 배치 전용 어댑터 (Port 구현)
│   │   ├── external/
│   │   │   ├── osm_client.py          # Overpass API 클라이언트
│   │   │   ├── google_places_client.py
│   │   │   └── foursquare_client.py
│   │   ├── persistence/               # DB 어댑터 (place-domain Port 구현)
│   │   │   ├── repository.py
│   │   │   └── orm_models.py          # 서버와 동일 ORM 모델 재사용
│   │   └── kafka/
│   │       └── producer.py
│   ├── infrastructure/
│   │   ├── config.py                  # Batch 전용 설정 (API 키, Rate Limit 등)
│   │   ├── database.py
│   │   └── container.py               # DI 컨테이너
│   └── schedules.py                   # Temporal Schedule 등록
└── tests/
    ├── unit/
    │   ├── workflows/
    │   └── activities/
    ├── integration/
    └── conftest.py
```

### 3.6 의존성 규칙

```
    ┌────────────────────────────────────────────────────┐
    │           배포 단위 (서버 vs 배치)                    │
    │                                                     │
    │  services/place-service     batch/place-batch       │
    │  ┌──────────────────┐     ┌──────────────────┐     │
    │  │ application/      │     │ workflows/        │     │
    │  │ adapters/inbound/ │     │ activities/       │     │
    │  │ adapters/outbound/│     │ adapters/         │     │
    │  │ infrastructure/   │     │ infrastructure/   │     │
    │  └────────┬─────────┘     └────────┬─────────┘     │
    │           │                         │                │
    │           └──────────┬──────────────┘                │
    │                      │                               │
    │           ┌──────────▼──────────┐                    │
    │           │  libs/place-domain   │ ← 공유 도메인 코어  │
    │           │  (순수 Python,       │                    │
    │           │   외부 의존성 없음)    │                    │
    │           └──────────┬──────────┘                    │
    │                      │                               │
    │           ┌──────────▼──────────┐                    │
    │           │  libs/tm-common      │ ← 공통 인프라 유틸  │
    │           │  libs/tm-proto       │ ← Proto 생성 코드  │
    │           └─────────────────────┘                    │
    └────────────────────────────────────────────────────┘
```

**핵심 원칙:**
- **domain 모듈**은 어떤 외부 패키지에도 의존하지 않는다 (grpcio, sqlalchemy, temporalio 등 금지)
- **서버**와 **배치**는 동일한 domain 모듈을 참조하되, 각자의 어댑터를 구현한다
- **서버 → 배치 직접 의존 금지**: 서버는 Temporal Client로 Workflow를 트리거만 한다
- 의존성은 항상 바깥(배포 단위)에서 안쪽(도메인)으로 흐른다

---

## 4. gRPC 통신 설계

### 4.1 Proto 디렉토리 구조 (Buf 관리)

```
proto/
├── buf.yaml                       # Buf 프로젝트 설정
├── buf.gen.yaml                   # 코드 생성 설정
├── buf.lock                       # 의존성 잠금
├── travel_mate/
│   ├── common/
│   │   └── v1/
│   │       ├── common.proto       # Location, Pagination, Error 등
│   │       └── enums.proto        # 공유 Enum 정의
│   ├── user/
│   │   └── v1/
│   │       └── user_service.proto
│   ├── trip/
│   │   └── v1/
│   │       └── trip_service.proto
│   ├── place/
│   │   └── v1/
│   │       └── place_service.proto
│   ├── ai/
│   │   └── v1/
│   │       └── ai_service.proto
│   ├── calendar/
│   │   └── v1/
│   │       └── calendar_service.proto
│   ├── route/
│   │   └── v1/
│   │       └── route_service.proto
│   ├── notification/
│   │   └── v1/
│   │       └── notification_service.proto
│   └── event/
│       └── v1/
│           └── events.proto       # Kafka 이벤트 메시지 정의
└── gen/                           # 자동 생성된 Python 코드
    └── python/
```

### 4.2 주요 Proto 정의

```protobuf
// proto/travel_mate/common/v1/common.proto
syntax = "proto3";
package travel_mate.common.v1;

message Location {
  double latitude = 1;
  double longitude = 2;
}

message Pagination {
  int32 page = 1;
  int32 per_page = 2;
  int64 total = 3;
}

message ErrorDetail {
  string code = 1;
  string message = 2;
  string details = 3;
}
```

```protobuf
// proto/travel_mate/trip/v1/trip_service.proto
syntax = "proto3";
package travel_mate.trip.v1;

import "travel_mate/common/v1/common.proto";

service TripService {
  rpc CreateTrip(CreateTripRequest) returns (CreateTripResponse);
  rpc GetTrip(GetTripRequest) returns (GetTripResponse);
  rpc ListTrips(ListTripsRequest) returns (ListTripsResponse);
  rpc UpdateTrip(UpdateTripRequest) returns (UpdateTripResponse);
  rpc DeleteTrip(DeleteTripRequest) returns (DeleteTripResponse);
  rpc GenerateItinerary(GenerateItineraryRequest) returns (GenerateItineraryResponse);
  rpc UpdateTripStatus(UpdateTripStatusRequest) returns (UpdateTripStatusResponse);
  rpc SyncToCalendar(SyncToCalendarRequest) returns (SyncToCalendarResponse);
}

message Trip {
  string id = 1;
  string user_id = 2;
  string title = 3;
  string country = 4;
  optional string city = 5;
  string concept = 6;
  string start_date = 7;     // ISO 8601
  string end_date = 8;
  string status = 9;
  TripPreferences preferences = 10;
  repeated DayPlan day_plans = 11;
  string created_at = 12;
  string updated_at = 13;
}

message TripPreferences {
  string budget_level = 1;
  string pace = 2;
  repeated string transport_modes = 3;
  string meal_preference = 4;
  string start_time = 5;
  string end_time = 6;
}

message DayPlan {
  int32 day_number = 1;
  string date = 2;
  string theme = 3;
  float total_distance_km = 4;
  int32 total_duration_minutes = 5;
  repeated Activity activities = 6;
}

message Activity {
  int32 order = 1;
  PlaceInfo place = 2;
  string start_time = 3;
  string end_time = 4;
  int32 duration_minutes = 5;
  string category = 6;
  optional string notes = 7;
  optional RouteInfo travel_to_next = 8;
}

message PlaceInfo {
  string place_id = 1;
  string name = 2;
  string address = 3;
  travel_mate.common.v1.Location location = 4;
  string category = 5;
  optional float rating = 6;
  optional int32 price_level = 7;
}

message RouteInfo {
  int32 distance_meters = 1;
  int32 duration_seconds = 2;
  string transport_mode = 3;
  string summary = 4;
}

// Request/Response messages
message CreateTripRequest {
  string title = 1;
  string country = 2;
  optional string city = 3;
  string concept = 4;
  string start_date = 5;
  string end_date = 6;
  TripPreferences preferences = 7;
}

message CreateTripResponse {
  Trip trip = 1;
}

message GenerateItineraryRequest {
  string trip_id = 1;
  repeated string additional_constraints = 2;
}

message GenerateItineraryResponse {
  Trip trip = 1;
  string ai_reasoning = 2;
}

message SyncToCalendarRequest {
  string trip_id = 1;
  optional string calendar_id = 2;
}

message SyncToCalendarResponse {
  string trip_id = 1;
  string calendar_id = 2;
  int32 events_created = 3;
  string calendar_link = 4;
}

message GetTripRequest { string trip_id = 1; }
message GetTripResponse { Trip trip = 1; }

message ListTripsRequest {
  string user_id = 1;
  int32 page = 2;
  int32 per_page = 3;
  optional string status = 4;
  optional string country = 5;
  optional string concept = 6;
  optional string keyword = 7;
  optional string sort_by = 8;
  optional string sort_order = 9;
}
message ListTripsResponse {
  repeated Trip trips = 1;
  travel_mate.common.v1.Pagination pagination = 2;
}

message UpdateTripRequest {
  string trip_id = 1;
  optional string title = 2;
  optional string concept = 3;
  optional string start_date = 4;
  optional string end_date = 5;
  optional TripPreferences preferences = 6;
}
message UpdateTripResponse { Trip trip = 1; }

message DeleteTripRequest { string trip_id = 1; }
message DeleteTripResponse {}

message UpdateTripStatusRequest {
  string trip_id = 1;
  string status = 2;            // DRAFT, PLANNED, CONFIRMED, COMPLETED
}
message UpdateTripStatusResponse { Trip trip = 1; }
```

```protobuf
// proto/travel_mate/place/v1/place_service.proto
syntax = "proto3";
package travel_mate.place.v1;

import "travel_mate/common/v1/common.proto";

service PlaceService {
  rpc SearchPlaces(SearchPlacesRequest) returns (SearchPlacesResponse);
  rpc SearchNearby(SearchNearbyRequest) returns (SearchNearbyResponse);
  rpc GetPlaceDetail(GetPlaceDetailRequest) returns (GetPlaceDetailResponse);
  rpc GetAttractions(GetAttractionsRequest) returns (GetAttractionsResponse);
  rpc GetRestaurants(GetRestaurantsRequest) returns (GetRestaurantsResponse);
}

message Place {
  string place_id = 1;
  string name = 2;
  string address = 3;
  travel_mate.common.v1.Location location = 4;
  string category = 5;
  optional float rating = 6;
  optional int32 price_level = 7;
  repeated string photos = 8;
  repeated string tags = 9;
  optional string reviews_summary = 10;
}

message SearchPlacesRequest {
  string query = 1;
  optional string category = 2;
  int32 limit = 3;
  string language = 4;
}

message SearchPlacesResponse {
  repeated Place places = 1;
  travel_mate.common.v1.Pagination pagination = 2;
}

message SearchNearbyRequest {
  travel_mate.common.v1.Location center = 1;
  int32 radius_meters = 2;
  optional string category = 3;
  optional string sort_by = 4;        // distance, rating
  int32 page = 5;
  int32 per_page = 6;
}
message SearchNearbyResponse {
  repeated Place places = 1;
  travel_mate.common.v1.Pagination pagination = 2;
}

message GetPlaceDetailRequest { string place_id = 1; }
message GetPlaceDetailResponse { Place place = 1; }

message GetAttractionsRequest {
  string city = 1;
  optional string sort_by = 2;       // rating, popularity
  int32 page = 3;
  int32 per_page = 4;
}
message GetAttractionsResponse {
  repeated Place places = 1;
  travel_mate.common.v1.Pagination pagination = 2;
}

message GetRestaurantsRequest {
  string city = 1;
  optional string cuisine = 2;
  optional int32 price_level = 3;
  optional float rating_min = 4;
  optional string sort_by = 5;       // rating, review_count, composite_score
  int32 page = 6;
  int32 per_page = 7;
}
message GetRestaurantsResponse {
  repeated Place places = 1;
  travel_mate.common.v1.Pagination pagination = 2;
}
```

```protobuf
// proto/travel_mate/user/v1/user_service.proto
syntax = "proto3";
package travel_mate.user.v1;

service UserService {
  rpc GetProfile(GetProfileRequest) returns (GetProfileResponse);
  rpc UpdateProfile(UpdateProfileRequest) returns (UpdateProfileResponse);
  rpc GetPreferences(GetPreferencesRequest) returns (GetPreferencesResponse);
  rpc UpdatePreferences(UpdatePreferencesRequest) returns (UpdatePreferencesResponse);
  rpc AddFavoritePlace(AddFavoritePlaceRequest) returns (AddFavoritePlaceResponse);
  rpc RemoveFavoritePlace(RemoveFavoritePlaceRequest) returns (RemoveFavoritePlaceResponse);
  rpc ListFavoritePlaces(ListFavoritePlacesRequest) returns (ListFavoritePlacesResponse);
}

message UserProfile {
  string user_id = 1;
  string email = 2;
  string name = 3;
  string picture = 4;
  string provider = 5;           // google, kakao, naver
  string locale = 6;             // ko, en, ja
  string created_at = 7;
}

message UserPreferences {
  string user_id = 1;
  string default_budget_level = 2;   // low, medium, high
  string default_pace = 3;          // relaxed, moderate, intensive
  repeated string preferred_transport = 4;
  string meal_preference = 5;       // local, any, vegetarian
  string default_start_time = 6;    // "09:00"
  string default_end_time = 7;      // "22:00"
}

message FavoritePlace {
  string place_id = 1;
  string place_name = 2;
  string city_name = 3;
  string category = 4;
  string added_at = 5;
}

message GetProfileRequest { string user_id = 1; }
message GetProfileResponse { UserProfile profile = 1; }
message UpdateProfileRequest {
  string user_id = 1;
  string name = 2;
  string locale = 3;
}
message UpdateProfileResponse { UserProfile profile = 1; }
message GetPreferencesRequest { string user_id = 1; }
message GetPreferencesResponse { UserPreferences preferences = 1; }
message UpdatePreferencesRequest { UserPreferences preferences = 1; }
message UpdatePreferencesResponse { UserPreferences preferences = 1; }
message AddFavoritePlaceRequest {
  string user_id = 1;
  string place_id = 2;
  string place_name = 3;
  string city_name = 4;
  string category = 5;
}
message AddFavoritePlaceResponse { FavoritePlace favorite = 1; }
message RemoveFavoritePlaceRequest {
  string user_id = 1;
  string place_id = 2;
}
message RemoveFavoritePlaceResponse {}
message ListFavoritePlacesRequest {
  string user_id = 1;
  int32 limit = 2;
}
message ListFavoritePlacesResponse { repeated FavoritePlace favorites = 1; }
```

```protobuf
// proto/travel_mate/route/v1/route_service.proto
syntax = "proto3";
package travel_mate.route.v1;

import "travel_mate/common/v1/common.proto";

service RouteService {
  rpc CalculateRoute(CalculateRouteRequest) returns (CalculateRouteResponse);
  rpc OptimizeWaypoints(OptimizeWaypointsRequest) returns (OptimizeWaypointsResponse);
  rpc GetDistanceMatrix(DistanceMatrixRequest) returns (DistanceMatrixResponse);
}

message Route {
  travel_mate.common.v1.Location origin = 1;
  travel_mate.common.v1.Location destination = 2;
  int32 distance_meters = 3;
  int32 duration_seconds = 4;
  string transport_mode = 5;
  string summary = 6;
  repeated RouteStep steps = 7;
}

message RouteStep {
  string instruction = 1;
  int32 distance_meters = 2;
  int32 duration_seconds = 3;
  string travel_mode = 4;
}

message CalculateRouteRequest {
  travel_mate.common.v1.Location origin = 1;
  travel_mate.common.v1.Location destination = 2;
  string mode = 3;
  optional string departure_time = 4;
}

message CalculateRouteResponse {
  Route route = 1;
}

message OptimizeWaypointsRequest {
  repeated travel_mate.common.v1.Location waypoints = 1;
  string mode = 2;
}

message OptimizeWaypointsResponse {
  repeated int32 optimized_order = 1;
  repeated Route legs = 2;
  int32 total_distance_meters = 3;
  int32 total_duration_seconds = 4;
}

message DistanceMatrixRequest {
  repeated travel_mate.common.v1.Location origins = 1;
  repeated travel_mate.common.v1.Location destinations = 2;
  string mode = 3;
}

message DistanceElement {
  int32 distance_meters = 1;
  int32 duration_seconds = 2;
}

message DistanceMatrixRow {
  repeated DistanceElement elements = 1;
}

message DistanceMatrixResponse {
  repeated DistanceMatrixRow rows = 1;
}
```

```protobuf
// proto/travel_mate/notification/v1/notification_service.proto
syntax = "proto3";
package travel_mate.notification.v1;

service NotificationService {
  // 디바이스 토큰 관리
  rpc RegisterDeviceToken(RegisterDeviceTokenRequest) returns (RegisterDeviceTokenResponse);
  rpc RemoveDeviceToken(RemoveDeviceTokenRequest) returns (RemoveDeviceTokenResponse);
  rpc ListDeviceTokens(ListDeviceTokensRequest) returns (ListDeviceTokensResponse);

  // 알림 설정
  rpc GetNotificationPreferences(GetNotificationPreferencesRequest) returns (GetNotificationPreferencesResponse);
  rpc UpdateNotificationPreferences(UpdateNotificationPreferencesRequest) returns (UpdateNotificationPreferencesResponse);

  // 알림 이력
  rpc ListNotifications(ListNotificationsRequest) returns (ListNotificationsResponse);
  rpc MarkAsRead(MarkAsReadRequest) returns (MarkAsReadResponse);
  rpc MarkAllAsRead(MarkAllAsReadRequest) returns (MarkAllAsReadResponse);
}

// ─── 디바이스 토큰 ───
message DeviceToken {
  string token_id = 1;
  string user_id = 2;
  string fcm_token = 3;
  string platform = 4;          // ios, android, web
  string device_name = 5;
  string created_at = 6;
  string last_used_at = 7;
}

message RegisterDeviceTokenRequest {
  string fcm_token = 1;
  string platform = 2;
  string device_name = 3;
}
message RegisterDeviceTokenResponse { DeviceToken token = 1; }
message RemoveDeviceTokenRequest { string token_id = 1; }
message RemoveDeviceTokenResponse {}
message ListDeviceTokensRequest { string user_id = 1; }
message ListDeviceTokensResponse { repeated DeviceToken tokens = 1; }

// ─── 알림 설정 ───
message NotificationPreferences {
  string user_id = 1;
  bool trip_reminder_enabled = 2;       // D-1 여행 리마인더
  bool daily_briefing_enabled = 3;      // 당일 일정 브리핑
  bool activity_reminder_enabled = 4;   // 활동 시작 전 알림
  int32 activity_reminder_minutes = 5;  // 활동 몇 분 전 (기본 30)
  bool ai_completion_enabled = 6;       // AI 일정 생성 완료
  bool favorite_update_enabled = 7;     // 즐겨찾기 장소 변경
  string quiet_start_time = 8;          // 방해금지 시작 "23:00"
  string quiet_end_time = 9;            // 방해금지 종료 "07:00"
}

message GetNotificationPreferencesRequest { string user_id = 1; }
message GetNotificationPreferencesResponse { NotificationPreferences preferences = 1; }
message UpdateNotificationPreferencesRequest { NotificationPreferences preferences = 1; }
message UpdateNotificationPreferencesResponse { NotificationPreferences preferences = 1; }

// ─── 알림 이력 ───
message Notification {
  string notification_id = 1;
  string user_id = 2;
  string type = 3;              // trip_reminder, daily_briefing, activity_reminder, ai_completion, favorite_update
  string title = 4;
  string body = 5;
  map<string, string> data = 6; // deep link 등 추가 데이터
  bool is_read = 7;
  string created_at = 8;
  string read_at = 9;
}

message ListNotificationsRequest {
  string user_id = 1;
  int32 limit = 2;
  string cursor = 3;           // 커서 기반 페이지네이션
  optional string type = 4;    // 타입별 필터
}
message ListNotificationsResponse {
  repeated Notification notifications = 1;
  string next_cursor = 2;
}
message MarkAsReadRequest { string notification_id = 1; }
message MarkAsReadResponse {}
message MarkAllAsReadRequest { string user_id = 1; }
message MarkAllAsReadResponse { int32 updated_count = 1; }
```

```protobuf
// proto/travel_mate/ai/v1/ai_service.proto
syntax = "proto3";
package travel_mate.ai.v1;

import "travel_mate/common/v1/common.proto";

service AIService {
  rpc GenerateItinerary(GenerateItineraryRequest) returns (GenerateItineraryResponse);
  rpc RegenerateDay(RegenerateDayRequest) returns (RegenerateDayResponse);
  rpc SuggestAlternatives(SuggestAlternativesRequest) returns (SuggestAlternativesResponse);
}

message PlaceCandidate {
  string place_id = 1;
  string name = 2;
  string category = 3;
  travel_mate.common.v1.Location location = 4;
  optional float rating = 5;
  optional int32 price_level = 6;
  repeated string tags = 7;
}

message GeneratedActivity {
  int32 order = 1;
  string place_id = 2;
  string place_name = 3;
  string category = 4;
  string start_time = 5;
  string end_time = 6;
  int32 duration_minutes = 7;
  string notes = 8;
}

message GeneratedDayPlan {
  int32 day_number = 1;
  string date = 2;
  string theme = 3;
  repeated GeneratedActivity activities = 4;
}

message GenerateItineraryRequest {
  string country = 1;
  string city = 2;
  string concept = 3;
  string start_date = 4;
  string end_date = 5;
  map<string, string> preferences = 6;
  repeated PlaceCandidate available_places = 7;
  repeated string constraints = 8;
}

message GenerateItineraryResponse {
  repeated GeneratedDayPlan day_plans = 1;
  string ai_reasoning = 2;
}

message RegenerateDayRequest {
  string country = 1;
  string city = 2;
  string concept = 3;
  int32 day_number = 4;
  string date = 5;
  map<string, string> preferences = 6;
  repeated PlaceCandidate available_places = 7;
  repeated string constraints = 8;
  repeated GeneratedDayPlan existing_day_plans = 9;  // 다른 날 일정 참조
}

message RegenerateDayResponse {
  GeneratedDayPlan day_plan = 1;
  string ai_reasoning = 2;
}

message SuggestAlternativesRequest {
  string place_id = 1;
  string category = 2;
  travel_mate.common.v1.Location location = 3;
  repeated PlaceCandidate available_places = 4;
  int32 max_results = 5;
}

message SuggestAlternativesResponse {
  repeated PlaceCandidate alternatives = 1;
  repeated string reasons = 2;
}
```

```protobuf
// proto/travel_mate/calendar/v1/calendar_service.proto
syntax = "proto3";
package travel_mate.calendar.v1;

import "travel_mate/common/v1/common.proto";

service CalendarService {
  rpc SyncTrip(SyncTripRequest) returns (SyncTripResponse);
  rpc GetSyncStatus(GetSyncStatusRequest) returns (GetSyncStatusResponse);
  rpc RemoveSync(RemoveSyncRequest) returns (RemoveSyncResponse);
  rpc ListEvents(ListEventsRequest) returns (ListEventsResponse);
  rpc UpdateEvent(UpdateEventRequest) returns (UpdateEventResponse);
  rpc DeleteEvent(DeleteEventRequest) returns (DeleteEventResponse);
}

message CalendarEvent {
  string event_id = 1;
  string trip_id = 2;
  string title = 3;
  string start_time = 4;
  string end_time = 5;
  string location = 6;
  string category = 7;
  string calendar_link = 8;
}

message SyncTripRequest {
  string trip_id = 1;
  string user_id = 2;
  optional string calendar_id = 3;   // 기본: "primary"
  repeated int32 reminder_minutes = 4;
}

message SyncTripResponse {
  string trip_id = 1;
  string calendar_id = 2;
  int32 events_created = 3;
  string calendar_link = 4;
}

message GetSyncStatusRequest {
  string trip_id = 1;
  string user_id = 2;
}

message GetSyncStatusResponse {
  string trip_id = 1;
  bool synced = 2;
  string calendar_id = 3;
  int32 events_count = 4;
  string last_synced_at = 5;
  string calendar_link = 6;
}

message RemoveSyncRequest {
  string trip_id = 1;
  string user_id = 2;
}

message RemoveSyncResponse {
  string trip_id = 1;
  int32 events_deleted = 2;
}

message ListEventsRequest {
  string user_id = 1;
  string start_date = 2;
  string end_date = 3;
  optional string trip_id = 4;
}

message ListEventsResponse {
  repeated CalendarEvent events = 1;
}

message UpdateEventRequest {
  string event_id = 1;
  string user_id = 2;
  optional string title = 3;
  optional string start_time = 4;
  optional string end_time = 5;
  optional string notes = 6;
}

message UpdateEventResponse {
  CalendarEvent event = 1;
}

message DeleteEventRequest {
  string event_id = 1;
  string user_id = 2;
}

message DeleteEventResponse {}
```

### 4.3 Buf 설정

```yaml
# proto/buf.yaml
version: v2
modules:
  - path: .
    name: buf.build/travel-mate/api
lint:
  use:
    - STANDARD
  except:
    - FIELD_NOT_REQUIRED
breaking:
  use:
    - FILE
```

```yaml
# proto/buf.gen.yaml
version: v2
plugins:
  - remote: buf.build/grpc/python
    out: gen/python
  - remote: buf.build/protocolbuffers/python
    out: gen/python
  - remote: buf.build/grpc/python-grpc
    out: gen/python
```

---

## 5. Kafka 이벤트 소싱 설계

### 5.1 토픽 설계

| 토픽 | Producer | Consumer(s) | 파티션 | 보존기간 |
|------|----------|-------------|--------|---------|
| `user.events` | User Service | Trip | 3 | 30일 |
| `trip.events` | Trip Service | Calendar, AI, User, Notification | 6 | 30일 |
| `place.events` | Place Service | Trip | 3 | 7일 |
| `calendar.events` | Calendar Service | Trip | 3 | 30일 |
| `ai.events` | AI Service | Trip | 3 | 7일 |
| `route.events` | Route Service | Trip | 3 | 7일 |
| `place.batch.events` | Place Batch Job | Place, Trip | 3 | 30일 |
| `notification.events` | Notification Service | Trip | 3 | 7일 |
| `trip.events.dlq` | Kafka (실패) | 모니터링 | 1 | 90일 |

### 5.2 이벤트 정의

```protobuf
// proto/travel_mate/event/v1/events.proto
syntax = "proto3";
package travel_mate.event.v1;

// 이벤트 엔벨로프 (모든 이벤트의 래퍼)
message EventEnvelope {
  string event_id = 1;          // UUID
  string event_type = 2;        // e.g. "trip.created"
  string aggregate_id = 3;      // e.g. trip_id
  string aggregate_type = 4;    // e.g. "Trip"
  int64 version = 5;            // 이벤트 버전 (순서 보장)
  string timestamp = 6;         // ISO 8601
  string produced_by = 7;       // 서비스명
  bytes payload = 8;            // 실제 이벤트 데이터 (protobuf 직렬화)
  map<string, string> metadata = 9;
}

// Trip 도메인 이벤트
message TripCreatedEvent {
  string trip_id = 1;
  string user_id = 2;
  string country = 3;
  string city = 4;
  string concept = 5;
  string start_date = 6;
  string end_date = 7;
}

message ItineraryGeneratedEvent {
  string trip_id = 1;
  string user_id = 2;
  int32 day_count = 3;
  int32 activity_count = 4;
}

message ItineraryGenerationFailedEvent {
  string trip_id = 1;
  string reason = 2;
}

message CalendarSyncRequestedEvent {
  string trip_id = 1;
  string user_id = 2;
}

message CalendarSyncCompletedEvent {
  string trip_id = 1;
  string user_id = 2;
  string calendar_id = 3;
  int32 events_created = 4;
  string calendar_link = 5;
}

message CalendarSyncFailedEvent {
  string trip_id = 1;
  string user_id = 2;
  string reason = 3;
}

message TripStatusChangedEvent {
  string trip_id = 1;
  string old_status = 2;
  string new_status = 3;
}

// User 도메인 이벤트
message UserRegisteredEvent {
  string user_id = 1;
  string email = 2;
  string name = 3;
  string provider = 4;       // google, kakao, naver
}

message UserPreferencesUpdatedEvent {
  string user_id = 1;
}

message UserFavoritePlaceAddedEvent {
  string user_id = 1;
  string place_id = 2;
  string city_name = 3;
}

// Notification 도메인 이벤트
message NotificationSentEvent {
  string notification_id = 1;
  string user_id = 2;
  string type = 3;              // trip_reminder, daily_briefing, activity_reminder, ...
  string status = 4;            // sent, failed
}

message NotificationScheduledEvent {
  string schedule_id = 1;
  string user_id = 2;
  string trip_id = 3;
  string type = 4;
  string scheduled_at = 5;      // ISO 8601
}
```

### 5.3 이벤트 소싱 패턴

```python
# domain/events/trip_events.py (도메인 이벤트 - 인프라 독립)
@dataclass(frozen=True)
class TripCreated:
    trip_id: UUID
    user_id: str
    country: str
    city: str | None
    concept: str

@dataclass(frozen=True)
class ItineraryGenerated:
    trip_id: UUID
    user_id: str
    day_count: int
    activity_count: int

# domain/ports/outbound/event_publisher_port.py
class EventPublisherPort(ABC):
    async def publish(self, event: DomainEvent) -> None: ...
    async def publish_many(self, events: list[DomainEvent]) -> None: ...

# adapters/outbound/kafka/producer.py (Kafka 어댑터)
class KafkaEventPublisher(EventPublisherPort):
    def __init__(self, producer: AIOKafkaProducer, topic: str):
        self.producer = producer
        self.topic = topic

    async def publish(self, event: DomainEvent) -> None:
        envelope = EventEnvelope(
            event_id=str(uuid4()),
            event_type=event.__class__.__name__,
            aggregate_id=str(event.trip_id),
            aggregate_type="Trip",
            version=1,
            timestamp=datetime.utcnow().isoformat(),
            produced_by="trip-service",
            payload=event.serialize(),
        )
        await self.producer.send_and_wait(
            self.topic,
            key=str(event.trip_id).encode(),
            value=envelope.SerializeToString(),
        )
```

### 5.4 이벤트 소싱 시퀀스 (일정 생성)

```
Trip Service                          Kafka                    Calendar Service
     │                                  │                            │
     │─ TripCreated ──────────────────▶│                            │
     │                                  │                            │
     │ (Place/AI/Route gRPC 호출)      │                            │
     │                                  │                            │
     │─ ItineraryGenerated ──────────▶│                            │
     │                                  │─ ItineraryGenerated ──────▶│
     │                                  │                            │
     │─ CalendarSyncRequested ───────▶│                            │
     │                                  │─ CalendarSyncRequested ──▶│
     │                                  │                            │
     │                                  │◀─ CalendarSyncCompleted ──│
     │◀─ CalendarSyncCompleted ────────│                            │
     │                                  │                            │
     │─ TripStatusChanged(CONFIRMED) ─▶│                            │
```

---

## 6. 인증/인가 (Keycloak)

### 6.1 아키텍처

```
Client
  │
  │ 1. /auth/login?provider=google
  ▼
Kong Ingress ──── 2. Redirect ────▶ Keycloak
                                      │
                                      │ 3. OAuth (Google/Kakao/Naver)
                                      ▼
                                   OAuth Provider
                                      │
                                      │ 4. Callback + Token
                                      ▼
                                   Keycloak
                                      │
                                      │ 5. JWT (access + refresh)
                                      ▼
Client ◀──────────────────────────── Kong
  │
  │ 6. API 요청 + JWT
  ▼
Kong ── JWT 검증 (Keycloak JWKS) ──▶ gRPC Service
         │
         └─ user_id, roles → gRPC metadata

※ 첫 로그인 시:
Keycloak ── Event Listener SPI ──▶ Kafka: user.events
                                         │
                                         ▼
                                  User Service → 프로필 자동 생성
                                  (email, name, picture, provider 저장)
```

### 6.2 Keycloak 설정

```
Realm: travel-mate
├── Clients:
│   ├── travel-mate-web         # 프론트엔드 (public)
│   └── travel-mate-api         # 백엔드 서비스 (confidential)
├── Identity Providers:
│   ├── google                  # Google OAuth 2.0
│   ├── kakao                   # Kakao OAuth 2.0
│   └── naver                   # Naver OAuth 2.0
├── Roles:
│   ├── user                    # 일반 사용자
│   ├── premium                 # 프리미엄 사용자
│   └── admin                   # 관리자
└── Client Scopes:
    ├── openid
    ├── profile
    ├── email
    └── calendar                # Google Calendar 접근 스코프
```

### 6.3 Kong OIDC 플러그인 설정

```yaml
# kong/plugins/oidc.yaml
apiVersion: configuration.konghq.com/v1
kind: KongPlugin
metadata:
  name: oidc-auth
plugin: openid-connect
config:
  issuer: https://keycloak.travel-mate.io/realms/travel-mate
  client_id: travel-mate-api
  client_secret: ${KEYCLOAK_CLIENT_SECRET}
  redirect_uri: /auth/callback
  scopes:
    - openid
    - profile
    - email
  token_endpoint_auth_method: client_secret_post
  consumer_claim:
    - sub
  upstream_headers_claims:
    - sub:x-user-id
    - realm_access.roles:x-user-roles
    - email:x-user-email
```

### 6.4 gRPC에서 인증 정보 접근

```python
# adapters/inbound/grpc/interceptors.py
class AuthInterceptor(grpc.aio.ServerInterceptor):
    """
    Kong이 JWT 검증 후 gRPC metadata로 전달한 사용자 정보를 추출.
    서비스 내부에서는 JWT 재검증 불필요.
    """

    async def intercept_service(self, continuation, handler_call_details):
        metadata = dict(handler_call_details.invocation_metadata)
        user_id = metadata.get("x-user-id")
        user_roles = metadata.get("x-user-roles", "")

        # Context에 사용자 정보 주입
        context = AuthContext(
            user_id=user_id,
            roles=user_roles.split(",") if user_roles else [],
        )
        # ... context 전파
```

---

## 7. 서비스 상세 설계

### 7.1 Trip Service (오케스트레이터)

**역할:** 여행 일정의 핵심 오케스트레이터. gRPC로 다른 서비스 호출, Kafka로 이벤트 발행.

**도메인 모델:** (이전 문서 Section 4.2와 동일)

**Outbound Port (gRPC 클라이언트):**

```python
# domain/ports/outbound/place_service_port.py
class PlaceServicePort(ABC):
    """Place Service gRPC 클라이언트 포트"""
    async def search_places(self, query: PlaceSearchQuery) -> list[PlaceInfo]: ...
    async def get_place_detail(self, place_id: str) -> PlaceInfo: ...

# adapters/outbound/grpc_clients/place_service_client.py
class PlaceServiceGrpcClient(PlaceServicePort):
    def __init__(self, channel: grpc.aio.Channel):
        self.stub = PlaceServiceStub(channel)

    async def search_places(self, query: PlaceSearchQuery) -> list[PlaceInfo]:
        request = SearchPlacesRequest(
            query=query.keyword,
            category=query.category,
            limit=query.limit,
        )
        response = await self.stub.SearchPlaces(request)
        return [PlaceMapper.to_domain(p) for p in response.places]
```

### 7.2 서비스별 핵심 역할 (요약)

| 모듈 | 유형 | Inbound | Outbound | Kafka |
|------|------|---------|----------|-------|
| **User Service** | API 서버 | gRPC Servicer | PostgreSQL | Producer + Consumer |
| **Trip Service** | API 서버 | gRPC Servicer | User/Place/AI/Route/Calendar gRPC Client, PostgreSQL | Producer + Consumer |
| **Place Service** | API 서버 | gRPC Servicer | Elasticsearch (검색 Read), Redis Cache, Temporal Client (트리거) | Consumer |
| **Place Batch** | 배치 워커 | Temporal Worker | Google Places, Foursquare, OSM Overpass, PostgreSQL (Write) | Producer (place.batch.events → ES 동기화) |
| **AI Service** | API 서버 (Stateless) | gRPC Servicer | OpenAI API, Redis Cache (DB 없음) | Producer |
| **Calendar Service** | API 서버 | gRPC Servicer | Google Calendar API, PostgreSQL | Producer + Consumer |
| **Route Service** | API 서버 (Stateless) | gRPC Servicer | Google Directions API, Redis Cache (DB 없음) | Producer |
| **Notification Service** | API 서버 | gRPC Servicer | PostgreSQL, Temporal Client (트리거) | Consumer |
| **Notification Batch** | 배치 워커 | Temporal Worker | FCM (Firebase Cloud Messaging), PostgreSQL | Producer |

---

## 8. 데이터베이스 스키마 (서비스별)

> **Stateless 서비스**: AI Service, Route Service는 자체 DB가 없다. Redis 캐시만 사용하며 상태를 영속하지 않는다.
>
> **Place Service DB**: Place Batch Worker가 PostgreSQL에 데이터를 적재한다 (CQRS Write). 스키마는 [batch-pipeline.md Section 6](batch-pipeline.md#6-데이터베이스-스키마)에 정의되어 있다. Place Service는 Elasticsearch에서만 읽기를 수행한다 (CQRS Read).

### 8.1 Trip Service DB

```sql
-- trips
CREATE TABLE trips (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         VARCHAR(255) NOT NULL,
    title           VARCHAR(500) NOT NULL,
    country         VARCHAR(100) NOT NULL,
    city            VARCHAR(200),
    concept         VARCHAR(50) NOT NULL,
    start_date      DATE NOT NULL,
    end_date        DATE NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    preferences     JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_trips_user_id ON trips(user_id);
CREATE INDEX idx_trips_status ON trips(status);
CREATE INDEX idx_trips_country ON trips(country);

-- day_plans
CREATE TABLE day_plans (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    trip_id         UUID NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    day_number      INTEGER NOT NULL,
    date            DATE NOT NULL,
    theme           VARCHAR(200),
    total_distance  FLOAT DEFAULT 0,
    total_duration  INTEGER DEFAULT 0,
    created_at      TIMESTAMP DEFAULT NOW()
);

-- activities
CREATE TABLE activities (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    day_plan_id         UUID NOT NULL REFERENCES day_plans(id) ON DELETE CASCADE,
    order_index         INTEGER NOT NULL,
    place_id            VARCHAR(500) NOT NULL,
    place_name          VARCHAR(500) NOT NULL,
    place_address       TEXT,
    latitude            DOUBLE PRECISION,
    longitude           DOUBLE PRECISION,
    category            VARCHAR(50) NOT NULL,
    start_time          TIMESTAMP NOT NULL,
    end_time            TIMESTAMP NOT NULL,
    duration_minutes    INTEGER NOT NULL,
    notes               TEXT,
    travel_to_next      JSONB,
    created_at          TIMESTAMP DEFAULT NOW()
);

-- event_store (이벤트 소싱 로그)
CREATE TABLE event_store (
    id              BIGSERIAL PRIMARY KEY,
    event_id        UUID NOT NULL UNIQUE,
    aggregate_id    UUID NOT NULL,
    aggregate_type  VARCHAR(50) NOT NULL,
    event_type      VARCHAR(100) NOT NULL,
    version         INTEGER NOT NULL,
    payload         JSONB NOT NULL,
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_event_store_aggregate ON event_store(aggregate_id, version);
```

### 8.2 Calendar Service DB

```sql
-- calendar_tokens (Keycloak이 OAuth 관리하므로 Google Calendar 전용 토큰만)
CREATE TABLE calendar_tokens (
    user_id             VARCHAR(255) PRIMARY KEY,
    google_access_token TEXT NOT NULL,       -- 암호화
    google_refresh_token TEXT NOT NULL,      -- 암호화
    expires_at          TIMESTAMP NOT NULL,
    created_at          TIMESTAMP DEFAULT NOW(),
    updated_at          TIMESTAMP DEFAULT NOW()
);

-- calendar_sync_logs
CREATE TABLE calendar_sync_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         VARCHAR(255) NOT NULL,
    trip_id         UUID NOT NULL,
    calendar_id     VARCHAR(500) NOT NULL,
    event_ids       JSONB NOT NULL DEFAULT '[]',
    events_count    INTEGER NOT NULL DEFAULT 0,
    status          VARCHAR(20) NOT NULL,
    error_message   TEXT,
    synced_at       TIMESTAMP DEFAULT NOW()
);
```

### 8.3 User Service DB

```sql
-- user_profiles (Keycloak 이벤트로 자동 생성)
CREATE TABLE user_profiles (
    user_id         VARCHAR(255) PRIMARY KEY,   -- Keycloak sub
    email           VARCHAR(255) NOT NULL UNIQUE,
    name            VARCHAR(200) NOT NULL,
    picture         TEXT,
    provider        VARCHAR(20) NOT NULL,       -- google, kakao, naver
    locale          VARCHAR(10) DEFAULT 'ko',
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW()
);

-- user_preferences (사용자 기본 여행 선호)
CREATE TABLE user_preferences (
    user_id             VARCHAR(255) PRIMARY KEY REFERENCES user_profiles(user_id),
    default_budget      VARCHAR(20) DEFAULT 'medium',
    default_pace        VARCHAR(20) DEFAULT 'moderate',
    preferred_transport JSONB DEFAULT '["public_transit", "walking"]',
    meal_preference     VARCHAR(20) DEFAULT 'local',
    default_start_time  TIME DEFAULT '09:00',
    default_end_time    TIME DEFAULT '22:00',
    updated_at          TIMESTAMP DEFAULT NOW()
);

-- user_favorite_places (장소 즐겨찾기)
CREATE TABLE user_favorite_places (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         VARCHAR(255) NOT NULL REFERENCES user_profiles(user_id),
    place_id        VARCHAR(500) NOT NULL,
    place_name      VARCHAR(500) NOT NULL,
    city_name       VARCHAR(200),
    category        VARCHAR(50),
    added_at        TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, place_id)
);

CREATE INDEX idx_favorites_user ON user_favorite_places(user_id);
```

### 8.4 Notification Service DB

```sql
-- device_tokens (FCM 디바이스 토큰)
CREATE TABLE device_tokens (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         VARCHAR(255) NOT NULL,
    fcm_token       TEXT NOT NULL UNIQUE,
    platform        VARCHAR(20) NOT NULL,       -- ios, android, web
    device_name     VARCHAR(200),
    is_active       BOOLEAN DEFAULT true,
    created_at      TIMESTAMP DEFAULT NOW(),
    last_used_at    TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_device_tokens_user ON device_tokens(user_id);
CREATE INDEX idx_device_tokens_active ON device_tokens(user_id, is_active);

-- notification_preferences (알림 설정)
CREATE TABLE notification_preferences (
    user_id                     VARCHAR(255) PRIMARY KEY,
    trip_reminder_enabled       BOOLEAN DEFAULT true,
    daily_briefing_enabled      BOOLEAN DEFAULT true,
    activity_reminder_enabled   BOOLEAN DEFAULT true,
    activity_reminder_minutes   INTEGER DEFAULT 30,
    ai_completion_enabled       BOOLEAN DEFAULT true,
    favorite_update_enabled     BOOLEAN DEFAULT true,
    quiet_start_time            TIME DEFAULT '23:00',
    quiet_end_time              TIME DEFAULT '07:00',
    updated_at                  TIMESTAMP DEFAULT NOW()
);

-- notification_logs (알림 발송 이력)
CREATE TABLE notification_logs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             VARCHAR(255) NOT NULL,
    type                VARCHAR(50) NOT NULL,       -- trip_reminder, daily_briefing, activity_reminder, ai_completion, favorite_update
    title               VARCHAR(500) NOT NULL,
    body                TEXT NOT NULL,
    data                JSONB DEFAULT '{}',          -- deep link, trip_id 등
    status              VARCHAR(20) NOT NULL,        -- pending, sent, failed, read
    fcm_message_id      VARCHAR(500),
    error_message       TEXT,
    is_read             BOOLEAN DEFAULT false,
    created_at          TIMESTAMP DEFAULT NOW(),
    read_at             TIMESTAMP
);

CREATE INDEX idx_notification_logs_user ON notification_logs(user_id, created_at DESC);
CREATE INDEX idx_notification_logs_unread ON notification_logs(user_id, is_read) WHERE is_read = false;

-- scheduled_notifications (Temporal이 관리하는 예약 알림 메타)
CREATE TABLE scheduled_notifications (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             VARCHAR(255) NOT NULL,
    trip_id             UUID NOT NULL,
    type                VARCHAR(50) NOT NULL,
    scheduled_at        TIMESTAMP NOT NULL,
    temporal_workflow_id VARCHAR(500),               -- Temporal Workflow 추적용
    status              VARCHAR(20) DEFAULT 'scheduled',  -- scheduled, sent, cancelled
    created_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_scheduled_user_trip ON scheduled_notifications(user_id, trip_id);
CREATE INDEX idx_scheduled_status ON scheduled_notifications(status, scheduled_at);
```

### 8.5 Elasticsearch 인덱스 (Place 검색 CQRS)

Place Service의 검색은 PostgreSQL 대신 Elasticsearch를 사용한다 (CQRS Read Model).

```
Write: Place Batch → PostgreSQL (원본)
                        │ place.batch.events (Kafka)
                        ▼
Sync:  Place Batch → Elasticsearch (검색 인덱스)
Read:  Place Service → Elasticsearch (검색/필터)
                     → Redis (캐시, TTL)
```

#### 인덱스: `place-index`

```json
{
  "mappings": {
    "properties": {
      "place_id":       { "type": "keyword" },
      "name":           { "type": "text", "analyzer": "multilingual",
                          "fields": { "keyword": { "type": "keyword" } } },
      "address":        { "type": "text", "analyzer": "multilingual" },
      "location":       { "type": "geo_point" },
      "city":           { "type": "keyword" },
      "country":        { "type": "keyword" },
      "category":       { "type": "keyword" },
      "tags":           { "type": "keyword" },
      "rating":         { "type": "float" },
      "price_level":    { "type": "integer" },
      "review_count":   { "type": "integer" },
      "photos":         { "type": "keyword", "index": false },
      "reviews_summary": { "type": "text", "analyzer": "multilingual" },
      "source":         { "type": "keyword" },
      "score":          { "type": "float" },
      "updated_at":     { "type": "date" }
    }
  },
  "settings": {
    "number_of_shards": 3,
    "number_of_replicas": 1,
    "analysis": {
      "analyzer": {
        "multilingual": {
          "type": "custom",
          "tokenizer": "nori_tokenizer",
          "filter": ["lowercase", "nori_readingform"]
        }
      }
    }
  }
}
```

#### 검색 쿼리 예시

| 기능 | ES 쿼리 | 설명 |
|------|---------|------|
| 키워드 검색 | `multi_match` (name, address, reviews_summary) | 다국어 형태소 분석 |
| 주변 검색 | `geo_distance` | 반경 기반 좌표 검색 |
| 카테고리 필터 | `term` / `terms` | 정확한 카테고리 매칭 |
| 복합 필터 | `bool` (must + filter) | 키워드 + 카테고리 + 평점 + 가격대 |
| 자동완성 | `match_phrase_prefix` 또는 `completion suggester` | 입력 중 실시간 추천 |
| 랭킹 | `function_score` (rating, review_count, distance decay) | 평점/거리 가중치 |

### 8.6 Place/Route/AI Service Cache (Redis)

```
# Place Service (ES 결과 캐싱)
place:detail:{place_id}            → Place JSON (TTL: 24h)
place:search:{query_hash}          → SearchResult JSON (TTL: 1h)
place:nearby:{lat}:{lng}:{radius}  → list[Place] JSON (TTL: 1h)

# Route Service
route:{origin_hash}:{dest_hash}:{mode}  → Route JSON (TTL: 1h)
matrix:{hash}                             → Matrix JSON (TTL: 30m)

# AI Service
ai:itinerary:{request_hash}       → ItineraryResponse JSON (TTL: 12h)
```

**캐시 무효화 전략:**

| 전략 | 적용 대상 | 설명 |
|------|----------|------|
| **TTL 만료** | 모든 캐시 | 기본 전략. TTL 도달 시 자동 삭제, 다음 요청 시 Cache Miss → 재조회 |
| **이벤트 기반 무효화** | place:detail, place:search | Place Batch가 ES 인덱스 갱신 후 `place.batch.events` 발행 → Place Service가 관련 캐시 키 삭제 |
| **Write-through 삭제** | trip 관련 캐시 | Trip 수정/삭제 시 Trip Service가 해당 캐시 키 즉시 삭제 |

**Stampede(Thundering Herd) 방지:**
```python
# 캐시 조회 시 분산 락으로 중복 갱신 방지
async def get_or_set(key: str, fetch_fn, ttl: int) -> Any:
    value = await redis.get(key)
    if value:
        return deserialize(value)

    # Redlock으로 단일 갱신 보장
    lock_key = f"lock:{key}"
    async with redis.lock(lock_key, timeout=10):
        # 락 획득 후 재확인 (다른 프로세스가 이미 갱신했을 수 있음)
        value = await redis.get(key)
        if value:
            return deserialize(value)

        result = await fetch_fn()
        await redis.setex(key, ttl, serialize(result))
        return result
```

**Place Batch 인덱싱 후 캐시 무효화 흐름:**
```
Place Batch → ES 인덱스 갱신 → Kafka (place.batch.events) 발행
                                         │
                                         ▼
                               Place Service (Consumer)
                               → 해당 city의 search 캐시 삭제
                               → 변경된 place의 detail 캐시 삭제
```

---

## 9. Kubernetes (EKS) 배포 구성

### 9.1 Namespace 구조

```
travel-mate-prod/       # 프로덕션 (Istio sidecar injection 활성화)
travel-mate-staging/    # 스테이징 (Istio sidecar injection 활성화)
travel-mate-dev/        # 개발
istio-system/           # Istio Control Plane
kong/                   # Kong Ingress
keycloak/               # Keycloak
kafka/                  # Kafka (Strimzi Operator)
temporal/               # Temporal Server
elasticsearch/          # Elasticsearch (장소 검색 인덱스)
monitoring/             # Prometheus + Grafana + Kiali (Istio 대시보드)
```

### 9.2 서비스별 K8s 리소스

```yaml
# k8s/trip-service/deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: trip-service
  namespace: travel-mate-prod
spec:
  replicas: 2
  selector:
    matchLabels:
      app: trip-service
  template:
    metadata:
      labels:
        app: trip-service
    spec:
      containers:
        - name: trip-service
          image: travel-mate/trip-service:latest
          ports:
            - name: grpc
              containerPort: 50051
            - name: http
              containerPort: 8001
          env:
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef:
                  name: trip-service-secrets
                  key: database-url
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: kafka-cluster-kafka-bootstrap.kafka:9092
          livenessProbe:
            httpGet:
              path: /health
              port: 8001
            periodSeconds: 10
          readinessProbe:
            grpc:
              port: 50051
            periodSeconds: 5
          resources:
            requests:
              cpu: 250m
              memory: 512Mi
            limits:
              cpu: 1000m
              memory: 1Gi
---
apiVersion: v1
kind: Service
metadata:
  name: trip-service
  namespace: travel-mate-prod
spec:
  selector:
    app: trip-service
  ports:
    - name: grpc
      port: 50051
      targetPort: 50051
    - name: http
      port: 8001
      targetPort: 8001
```

### 9.3 Kong Ingress 라우팅

```yaml
# k8s/kong/ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: travel-mate-api
  namespace: travel-mate-prod
  annotations:
    konghq.com/plugins: oidc-auth,rate-limiting,cors
    konghq.com/protocols: https
spec:
  ingressClassName: kong
  tls:
    - hosts:
        - api.travel-mate.io
      secretName: travel-mate-tls
  rules:
    - host: api.travel-mate.io
      http:
        paths:
          - path: /api/v1/trips
            pathType: Prefix
            backend:
              service:
                name: trip-service
                port:
                  number: 50051
          - path: /api/v1/places
            pathType: Prefix
            backend:
              service:
                name: place-service
                port:
                  number: 50052
          - path: /api/v1/calendar
            pathType: Prefix
            backend:
              service:
                name: calendar-service
                port:
                  number: 50054
          - path: /api/v1/routes
            pathType: Prefix
            backend:
              service:
                name: route-service
                port:
                  number: 50055
          - path: /api/v1/notifications
            pathType: Prefix
            backend:
              service:
                name: notification-service
                port:
                  number: 50056
          - path: /api/v1/users/me
            pathType: Prefix
            backend:
              service:
                name: user-service
                port:
                  number: 50050
```

### 9.4 Kafka on K8s (Strimzi)

```yaml
# k8s/kafka/kafka-cluster.yaml
apiVersion: kafka.strimzi.io/v1beta2
kind: Kafka
metadata:
  name: kafka-cluster
  namespace: kafka
spec:
  kafka:
    version: 3.8.0
    replicas: 3
    listeners:
      - name: plain
        port: 9092
        type: internal
        tls: false
    storage:
      type: persistent-claim
      size: 50Gi
    config:
      offsets.topic.replication.factor: 3
      transaction.state.log.replication.factor: 3
      default.replication.factor: 3
      min.insync.replicas: 2
      log.retention.hours: 720    # 30일
  zookeeper:
    replicas: 3
    storage:
      type: persistent-claim
      size: 10Gi
```

### 9.5 Istio Service Mesh

#### Sidecar Injection 활성화

```yaml
# k8s/base/namespace.yaml
apiVersion: v1
kind: Namespace
metadata:
  name: travel-mate-prod
  labels:
    istio-injection: enabled    # 모든 Pod에 Envoy sidecar 자동 주입
```

#### gRPC Circuit Breaker (DestinationRule)

```yaml
# k8s/istio/destination-rules.yaml

# ─── 서비스 간 gRPC 통신 Circuit Breaker ───
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: user-service-circuit-breaker
  namespace: travel-mate-prod
spec:
  host: user-service.travel-mate-prod.svc.cluster.local
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 100
      http:
        h2UpgradePolicy: UPGRADE
        maxRetries: 3
    outlierDetection:
      consecutive5xxErrors: 5
      interval: 10s
      baseEjectionTime: 30s
      maxEjectionPercent: 50
---
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: place-service-circuit-breaker
  namespace: travel-mate-prod
spec:
  host: place-service.travel-mate-prod.svc.cluster.local
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 100         # 최대 동시 연결
      http:
        h2UpgradePolicy: UPGRADE   # gRPC는 HTTP/2
        maxRequestsPerConnection: 1000
        maxRetries: 3               # 재시도 횟수
    outlierDetection:               # Circuit Breaker 핵심 설정
      consecutive5xxErrors: 5       # 5xx 5회 연속 → OPEN
      interval: 10s                 # 감지 주기
      baseEjectionTime: 30s         # Circuit OPEN 유지 시간
      maxEjectionPercent: 50        # 최대 50% Pod를 제외
      splitExternalLocalOriginErrors: true
---
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: ai-service-circuit-breaker
  namespace: travel-mate-prod
spec:
  host: ai-service.travel-mate-prod.svc.cluster.local
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 50          # AI 서비스는 느릴 수 있으므로 보수적
      http:
        h2UpgradePolicy: UPGRADE
        maxRetries: 2
    outlierDetection:
      consecutive5xxErrors: 3       # 3회 실패 → OPEN (GPT 호출 실패에 민감)
      interval: 15s
      baseEjectionTime: 60s         # 1분간 차단 (외부 API 회복 대기)
      maxEjectionPercent: 50
---
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: route-service-circuit-breaker
  namespace: travel-mate-prod
spec:
  host: route-service.travel-mate-prod.svc.cluster.local
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 100
      http:
        h2UpgradePolicy: UPGRADE
        maxRetries: 3
    outlierDetection:
      consecutive5xxErrors: 5
      interval: 10s
      baseEjectionTime: 30s
      maxEjectionPercent: 50
---
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: calendar-service-circuit-breaker
  namespace: travel-mate-prod
spec:
  host: calendar-service.travel-mate-prod.svc.cluster.local
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 50
      http:
        h2UpgradePolicy: UPGRADE
        maxRetries: 2
    outlierDetection:
      consecutive5xxErrors: 5
      interval: 10s
      baseEjectionTime: 30s
      maxEjectionPercent: 50
---
apiVersion: networking.istio.io/v1
kind: DestinationRule
metadata:
  name: notification-service-circuit-breaker
  namespace: travel-mate-prod
spec:
  host: notification-service.travel-mate-prod.svc.cluster.local
  trafficPolicy:
    connectionPool:
      tcp:
        maxConnections: 50
      http:
        h2UpgradePolicy: UPGRADE
        maxRetries: 2
    outlierDetection:
      consecutive5xxErrors: 5
      interval: 10s
      baseEjectionTime: 30s
      maxEjectionPercent: 50
```

#### gRPC Retry Policy (VirtualService)

```yaml
# k8s/istio/virtual-services.yaml
apiVersion: networking.istio.io/v1
kind: VirtualService
metadata:
  name: place-service-retry
  namespace: travel-mate-prod
spec:
  hosts:
    - place-service.travel-mate-prod.svc.cluster.local
  http:
    - retries:
        attempts: 3
        perTryTimeout: 5s
        retryOn: unavailable,resource-exhausted,deadline-exceeded
      timeout: 15s
---
apiVersion: networking.istio.io/v1
kind: VirtualService
metadata:
  name: ai-service-retry
  namespace: travel-mate-prod
spec:
  hosts:
    - ai-service.travel-mate-prod.svc.cluster.local
  http:
    - retries:
        attempts: 2
        perTryTimeout: 30s          # AI 생성은 오래 걸릴 수 있음
        retryOn: unavailable,resource-exhausted
      timeout: 90s
```

#### mTLS (서비스 간 암호화 통신)

```yaml
# k8s/istio/peer-authentication.yaml
apiVersion: security.istio.io/v1
kind: PeerAuthentication
metadata:
  name: default
  namespace: travel-mate-prod
spec:
  mtls:
    mode: STRICT                    # 모든 서비스 간 mTLS 강제
```

#### Istio 모니터링

```
Kiali   → 서비스 메시 토폴로지, 트래픽 플로우 시각화
Jaeger  → 분산 트레이싱 (gRPC 호출 체인 추적)
Grafana → Istio 메트릭 대시보드 (Circuit Breaker 상태, 지연시간)
```

---

## 10. 멀티 모듈 모노레포 디렉토리 구조

```
travel-mate/
│
├── proto/                                # ─── Proto 정의 (Buf 관리) ───
│   ├── buf.yaml
│   ├── buf.gen.yaml
│   └── travel_mate/
│       ├── common/v1/
│       ├── trip/v1/
│       ├── place/v1/
│       ├── ai/v1/
│       ├── calendar/v1/
│       ├── route/v1/
│       ├── notification/v1/
│       └── event/v1/
│
├── libs/                                 # ─── 공유 라이브러리 (멀티 모듈) ───
│   │
│   ├── tm-proto/                         # [LIB] Proto 생성 코드
│   │   ├── pyproject.toml
│   │   └── src/tm_proto/
│   │       ├── __init__.py
│   │       └── gen/                      # buf generate 결과 (자동 생성)
│   │           ├── travel_mate/
│   │           │   ├── common/v1/
│   │           │   ├── trip/v1/
│   │           │   ├── place/v1/
│   │           │   ├── ai/v1/
│   │           │   ├── calendar/v1/
│   │           │   ├── route/v1/
│   │           │   ├── notification/v1/
│   │           │   └── event/v1/
│   │           └── __init__.py
│   │
│   ├── tm-common/                        # [LIB] 공통 인프라 유틸리티
│   │   ├── pyproject.toml                # deps: tm-proto
│   │   └── src/tm_common/
│   │       ├── __init__.py
│   │       ├── grpc/
│   │       │   ├── interceptors.py       # Auth/Logging gRPC 인터셉터
│   │       │   └── utils.py
│   │       ├── kafka/
│   │       │   ├── producer.py           # AIOKafkaProducer 래퍼
│   │       │   ├── consumer.py           # AIOKafkaConsumer 래퍼
│   │       │   └── event_envelope.py     # EventEnvelope 직렬화
│   │       ├── database/
│   │       │   ├── session.py            # AsyncSession 팩토리
│   │       │   ├── base_repository.py    # 베이스 Repository 패턴
│   │       │   └── base_entity.py        # SQLAlchemy 베이스 엔티티
│   │       ├── cache/
│   │       │   └── redis_client.py
│   │       ├── config.py                 # 공통 Settings 베이스
│   │       └── exceptions.py             # 공통 예외
│   │
│   ├── user-domain/                      # [DOMAIN] User 도메인 코어
│   │   ├── pyproject.toml                # deps: 없음 (순수 Python)
│   │   └── src/user_domain/
│   │       ├── __init__.py
│   │       ├── models/
│   │       │   ├── user_profile.py
│   │       │   ├── user_preferences.py
│   │       │   └── favorite_place.py
│   │       ├── ports/
│   │       │   ├── inbound/
│   │       │   │   └── user_use_case.py
│   │       │   └── outbound/
│   │       │       ├── user_repository_port.py
│   │       │       └── event_publisher_port.py
│   │       ├── services/
│   │       │   └── user_service.py
│   │       ├── events/
│   │       │   └── user_events.py
│   │       └── exceptions.py
│   │
│   ├── trip-domain/                      # [DOMAIN] Trip 도메인 코어
│   │   ├── pyproject.toml                # deps: 없음 (순수 Python)
│   │   └── src/trip_domain/
│   │       ├── __init__.py
│   │       ├── models/
│   │       │   ├── trip.py
│   │       │   ├── day_plan.py
│   │       │   └── activity.py
│   │       ├── ports/
│   │       │   ├── inbound/
│   │       │   │   └── trip_use_case.py
│   │       │   └── outbound/
│   │       │       ├── trip_repository_port.py
│   │       │       ├── place_service_port.py
│   │       │       ├── ai_service_port.py
│   │       │       ├── route_service_port.py
│   │       │       └── event_publisher_port.py
│   │       ├── services/
│   │       │   └── trip_orchestrator.py
│   │       ├── events/
│   │       │   └── trip_events.py
│   │       └── exceptions.py
│   │
│   ├── place-domain/                     # [DOMAIN] Place 도메인 코어
│   │   ├── pyproject.toml                # deps: 없음
│   │   └── src/place_domain/
│   │       ├── __init__.py
│   │       ├── models/
│   │       │   ├── place.py
│   │       │   ├── city.py
│   │       │   ├── review.py
│   │       │   └── batch_job.py
│   │       ├── ports/
│   │       │   ├── inbound/
│   │       │   │   ├── place_search_use_case.py
│   │       │   │   └── batch_use_case.py
│   │       │   └── outbound/
│   │       │       ├── place_repository_port.py
│   │       │       ├── city_repository_port.py
│   │       │       ├── osm_port.py
│   │       │       ├── google_places_port.py
│   │       │       ├── foursquare_port.py
│   │       │       ├── place_search_port.py   # 검색 엔진 포트 (ES 어댑터)
│   │       │       └── place_cache_port.py
│   │       ├── services/
│   │       │   ├── place_merger.py
│   │       │   ├── place_deduplicator.py
│   │       │   └── place_scorer.py
│   │       ├── events/
│   │       │   └── place_events.py
│   │       └── exceptions.py
│   │
│   ├── ai-domain/                        # [DOMAIN] AI 도메인 코어
│   │   ├── pyproject.toml
│   │   └── src/ai_domain/
│   │       └── ...                       # (동일 패턴)
│   │
│   ├── calendar-domain/                  # [DOMAIN] Calendar 도메인 코어
│   │   ├── pyproject.toml
│   │   └── src/calendar_domain/
│   │       └── ...
│   │
│   ├── route-domain/                     # [DOMAIN] Route 도메인 코어
│   │   ├── pyproject.toml
│   │   └── src/route_domain/
│   │       └── ...
│   │
│   └── notification-domain/              # [DOMAIN] Notification 도메인 코어
│       ├── pyproject.toml                # deps: 없음 (순수 Python)
│       └── src/notification_domain/
│           ├── __init__.py
│           ├── models/
│           │   ├── device_token.py
│           │   ├── notification.py
│           │   ├── notification_preferences.py
│           │   └── scheduled_notification.py
│           ├── ports/
│           │   ├── inbound/
│           │   │   ├── device_token_use_case.py
│           │   │   ├── notification_use_case.py
│           │   │   └── notification_preferences_use_case.py
│           │   └── outbound/
│           │       ├── device_token_repository_port.py
│           │       ├── notification_repository_port.py
│           │       ├── notification_preferences_repository_port.py
│           │       ├── fcm_port.py
│           │       └── event_publisher_port.py
│           ├── services/
│           │   └── notification_scheduler.py
│           ├── events/
│           │   └── notification_events.py
│           └── exceptions.py
│
├── services/                             # ─── API 서버 (각 서비스별) ───
│   │
│   ├── user-service/                     # [SERVER] User API
│   │   ├── pyproject.toml                # deps: user-domain, tm-common, tm-proto
│   │   ├── Dockerfile
│   │   ├── main.py
│   │   ├── src/user_service/
│   │   │   ├── application/
│   │   │   │   ├── use_cases/
│   │   │   │   │   ├── register_user.py        # Keycloak 이벤트 → 프로필 생성
│   │   │   │   │   ├── manage_preferences.py
│   │   │   │   │   └── manage_favorites.py
│   │   │   │   ├── dto/
│   │   │   │   └── event_handlers/
│   │   │   │       └── keycloak_event_handler.py
│   │   │   ├── adapters/
│   │   │   │   ├── inbound/grpc/
│   │   │   │   └── outbound/
│   │   │   │       ├── persistence/
│   │   │   │       └── kafka/
│   │   │   └── infrastructure/
│   │   ├── alembic/
│   │   └── tests/
│   │
│   ├── trip-service/                     # [SERVER] Trip API
│   │   ├── pyproject.toml                # deps: trip-domain, tm-common, tm-proto
│   │   ├── Dockerfile
│   │   ├── main.py
│   │   ├── src/trip_service/
│   │   │   ├── application/
│   │   │   │   ├── use_cases/
│   │   │   │   ├── dto/
│   │   │   │   └── event_handlers/
│   │   │   ├── adapters/
│   │   │   │   ├── inbound/
│   │   │   │   │   ├── grpc/
│   │   │   │   │   └── rest/
│   │   │   │   └── outbound/
│   │   │   │       ├── persistence/
│   │   │   │       ├── grpc_clients/
│   │   │   │       └── kafka/
│   │   │   └── infrastructure/
│   │   │       ├── config.py
│   │   │       ├── database.py
│   │   │       └── container.py
│   │   ├── alembic/
│   │   └── tests/
│   │
│   ├── place-service/                    # [SERVER] Place API (CQRS Read)
│   │   ├── pyproject.toml                # deps: place-domain, tm-common, tm-proto, elasticsearch
│   │   ├── Dockerfile
│   │   ├── main.py
│   │   ├── src/place_service/
│   │   │   ├── application/
│   │   │   │   ├── use_cases/
│   │   │   │   │   ├── search_places.py        # ES에서 검색
│   │   │   │   │   └── trigger_collection.py   # Temporal Workflow 트리거만
│   │   │   │   └── dto/
│   │   │   ├── adapters/
│   │   │   │   ├── inbound/grpc/
│   │   │   │   └── outbound/
│   │   │   │       ├── elasticsearch/           # ES 검색 어댑터 (place_search_port 구현)
│   │   │   │       │   ├── place_search_adapter.py
│   │   │   │       │   └── index_mappings.py    # ES 인덱스 매핑 정의
│   │   │   │       ├── cache/
│   │   │   │       ├── kafka/
│   │   │   │       └── temporal_trigger/        # Temporal Client (트리거 전용)
│   │   │   └── infrastructure/
│   │   └── tests/
│   │
│   ├── ai-service/                       # [SERVER] AI API
│   │   ├── pyproject.toml                # deps: ai-domain, tm-common, tm-proto
│   │   └── ...                           # (동일 패턴)
│   │
│   ├── calendar-service/                 # [SERVER] Calendar API
│   │   ├── pyproject.toml                # deps: calendar-domain, tm-common, tm-proto
│   │   └── ...
│   │
│   ├── route-service/                    # [SERVER] Route API
│   │   ├── pyproject.toml                # deps: route-domain, tm-common, tm-proto
│   │   └── ...
│   │
│   └── notification-service/             # [SERVER] Notification API
│       ├── pyproject.toml                # deps: notification-domain, tm-common, tm-proto
│       ├── Dockerfile
│       ├── main.py
│       ├── src/notification_service/
│       │   ├── application/
│       │   │   ├── use_cases/
│       │   │   │   ├── manage_device_tokens.py
│       │   │   │   ├── manage_preferences.py
│       │   │   │   ├── list_notifications.py
│       │   │   │   └── schedule_trip_notifications.py  # Temporal Client로 Workflow 트리거
│       │   │   ├── dto/
│       │   │   └── event_handlers/
│       │   │       ├── trip_event_handler.py            # trip.events → 알림 스케줄링
│       │   │       └── ai_event_handler.py              # ai.events → 완료 알림
│       │   ├── adapters/
│       │   │   ├── inbound/grpc/
│       │   │   └── outbound/
│       │   │       ├── persistence/
│       │   │       ├── kafka/
│       │   │       └── temporal_trigger/                # Temporal Client (스케줄 트리거)
│       │   └── infrastructure/
│       ├── alembic/
│       └── tests/
│
├── batch/                                # ─── 배치 워커 (별도 배포 단위) ───
│   │
│   ├── place-batch/                      # [BATCH] Place 데이터 수집 (CQRS Write)
│   │   ├── pyproject.toml                # deps: place-domain, tm-common, tm-proto, temporalio, elasticsearch
│   │   ├── Dockerfile
│   │   ├── worker.py                     # Temporal Worker 엔트리포인트
│   │   ├── src/place_batch/
│   │   │   ├── workflows/                # Temporal Workflow 정의
│   │   │   │   ├── daily_sync.py
│   │   │   │   ├── city_collection.py
│   │   │   │   ├── on_demand.py
│   │   │   │   └── weekly_full_sync.py
│   │   │   ├── activities/               # Temporal Activity 정의
│   │   │   │   ├── osm_collector.py
│   │   │   │   ├── google_enricher.py
│   │   │   │   ├── foursquare_enricher.py
│   │   │   │   ├── merger.py
│   │   │   │   ├── es_indexer.py         # ES 인덱싱 Activity
│   │   │   │   └── event_publisher.py
│   │   │   ├── adapters/                 # 배치 전용 어댑터
│   │   │   │   ├── external/
│   │   │   │   │   ├── osm_client.py
│   │   │   │   │   ├── google_places_client.py
│   │   │   │   │   └── foursquare_client.py
│   │   │   │   ├── persistence/          # PostgreSQL (원본 저장)
│   │   │   │   │   ├── repository.py
│   │   │   │   │   └── orm_models.py
│   │   │   │   ├── elasticsearch/        # ES 인덱싱 어댑터
│   │   │   │   │   ├── es_client.py
│   │   │   │   │   └── index_mappings.py
│   │   │   │   └── kafka/
│   │   │   │       └── producer.py
│   │   │   ├── infrastructure/
│   │   │   │   ├── config.py
│   │   │   │   ├── database.py
│   │   │   │   └── container.py
│   │   │   └── schedules.py
│   │   └── tests/
│   │
│   └── notification-batch/               # [BATCH] 알림 스케줄링/발송
│       ├── pyproject.toml                # deps: notification-domain, tm-common, tm-proto, temporalio
│       ├── Dockerfile
│       ├── worker.py                     # Temporal Worker 엔트리포인트
│       ├── src/notification_batch/
│       │   ├── workflows/                # Temporal Workflow 정의
│       │   │   ├── trip_reminder.py      # TripReminderWorkflow (D-1 알림)
│       │   │   ├── daily_briefing.py     # DailyBriefingWorkflow (당일 일정)
│       │   │   ├── activity_reminder.py  # ActivityReminderWorkflow (활동 시작 전)
│       │   │   └── event_notification.py # EventNotificationWorkflow (즉시 알림)
│       │   ├── activities/               # Temporal Activity 정의
│       │   │   ├── fcm_sender.py         # FCM 푸시 발송
│       │   │   ├── notification_composer.py  # 알림 메시지 구성
│       │   │   ├── preference_checker.py     # 사용자 알림 설정 확인
│       │   │   └── notification_logger.py    # 발송 이력 저장
│       │   ├── adapters/                 # 배치 전용 어댑터
│       │   │   ├── external/
│       │   │   │   └── fcm_client.py     # Firebase Cloud Messaging 클라이언트
│       │   │   ├── persistence/
│       │   │   │   ├── repository.py
│       │   │   │   └── orm_models.py
│       │   │   └── kafka/
│       │   │       └── producer.py
│       │   ├── infrastructure/
│       │   │   ├── config.py             # FCM 설정, Temporal 설정
│       │   │   ├── database.py
│       │   │   └── container.py
│       │   └── schedules.py              # Temporal Schedule 등록
│       └── tests/
│
├── k8s/                                  # ─── Kubernetes 매니페스트 ───
│   ├── base/                             # Kustomize base
│   ├── overlays/
│   │   ├── dev/
│   │   ├── staging/
│   │   └── prod/
│   ├── kong/
│   ├── keycloak/
│   ├── kafka/
│   ├── temporal/                         # Temporal Server 배포
│   ├── elasticsearch/                    # ES 클러스터 (ECK Operator)
│   ├── istio/                            # Istio DestinationRule, VirtualService, PeerAuth
│   └── monitoring/
│
├── docker-compose.yml                    # 로컬 개발: 전체 서비스
├── docker-compose.temporal.yml           # 로컬 개발: Temporal Server + UI
├── .env.example
├── pyproject.toml                        # 루트 프로젝트 (workspace 설정)
├── Makefile                              # 빌드/테스트 명령
├── CLAUDE.md
├── README.md
└── docs/
    ├── architecture.md                   # 이 문서
    ├── tech-stack.md
    ├── api-specification.md
    └── batch-pipeline.md
```

### 10.1 루트 pyproject.toml (Workspace)

```toml
[project]
name = "travel-mate"
version = "0.1.0"
requires-python = ">=3.14"

[tool.hatch.envs.default]
# 개발 환경: 모든 모듈을 editable 설치
dependencies = [
    # 공유 라이브러리
    "tm-proto @ {root:uri}/libs/tm-proto",
    "tm-common @ {root:uri}/libs/tm-common",
    "trip-domain @ {root:uri}/libs/trip-domain",
    "place-domain @ {root:uri}/libs/place-domain",
    "ai-domain @ {root:uri}/libs/ai-domain",
    "calendar-domain @ {root:uri}/libs/calendar-domain",
    "route-domain @ {root:uri}/libs/route-domain",
    "notification-domain @ {root:uri}/libs/notification-domain",
    # 개발 도구
    "pytest", "pytest-asyncio", "pytest-cov",
    "ruff", "black", "mypy",
]

[tool.ruff]
src = ["libs/*/src", "services/*/src", "batch/*/src"]

[tool.mypy]
mypy_path = "libs/tm-proto/src:libs/tm-common/src:libs/trip-domain/src:libs/place-domain/src"

[tool.pytest.ini_options]
testpaths = ["libs", "services", "batch"]
```

### 10.2 Makefile (멀티 모듈 빌드)

```makefile
# ─── Proto ───
proto-gen:
	cd proto && buf generate
	cp -r proto/gen/python/* libs/tm-proto/src/tm_proto/gen/

proto-lint:
	cd proto && buf lint

# ─── 공유 라이브러리 설치 (개발용) ───
install-libs:
	pip install -e libs/tm-proto
	pip install -e libs/tm-common
	pip install -e libs/trip-domain
	pip install -e libs/place-domain
	pip install -e libs/ai-domain
	pip install -e libs/calendar-domain
	pip install -e libs/route-domain
	pip install -e libs/notification-domain

# ─── 서비스별 실행 ───
run-trip:
	cd services/trip-service && python main.py

run-place:
	cd services/place-service && python main.py

run-place-batch:
	cd batch/place-batch && python worker.py

run-notification:
	cd services/notification-service && python main.py

run-notification-batch:
	cd batch/notification-batch && python worker.py

# ─── 테스트 ───
test-all:
	pytest libs/ services/ batch/ -v

test-domain:
	pytest libs/ -v

test-service-%:
	pytest services/$*-service/tests/ -v

test-batch-%:
	pytest batch/$*-batch/tests/ -v

# ─── Docker ───
docker-build-service-%:
	docker build -t travel-mate/$*-service:latest -f services/$*-service/Dockerfile .

docker-build-batch-%:
	docker build -t travel-mate/$*-batch:latest -f batch/$*-batch/Dockerfile .

docker-up:
	docker-compose -f docker-compose.yml -f docker-compose.temporal.yml up -d

# ─── 코드 품질 ───
lint:
	ruff check libs/ services/ batch/

format:
	black libs/ services/ batch/

typecheck:
	mypy libs/ services/ batch/
```

---

## 11. 보안 고려사항

1. **인증/인가**: Keycloak OIDC. Kong에서 JWT 검증. 서비스 내부 재검증 불필요.
2. **OAuth 토큰 관리**: Google Calendar용 OAuth 토큰은 Calendar Service DB에 AES-256 암호화 저장.
3. **API 키 보호**: 외부 API 키는 K8s Secret으로 관리. 서비스 내부에서만 접근.
4. **내부 통신**: Istio mTLS (STRICT 모드)로 서비스 간 암호화 통신 + NetworkPolicy로 접근 제어.
5. **Rate Limiting**: Kong 플러그인으로 사용자별/IP별 요청 제한.
6. **HTTPS**: Kong Ingress에서 TLS 종단. 내부는 평문 gRPC (NetworkPolicy로 보호).
7. **CORS**: Kong CORS 플러그인으로 허용 도메인 제한.
8. **Secret 관리**: AWS Secrets Manager + External Secrets Operator.

---

## 12. 구현 우선순위

| Phase | 범위 | 설명 |
|-------|------|------|
| **Phase 0** | 멀티 모듈 기반 | 모노레포 구조 셋업, Proto 정의, Docker Compose, libs/ 공유 라이브러리 |
| **Phase 1** | Place Domain + API | place-domain, Place Service(API), gRPC 서비스 구현 |
| **Phase 2** | Place Batch | place-batch, Temporal Worker, OSM/Google/FSQ 연동 |
| **Phase 3** | Trip + AI + Route | Trip 오케스트레이션, AI 일정 생성, 경로 최적화, Kafka 이벤트 |
| **Phase 4** | Calendar + Auth | Google Calendar 연동, Kong + Keycloak 통합 |
| **Phase 5** | Notification | notification-domain, Notification Service, Notification Batch Worker (FCM + Temporal) |
| **Phase 6** | K8s 배포 | EKS 클러스터, Helm/Kustomize, Istio, CI/CD 파이프라인 |
| **Phase 7** | 모니터링 + 최적화 | Prometheus/Grafana, Kiali, 부하 테스트, 성능 최적화 |

---

## 13. 에러 처리 패턴

### 13.1 도메인 예외 → gRPC 상태 코드 매핑

```python
# tm-common/src/tm_common/grpc/error_handler.py

DOMAIN_TO_GRPC_STATUS = {
    # 도메인 예외               → gRPC 상태 코드
    "EntityNotFoundError":      grpc.StatusCode.NOT_FOUND,
    "ValidationError":          grpc.StatusCode.INVALID_ARGUMENT,
    "PermissionDeniedError":    grpc.StatusCode.PERMISSION_DENIED,
    "ConflictError":            grpc.StatusCode.ALREADY_EXISTS,
    "InvalidStateError":        grpc.StatusCode.FAILED_PRECONDITION,
    "ExternalServiceError":     grpc.StatusCode.UNAVAILABLE,
    "RateLimitExceededError":   grpc.StatusCode.RESOURCE_EXHAUSTED,
}
```

### 13.2 gRPC 상태 코드 → REST HTTP 상태 코드 매핑 (Kong Gateway)

| gRPC 상태 코드 | HTTP Status | REST 에러 코드 패턴 |
|---------------|-------------|-------------------|
| NOT_FOUND | 404 | `*_NOT_FOUND` |
| INVALID_ARGUMENT | 400 | `INVALID_*` |
| PERMISSION_DENIED | 403 | `FORBIDDEN_*` |
| ALREADY_EXISTS | 409 | `CONFLICT_*` |
| FAILED_PRECONDITION | 400 | `INVALID_*_STATUS` |
| UNAVAILABLE | 502 | `EXTERNAL_*` |
| RESOURCE_EXHAUSTED | 429 | `RATE_LIMIT_*` |
| INTERNAL | 500 | `INTERNAL_*` |

### 13.3 Kafka Dead Letter Queue (DLQ)

```
[Consumer] → 처리 실패 (3회 재시도)
    │
    ▼
[원본 토픽].dlq 에 메시지 전송
  (예: trip.events.dlq)
    │
    ▼
[모니터링 알림] → Grafana Alert → Slack
    │
    ▼
[수동 재처리] → 관리자가 DLQ 메시지 확인 후 원본 토픽으로 재발행
```

**DLQ 정책:**
| 설정 | 값 | 설명 |
|------|-----|------|
| 최대 재시도 | 3회 | Exponential backoff (1s, 5s, 30s) |
| DLQ 보존기간 | 90일 | 수동 재처리 대기 |
| DLQ 파티션 | 1 | 순서 보존 |

### 13.4 외부 API Circuit Breaker

```python
# tenacity + pybreaker 조합
import pybreaker
from tenacity import retry, stop_after_attempt, wait_exponential

# Circuit Breaker: 5회 연속 실패 시 30초간 차단
google_breaker = pybreaker.CircuitBreaker(
    fail_max=5,
    reset_timeout=30,
    name="google_places"
)

openai_breaker = pybreaker.CircuitBreaker(
    fail_max=3,
    reset_timeout=60,
    name="openai"
)

# 외부 API 호출 패턴
@google_breaker
@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
async def call_google_places(request):
    ...
```

**외부 API별 Circuit Breaker 설정:**
| 외부 API | fail_max | reset_timeout | 재시도 | Fallback |
|----------|----------|---------------|--------|----------|
| Google Places | 5 | 30s | 3회 | 캐시된 데이터 반환 |
| Google Directions | 5 | 30s | 3회 | 직선 거리 추정 |
| OpenAI | 3 | 60s | 2회 | 에러 반환 (대체 불가) |
| Google Calendar | 5 | 30s | 3회 | 에러 반환 + 재동기화 큐 |
| FCM | 5 | 30s | 3회 | 발송 실패 로깅 + 재시도 큐 |

> **Istio 재시도와의 중복 방지**: Istio VirtualService의 retry는 내부 서비스 간 gRPC 호출에만 적용. 외부 API 호출은 어플리케이션 레벨 Circuit Breaker가 담당. `ServiceEntry`로 외부 API를 등록하되 Istio retry는 비활성화.

---

## 14. 테스팅 전략

### 14.1 테스트 피라미드

| 레벨 | 대상 | 도구 | 커버리지 목표 |
|------|------|------|-------------|
| **단위 테스트** | Domain 모델, Value Object, 비즈니스 로직 | pytest, pytest-asyncio | 90% |
| **통합 테스트** | Repository, gRPC Client/Server, Kafka Producer/Consumer | testcontainers, grpcio-testing | 80% |
| **E2E 테스트** | API 시나리오 (생성→AI생성→캘린더동기화) | pytest + httpx | 주요 시나리오 |
| **부하 테스트** | 동시 사용자, 응답 시간, 처리량 | Locust | P99 < 500ms |

### 14.2 단위 테스트 (Domain)

```python
# libs/trip-domain/tests/test_trip.py
class TestTrip:
    def test_create_trip_with_valid_dates(self):
        trip = Trip.create(title="도쿄", country="Japan", ...)
        assert trip.status == TripStatus.DRAFT

    def test_cannot_generate_itinerary_when_not_draft(self):
        trip = Trip.create(...)
        trip.status = TripStatus.COMPLETED
        with pytest.raises(InvalidStateError):
            trip.request_itinerary_generation()

    def test_status_transition_draft_to_planned(self):
        trip = Trip.create(...)
        trip.change_status(TripStatus.PLANNED)
        assert trip.status == TripStatus.PLANNED

    def test_invalid_status_transition_raises(self):
        trip = Trip.create(...)
        with pytest.raises(InvalidStateError):
            trip.change_status(TripStatus.COMPLETED)
```

### 14.3 통합 테스트 (Repository + DB)

```python
# services/trip-service/tests/test_trip_repository.py
@pytest.fixture
async def postgres_container():
    """testcontainers로 PostgreSQL 컨테이너 생성"""
    with PostgresContainer("postgres:16-alpine") as pg:
        engine = create_async_engine(pg.get_connection_url())
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        yield engine

class TestTripRepository:
    async def test_save_and_find_by_id(self, postgres_container):
        repo = TripRepository(session_factory)
        trip = Trip.create(...)
        saved = await repo.save(trip)
        found = await repo.find_by_id(saved.id)
        assert found.title == trip.title
```

### 14.4 테스트 데이터 관리

```python
# libs/tm-common/src/tm_common/testing/factories.py
class TripFactory:
    @staticmethod
    def create(**overrides) -> Trip:
        defaults = {
            "title": "테스트 여행",
            "country": "Japan",
            "city": "Tokyo",
            "concept": "food_tour",
            "start_date": date(2026, 4, 1),
            "end_date": date(2026, 4, 5),
        }
        defaults.update(overrides)
        return Trip.create(**defaults)
```

---

## 15. 모니터링 & 관측성 (Observability)

### 15.1 구조화 로깅

```python
# tm-common/src/tm_common/logging/structured.py
import structlog

logger = structlog.get_logger()

# 모든 로그에 포함되는 컨텍스트
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
)

# 사용 예시
logger.info("trip_created",
    trip_id=trip.id,
    user_id=user_id,
    country=trip.country,
    correlation_id=correlation_id,
)
```

**로그 레벨 기준:**
| 레벨 | 사용 기준 |
|------|----------|
| ERROR | 즉시 대응 필요 (DB 연결 실패, 외부 API 장애) |
| WARN | 주의 필요하나 서비스 운영 가능 (캐시 미스 급증, 느린 쿼리) |
| INFO | 비즈니스 이벤트 (trip_created, itinerary_generated, calendar_synced) |
| DEBUG | 개발 디버깅 (쿼리 파라미터, 응답 바디) |

### 15.2 분산 추적 (Distributed Tracing)

```
Client → Kong → [Trip Service] →gRPC→ [AI Service] →HTTP→ [OpenAI]
                      │
                      ├─gRPC→ [Place Service] →ES→ [Elasticsearch]
                      │
                      └─gRPC→ [Route Service] →HTTP→ [Google Directions]
```

- **Istio Sidecar**: 자동으로 `x-request-id`, `x-b3-traceid` 등 추적 헤더를 전파
- **Jaeger**: 분산 추적 수집/시각화 (sampling rate: 1% production, 100% staging)
- **Correlation ID**: gRPC metadata에 `x-correlation-id` 전달, 모든 로그에 포함

### 15.3 메트릭 수집 (Prometheus)

| 메트릭 | 타입 | 설명 |
|--------|------|------|
| `grpc_server_handled_total` | Counter | gRPC 요청 수 (method, status) |
| `grpc_server_handling_seconds` | Histogram | gRPC 응답 시간 |
| `kafka_consumer_lag` | Gauge | Kafka Consumer 지연 |
| `external_api_requests_total` | Counter | 외부 API 호출 수 (provider, status) |
| `external_api_duration_seconds` | Histogram | 외부 API 응답 시간 |
| `circuit_breaker_state` | Gauge | Circuit Breaker 상태 (0=closed, 1=open, 2=half-open) |
| `cache_hit_ratio` | Gauge | Redis 캐시 적중률 |
| `temporal_workflow_active` | Gauge | 실행 중인 Temporal Workflow 수 |
| `es_search_duration_seconds` | Histogram | Elasticsearch 검색 응답 시간 |

### 15.4 알림 규칙 (Grafana Alert)

| 조건 | 심각도 | 알림 채널 |
|------|--------|----------|
| gRPC 에러율 > 5% (5분간) | Critical | Slack + PagerDuty |
| 외부 API Circuit Breaker Open | Warning | Slack |
| Kafka Consumer Lag > 1000 | Warning | Slack |
| P99 응답시간 > 3s (5분간) | Warning | Slack |
| Temporal Workflow 실패율 > 10% | Critical | Slack + PagerDuty |
| ES 검색 P99 > 1s | Warning | Slack |
| DB 커넥션 풀 사용률 > 80% | Warning | Slack |
