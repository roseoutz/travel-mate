# Travel Mate - 기술 스택 상세

## 1. 핵심 프레임워크

### 1.1 런타임 스택

| 항목 | 기술 | 역할 |
|------|------|------|
| REST Framework | FastAPI 0.115+ | 외부 REST API, 헬스체크 |
| gRPC Framework | grpcio 1.68+ | 내부 서비스 간 통신 |
| Proto Management | Buf CLI | Proto 린트, 빌드, 레지스트리 |
| Validation | Pydantic v2 | Request/Response 유효성 검증 |
| API Gateway | Kong Ingress Controller | REST→gRPC 변환, 인증, Rate Limiting |
| Auth | Keycloak 26+ | OAuth 2.0 / OIDC (Google/Kakao/Naver) |

### 1.2 데이터 스택

| Java 대응 | Python (Travel Mate) | 역할 |
|-----------|---------------------|------|
| JPA / Hibernate | **SQLAlchemy ORM** (async) | 엔티티 매핑, 관계 관리, CRUD |
| QueryDSL | **SQLAlchemy Core Expression** | 타입 세이프 동적 쿼리 빌딩 |
| Flyway / Liquibase | **Alembic** | DB 스키마 마이그레이션 |
| HikariCP | **asyncpg** (connection pool) | 비동기 PostgreSQL 드라이버 |
| Spring Data Elasticsearch | **elasticsearch-py** (async) | 장소 검색 (CQRS Read, 전문 검색, 지리 검색) |

### 1.3 인프라 스택

| 항목 | 기술 | 역할 |
|------|------|------|
| Container Orchestration | AWS EKS (Kubernetes) | 서비스 배포/스케일링 |
| Service Mesh | Istio | gRPC Circuit Breaker, mTLS, 트래픽 관리, 분산 트레이싱 |
| Message Broker | Apache Kafka (Strimzi) | 이벤트 소싱, 비동기 통신 |
| Cache | Redis 7 | API 응답 캐싱, 세션 |
| Database | PostgreSQL 16 | 서비스별 독립 DB |
| Search Engine | Elasticsearch 8 (ECK) | 장소 검색 인덱스 (CQRS Read) |
| Service Discovery | K8s 내장 DNS | 서비스 라우팅 |
| Push Notification | Firebase Cloud Messaging (FCM) | 앱 푸시 알림 (Android/iOS/Web) |
| Secret Management | AWS Secrets Manager + ESO | 민감 정보 관리 |
| CI/CD | GitHub Actions + ArgoCD | 빌드/배포 자동화 |

### 1.4 Resilience 스택

| 적용 대상 | 기술 | 역할 |
|-----------|------|------|
| 서비스 간 gRPC 통신 | **Istio** (DestinationRule + VirtualService) | Circuit Breaker, Retry, Timeout (인프라 레벨, 코드 수정 없음) |
| 외부 API 호출 | **tenacity** | 재시도 (exponential backoff, jitter, 조건부 retry) |
| 외부 API 호출 | **pybreaker** (Redis backend) | Circuit Breaker (Pod 간 상태 공유) |
| 서비스 간 암호화 | **Istio mTLS** | STRICT 모드 — 모든 gRPC 트래픽 자동 암호화 |
| 관측성 | **Kiali** + **Jaeger** + **Grafana** | 서비스 메시 토폴로지, 분산 트레이싱, Circuit Breaker 대시보드 |

#### Resilience 적용 레이어

```
┌──────────────────────────────────────────────────────┐
│                    Istio Envoy Sidecar                │
│  ┌─────────────────────────────────────────────────┐ │
│  │ gRPC 서비스 간 통신                               │ │
│  │ • Circuit Breaker (DestinationRule)              │ │
│  │ • Retry (VirtualService: 3회, 5s/try)            │ │
│  │ • Timeout (VirtualService: 15s)                  │ │
│  │ • mTLS (PeerAuthentication: STRICT)              │ │
│  │ → 코드 수정 없음. 인프라 레벨에서 처리.             │ │
│  └─────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────┐
│              Application Level (adapters/outbound/)   │
│  ┌─────────────────────────────────────────────────┐ │
│  │ 외부 API 호출 (Google, OpenAI, Foursquare)       │ │
│  │ • tenacity: @retry(exponential backoff, max 3)  │ │
│  │ • pybreaker: 5회 실패 → 30s OPEN → HALF-OPEN    │ │
│  │ → Istio 관할 밖이므로 코드 레벨에서 직접 보호.     │ │
│  └─────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────┘
```

#### 외부 API Resilience 패턴 예시

```python
# batch/place-batch/adapters/external/google_places_client.py

import pybreaker
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from httpx import HTTPStatusError, TimeoutException


# Circuit Breaker: 5회 연속 실패 → 30초 OPEN
google_breaker = pybreaker.CircuitBreaker(
    fail_max=5,
    reset_timeout=30,
    state_storage=pybreaker.CircuitRedisStorage(
        pybreaker.STATE_CLOSED,
        redis_object=redis_client,
        namespace="cb:google_places",
    ),
)


class GooglePlacesClient:
    """Google Places API 어댑터 (pybreaker + tenacity 적용)."""

    @google_breaker
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((HTTPStatusError, TimeoutException)),
    )
    async def get_place_details(self, place_id: str) -> dict:
        response = await self._client.get(
            f"https://places.googleapis.com/v1/places/{place_id}",
            headers={"X-Goog-Api-Key": self._api_key},
            params={"fields": self.DETAIL_FIELD_MASK},
            timeout=10.0,
        )
        response.raise_for_status()
        return response.json()
```

---

## 2. SQLAlchemy ORM (JPA 역할)

### 2.1 엔티티 정의 (Mapped Class)

JPA의 `@Entity`처럼 선언적 엔티티 매핑을 사용한다.

```python
# adapters/outbound/persistence/orm_models.py
from sqlalchemy import String, Float, Integer, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB
from datetime import date, datetime
import uuid


class Base(DeclarativeBase):
    """JPA의 @MappedSuperclass에 해당"""
    pass


class TripEntity(Base):
    """
    JPA 대응:
    @Entity
    @Table(name = "trips")
    public class Trip { ... }
    """
    __tablename__ = "trips"

    # JPA의 @Id @GeneratedValue와 동일
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str | None] = mapped_column(String(200), nullable=True)
    concept: Mapped[str] = mapped_column(String(50), nullable=False)
    start_date: Mapped[date] = mapped_column(nullable=False)
    end_date: Mapped[date] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    preferences: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # JPA의 @OneToMany(cascade = CascadeType.ALL, orphanRemoval = true)
    day_plans: Mapped[list["DayPlanEntity"]] = relationship(
        back_populates="trip",
        cascade="all, delete-orphan",
        lazy="selectin"  # JPA의 FetchType.EAGER + 최적화
    )


class DayPlanEntity(Base):
    __tablename__ = "day_plans"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # JPA의 @ManyToOne @JoinColumn(name = "trip_id")
    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"), nullable=False
    )
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    date: Mapped[date] = mapped_column(nullable=False)
    theme: Mapped[str | None] = mapped_column(String(200), nullable=True)
    total_distance: Mapped[float] = mapped_column(Float, default=0)
    total_duration: Mapped[int] = mapped_column(Integer, default=0)

    trip: Mapped["TripEntity"] = relationship(back_populates="day_plans")
    activities: Mapped[list["ActivityEntity"]] = relationship(
        back_populates="day_plan",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="ActivityEntity.order_index"
    )


class ActivityEntity(Base):
    __tablename__ = "activities"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    day_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("day_plans.id", ondelete="CASCADE"), nullable=False
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    place_id: Mapped[str] = mapped_column(String(500), nullable=False)
    place_name: Mapped[str] = mapped_column(String(500), nullable=False)
    place_address: Mapped[str | None] = mapped_column(nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    start_time: Mapped[datetime] = mapped_column(nullable=False)
    end_time: Mapped[datetime] = mapped_column(nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str | None] = mapped_column(nullable=True)
    travel_to_next: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    day_plan: Mapped["DayPlanEntity"] = relationship(back_populates="activities")
```

### 2.2 Repository 패턴 (JPA Repository 대응)

```python
# adapters/outbound/persistence/trip_repository.py
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


class TripRepository(TripRepositoryPort):
    """
    JPA 대응:
    public interface TripRepository extends JpaRepository<Trip, UUID> { ... }
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def save(self, trip: Trip) -> Trip:
        """JPA의 repository.save()"""
        entity = TripMapper.to_entity(trip)
        self.session.add(entity)
        await self.session.flush()
        await self.session.refresh(entity)
        return TripMapper.to_domain(entity)

    async def find_by_id(self, trip_id: uuid.UUID) -> Trip | None:
        """JPA의 repository.findById()"""
        stmt = (
            select(TripEntity)
            .options(
                selectinload(TripEntity.day_plans)
                .selectinload(DayPlanEntity.activities)
            )
            .where(TripEntity.id == trip_id)
        )
        result = await self.session.execute(stmt)
        entity = result.scalar_one_or_none()
        return TripMapper.to_domain(entity) if entity else None

    async def find_by_user(self, user_id: str) -> list[Trip]:
        """JPA의 repository.findByUserId()"""
        stmt = (
            select(TripEntity)
            .where(TripEntity.user_id == user_id)
            .order_by(TripEntity.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return [TripMapper.to_domain(e) for e in result.scalars().all()]
```

---

## 3. SQLAlchemy Core Expression (QueryDSL 역할)

JPA의 QueryDSL/Criteria API처럼 타입 세이프하게 동적 쿼리를 빌딩한다.

### 3.1 동적 검색 쿼리 빌딩

```python
# adapters/outbound/persistence/trip_query_builder.py
from sqlalchemy import select, and_, or_, func, case
from sqlalchemy.sql import Select


class TripQueryBuilder:
    """
    QueryDSL 대응:
    new JPAQueryFactory(em)
        .selectFrom(trip)
        .where(trip.country.eq("Japan"))
        .orderBy(trip.startDate.asc())
        .fetch();
    """

    def __init__(self):
        self._stmt: Select = select(TripEntity)
        self._filters: list = []
        self._order_by: list = []

    def filter_by_user(self, user_id: str) -> "TripQueryBuilder":
        """WHERE user_id = :user_id"""
        self._filters.append(TripEntity.user_id == user_id)
        return self

    def filter_by_country(self, country: str) -> "TripQueryBuilder":
        """WHERE country = :country"""
        self._filters.append(TripEntity.country == country)
        return self

    def filter_by_concept(self, concept: str) -> "TripQueryBuilder":
        """WHERE concept = :concept"""
        self._filters.append(TripEntity.concept == concept)
        return self

    def filter_by_status(self, statuses: list[str]) -> "TripQueryBuilder":
        """WHERE status IN (:statuses)"""
        self._filters.append(TripEntity.status.in_(statuses))
        return self

    def filter_by_date_range(self, start: date, end: date) -> "TripQueryBuilder":
        """WHERE start_date >= :start AND end_date <= :end"""
        self._filters.append(
            and_(
                TripEntity.start_date >= start,
                TripEntity.end_date <= end
            )
        )
        return self

    def search_by_keyword(self, keyword: str) -> "TripQueryBuilder":
        """
        QueryDSL 대응:
        trip.title.containsIgnoreCase(keyword)
            .or(trip.country.containsIgnoreCase(keyword))
        """
        pattern = f"%{keyword}%"
        self._filters.append(
            or_(
                TripEntity.title.ilike(pattern),
                TripEntity.country.ilike(pattern),
                TripEntity.city.ilike(pattern)
            )
        )
        return self

    def order_by_start_date(self, ascending: bool = True) -> "TripQueryBuilder":
        col = TripEntity.start_date.asc() if ascending else TripEntity.start_date.desc()
        self._order_by.append(col)
        return self

    def order_by_created_at(self, ascending: bool = False) -> "TripQueryBuilder":
        col = TripEntity.created_at.asc() if ascending else TripEntity.created_at.desc()
        self._order_by.append(col)
        return self

    def with_day_plans(self) -> "TripQueryBuilder":
        """JPA의 @EntityGraph, fetch join"""
        self._stmt = self._stmt.options(
            selectinload(TripEntity.day_plans)
            .selectinload(DayPlanEntity.activities)
        )
        return self

    def paginate(self, page: int, size: int) -> "TripQueryBuilder":
        """Pageable 대응"""
        self._stmt = self._stmt.offset((page - 1) * size).limit(size)
        return self

    def build(self) -> Select:
        """최종 쿼리 빌드"""
        if self._filters:
            self._stmt = self._stmt.where(and_(*self._filters))
        if self._order_by:
            self._stmt = self._stmt.order_by(*self._order_by)
        return self._stmt
```

### 3.2 복잡한 집계/통계 쿼리

```python
# adapters/outbound/persistence/trip_statistics_query.py
from sqlalchemy import select, func, extract, case


class TripStatisticsQuery:
    """
    QueryDSL의 Projections, GroupBy 등 복잡한 쿼리 대응

    QueryDSL 대응:
    queryFactory
        .select(Projections.constructor(TripStats.class,
            trip.country,
            trip.count(),
            trip.startDate.min()
        ))
        .from(trip)
        .groupBy(trip.country)
        .fetch();
    """

    @staticmethod
    def trips_per_country(user_id: str) -> Select:
        """국가별 여행 횟수 통계"""
        return (
            select(
                TripEntity.country,
                func.count(TripEntity.id).label("trip_count"),
                func.min(TripEntity.start_date).label("first_trip"),
                func.max(TripEntity.start_date).label("last_trip"),
            )
            .where(TripEntity.user_id == user_id)
            .group_by(TripEntity.country)
            .order_by(func.count(TripEntity.id).desc())
        )

    @staticmethod
    def monthly_trip_summary(user_id: str, year: int) -> Select:
        """월별 여행 요약"""
        return (
            select(
                extract("month", TripEntity.start_date).label("month"),
                func.count(TripEntity.id).label("trip_count"),
                func.sum(
                    extract("day", TripEntity.end_date - TripEntity.start_date)
                ).label("total_days"),
            )
            .where(
                and_(
                    TripEntity.user_id == user_id,
                    extract("year", TripEntity.start_date) == year,
                )
            )
            .group_by(extract("month", TripEntity.start_date))
            .order_by(extract("month", TripEntity.start_date))
        )

    @staticmethod
    def concept_distribution(user_id: str) -> Select:
        """컨셉별 여행 분포"""
        return (
            select(
                TripEntity.concept,
                func.count(TripEntity.id).label("count"),
                func.round(
                    func.count(TripEntity.id) * 100.0
                    / func.sum(func.count(TripEntity.id)).over(),
                    1,
                ).label("percentage"),
            )
            .where(TripEntity.user_id == user_id)
            .group_by(TripEntity.concept)
        )
```

### 3.3 서브쿼리 / 조인 쿼리

```python
# adapters/outbound/persistence/complex_queries.py

class TripComplexQueries:
    """
    QueryDSL의 서브쿼리, 조인 등 복잡한 쿼리 패턴 대응
    """

    @staticmethod
    def trips_with_activity_count(user_id: str) -> Select:
        """
        JPA/QueryDSL 대응:
        queryFactory
            .select(trip, JPAExpressions.select(activity.count())
                .from(activity)
                .where(activity.dayPlan.trip.eq(trip)))
            .from(trip)
            .fetch();
        """
        activity_count_subquery = (
            select(func.count(ActivityEntity.id))
            .join(DayPlanEntity, ActivityEntity.day_plan_id == DayPlanEntity.id)
            .where(DayPlanEntity.trip_id == TripEntity.id)
            .correlate(TripEntity)
            .scalar_subquery()
        )

        return (
            select(
                TripEntity,
                activity_count_subquery.label("activity_count"),
            )
            .where(TripEntity.user_id == user_id)
        )

    @staticmethod
    def popular_places_in_trips(country: str, limit: int = 10) -> Select:
        """특정 국가에서 가장 많이 포함된 장소"""
        return (
            select(
                ActivityEntity.place_id,
                ActivityEntity.place_name,
                ActivityEntity.category,
                func.count(ActivityEntity.id).label("usage_count"),
                func.avg(ActivityEntity.duration_minutes).label("avg_duration"),
            )
            .join(DayPlanEntity, ActivityEntity.day_plan_id == DayPlanEntity.id)
            .join(TripEntity, DayPlanEntity.trip_id == TripEntity.id)
            .where(TripEntity.country == country)
            .group_by(
                ActivityEntity.place_id,
                ActivityEntity.place_name,
                ActivityEntity.category,
            )
            .order_by(func.count(ActivityEntity.id).desc())
            .limit(limit)
        )
```

---

## 4. Alembic 마이그레이션 (Flyway 역할)

### 4.1 설정

```
# 각 서비스의 마이그레이션 디렉토리
service-name/
├── alembic/
│   ├── versions/              # Flyway의 V1__xxx.sql 에 해당
│   │   ├── 001_create_trips.py
│   │   └── 002_add_preferences.py
│   ├── env.py
│   └── script.py.mako
└── alembic.ini
```

### 4.2 마이그레이션 명령어

```bash
# Flyway의 flyway migrate → alembic upgrade head
alembic upgrade head

# Flyway의 flyway info → alembic history
alembic history

# 새 마이그레이션 생성 (자동 감지)
alembic revision --autogenerate -m "add preferences column"

# 롤백
alembic downgrade -1
```

### 4.3 마이그레이션 예시

```python
# alembic/versions/001_create_trips.py
"""create trips table

Revision ID: 001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

def upgrade() -> None:
    op.create_table(
        "trips",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.String(255), nullable=False, index=True),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("country", sa.String(100), nullable=False),
        sa.Column("city", sa.String(200), nullable=True),
        sa.Column("concept", sa.String(50), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("end_date", sa.Date, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="DRAFT"),
        sa.Column("preferences", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
    )

def downgrade() -> None:
    op.drop_table("trips")
```

---

## 5. 비동기 데이터베이스 연결

```python
# infrastructure/database.py
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

class Database:
    """
    JPA의 EntityManagerFactory에 해당
    """

    def __init__(self, url: str):
        # asyncpg 드라이버 사용 (HikariCP 역할)
        self.engine = create_async_engine(
            url,
            pool_size=10,           # HikariCP의 maximumPoolSize
            max_overflow=20,        # HikariCP의 overflow 설정
            pool_timeout=30,        # HikariCP의 connectionTimeout
            pool_recycle=1800,      # 커넥션 재활용 주기
            echo=False,             # SQL 로깅 (개발시 True)
        )
        # JPA의 @PersistenceContext EntityManager에 해당
        self.session_factory = async_sessionmaker(
            self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    async def get_session(self) -> AsyncSession:
        """
        JPA의 @Transactional에서 EntityManager를 주입받는 것과 유사
        FastAPI의 Depends()와 함께 사용
        """
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
```

---

## 6. DI 컨테이너

```python
# infrastructure/container.py
from dependency_injector import containers, providers


class Container(containers.DeclarativeContainer):
    """
    Spring의 ApplicationContext에 해당하는 DI 컨테이너
    """

    config = providers.Configuration()

    # Infrastructure
    database = providers.Singleton(
        Database,
        url=config.database_url,
    )

    redis = providers.Singleton(
        RedisClient,
        url=config.redis_url,
    )

    http_client = providers.Singleton(
        httpx.AsyncClient,
        timeout=30.0,
    )

    # Outbound Adapters (Driven)
    trip_repository = providers.Factory(
        TripRepository,
        session=database.provided.get_session,
    )

    # gRPC Channels (서비스 간 통신)
    place_service_channel = providers.Singleton(
        grpc.aio.insecure_channel,
        target=config.place_service_grpc_addr,  # place-service.travel-mate-prod:50052
    )

    route_service_channel = providers.Singleton(
        grpc.aio.insecure_channel,
        target=config.route_service_grpc_addr,
    )

    ai_service_channel = providers.Singleton(
        grpc.aio.insecure_channel,
        target=config.ai_service_grpc_addr,
    )

    calendar_service_channel = providers.Singleton(
        grpc.aio.insecure_channel,
        target=config.calendar_service_grpc_addr,
    )

    # gRPC Clients (Outbound Adapters)
    place_service_client = providers.Singleton(
        PlaceServiceGrpcClient,
        channel=place_service_channel,
    )

    route_service_client = providers.Singleton(
        RouteServiceGrpcClient,
        channel=route_service_channel,
    )

    ai_service_client = providers.Singleton(
        AIServiceGrpcClient,
        channel=ai_service_channel,
    )

    calendar_service_client = providers.Singleton(
        CalendarServiceGrpcClient,
        channel=calendar_service_channel,
    )

    # Kafka
    kafka_producer = providers.Singleton(
        KafkaEventPublisher,
        bootstrap_servers=config.kafka_bootstrap_servers,
    )

    # Application Layer (Use Cases)
    create_trip_use_case = providers.Factory(
        CreateTripUseCase,
        trip_repository=trip_repository,
    )

    generate_itinerary_use_case = providers.Factory(
        GenerateItineraryUseCase,
        trip_repository=trip_repository,
        place_service=place_service_client,
        ai_service=ai_service_client,
        route_service=route_service_client,
    )
```

---

## 7. 전체 의존성 패키지

```txt
# requirements.txt (공통)
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
pydantic>=2.10.0
pydantic-settings>=2.7.0

# gRPC
grpcio>=1.68.0
grpcio-tools>=1.68.0
grpcio-reflection>=1.68.0
grpcio-health-checking>=1.68.0
protobuf>=5.29.0

# ORM / DB (JPA + QueryDSL 대응)
sqlalchemy[asyncio]>=2.0.36
asyncpg>=0.30.0
alembic>=1.14.0

# DI Container (Spring Context 대응)
dependency-injector>=4.43.0

# Kafka
aiokafka>=0.12.0

# Cache
redis>=5.2.0

# Google APIs
google-api-python-client>=2.160.0
google-auth-oauthlib>=1.2.1
google-auth-httplib2>=0.2.0

# OpenAI
openai>=1.60.0

# Search Engine (Place Service CQRS)
elasticsearch[async]>=8.17.0

# Resilience (외부 API)
tenacity>=9.0.0
pybreaker>=1.2.0

# Workflow Engine (Batch Worker 전용)
temporalio>=1.9.0

# Push Notification (Notification Service 전용)
firebase-admin>=6.6.0

# Security
cryptography>=44.0.0

# HTTP Client (외부 API 호출용)
httpx>=0.28.0

# Utilities
python-multipart>=0.0.18
python-dotenv>=1.0.1

# Testing
pytest>=8.3.0
pytest-asyncio>=0.25.0
grpcio-testing>=1.68.0
testcontainers[postgres,redis,kafka]>=4.10.0
```

---

## 8. Java ↔ Python 대응표 요약

| Java/Spring | Python/FastAPI (Travel Mate) |
|-------------|----------------------------|
| `@Entity` | `class XxxEntity(Base)` with `Mapped[]` |
| `@Table` | `__tablename__` |
| `@Id @GeneratedValue` | `mapped_column(primary_key=True, default=uuid4)` |
| `@OneToMany` | `relationship(back_populates=..., cascade=...)` |
| `@ManyToOne @JoinColumn` | `mapped_column(ForeignKey(...))` |
| `FetchType.LAZY` | `lazy="select"` (기본값) |
| `FetchType.EAGER` | `lazy="selectin"` |
| `@EntityGraph` | `selectinload()` / `joinedload()` |
| `JpaRepository<T, ID>` | `TripRepositoryPort` + `TripRepository` |
| `QueryDSL JPAQueryFactory` | `TripQueryBuilder` (SQLAlchemy Core) |
| `BooleanExpression` | SQLAlchemy `ColumnElement[bool]` |
| `Projections.constructor()` | `select(func.count(), ...)` |
| `@Transactional` | `async with session.begin()` |
| `EntityManager` | `AsyncSession` |
| `EntityManagerFactory` | `async_sessionmaker` |
| `Flyway migrate` | `alembic upgrade head` |
| `@Configuration @Bean` | `Container` (dependency-injector) |
| `@Autowired` | `Depends()` |
| `@RestController` | `APIRouter` (REST) / gRPC `Servicer` (내부) |
| `@Service` | Use Case 클래스 |
| `@Component` | `providers.Factory()` / `providers.Singleton()` |
| `@KafkaListener` | `KafkaConsumer` (aiokafka) |
| `KafkaTemplate.send()` | `KafkaProducer.send_and_wait()` |
| Spring Cloud Gateway | Kong Ingress Controller |
| Spring Security + OAuth | Keycloak OIDC + Kong Plugin |
| `@FeignClient` | gRPC `Stub` 클래스 |
| Eureka / Consul | K8s Service DNS |
| Spring Cloud Stream | aiokafka Producer/Consumer |
| Resilience4j CircuitBreaker | Istio DestinationRule (서비스 간) + pybreaker (외부 API) |
| Resilience4j Retry | Istio VirtualService (서비스 간) + tenacity (외부 API) |
| Resilience4j TimeLimiter | Istio VirtualService timeout + gRPC deadline |
| Istio / Linkerd | Istio (mTLS, Circuit Breaker, 트레이싱) |
| Firebase Admin SDK (Java) | `firebase-admin` (Python) — FCM 푸시 알림 |
| Spring Data Elasticsearch | `elasticsearch-py` (async) — CQRS Read (장소 검색) |
| ElasticsearchRepository | Place `place_search_port.py` + `place_search_adapter.py` |
| Spring Scheduling / Quartz | Temporal Workflow (Durable Timer) — 알림 스케줄링 |
