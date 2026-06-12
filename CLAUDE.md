# Travel Mate - Project Instructions

## Project Status

Travel Mate는 현재 `curated seed 기반 일본 여행 일정 생성 API` MVP를 구현하는 단계다.

기존 대형 MSA 구상은 MVP 확정 사항이 아니다. 제품 범위와 문서 기준은 `docs/prd.md`를 최우선으로 따른다.

## Source Of Truth

문서를 읽을 때 우선순위:

1. `docs/prd.md` - MVP 제품 범위
2. `docs/architecture.md` - MVP 아키텍처 방향
3. `docs/tech-stack.md` - MVP 기술 스택
4. `docs/api-specification.md` - MVP API 계약
5. `docs/batch-pipeline.md` - 후속 배치 파이프라인 후보
6. `docs/design/mvp-implementation/` - MVP 구현 설계와 작업 분해

## MVP Summary

MVP 목표:

- 일본 여행 일정 생성 API
- 사용자가 일본 내 도시를 1개 이상 선택
- 단일 도시와 다도시 여행 모두 지원
- 도시별 체류일수, 숙소/출발지, 관심사, 여행강도 입력
- 시간대, 방문 순서, 예상 이동시간, 숙소/출발지 복귀를 포함한 일정 출력
- 장소별 영업시간과 휴무일 반영
- 도쿄, 오사카, 교토의 curated seed 데이터로 시작
- Keycloak 기반 로그인/인증/인가 포함

## MVP Non-Goals

다음 항목은 MVP 확정 사항이 아니며, 후속 로드맵으로만 취급한다.

- Microservice Architecture
- gRPC 내부 통신
- Kong API Gateway
- Kafka 이벤트 처리
- Temporal Workflow
- EKS/Istio 운영 인프라
- Elasticsearch 장소 검색
- Redis 캐시
- Google Places/Maps를 주요 장소 데이터 소스로 사용
- OSM/Nominatim 공개 API를 핵심 장소 데이터 소스로 사용
- OpenAI/Claude/LLM 필수 사용
- 항공권 조회
- 숙박 예약 조회
- 일정 공유
- 자체 사용자 프로필/선호 설정 관리
- 복잡한 RBAC/관리자 권한 체계
- 외부 API 기반 대량 장소 수집
- 크롤링/학습 파이프라인

## Architecture Direction

MVP는 작은 단일 API 서버로 시작한다.

현재 방향:

- HTTP JSON API
- FastAPI 후보
- Pydantic 기반 요청/응답 검증 후보
- Keycloak OIDC + Bearer JWT 검증
- 직접 관리하는 seed 데이터
- deterministic planner 우선
- stateless generation 우선

상세 패키지 구조, Python 버전, seed 파일 포맷, DB 도입 여부, 테스트 명령은 다음 설계 단계에서 확정한다.

현재 구현 설계 초안은 `docs/design/mvp-implementation/`에 있다.

## Coding Conventions

구현 단계에서 별도 결정이 없으면 다음 기준을 따른다.

- Python 코드는 타입 힌트를 사용한다.
- public API에는 필요한 경우 Google 스타일 docstring을 사용한다.
- 파일/모듈은 `snake_case`, 클래스는 `PascalCase`, 함수/변수는 `snake_case`를 사용한다.
- REST URL은 `kebab-case`를 사용한다.
- 불필요한 추상화보다 작은 모듈과 명확한 테스트를 우선한다.
- domain 성격의 일정 생성 규칙은 FastAPI, DB, 외부 API에 직접 의존하지 않게 둔다.

## Testing Expectations

MVP 구현 시 우선 테스트할 항목:

- seed 데이터 스키마 검증
- Keycloak token 누락/만료/권한 부족 검증
- 지원 도시 검증
- 단일 도시 일정 생성
- 다도시 일정 생성
- 영업시간 검증
- 휴무일 검증
- 여행강도별 방문지 수 조절
- 숙소/출발지 복귀 포함 여부

## Current Repository Note

현재 root `pyproject.toml`은 Travel Mate MVP 패키지 기준으로 정리되어 있다.

기존 대형 MSA 설계가 구현되어 있다고 판단하지 않는다.

## Project Commands

- Install: `uv sync --extra dev`
- Test: `uv run pytest`
- Run API: `uv run uvicorn travel_mate.main:app --reload`

## Git

브랜치, 커밋, PR, 배포 흐름은 상위 workspace의 Release Base Flow 규칙을 따른다.
