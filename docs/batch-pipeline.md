# Travel Mate - 장소 데이터 배치 파이프라인

> **참고:** 이 문서는 **Place Batch Worker** (장소 데이터 수집) 전용입니다.
> Notification Batch Worker (알림 스케줄링/발송)는 `docs/architecture.md`를 참조하세요.

## 1. 개요

도시별 관광지/맛집/카페 데이터를 멀티소스에서 배치 수집하고, 매일 동기화하여 자체 DB에 유지한다.

### 목표
- 인기 도시 30개: **사전 수집** (매일 싱크)
- 나머지 도시: **온디맨드 수집** (사용자 요청 시 트리거, 캐시 만료 시 갱신)
- 데이터 소스 3개를 병합하여 **가장 풍부한 장소 데이터** 확보
- 리뷰/평점/영업시간을 **일 단위**로 갱신

### 데이터 소스 역할 분담

| 소스 | 역할 | 비용 | 데이터 특성 |
|------|------|------|------------|
| **OpenStreetMap (Overpass)** | 벌크 장소 목록 수집 | 무료 | 위치, 이름, 기본 카테고리. 리뷰 없음 |
| **Google Places API** | 리뷰/평점/사진/영업시간 보강 | 유료 ($200 무료 크레딧) | 리뷰(최대5), 평점, 사진, 영업시간 |
| **Foursquare Places API** | 카테고리/팁/인기도 보강 | 무료 (월 10만) | 상세 카테고리, 유저 팁, 인기 시간대 |

---

## 2. 아키텍처

### 2.1 시스템 구성도 (서버/배치 분리)

```
                     ┌────────────────────┐
                     │  Temporal Server    │  ← 워크플로우 오케스트레이션
                     │  (Self-hosted)      │
                     └─────┬──────┬───────┘
                           │      │
          Temporal Client  │      │ Temporal Worker
          (Workflow 트리거)  │      │ (Workflow 실행)
                           │      │
 ┌─────────────────────────▼──┐ ┌─▼──────────────────────────────────┐
 │  Place Service (API 서버)   │ │  Place Batch (배치 워커)             │
 │  services/place-service     │ │  batch/place-batch                  │
 │                             │ │                                     │
 │  • gRPC Servicer            │ │  Workflow: CityCollectionWorkflow   │
 │  • ES에서 장소 검색 (Read)    │ │  ┌──────────────────────────────┐  │
 │  • 캐시(Redis) 조회          │ │  │ Activity 1: collect_osm      │  │
 │  • 온디맨드 수집 트리거       │ │  │ Activity 2: enrich_google    │  │
 │                             │ │  │ Activity 3: enrich_foursquare│  │
 │  ┌────┐ ┌──────┐           │ │  │ Activity 4: merge_and_score  │  │
 │  │ ES │ │Redis │           │ │  │ Activity 5: index_to_es      │  │
 │  └────┘ └──────┘           │ │  └──────────────────────────────┘  │
 │  (CQRS Read)                │ │                                     │
 │                             │ │  ┌────────┐ ┌───────┐ ┌────┐      │
 │  ※ temporalio 의존성 없음    │ │  │Place DB│ │ Kafka │ │ ES │      │
 └─────────────────────────────┘ │  └────────┘ └───────┘ └────┘      │
                                 │  (Write)              (Index)      │
                                 │                                     │
 ┌──────────────────────┐       │  ※ grpcio/fastapi 의존성 없음       │
 │ libs/place-domain     │◀──────┤                                     │
 │ (공유 도메인 코어)     │◀──────┘─────────────────────────────────────┘
 │ • Place, City 모델    │
 │ • Port 인터페이스      │
 │ • 도메인 서비스        │
 └──────────────────────┘
```

> **분리 핵심:** Place Service(API)와 Place Batch(Worker)는 **별도 프로세스/컨테이너**로 배포되며,
> `libs/place-domain`을 공유하여 도메인 모델과 포트 인터페이스를 재사용한다.
>
> **CQRS 패턴:** Place Batch가 PostgreSQL에 원본 저장 후 Elasticsearch에 인덱싱 (Write).
> Place Service는 Elasticsearch에서만 검색 (Read). Redis는 ES 결과 캐싱 용도.

### 2.2 왜 Temporal인가

| 항목 | K8s CronJob | Celery Beat | **Temporal** |
|------|-------------|-------------|-------------|
| 중간 실패 복구 | 처음부터 재시작 | 수동 구현 | **자동 재개 (정확히 멈춘 지점부터)** |
| 상태 추적 | 로그/DB 수동 | Redis 수동 | **내장 (Web UI에서 실시간 확인)** |
| 재시도 정책 | backoffLimit만 | 기본 제공 | **Activity별 세밀한 재시도 정책** |
| 장시간 워크플로우 | 타임아웃 제한 | 메모리 이슈 | **무제한 (heartbeat 기반)** |
| 크론 스케줄 | 네이티브 | Beat 필요 | **내장 (Temporal Schedule)** |
| K8s 의존성 | 필수 | 불필요 | **불필요 (어디서든 실행)** |
| 가시성 | kubectl logs | Flower | **Temporal Web UI (워크플로우/활동 상세)** |

### 2.3 멀티 모듈 패키지 구조 (서버/배치 분리)

#### 공유 도메인: libs/place-domain

```
libs/place-domain/                        # [DOMAIN] 서버 + 배치가 공유
├── pyproject.toml                        # 외부 의존성 없음 (순수 Python)
└── src/place_domain/
    ├── __init__.py
    ├── models/
    │   ├── place.py                      # Place 도메인 모델
    │   ├── city.py                       # City 도메인 모델
    │   ├── review.py                     # Review Value Object
    │   └── batch_job.py                  # BatchJob 도메인 모델
    ├── ports/
    │   ├── inbound/
    │   │   ├── place_search_use_case.py  # Place Service(API)가 구현
    │   │   └── batch_use_case.py         # Place Batch(Worker)가 구현
    │   └── outbound/
    │       ├── place_repository_port.py  # 서버/배치 각각 어댑터 구현
    │       ├── city_repository_port.py
    │       ├── osm_port.py              # 배치만 구현
    │       ├── google_places_port.py    # 배치만 구현
    │       ├── foursquare_port.py       # 배치만 구현
    │       └── place_cache_port.py      # 서버만 구현
    ├── services/
    │   ├── place_merger.py              # 멀티소스 데이터 병합 (배치에서 호출)
    │   ├── place_deduplicator.py        # 중복 제거 (배치에서 호출)
    │   └── place_scorer.py             # Composite Score 계산 (서버/배치 공용)
    ├── events/
    │   └── place_events.py
    └── exceptions.py
```

#### API 서버: services/place-service

```
services/place-service/                   # [SERVER] Place API (배치 로직 없음)
├── pyproject.toml                        # deps: place-domain, tm-common, tm-proto
├── Dockerfile
├── main.py                               # gRPC + FastAPI 엔트리포인트
└── src/place_service/
    ├── __init__.py
    ├── application/
    │   ├── use_cases/
    │   │   ├── search_places.py          # 장소 검색 (DB + 캐시)
    │   │   └── trigger_collection.py     # 온디맨드 수집 트리거 (Temporal Client)
    │   ├── dto/
    │   │   └── place_dto.py
    │   └── event_handlers/
    │       └── batch_completed_handler.py # Kafka: batch 완료 시 캐시 무효화
    ├── adapters/
    │   ├── inbound/
    │   │   ├── grpc/servicer.py          # gRPC PlaceService Servicer
    │   │   └── rest/routes.py            # 헬스체크, 관리 API
    │   └── outbound/
    │       ├── persistence/
    │       │   ├── place_repository.py   # PlaceRepositoryPort 구현
    │       │   ├── city_repository.py
    │       │   └── orm_models.py
    │       ├── cache/
    │       │   └── place_cache.py        # PlaceCachePort 구현
    │       ├── kafka/
    │       │   └── consumer.py
    │       └── temporal_trigger/
    │           └── workflow_trigger.py    # TemporalClient → Workflow 시작만
    └── infrastructure/
        ├── config.py
        ├── database.py
        └── container.py
```

#### 배치 워커: batch/place-batch

```
batch/place-batch/                        # [BATCH] Place 데이터 수집 (별도 배포)
├── pyproject.toml                        # deps: place-domain, tm-common, tm-proto, temporalio
├── Dockerfile
├── worker.py                             # Temporal Worker 엔트리포인트
└── src/place_batch/
    ├── __init__.py
    ├── workflows/                        # Temporal Workflow 정의
    │   ├── daily_sync.py                 # DailySyncWorkflow
    │   ├── city_collection.py            # CityCollectionWorkflow
    │   ├── on_demand.py                  # OnDemandCollectionWorkflow
    │   └── weekly_full_sync.py           # WeeklyFullSyncWorkflow
    ├── activities/                       # Temporal Activity 정의
    │   ├── osm_collector.py              # collect_osm_places
    │   ├── google_enricher.py            # enrich_google_reviews
    │   ├── foursquare_enricher.py        # enrich_foursquare_data
    │   ├── merger.py                     # merge_and_score
    │   └── event_publisher.py            # Kafka 이벤트 발행
    ├── adapters/                         # 배치 전용 어댑터 (Port 구현)
    │   ├── external/
    │   │   ├── osm_client.py             # OsmPort 구현 → Overpass API
    │   │   ├── google_places_client.py   # GooglePlacesPort 구현
    │   │   └── foursquare_client.py      # FoursquarePort 구현
    │   ├── persistence/
    │   │   ├── place_repository.py       # PlaceRepositoryPort 구현 (배치용)
    │   │   ├── city_repository.py
    │   │   └── orm_models.py             # 서버와 동일 ORM 모델
    │   └── kafka/
    │       └── producer.py               # EventPublisherPort 구현
    ├── infrastructure/
    │   ├── config.py                     # 배치 전용 설정 (API 키, Rate Limit)
    │   ├── database.py
    │   └── container.py
    └── schedules.py                      # Temporal Schedule 등록
```

#### 모듈간 역할 분담

| 역할 | 위치 | 설명 |
|------|------|------|
| Place/City/Review 모델 | `libs/place-domain` | 서버 + 배치 공유 |
| Port 인터페이스 (ABC) | `libs/place-domain/ports` | 서버 + 배치 공유 |
| 도메인 서비스 (Merger, Scorer) | `libs/place-domain/services` | 배치가 주로 호출, 서버도 사용 가능 |
| gRPC Servicer | `services/place-service` | API 서버만 |
| Temporal Workflow/Activity | `batch/place-batch` | 배치 워커만 |
| 외부 API 클라이언트 (OSM, Google, FSQ) | `batch/place-batch/adapters` | 배치 워커만 |
| Temporal Client (트리거) | `services/place-service` | API 서버만 (start_workflow 호출) |
| ORM 모델 | `services/` + `batch/` 각각 | 동일 스키마, 각 모듈에서 참조 |

---

## 3. 도메인 모델

### 3.1 City (수집 대상 도시)

```python
# domain/models/city.py
@dataclass
class City:
    id: UUID
    country_code: str            # ISO 3166-1 alpha-2 (JP, KR, FR...)
    country_name: str
    city_name: str
    city_name_local: str | None  # 현지어 이름 (京都, 파리...)
    bounding_box: BoundingBox    # 도시 경계 (위경도)
    timezone: str                # Asia/Tokyo
    collection_tier: CollectionTier
    last_full_sync_at: datetime | None
    last_review_sync_at: datetime | None
    place_count: int
    status: CityStatus

class CollectionTier(Enum):
    TIER_1 = "tier_1"    # 인기 도시 30개 - 매일 전체 싱크
    TIER_2 = "tier_2"    # 중간 인기 - 주 1회 싱크
    ON_DEMAND = "on_demand"  # 사용자 요청 시만 수집

class CityStatus(Enum):
    PENDING = "pending"          # 수집 대기
    COLLECTING = "collecting"    # 수집 중
    COLLECTED = "collected"      # 수집 완료
    ENRICHING = "enriching"      # 보강 중
    READY = "ready"              # 서비스 가능
    STALE = "stale"              # 갱신 필요 (7일 경과)
    ERROR = "error"

class BoundingBox:
    south: float   # min latitude
    west: float    # min longitude
    north: float   # max latitude
    east: float    # max longitude
```

### 3.2 Place (확장)

```python
# domain/models/place.py
@dataclass
class Place:
    id: UUID
    city_id: UUID

    # 기본 정보
    name: str
    name_local: str | None         # 현지어 이름
    address: str
    location: Location
    category: PlaceCategory
    sub_categories: list[str]      # ["라멘", "일식", "미슐랭"]

    # 외부 ID 매핑 (멀티소스)
    osm_id: str | None
    google_place_id: str | None
    foursquare_id: str | None

    # Google Places 보강 데이터
    google_rating: float | None
    google_rating_count: int | None
    google_price_level: int | None  # 0~4
    google_reviews: list[Review]
    google_photos: list[PhotoRef]
    opening_hours: list[OpeningHour] | None

    # Foursquare 보강 데이터
    fsq_rating: float | None
    fsq_popularity: float | None    # 인기도 점수
    fsq_tips: list[Tip]
    fsq_categories: list[str]
    fsq_price_tier: int | None

    # 통합 점수 (자체 계산)
    composite_score: float | None   # Google + Foursquare + 리뷰 수 가중 합산
    tags: list[str]                 # 자동 태깅 (뷰맛집, 줄서는곳, 현지인맛집...)

    # 메타
    data_sources: list[str]         # ["osm", "google", "foursquare"]
    first_collected_at: datetime
    last_updated_at: datetime
    review_last_synced_at: datetime | None

@dataclass(frozen=True)
class Review:
    author: str
    rating: float
    text: str
    language: str
    time: datetime
    translated_text: str | None     # 한국어 번역

@dataclass(frozen=True)
class Tip:
    text: str
    created_at: datetime
    agrees_count: int

@dataclass(frozen=True)
class PhotoRef:
    reference: str
    width: int
    height: int
    attributions: list[str]
```

### 3.3 BatchJob (배치 작업 추적)

```python
# domain/models/batch_job.py
@dataclass
class BatchJob:
    id: UUID
    city_id: UUID
    job_type: BatchJobType
    status: BatchJobStatus
    phase: BatchPhase
    started_at: datetime
    completed_at: datetime | None
    stats: BatchStats
    error_message: str | None

class BatchJobType(Enum):
    FULL_COLLECTION = "full_collection"      # 전체 수집 (OSM + Google + FSQ)
    REVIEW_SYNC = "review_sync"              # 리뷰/평점만 갱신
    ON_DEMAND = "on_demand"                  # 온디맨드 수집

class BatchPhase(Enum):
    OSM_COLLECTION = "osm_collection"
    GOOGLE_ENRICHMENT = "google_enrichment"
    FOURSQUARE_ENRICHMENT = "foursquare_enrichment"
    MERGING = "merging"
    SCORING = "scoring"
    COMPLETED = "completed"

@dataclass
class BatchStats:
    osm_places_found: int = 0
    google_enriched: int = 0
    foursquare_enriched: int = 0
    new_places: int = 0
    updated_places: int = 0
    reviews_collected: int = 0
    photos_collected: int = 0
    errors: int = 0
    api_calls_google: int = 0
    api_calls_foursquare: int = 0
    estimated_cost_usd: float = 0.0
```

---

## 4. 배치 파이프라인 상세

### 4.1 Phase 1: OSM 벌크 수집

OpenStreetMap Overpass API로 도시 경계 내 모든 장소를 무료로 벌크 수집한다.

```python
# adapters/outbound/external/osm_client.py
class OSMOverpassClient(OSMPort):
    """
    Overpass API를 통해 도시 내 모든 POI를 벌크 수집.
    비용: 완전 무료 (rate limit: 2 req/sec 권장)
    """
    OVERPASS_URL = "https://overpass-api.de/api/interpreter"

    async def collect_city_places(
        self, bbox: BoundingBox, category: PlaceCategory
    ) -> list[OSMPlace]:
        query = self._build_query(bbox, category)
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(self.OVERPASS_URL, data={"data": query})
            return self._parse_response(response.json())

    def _build_query(self, bbox: BoundingBox, category: PlaceCategory) -> str:
        """Overpass QL 쿼리 생성"""
        osm_tags = self._category_to_osm_tags(category)
        # 예: 교토의 모든 레스토랑
        return f"""
        [out:json][timeout:90];
        (
          node{osm_tags}({bbox.south},{bbox.west},{bbox.north},{bbox.east});
          way{osm_tags}({bbox.south},{bbox.west},{bbox.north},{bbox.east});
        );
        out center meta;
        """

    def _category_to_osm_tags(self, category: PlaceCategory) -> str:
        mapping = {
            PlaceCategory.RESTAURANT: '["amenity"="restaurant"]',
            PlaceCategory.CAFE: '["amenity"="cafe"]',
            PlaceCategory.TOURIST_ATTRACTION: '["tourism"~"attraction|museum|artwork|viewpoint"]',
            PlaceCategory.MUSEUM: '["tourism"="museum"]',
            PlaceCategory.PARK: '["leisure"="park"]',
            PlaceCategory.SHOPPING: '["shop"~"mall|department_store|supermarket"]',
            PlaceCategory.NIGHTLIFE: '["amenity"~"bar|pub|nightclub"]',
        }
        return mapping.get(category, '["tourism"="attraction"]')
```

**예상 수집량 (교토):**
| 카테고리 | OSM 장소 수 (추정) |
|---------|------------------|
| 레스토랑 | ~3,000 |
| 카페 | ~800 |
| 관광지 | ~500 |
| 박물관 | ~100 |
| 공원 | ~200 |
| 쇼핑 | ~300 |
| **합계** | **~5,000** |

### 4.2 Phase 2: Google Places 보강

OSM에서 수집한 장소를 Google Places API로 매칭하여 리뷰/평점/사진/영업시간을 보강한다.

```python
# adapters/outbound/external/google_places_client.py
class GooglePlacesClient(GooglePlacesPort):
    """
    비용 최적화 전략:
    - Find Place: $0.017/req (이름+위치로 Google Place ID 매칭)
    - Place Details (Basic): $0.017/req (이름, 주소, 영업시간)
    - Place Details (Contact): $0.003/req (전화번호, 웹사이트)
    - Place Details (Atmosphere): $0.005/req (리뷰, 평점)

    교토 5,000곳 전체 보강:
    - Find Place: 5,000 × $0.017 = $85
    - Details (Basic+Atmosphere): 5,000 × $0.022 = $110
    - 총: ~$195/초기, 이후 변경분만 갱신
    """

    async def find_and_enrich(
        self, osm_place: OSMPlace
    ) -> GooglePlaceData | None:
        # 1. OSM 장소를 Google Place ID로 매칭
        place_id = await self._find_place(
            name=osm_place.name,
            location=osm_place.location,
        )
        if not place_id:
            return None

        # 2. Place Details 조회 (필드 마스크로 비용 최적화)
        details = await self._get_place_details(
            place_id=place_id,
            fields=[
                # Basic ($0.017)
                "displayName", "formattedAddress", "location",
                "businessStatus", "currentOpeningHours",
                # Atmosphere ($0.005)
                "rating", "userRatingCount", "reviews",
                "priceLevel", "photos",
            ],
        )
        return details

    async def sync_reviews_only(
        self, google_place_id: str
    ) -> list[Review]:
        """일일 리뷰 싱크 (Atmosphere 필드만 = $0.005/req)"""
        details = await self._get_place_details(
            place_id=google_place_id,
            fields=["rating", "userRatingCount", "reviews"],
        )
        return details.reviews
```

**비용 최적화 전략:**

| 작업 | API 호출 | 단가 | 교토 (5,000곳) | 빈도 |
|------|---------|------|---------------|------|
| 초기 매칭 (Find Place) | 5,000 | $0.017 | $85 | 1회 |
| 초기 보강 (Details) | 5,000 | $0.022 | $110 | 1회 |
| 일일 리뷰 싱크 (상위 500곳만) | 500 | $0.005 | $2.5 | 매일 |
| 주간 전체 갱신 | 5,000 | $0.005 | $25 | 주 1회 |
| **월간 비용 (초기 이후)** | | | **~$175** | |

### 4.3 Phase 3: Foursquare 보강

```python
# adapters/outbound/external/foursquare_client.py
class FoursquareClient(FoursquarePort):
    """
    무료 티어: 월 100,000 호출
    - Place Search: 이름+위치로 매칭
    - Place Details: 카테고리, 팁, 인기도, 가격대

    교토 5,000곳: 10,000 호출 (매칭 + 상세) = 무료 범위 내
    """

    async def find_and_enrich(
        self, osm_place: OSMPlace
    ) -> FoursquarePlaceData | None:
        # 1. Foursquare Place 매칭
        fsq_id = await self._search_place(
            name=osm_place.name,
            lat=osm_place.location.latitude,
            lng=osm_place.location.longitude,
        )
        if not fsq_id:
            return None

        # 2. Place Details (팁, 인기도 포함)
        details = await self._get_place_details(fsq_id)
        tips = await self._get_place_tips(fsq_id)

        return FoursquarePlaceData(
            fsq_id=fsq_id,
            categories=details.categories,
            rating=details.rating,
            popularity=details.popularity,
            price_tier=details.price,
            tips=tips,
        )
```

### 4.4 Phase 4: 데이터 병합 (Merger)

```python
# domain/services/place_merger.py
class PlaceMerger:
    """
    멀티소스 데이터를 하나의 Place 엔티티로 병합.
    도메인 서비스 — 순수 비즈니스 로직만.
    """

    def merge(
        self,
        osm: OSMPlace,
        google: GooglePlaceData | None,
        foursquare: FoursquarePlaceData | None,
    ) -> Place:
        place = Place(
            id=uuid4(),
            # 기본 정보는 OSM 기준
            name=google.name if google else osm.name,
            name_local=osm.name_local,
            address=google.address if google else osm.address,
            location=osm.location,
            category=osm.category,

            # 외부 ID 매핑
            osm_id=osm.osm_id,
            google_place_id=google.place_id if google else None,
            foursquare_id=foursquare.fsq_id if foursquare else None,

            # Google 데이터
            google_rating=google.rating if google else None,
            google_rating_count=google.user_rating_count if google else None,
            google_price_level=google.price_level if google else None,
            google_reviews=google.reviews if google else [],
            google_photos=google.photos if google else [],
            opening_hours=google.opening_hours if google else None,

            # Foursquare 데이터
            fsq_rating=foursquare.rating if foursquare else None,
            fsq_popularity=foursquare.popularity if foursquare else None,
            fsq_tips=foursquare.tips if foursquare else [],
            fsq_categories=foursquare.categories if foursquare else [],
            fsq_price_tier=foursquare.price_tier if foursquare else None,

            # 통합 점수 계산
            composite_score=self._calculate_score(google, foursquare),
            tags=self._generate_tags(osm, google, foursquare),

            data_sources=self._get_sources(osm, google, foursquare),
        )
        return place

    def _calculate_score(
        self, google: GooglePlaceData | None, fsq: FoursquarePlaceData | None
    ) -> float:
        """
        통합 점수 (0~10):
        - Google 평점 (40%)
        - Google 리뷰 수 보정 (20%)
        - Foursquare 평점 (20%)
        - Foursquare 인기도 (20%)
        """
        score = 0.0
        weights_used = 0.0

        if google and google.rating:
            score += (google.rating / 5.0) * 10 * 0.4
            weights_used += 0.4
            # 리뷰 수 보정: log scale
            if google.user_rating_count:
                review_factor = min(1.0, log10(google.user_rating_count + 1) / 4)
                score += review_factor * 10 * 0.2
                weights_used += 0.2

        if fsq and fsq.rating:
            score += (fsq.rating / 10.0) * 10 * 0.2
            weights_used += 0.2
            if fsq.popularity:
                score += fsq.popularity * 10 * 0.2
                weights_used += 0.2

        return round(score / weights_used, 2) if weights_used > 0 else 0.0

    def _generate_tags(self, osm, google, fsq) -> list[str]:
        """자동 태깅"""
        tags = []
        if google:
            if google.rating and google.rating >= 4.5:
                tags.append("highly_rated")
            if google.user_rating_count and google.user_rating_count >= 1000:
                tags.append("popular")
            if google.price_level == 1:
                tags.append("budget_friendly")
            if google.price_level >= 3:
                tags.append("fine_dining")
        if fsq:
            if fsq.popularity and fsq.popularity >= 0.8:
                tags.append("trending")
        return tags
```

### 4.5 Phase 5: 중복 제거

```python
# domain/services/place_deduplicator.py
class PlaceDeduplicator:
    """
    멀티소스에서 같은 장소가 다른 이름/위치로 수집될 수 있으므로
    중복을 감지하고 병합한다.
    """

    DISTANCE_THRESHOLD_METERS = 50  # 50m 이내
    NAME_SIMILARITY_THRESHOLD = 0.7  # 70% 유사도

    def find_duplicates(self, places: list[Place]) -> list[tuple[Place, Place]]:
        """중복 쌍 감지"""
        duplicates = []
        for i, p1 in enumerate(places):
            for p2 in places[i + 1:]:
                if self._is_duplicate(p1, p2):
                    duplicates.append((p1, p2))
        return duplicates

    def _is_duplicate(self, p1: Place, p2: Place) -> bool:
        # 1. Google Place ID가 같으면 확실한 중복
        if p1.google_place_id and p1.google_place_id == p2.google_place_id:
            return True
        # 2. 거리 + 이름 유사도로 판단
        distance = self._haversine(p1.location, p2.location)
        if distance > self.DISTANCE_THRESHOLD_METERS:
            return False
        name_sim = self._name_similarity(p1.name, p2.name)
        return name_sim >= self.NAME_SIMILARITY_THRESHOLD

    def merge_duplicates(self, primary: Place, duplicate: Place) -> Place:
        """중복 장소를 병합. 더 많은 데이터를 가진 쪽을 우선."""
        # Google/Foursquare ID가 없는 필드를 상대방에서 채움
        if not primary.google_place_id and duplicate.google_place_id:
            primary.google_place_id = duplicate.google_place_id
            primary.google_rating = duplicate.google_rating
            primary.google_reviews = duplicate.google_reviews
            # ...
        return primary
```

---

## 5. 배치 실행 플로우 (Temporal Workflow)

### 5.1 일일 싱크 Workflow

```
Temporal Schedule (매일 02:00 UTC)
     │
     ▼ DailySyncWorkflow 시작
     │
  ┌─ Tier 1 도시 (30개) ─────────────────────────────┐
  │  교토, 도쿄, 오사카, 파리, 로마, 바르셀로나,       │
  │  런던, 뉴욕, 방콕, 하노이, 호치민, 다낭,           │
  │  발리, 싱가포르, 홍콩, 타이베이, 서울,             │
  │  부산, 제주, 프라하, 비엔나, 이스탄불,             │
  │  두바이, 시드니, 멜버른, 리스본, 암스테르담,        │
  │  베를린, 뮌헨, 취리히                              │
  └────────────────────────────────────────────────────┘
     │
     ▼ CityCollectionWorkflow (Child) × 도시 수
     │  (max_concurrent=5, Temporal이 자동 관리)
     │
  ┌──▼──────────────────────────────────────┐
  │  Activity 1: collect_osm_places         │
  │  (새 장소 추가, 폐업 장소 마킹)          │ ~3분/도시
  │                                          │
  │  Activity 2: enrich_google_reviews       │
  │  (composite_score 상위 500곳만)          │ ~5분/도시
  │                                          │
  │  Activity 3: enrich_foursquare_data      │
  │  (상위 500곳만)                          │ ~2분/도시
  │                                          │
  │  Activity 4: merge_and_score             │ ~1분/도시
  │                                          │
  │  ※ Activity별 자동 Retry + Heartbeat     │
  │  ※ 실패 시 해당 도시만 재시도 (전체 중단 X)│
  └──────────────────────────────────────────┘
     │
     ▼
  Kafka: place.batch.completed
  (Trip Service가 구독 → 캐시 무효화)
```

**Temporal Workflow 정의:**

```python
# adapters/outbound/temporal/workflows.py

from datetime import timedelta
from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from .activities import (
        collect_osm_places,
        enrich_google_reviews,
        enrich_foursquare_data,
        merge_and_score,
        publish_batch_completed,
        CityInput,
    )


@workflow.defn
class DailySyncWorkflow:
    """매일 Tier 1 도시들에 대해 장소 데이터를 수집하는 Workflow."""

    @workflow.run
    async def run(self, tier: str = "tier_1") -> dict:
        # Activity: DB에서 대상 도시 목록 조회
        cities = await workflow.execute_activity(
            "fetch_cities_by_tier",
            tier,
            start_to_close_timeout=timedelta(seconds=30),
        )

        # Child Workflow로 도시별 병렬 수집 (동시 5개)
        handles = []
        semaphore_count = 0
        results = []

        for city in cities:
            # Temporal은 Child Workflow를 자동으로 스케줄링
            handle = await workflow.start_child_workflow(
                CityCollectionWorkflow.run,
                CityInput(city_id=city["id"], city_name=city["name"], mode="daily"),
                id=f"city-sync-{city['id']}-{workflow.now().strftime('%Y%m%d')}",
            )
            handles.append(handle)

        # 모든 Child Workflow 완료 대기
        for handle in handles:
            result = await handle
            results.append(result)

        return {
            "total_cities": len(cities),
            "completed": len([r for r in results if r["status"] == "completed"]),
            "failed": len([r for r in results if r["status"] == "failed"]),
        }


@workflow.defn
class CityCollectionWorkflow:
    """단일 도시에 대한 데이터 수집 Workflow (4단계 파이프라인)."""

    RETRY_POLICY = RetryPolicy(
        initial_interval=timedelta(seconds=10),
        backoff_coefficient=2.0,
        maximum_attempts=3,
        maximum_interval=timedelta(minutes=5),
    )

    @workflow.run
    async def run(self, input: CityInput) -> dict:
        city_id = input.city_id
        mode = input.mode
        stats = {}

        try:
            # Phase 1: OSM 벌크 수집
            osm_result = await workflow.execute_activity(
                collect_osm_places,
                args=[city_id],
                start_to_close_timeout=timedelta(minutes=10),
                heartbeat_timeout=timedelta(minutes=2),
                retry_policy=self.RETRY_POLICY,
            )
            stats["osm"] = osm_result

            # Phase 2: Google 리뷰 보강
            top_n = 500 if mode == "daily" else 300
            google_result = await workflow.execute_activity(
                enrich_google_reviews,
                args=[city_id, top_n],
                start_to_close_timeout=timedelta(minutes=15),
                heartbeat_timeout=timedelta(minutes=3),
                retry_policy=self.RETRY_POLICY,
            )
            stats["google"] = google_result

            # Phase 3: Foursquare 보강
            fsq_result = await workflow.execute_activity(
                enrich_foursquare_data,
                args=[city_id, top_n],
                start_to_close_timeout=timedelta(minutes=10),
                heartbeat_timeout=timedelta(minutes=2),
                retry_policy=self.RETRY_POLICY,
            )
            stats["foursquare"] = fsq_result

            # Phase 4: Merge + Score 재계산
            merge_result = await workflow.execute_activity(
                merge_and_score,
                args=[city_id],
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=self.RETRY_POLICY,
            )
            stats["merge"] = merge_result

            # Kafka 이벤트 발행
            await workflow.execute_activity(
                publish_batch_completed,
                args=[city_id, stats],
                start_to_close_timeout=timedelta(seconds=30),
            )

            return {"city_id": city_id, "status": "completed", "stats": stats}

        except Exception as e:
            return {"city_id": city_id, "status": "failed", "error": str(e)}
```

**Temporal Activity 정의:**

```python
# adapters/outbound/temporal/activities.py

from dataclasses import dataclass
from temporalio import activity


@dataclass
class CityInput:
    city_id: str
    city_name: str
    mode: str  # "daily", "weekly", "on_demand"


@activity.defn
async def collect_osm_places(city_id: str) -> dict:
    """Phase 1: OSM Overpass API로 벌크 장소 수집."""
    # Heartbeat로 Temporal에 진행 상황 보고
    activity.heartbeat(f"Starting OSM collection for {city_id}")

    # OSMOverpassClient를 사용하여 장소 수집
    # ... (application/service 계층 호출)

    activity.heartbeat(f"OSM collection completed: {new_count} new, {updated_count} updated")
    return {"new_places": new_count, "updated_places": updated_count}


@activity.defn
async def enrich_google_reviews(city_id: str, top_n: int) -> dict:
    """Phase 2: Google Places API로 리뷰/평점 보강."""
    activity.heartbeat(f"Starting Google enrichment for top {top_n} places")
    # GooglePlacesClient를 사용
    # ...
    return {"enriched_count": enriched_count}


@activity.defn
async def enrich_foursquare_data(city_id: str, top_n: int) -> dict:
    """Phase 3: Foursquare API로 팁/인기도 보강."""
    activity.heartbeat(f"Starting Foursquare enrichment for top {top_n} places")
    # FoursquareClient를 사용
    # ...
    return {"enriched_count": enriched_count}


@activity.defn
async def merge_and_score(city_id: str) -> dict:
    """Phase 4: 중복 제거 + Composite Score 재계산."""
    # PlaceMerger, PlaceDeduplicator 사용
    # ...
    return {"merged_count": merged_count, "duplicates_removed": dup_count}


@activity.defn
async def publish_batch_completed(city_id: str, stats: dict) -> None:
    """Kafka에 place.batch.completed 이벤트 발행."""
    # KafkaProducer를 사용
    # ...
```

### 5.2 온디맨드 수집 플로우

```
사용자 → "몬트리올 여행 일정 만들어줘"
     │
     ▼
  Trip Service
     │ gRPC → Place Service: SearchPlaces("Montreal")
     ▼
  Place Service
     │ DB 조회: Montreal 데이터 있음?
     │
     ├─ YES + READY → 즉시 반환
     │
     └─ NO 또는 STALE
           │
           ├─ Temporal: OnDemandCollectionWorkflow 시작
           │  (workflow_id = "on-demand-montreal-{timestamp}")
           │
           ├─ 임시 응답: "일정 생성 중..." (비동기)
           │
           ▼ CityCollectionWorkflow (Child, mode=on_demand)
           │
           Activity 1: collect_osm_places (~3분)
           Activity 2: enrich_google_reviews (상위 300곳, ~5분)
           Activity 3: enrich_foursquare_data (~2분)
           Activity 4: merge_and_score
           │
           ▼
           Kafka: place.batch.completed (city: Montreal)
           │
           ▼
           Trip Service → AI 일정 생성 시작
```

**온디맨드 Workflow:**

```python
@workflow.defn
class OnDemandCollectionWorkflow:
    """사용자 요청에 의한 즉시 도시 수집 Workflow."""

    @workflow.run
    async def run(self, city_name: str, country_code: str, requested_by: str) -> dict:
        # 1. 도시 등록 (없으면 생성)
        city = await workflow.execute_activity(
            "ensure_city_registered",
            args=[city_name, country_code],
            start_to_close_timeout=timedelta(seconds=30),
        )

        # 2. CityCollectionWorkflow를 Child로 실행
        result = await workflow.execute_child_workflow(
            CityCollectionWorkflow.run,
            CityInput(city_id=city["id"], city_name=city_name, mode="on_demand"),
            id=f"on-demand-{city['id']}-{workflow.now().strftime('%Y%m%d%H%M%S')}",
        )

        return result
```

**Place Service에서 Temporal Workflow 트리거:**

```python
# application/service/place_query_service.py

from temporalio.client import Client as TemporalClient


class PlaceQueryService:
    def __init__(self, temporal_client: TemporalClient, ...):
        self._temporal = temporal_client

    async def search_places(self, city_name: str, country_code: str, user_id: str):
        city = await self._city_repo.find_by_name(city_name)

        if city and city.status == "ready" and not city.is_stale():
            return await self._place_repo.find_by_city(city.id)

        # 온디맨드 수집 Workflow 시작 (비동기)
        await self._temporal.start_workflow(
            OnDemandCollectionWorkflow.run,
            args=[city_name, country_code, user_id],
            id=f"on-demand-{city_name.lower()}-{user_id}",
            task_queue="place-batch-queue",
        )

        raise PlaceCollectionInProgressError(city_name)
```

### 5.3 주간 전체 갱신 (토요일 02:00 UTC)

```
Temporal Schedule: WeeklyFullSyncWorkflow
     │
     ▼ Tier 1 도시 30개
     │
     ▼ CityCollectionWorkflow (mode=weekly)
     │  - 전체 장소에 대해 Google Details 갱신
     │  - 리뷰, 평점, 영업시간, 폐업 여부
     │
     ▼ 소요: ~6시간 (Rate Limit 고려)
     │
     ▼ 비용: 30 도시 × 5,000곳 × $0.005 = $750/주
     │       → 최적화: 변경 감지 시에만 상세 갱신 = ~$200/주
     │
     ※ Temporal 장점: 6시간 중 Worker 재시작/장애 발생 시
       완료된 Activity는 건너뛰고 이어서 실행 (Durable Execution)
```

---

## 6. 데이터베이스 스키마

```sql
-- cities (수집 대상 도시)
CREATE TABLE cities (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    country_code    VARCHAR(2) NOT NULL,
    country_name    VARCHAR(100) NOT NULL,
    city_name       VARCHAR(200) NOT NULL,
    city_name_local VARCHAR(200),
    bbox_south      DOUBLE PRECISION NOT NULL,
    bbox_west       DOUBLE PRECISION NOT NULL,
    bbox_north      DOUBLE PRECISION NOT NULL,
    bbox_east       DOUBLE PRECISION NOT NULL,
    timezone        VARCHAR(50) NOT NULL,
    collection_tier VARCHAR(20) NOT NULL DEFAULT 'on_demand',
    place_count     INTEGER DEFAULT 0,
    last_full_sync  TIMESTAMP,
    last_review_sync TIMESTAMP,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at      TIMESTAMP DEFAULT NOW(),
    updated_at      TIMESTAMP DEFAULT NOW(),
    UNIQUE(country_code, city_name)
);

-- places (장소 마스터)
CREATE TABLE places (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    city_id             UUID NOT NULL REFERENCES cities(id),
    name                VARCHAR(500) NOT NULL,
    name_local          VARCHAR(500),
    address             TEXT,
    latitude            DOUBLE PRECISION NOT NULL,
    longitude           DOUBLE PRECISION NOT NULL,
    category            VARCHAR(50) NOT NULL,
    sub_categories      JSONB DEFAULT '[]',

    -- 외부 ID
    osm_id              VARCHAR(50),
    google_place_id     VARCHAR(500),
    foursquare_id       VARCHAR(100),

    -- Google 데이터
    google_rating       FLOAT,
    google_rating_count INTEGER,
    google_price_level  SMALLINT,
    opening_hours       JSONB,
    google_photos       JSONB DEFAULT '[]',

    -- Foursquare 데이터
    fsq_rating          FLOAT,
    fsq_popularity      FLOAT,
    fsq_price_tier      SMALLINT,
    fsq_categories      JSONB DEFAULT '[]',

    -- 통합
    composite_score     FLOAT,
    tags                JSONB DEFAULT '[]',
    data_sources        JSONB DEFAULT '[]',

    -- 메타
    is_active           BOOLEAN DEFAULT true,
    first_collected_at  TIMESTAMP DEFAULT NOW(),
    last_updated_at     TIMESTAMP DEFAULT NOW(),
    review_last_synced  TIMESTAMP
);

CREATE INDEX idx_places_city ON places(city_id);
CREATE INDEX idx_places_category ON places(city_id, category);
CREATE INDEX idx_places_score ON places(city_id, composite_score DESC);
CREATE INDEX idx_places_google_id ON places(google_place_id);
CREATE INDEX idx_places_location ON places USING GIST (
    ST_MakePoint(longitude, latitude)  -- PostGIS 필요
);

-- place_reviews (리뷰 히스토리)
CREATE TABLE place_reviews (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    place_id        UUID NOT NULL REFERENCES places(id) ON DELETE CASCADE,
    source          VARCHAR(20) NOT NULL,   -- google, foursquare
    author          VARCHAR(200),
    rating          FLOAT,
    text            TEXT,
    language        VARCHAR(10),
    translated_text TEXT,                   -- 한국어 번역
    original_time   TIMESTAMP,
    collected_at    TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_reviews_place ON place_reviews(place_id);

-- batch_jobs (배치 실행 이력)
CREATE TABLE batch_jobs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    city_id         UUID NOT NULL REFERENCES cities(id),
    job_type        VARCHAR(30) NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    phase           VARCHAR(30),
    stats           JSONB DEFAULT '{}',
    error_message   TEXT,
    started_at      TIMESTAMP DEFAULT NOW(),
    completed_at    TIMESTAMP
);

CREATE INDEX idx_batch_jobs_city ON batch_jobs(city_id, started_at DESC);
```

---

## 7. 비용 추산 (월간)

### Tier 1 도시 30개 기준

| 항목 | 호출 수/월 | 단가 | 월 비용 |
|------|----------|------|--------|
| **OSM (Overpass)** | 30 × 30일 = 900 | 무료 | $0 |
| **Google Find Place** (신규만) | ~1,000 | $0.017 | $17 |
| **Google Details** (일일 상위) | 30 × 500 × 30일 = 450,000 | $0.005 | $2,250 → **$200 크레딧 차감** |
| **Google Details** (주간 전체) | 30 × 5,000 × 4주 = 600,000 | $0.005 | 위에 포함 |
| **Foursquare** | 30 × 500 × 30일 = 450,000 | 무료 (10만/월) | **초과분 유료** |
| **합계 (최적화 후)** | | | **~$150~300/월** |

### 비용 최적화 전략

1. **변경 감지**: `etag`/`last_modified` 체크로 미변경 장소 스킵
2. **점진적 갱신**: composite_score 상위 장소만 매일, 나머지는 주간
3. **필드 마스크**: Google API 호출 시 필요한 필드만 요청 (비용 절감)
4. **Foursquare 우선**: 무료 한도 내에서 Foursquare를 먼저 활용
5. **캐시 TTL**: 자주 변하지 않는 데이터(주소, 위치)는 긴 TTL

---

## 8. Kafka 이벤트

```protobuf
// proto/travel_mate/event/v1/place_events.proto

message PlaceBatchStartedEvent {
  string city_id = 1;
  string city_name = 2;
  string job_type = 3;
}

message PlaceBatchCompletedEvent {
  string city_id = 1;
  string city_name = 2;
  int32 total_places = 3;
  int32 new_places = 4;
  int32 updated_places = 5;
}

message PlaceBatchFailedEvent {
  string city_id = 1;
  string reason = 2;
  string phase = 3;
}

message PlaceCollectionRequestedEvent {
  string city_name = 1;
  string country_code = 2;
  string requested_by = 3;   // user_id 또는 "system"
}

message PlaceReviewsSyncedEvent {
  string city_id = 1;
  int32 reviews_updated = 2;
}
```

---

## 9. Temporal 인프라 설정

### 9.1 Docker Compose (로컬 개발)

```yaml
# docker-compose.temporal.yaml
services:
  temporal-server:
    image: temporalio/auto-setup:1.24
    ports:
      - "7233:7233"     # gRPC (Worker/Client 연결)
    environment:
      - DB=postgresql
      - DB_PORT=5432
      - POSTGRES_USER=temporal
      - POSTGRES_PWD=temporal
      - POSTGRES_SEEDS=temporal-db
      - DYNAMIC_CONFIG_FILE_PATH=config/dynamicconfig/development.yaml
    depends_on:
      - temporal-db
    volumes:
      - ./temporal/dynamicconfig:/etc/temporal/config/dynamicconfig

  temporal-db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: temporal
      POSTGRES_PASSWORD: temporal
    ports:
      - "5433:5432"
    volumes:
      - temporal-db-data:/var/lib/postgresql/data

  temporal-ui:
    image: temporalio/ui:2.26
    ports:
      - "8088:8080"     # Temporal Web UI
    environment:
      - TEMPORAL_ADDRESS=temporal-server:7233

  # Place Service Batch Worker
  place-batch-worker:
    build:
      context: .
      dockerfile: services/place-service/Dockerfile
    command: ["python", "-m", "place_service.adapters.outbound.temporal.worker"]
    environment:
      - TEMPORAL_ADDRESS=temporal-server:7233
      - TEMPORAL_TASK_QUEUE=place-batch-queue
      - GOOGLE_PLACES_API_KEY=${GOOGLE_PLACES_API_KEY}
      - FOURSQUARE_API_KEY=${FOURSQUARE_API_KEY}
      - DATABASE_URL=postgresql+asyncpg://place:place@place-db:5432/place_service
      - KAFKA_BOOTSTRAP_SERVERS=kafka:9092
    depends_on:
      - temporal-server
      - place-db
      - kafka

volumes:
  temporal-db-data:
```

### 9.2 Temporal Worker 엔트리포인트

```python
# adapters/outbound/temporal/worker.py

import asyncio
import os

from temporalio.client import Client
from temporalio.worker import Worker

from .workflows import (
    DailySyncWorkflow,
    CityCollectionWorkflow,
    OnDemandCollectionWorkflow,
    WeeklyFullSyncWorkflow,
)
from .activities import (
    collect_osm_places,
    enrich_google_reviews,
    enrich_foursquare_data,
    merge_and_score,
    publish_batch_completed,
    fetch_cities_by_tier,
    ensure_city_registered,
)


async def main():
    # Temporal Server 연결
    client = await Client.connect(
        os.getenv("TEMPORAL_ADDRESS", "localhost:7233"),
    )

    task_queue = os.getenv("TEMPORAL_TASK_QUEUE", "place-batch-queue")

    # Worker 실행 (Workflow + Activity 등록)
    worker = Worker(
        client,
        task_queue=task_queue,
        workflows=[
            DailySyncWorkflow,
            CityCollectionWorkflow,
            OnDemandCollectionWorkflow,
            WeeklyFullSyncWorkflow,
        ],
        activities=[
            collect_osm_places,
            enrich_google_reviews,
            enrich_foursquare_data,
            merge_and_score,
            publish_batch_completed,
            fetch_cities_by_tier,
            ensure_city_registered,
        ],
        max_concurrent_activities=5,    # 동시 Activity 수 제한
        max_concurrent_workflow_tasks=10,
    )

    print(f"Temporal Worker started on task queue: {task_queue}")
    await worker.run()


if __name__ == "__main__":
    asyncio.run(main())
```

### 9.3 Temporal Schedule 등록

```python
# adapters/outbound/temporal/schedules.py

from datetime import timedelta
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleIntervalSpec,
    ScheduleCalendarSpec,
    ScheduleSpec,
    SchedulePolicy,
    ScheduleOverlapPolicy,
)

from .workflows import DailySyncWorkflow, WeeklyFullSyncWorkflow


async def register_schedules(client: Client):
    """애플리케이션 시작 시 Temporal Schedule 등록."""

    # 1. 일일 싱크 (매일 02:00 UTC)
    await client.create_schedule(
        id="place-daily-sync",
        schedule=Schedule(
            action=ScheduleActionStartWorkflow(
                DailySyncWorkflow.run,
                args=["tier_1"],
                id="daily-sync",
                task_queue="place-batch-queue",
            ),
            spec=ScheduleSpec(
                calendars=[
                    ScheduleCalendarSpec(
                        hour=[2],       # 02:00 UTC
                        minute=[0],
                    ),
                ],
            ),
            policy=SchedulePolicy(
                overlap=ScheduleOverlapPolicy.SKIP,  # 이전 실행 중이면 건너뛰기
            ),
        ),
    )

    # 2. 주간 전체 갱신 (매주 토요일 02:00 UTC)
    await client.create_schedule(
        id="place-weekly-full-sync",
        schedule=Schedule(
            action=ScheduleActionStartWorkflow(
                WeeklyFullSyncWorkflow.run,
                args=["tier_1"],
                id="weekly-full-sync",
                task_queue="place-batch-queue",
            ),
            spec=ScheduleSpec(
                calendars=[
                    ScheduleCalendarSpec(
                        day_of_week=[6],  # 토요일
                        hour=[2],
                        minute=[0],
                    ),
                ],
            ),
            policy=SchedulePolicy(
                overlap=ScheduleOverlapPolicy.SKIP,
            ),
        ),
    )

    print("Temporal Schedules registered: daily-sync, weekly-full-sync")
```

### 9.4 운영 환경 배포 (EKS)

> Temporal Server는 K8s 외부 또는 내부 어디서든 독립 실행 가능.
> Worker만 Place Service와 함께 배포하면 된다.

```yaml
# k8s/place-service/temporal-worker.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: place-batch-worker
  namespace: travel-mate-prod
spec:
  replicas: 2                       # Worker 수평 확장 가능
  selector:
    matchLabels:
      app: place-batch-worker
  template:
    metadata:
      labels:
        app: place-batch-worker
    spec:
      containers:
        - name: worker
          image: travel-mate/place-service:latest
          command: ["python", "-m", "place_service.adapters.outbound.temporal.worker"]
          env:
            - name: TEMPORAL_ADDRESS
              value: "temporal-server.temporal:7233"
            - name: TEMPORAL_TASK_QUEUE
              value: "place-batch-queue"
            - name: GOOGLE_PLACES_API_KEY
              valueFrom:
                secretKeyRef:
                  name: place-service-secrets
                  key: google-api-key
            - name: FOURSQUARE_API_KEY
              valueFrom:
                secretKeyRef:
                  name: place-service-secrets
                  key: foursquare-api-key
          resources:
            requests:
              cpu: 500m
              memory: 512Mi
            limits:
              cpu: 2000m
              memory: 2Gi
```

### 9.5 K8s CronJob 대비 Temporal 운영 이점

| 항목 | K8s CronJob | Temporal |
|------|-------------|----------|
| **장애 복구** | Pod 재시작 시 처음부터 재실행 | 마지막 완료 Activity 이후부터 재개 |
| **가시성** | kubectl logs 수동 확인 | Web UI에서 Workflow 실행 히스토리 실시간 조회 |
| **디버깅** | Pod 로그 소멸 가능 | 모든 Activity 입/출력 영구 보존 |
| **동적 트리거** | API 호출로 Job 생성 필요 | `client.start_workflow()` 한 줄 |
| **동시성 제어** | `concurrencyPolicy: Forbid` (단순) | Workflow ID 기반 중복 방지 + Semaphore |
| **스케일링** | Job 단위 Pod 생성 | Worker `replicas` 수만 조절 |
| **K8s 의존성** | 필수 | 선택 (Docker Compose로도 운영 가능) |

---

## 10. Elasticsearch 인덱스 관리

### 10.1 Alias 기반 Zero-downtime Reindexing

```
place-index-v1  ← place-index (alias, 현재 서비스 중)
place-index-v2  ← (새 매핑으로 인덱싱 진행 중)

# 인덱싱 완료 후 alias 전환
POST /_aliases
{
  "actions": [
    { "remove": { "index": "place-index-v1", "alias": "place-index" } },
    { "add":    { "index": "place-index-v2", "alias": "place-index" } }
  ]
}
```

- Place Service는 항상 `place-index` alias로 검색 → 전환 시 무중단
- 전환 후 구버전 인덱스는 24시간 후 삭제

### 10.2 Bulk 인덱싱 패턴

```python
# batch/place-batch/src/place_batch/adapters/elasticsearch/es_client.py

async def bulk_index_places(self, places: list[Place]) -> int:
    """Elasticsearch bulk API로 대량 인덱싱."""
    actions = []
    for place in places:
        actions.append({"index": {"_index": "place-index", "_id": str(place.id)}})
        actions.append(place_to_es_document(place))

    # 500개씩 청크로 나눠서 전송
    indexed = 0
    for chunk in chunked(actions, 1000):  # 500 docs × 2 (action + body)
        response = await self.es.bulk(body=chunk, refresh=False)
        if response["errors"]:
            failed = [item for item in response["items"] if "error" in item.get("index", {})]
            logger.warning("bulk_index_partial_failure", failed_count=len(failed))
        indexed += len(chunk) // 2

    # 배치 완료 후 한 번만 refresh
    await self.es.indices.refresh(index="place-index")
    return indexed
```

### 10.3 인덱스 템플릿

```json
PUT _index_template/place-template
{
  "index_patterns": ["place-index-*"],
  "template": {
    "settings": {
      "number_of_shards": 2,
      "number_of_replicas": 1,
      "refresh_interval": "30s",
      "analysis": {
        "analyzer": {
          "multilingual": {
            "type": "custom",
            "tokenizer": "nori_tokenizer",
            "filter": ["lowercase", "nori_readingform"]
          }
        }
      }
    },
    "mappings": {
      "properties": {
        "place_id": { "type": "keyword" },
        "name": { "type": "text", "analyzer": "multilingual" },
        "name_local": { "type": "text", "analyzer": "multilingual" },
        "address": { "type": "text", "analyzer": "multilingual" },
        "location": { "type": "geo_point" },
        "category": { "type": "keyword" },
        "sub_categories": { "type": "keyword" },
        "rating": { "type": "float" },
        "review_count": { "type": "integer" },
        "price_level": { "type": "integer" },
        "composite_score": { "type": "float" },
        "tags": { "type": "keyword" },
        "reviews_summary": { "type": "text", "analyzer": "multilingual" },
        "city_name": { "type": "keyword" },
        "country_code": { "type": "keyword" },
        "data_sources": { "type": "keyword" },
        "last_updated_at": { "type": "date" }
      }
    }
  }
}
```

### 10.4 인덱스 갱신 주기

| 작업 | 주기 | 설명 |
|------|------|------|
| **Incremental Update** | 매일 02:00 UTC | DailySyncWorkflow 완료 후 변경된 장소만 bulk update |
| **Full Reindex** | 매주 토요일 | WeeklyFullSyncWorkflow 후 전체 재인덱싱 (alias 전환) |
| **On-demand** | 신규 도시 수집 시 | CityCollectionWorkflow 완료 후 해당 도시 장소 bulk index |
