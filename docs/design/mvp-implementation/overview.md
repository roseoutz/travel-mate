# Travel Mate MVP Implementation - Overview

## 1. Purpose

이 문서는 Travel Mate MVP 구현 설계의 기준 문서다.

제품 범위는 `docs/prd.md`, API 계약은 `docs/api-specification.md`를 따른다. 이번 설계는 API 코드 구현 전에 구현 경계, 작업 단위, 테스트 전략을 고정하기 위한 것이다.

## 2. Work Type

- 작업 유형: 신규 기능 설계
- Flow: Full Flow
- 이유: Keycloak 인증/인가, public API contract, seed 데이터 스키마, itinerary planner 구현 구조를 함께 결정한다.
- 구현 여부: 이 문서에서 구현 범위를 고정한 뒤 Task 1~8까지 초기 구현을 진행했다.

## 3. Current Repository Baseline

현재 repo는 pre-bootstrap 상태에 가깝다.

- `pyproject.toml`은 Travel Mate MVP 패키지 기준으로 정리됐다.
- `src/travel_mate/` 패키지가 생성됐다.
- FastAPI app, Keycloak auth boundary, API schemas, seed catalog, deterministic planner가 초기 구현됐다.
- 기존 문서들은 MVP 기준으로 축소되어 있다.
- `docs/design/README.md`는 없다. 따라서 설계 문서는 `docs/design/mvp-implementation/` 아래에 둔다.

## 4. Goal

MVP 구현은 다음을 만족하는 단일 API 서버를 목표로 한다.

- Keycloak OIDC access token을 검증한다.
- 인증된 사용자가 일본 여행 일정 생성 API를 호출한다.
- 도쿄, 오사카, 교토의 curated seed 데이터를 읽는다.
- 사용자의 도시/체류일수/숙소 또는 출발지/관심사/여행강도 입력을 검증한다.
- 영업시간과 휴무일을 반영한 일자별 실행 가능 일정을 반환한다.
- 대형 MSA, DB, Kafka, Temporal, Elasticsearch, Google Places/Maps 연동 없이 시작한다.

## 5. Non-Goals

이번 MVP 구현 설계의 비목표:

- 항공권 조회
- 숙박 예약 조회
- 일정 공유
- 일정 저장/수정/삭제
- 사용자 프로필/선호 설정 CRUD
- 자체 회원가입/비밀번호 관리
- 복잡한 RBAC/관리자 권한
- API Gateway/Kong 인증 위임
- DB schema 설계
- 외부 장소 API 대량 수집
- 크롤링/학습 파이프라인
- MSA 분리

## 6. Impact Analysis

### 6.1 Public API

영향 있음.

- `POST /api/v1/itineraries/generate`
- `Authorization: Bearer <keycloak_access_token>` 필수
- 400/401/403/422/500 에러 계약 필요

### 6.2 Permission

영향 있음.

- Keycloak token 검증
- 일정 생성 권한 role/scope 확인
- MVP 기준 required scope: `itinerary:generate`

### 6.3 DB / Transaction

영향 없음.

MVP는 stateless generation과 파일 기반 seed 데이터를 전제로 한다. DB, migration, transaction boundary는 이번 설계에서 제외한다.

### 6.4 External Integration

영향 있음.

- Keycloak JWKS endpoint 또는 local JWKS 설정이 필요하다.
- Google Places/Maps, OSM/Nominatim, OpenAI/Claude는 MVP 핵심 경로에 넣지 않는다.

### 6.5 Tests

영향 있음.

- Auth unit tests
- API contract tests
- Seed schema tests
- Planner policy tests
- Feasibility rule tests

## 7. Analysis Closure

- 분석 수렴 루프 반복 횟수: 1회
- Closure Gate: 통과
- 코드 분석 결과: 기존 구현은 템플릿 수준이라 보존해야 할 runtime pattern이 없다.
- 요구사항 매핑: PRD/API/Architecture/Tech Stack 문서에 매핑됨
- 구현 전 blocker: 없음

## 8. Assumptions

- Keycloak realm/client/role 이름은 문서 기본값을 사용하되 구현 시 환경변수로 바꿀 수 있게 한다.
- MVP는 API 서버가 직접 JWT를 검증한다.
- seed 데이터는 repo 안의 파일로 시작한다.
- 일정 생성은 deterministic planner로 시작한다.
- 도시 간 이동은 seed 기반 추정 이동시간 또는 단순 추정으로 처리한다.
- generated itinerary는 저장하지 않는다.

## 9. Remaining Unknowns

아래 항목은 구현 시작 시 세부 결정이 필요하지만, 현재 설계를 막지는 않는다.

- local Keycloak 실행 방식을 Docker Compose로 둘지 여부
- 실제 seed 장소 목록의 최소 개수

## 10. Verification Plan Summary

구현 완료 판단은 다음 증거로 한다.

- 단위 테스트 통과
- API contract 테스트 통과
- 인증 실패/권한 실패 테스트 통과
- seed schema validation 테스트 통과
- 도쿄 3일/시부야/맛집·쇼핑·문화/보통 샘플 요청 테스트 통과
- `git diff --check` 통과
