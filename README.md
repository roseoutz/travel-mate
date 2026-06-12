# Travel Mate

Travel Mate는 일본 여행 일정을 자동 생성하는 API를 목표로 하는 개인 프로젝트다.

현재 단계는 MVP API의 초기 구현이다. 기존 대형 MSA 구상은 MVP 확정 사항이 아니다.

## MVP Direction

MVP는 사용자가 일본 내 도시, 도시별 체류일수, 숙소 또는 출발지, 관심사, 여행강도를 입력하면 일자별 시간대, 방문 순서, 예상 이동시간, 숙소/출발지 복귀를 포함한 실행 가능한 일정을 생성하는 API를 목표로 한다.

초기 장소 데이터는 외부 유료 API나 크롤링 대신 도쿄, 오사카, 교토의 curated seed 데이터로 직접 관리한다. 로그인/인증/인가는 Keycloak OIDC와 Bearer token 검증까지만 포함한다.

## Documents

- [MVP PRD](./docs/prd.md)
- [MVP Architecture](./docs/architecture.md)
- [MVP Tech Stack](./docs/tech-stack.md)
- [MVP API Specification](./docs/api-specification.md)
- [Deferred Batch Pipeline](./docs/batch-pipeline.md)
- [MVP Implementation Design](./docs/design/mvp-implementation/overview.md)

## Current Scope

In scope:

- 일본 여행 일정 생성 MVP 기획
- curated seed 장소 데이터 전략
- 단일 도시/다도시 일정 생성 범위
- 영업시간/휴무일 기반 실행 가능성 기준
- Keycloak 기반 로그인/인증/인가
- MVP API 요청/응답 계약

Out of scope for MVP:

- 항공권 조회
- 숙박 예약 조회
- 일정 공유
- 자체 사용자 프로필/선호 설정 관리
- 복잡한 RBAC/관리자 권한 체계
- Google Places/Maps를 주요 장소 데이터 소스로 사용
- OSM/Nominatim 공개 API를 핵심 장소 데이터 소스로 사용
- 대형 MSA, Kafka, Temporal, EKS/Istio 기반 운영 구조

## Implementation Status

Root `pyproject.toml`은 Travel Mate MVP 패키지 기준으로 정리되어 있다.

구현 설계 초안은 `docs/design/mvp-implementation/`에 있다.

## Development

Install dependencies:

```bash
uv sync --extra dev
```

Run tests:

```bash
uv run pytest
```

Run the API locally:

```bash
uv run uvicorn travel_mate.main:app --reload
```

The itinerary endpoint requires a Keycloak Bearer token unless the auth dependency is overridden in tests.
