# Travel Mate - MVP Architecture

## 1. Purpose

이 문서는 Travel Mate MVP의 아키텍처 방향을 정의한다.

제품 범위의 기준 문서는 [MVP PRD](./prd.md)이다. 이 문서는 PRD에서 정한 `curated seed 기반 일본 여행 일정 생성 API`를 구현 가능한 구조로 낮추는 역할만 한다.

상세 모듈 설계, 패키지 구조, 데이터 저장 방식, 알고리즘 세부 구현은 다음 설계 단계에서 다시 확정한다.

## 2. MVP Architecture Goal

MVP는 대형 MSA가 아니라 작은 단일 API 서버로 시작한다.

목표는 다음이다.

- 일본 여행 일정 생성 API를 빠르게 검증한다.
- 도쿄, 오사카, 교토의 curated seed 장소 데이터로 동작한다.
- 영업시간과 휴무일을 반영한 실행 가능한 일정을 생성한다.
- 로그인/인증/인가는 Keycloak까지만 사용한다.
- 외부 유료 API, 대규모 수집 파이프라인, 자체 사용자 관리 시스템 없이 개인 프로젝트 비용을 낮춘다.

## 3. Architecture Summary

```text
Client
  |
  | Keycloak login -> Bearer JWT
  | HTTP JSON
  v
FastAPI App
  |
  +-- Auth Middleware
  |     |
  |     +-- Keycloak JWKS / Token Claims
  |
  +-- Request Validation
  |
  +-- Itinerary Planner
  |     |
  |     +-- Place Catalog
  |     |     |
  |     |     +-- Curated Seed Data
  |     |
  |     +-- Feasibility Checker
  |     |     |
  |     |     +-- Opening Hours
  |     |     +-- Closed Days
  |     |
  |     +-- Travel Time Estimator
  |           |
  |           +-- Static / Seed-Based Estimates
  |
  +-- Response Mapper
  |
  v
Executable Itinerary Response
```

## 4. MVP Components

### 4.1 FastAPI App

MVP의 외부 인터페이스는 HTTP JSON API이다.

초기 API 서버는 단일 배포 단위로 둔다. 내부 gRPC, API Gateway, 서비스 메시, 독립 서비스 DB는 MVP 범위가 아니다.

### 4.2 Auth Middleware

API 요청의 Keycloak access token을 검증하는 컴포넌트이다.

주요 책임:

- `Authorization: Bearer <token>` 헤더 확인
- Keycloak JWKS 기반 token signature 검증
- issuer, audience/client, expiry 검증
- 일정 생성 API 호출에 필요한 role 또는 scope 확인

MVP는 Keycloak까지만 사용한다. 자체 사용자 서비스, 자체 회원가입, 비밀번호 관리, 복잡한 RBAC, API Gateway 기반 인증 위임은 MVP 범위가 아니다.

### 4.3 Request Validation

요청 입력을 검증한다.

필수 입력:

- 일본 내 도시 목록
- 도시별 체류일수
- 숙소 또는 일별 출발지
- 관심사
- 여행강도

검증 실패는 명확한 400 응답으로 반환한다.

### 4.4 Place Catalog

장소 후보를 조회하는 컴포넌트이다.

MVP에서는 Google Places, OSM/Nominatim, 크롤링 데이터가 아니라 직접 관리하는 curated seed 데이터를 사용한다.

초기 seed 데이터는 다음 도시를 대상으로 한다.

- Tokyo
- Osaka
- Kyoto

### 4.5 Itinerary Planner

여행 일정을 구성하는 핵심 컴포넌트이다.

주요 책임:

- 도시별 체류일수에 따라 일자 배정
- 관심사와 장소 카테고리 매칭
- 여행강도에 따른 하루 방문지 수 조절
- 숙소 또는 출발지 기준 일정 시작
- 숙소 또는 출발지 복귀 일정 포함
- 방문지 간 예상 이동시간 반영

### 4.6 Feasibility Checker

일정이 실행 가능한지 확인한다.

필수 확인:

- 장소가 방문 시간대에 영업 중인지
- 장소가 해당 날짜에 휴무가 아닌지
- 권장 체류시간을 확보했는지
- 이동시간을 일정에 반영했는지
- 하루 일정이 숙소 또는 출발지로 복귀하는지

하루 총 도보거리 상한과 하루 총 이동시간 상한은 MVP 필수 기준이 아니다.

### 4.7 Travel Time Estimator

방문지 간 예상 이동시간을 제공한다.

MVP에서는 Google Directions 같은 실시간 경로 API를 주요 의존성으로 두지 않는다. 대신 seed 데이터나 단순 추정 규칙을 사용한다.

후속 설계에서 다음 중 하나를 선택할 수 있다.

- 지역 태그 간 고정 이동시간 매트릭스
- 좌표 기반 단순 거리 추정
- 외부 경로 API의 선택적 검증 연동

### 4.8 Response Mapper

Planner 결과를 API 응답 형식으로 변환한다.

응답에는 일자별 시간대, 방문지 순서, 예상 이동시간, 숙소 또는 출발지 복귀 여부가 포함된다.

장소 선정 이유, 대체 후보, 무리한 동선 경고는 MVP 필수 응답이 아니다.

## 5. Data Ownership

### 5.1 Curated Place Seed

MVP의 장소 데이터는 프로젝트가 직접 소유하고 관리한다.

필수 필드:

- `id`
- `city`
- `name`
- `category`
- `interests`
- `latitude`
- `longitude`
- `areaTag`
- `recommendedStayMinutes`
- `openingHours`
- `closedDays`

### 5.2 Generated Itinerary

MVP 기획 단계에서는 일정 저장을 필수로 두지 않는다.

초기 API는 요청에 대해 바로 일정을 생성해 반환하는 stateless generation을 기본 가정으로 한다. 일정 저장, 사용자별 이력, 공유 기능은 후속 설계에서 다시 결정한다.

## 6. Single-City Flow

```text
Request
  -> Validate one city and stay days
  -> Load city place seed
  -> Filter by interests
  -> Split places by day and intensity
  -> Place activities into valid opening-hour windows
  -> Add travel-time estimates
  -> Add return to accommodation/departure point
  -> Return itinerary
```

## 7. Multi-City Flow

```text
Request
  -> Validate multiple cities and city stay days
  -> Assign date/day ranges per city
  -> Load each city place seed
  -> Generate city-local day plans
  -> Insert estimated inter-city transfer blocks
  -> Return combined itinerary
```

MVP는 도시 간 교통편의 실시간 예약 가능 여부나 가격을 조회하지 않는다.

## 8. Error And Degraded Cases

MVP에서 다뤄야 하는 주요 실패 케이스:

- 지원하지 않는 도시 요청
- 인증 토큰 누락 또는 만료
- 일정 생성 권한 부족
- 도시별 체류일수 누락
- 숙소 또는 출발지 누락
- 관심사에 맞는 장소 부족
- 영업시간/휴무일 때문에 특정 날짜에 배치 가능한 장소 부족
- 여행강도에 맞는 일정 생성 실패

이 경우 API는 가능한 경우 부분 일정을 반환하기보다 명확한 실패 이유를 반환한다. 부분 일정 허용 여부는 후속 설계에서 다시 결정한다.

## 9. MVP Non-Goals

다음은 MVP 아키텍처의 목표가 아니다.

- Microservice Architecture
- gRPC 내부 통신
- Kong API Gateway
- 자체 사용자 서비스
- 자체 회원가입/비밀번호 관리
- 복잡한 RBAC/관리자 권한 체계
- Kafka 이벤트 처리
- Temporal Workflow
- EKS 배포
- Istio Service Mesh
- Elasticsearch 장소 검색
- Redis 캐시
- Google Places를 주요 장소 데이터 소스로 사용
- Google Directions를 필수 경로 계산기로 사용
- Google Calendar 연동
- FCM 알림
- 항공권 조회
- 숙박 예약 조회
- 일정 공유
- 외부 API 기반 대량 장소 수집
- 크롤링/학습 파이프라인

## 10. Later Roadmap

MVP 검증 이후 다음 항목을 순차적으로 검토한다.

| Phase | Item | Notes |
| --- | --- | --- |
| 2 | 실제 경로 계산 | Google Directions 또는 대체 경로 API를 선택적으로 연동 |
| 2 | 장소 데이터 확장 | seed 관리 도구 또는 외부 API 검증 연동 |
| 2 | 일정 저장 | 사용자 이력, 재조회, 수정 기능의 기반 |
| 3 | 사용자 프로필 | Keycloak user id 기반 프로필/선호 설정 |
| 3 | 세분화된 인가 | 저장 일정 소유권, 공유 권한, 관리자 권한 |
| 3 | 일정 공유 | 저장된 일정 기반 공유 링크 |
| 3 | 검색 인프라 | 장소 수가 커진 뒤 Elasticsearch 검토 |
| 4 | 비동기 처리 | 긴 작업이 생긴 뒤 Kafka/Temporal 검토 |
| 4 | MSA 분리 | 단일 앱의 경계가 충분히 검증된 뒤 서비스 분리 |
| 4 | 운영 인프라 | 실제 트래픽과 배포 요구가 생긴 뒤 EKS/Istio 검토 |

## 11. Documentation Impact

이전 문서에 있던 MSA, Kafka, Temporal, EKS/Istio, Google API 중심 설계는 MVP 확정 사항이 아니다. Keycloak은 MVP 인증/인가 범위로 포함하되, 자체 사용자 서비스나 API Gateway까지 확장하지 않는다.

해당 항목들은 후속 로드맵 후보로만 유지하고, MVP 문서는 curated seed 기반 단일 API 서버를 기준으로 정렬한다.
