# Travel Mate MVP Implementation - Architecture

## 1. Design Objective

Travel Mate MVP는 단일 FastAPI 앱으로 시작한다.

핵심 설계 목표는 다음이다.

- Keycloak 인증/인가를 API 진입점에서 처리한다.
- 일정 생성 규칙은 FastAPI와 Keycloak에 직접 의존하지 않게 한다.
- seed 데이터는 작은 파일 기반 catalog로 시작한다.
- DB, MSA, 메시징, 검색 인프라 없이도 테스트 가능한 구조를 만든다.

## 2. Architecture Options

### 2.1 현실안: Flat FastAPI App

단일 `main.py` 또는 소수 파일에 route, auth, seed loading, planner를 모두 둔다.

장점:

- 가장 빠르게 구현할 수 있다.
- 파일 수가 적다.
- 초기 진입 장벽이 낮다.

단점:

- 인증, validation, planner 규칙이 쉽게 섞인다.
- 영업시간/휴무일 규칙 테스트가 route 테스트에 종속될 수 있다.
- 다음 기능 추가 시 리팩토링 비용이 커질 가능성이 높다.

선택하지 않는 이유:

- MVP에도 권한과 일정 생성 규칙이라는 서로 다른 변경 이유가 있다.
- flat 구조는 작은 속도 이득보다 테스트/변경 위험이 크다.

### 2.2 중간안: Single App With Thin Boundaries

단일 배포 단위는 유지하되 route, auth, schemas, planner, seed catalog를 패키지 경계로 나눈다.

장점:

- 단일 앱이라 운영과 구현이 단순하다.
- planner를 순수 Python으로 테스트할 수 있다.
- Keycloak/JWT 의존성이 API boundary 안에 머문다.
- DB나 MSA 없이도 후속 확장 경계가 보인다.

단점:

- flat 구조보다 파일이 늘어난다.
- 아직 한 번만 쓰는 port/interface를 만들면 과해질 수 있다.

선택:

- 권고안이다.
- interface/factory 남발 없이 모듈 경계만 둔다.
- MVP 요구사항을 만족하면서 과한 인프라를 피한다.

### 2.3 이상안: Modular Monolith With Persistent Domain

초기부터 DB, SQLAlchemy, migration, user profile, saved itinerary, admin seed tooling까지 포함한 modular monolith로 설계한다.

장점:

- 저장/공유/사용자별 이력으로 확장하기 쉽다.
- seed 관리와 운영 도구까지 설계할 수 있다.

단점:

- 현재 MVP 범위를 넘어선다.
- DB schema, migration, user domain, permission model이 한 번에 생긴다.
- 개인 프로젝트 초기 검증 속도가 느려진다.

선택하지 않는 이유:

- 일정 저장과 사용자 프로필은 명시적 out of scope다.
- 지금은 일정 생성 품질과 인증 boundary 검증이 우선이다.

## 3. Recommended Structure

권고 구조:

```text
src/travel_mate/
├── __init__.py
├── main.py
├── api/
│   ├── __init__.py
│   ├── dependencies.py
│   ├── error_handlers.py
│   └── routes/
│       ├── __init__.py
│       └── itineraries.py
├── auth/
│   ├── __init__.py
│   ├── keycloak.py
│   └── models.py
├── config/
│   ├── __init__.py
│   └── settings.py
├── schemas/
│   ├── __init__.py
│   └── itinerary.py
├── planner/
│   ├── __init__.py
│   ├── models.py
│   ├── planner.py
│   ├── feasibility.py
│   └── travel_time.py
├── seed/
│   ├── __init__.py
│   ├── catalog.py
│   └── schema.py
└── data/
    ├── places/
    │   ├── tokyo.json
    │   ├── osaka.json
    │   └── kyoto.json
    └── travel_times.json
```

테스트 구조:

```text
tests/
├── api/
│   └── test_generate_itinerary.py
├── auth/
│   └── test_keycloak_token_validation.py
├── planner/
│   ├── test_feasibility.py
│   ├── test_single_city_planner.py
│   └── test_multi_city_planner.py
└── seed/
    └── test_seed_schema.py
```

## 4. Runtime Flow

```text
POST /api/v1/itineraries/generate
  -> Auth dependency validates Keycloak access token
  -> Pydantic validates request body
  -> Seed catalog loads supported city data
  -> Planner filters places by city/interests
  -> Planner allocates places by day and intensity
  -> Feasibility checker applies opening hours/closed days
  -> Travel time estimator inserts travel/return blocks
  -> API maps planner result to response schema
```

## 5. Auth Design

### 5.1 Responsibility

API 서버가 직접 Keycloak access token을 검증한다.

검증 항목:

- Authorization header presence
- Bearer token format
- JWT signature via Keycloak JWKS
- issuer
- audience 또는 client id
- expiry
- role 또는 scope: `itinerary:generate`

### 5.2 Boundary

Auth 모듈은 다음만 제공한다.

- token parsing
- token validation
- authenticated principal model
- required scope/role check

Auth 모듈은 사용자 프로필을 저장하지 않는다. DB를 사용하지 않는다. refresh token을 발급하지 않는다.

## 6. Planner Design

Planner는 순수 Python 입력/출력으로 동작한다.

입력:

- selected cities
- stay days per city
- base per city
- interests
- travel intensity
- place seeds
- travel time seed

출력:

- day plans
- place activities
- travel blocks
- return block
- feasibility flags

Planner는 FastAPI request/response 객체를 직접 받지 않는다. API layer가 schema와 planner model 사이를 변환한다.

## 7. Seed Data Design

Place seed 필수 필드:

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

Travel time seed 후보:

```json
{
  "tokyo": {
    "shibuya": {
      "harajuku": 12,
      "omotesando": 15
    }
  }
}
```

좌표 기반 추정은 fallback으로만 둔다. MVP 품질 기준은 seed 기반 시간 추정으로 먼저 맞춘다.

## 8. API / Error Mapping

API는 `docs/api-specification.md`의 error code를 따른다.

| Situation | HTTP | Code |
| --- | --- | --- |
| Missing token | 401 | `AUTH_MISSING_TOKEN` |
| Invalid token | 401 | `AUTH_INVALID_TOKEN` |
| Expired token | 401 | `AUTH_EXPIRED_TOKEN` |
| Missing scope | 403 | `FORBIDDEN_SCOPE` |
| Unsupported city | 400 | `INVALID_CITY` |
| Invalid request shape | 400 | `INVALID_REQUEST` |
| Not enough places | 422 | `INSUFFICIENT_PLACES` |
| No feasible schedule | 422 | `NO_FEASIBLE_ITINERARY` |

## 9. Security Notes

- `alg=none` token은 허용하지 않는다.
- issuer/audience 검증을 생략하지 않는다.
- JWKS fetch 실패 시 인증 실패로 처리한다.
- test token 우회는 test 환경에만 둔다.
- 인증된 principal을 로그에 남길 때 token 원문은 기록하지 않는다.

## 10. Rollback Strategy

MVP 구현은 DB migration이 없으므로 rollback은 코드 되돌리기 중심이다.

Keycloak 설정 변경은 문서화된 realm/client/scope 값으로 되돌릴 수 있어야 한다.

## 11. Overengineering Guardrails

이번 구현에서 만들지 않는다.

- repository interface
- service registry
- event bus
- workflow abstraction
- DB transaction abstraction
- multi-provider auth abstraction
- generic rule engine

필요한 경계만 둔다.

- API boundary
- Auth boundary
- Planner boundary
- Seed catalog boundary
