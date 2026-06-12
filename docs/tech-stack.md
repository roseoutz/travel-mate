# Travel Mate - MVP Tech Stack

## 1. Purpose

이 문서는 Travel Mate MVP의 기술 스택을 정의한다.

제품 범위는 [MVP PRD](./prd.md)를 기준으로 한다. MVP는 curated seed 기반 일본 여행 일정 생성 API를 검증하는 단계이며, 기존 문서에 있던 대형 MSA/클라우드 운영 스택은 후속 로드맵으로 내린다.

## 2. MVP Stack Principles

- 개인 프로젝트 비용을 낮춘다.
- 외부 유료 API를 핵심 동작 경로에 두지 않는다.
- 작은 단일 API 서버로 시작한다.
- 데이터 수집 자동화보다 직접 관리 가능한 seed 데이터를 우선한다.
- 상세 설계 전에는 불필요한 인프라를 확정하지 않는다.

## 3. MVP Runtime Stack

| Area | Technology | MVP Role |
| --- | --- | --- |
| Language | Python 3.12+ | API 서버와 일정 생성 로직 |
| Package Manager | uv | dependency sync, virtualenv, command runner |
| Web Framework | FastAPI | HTTP JSON API |
| Validation | Pydantic v2 | 요청/응답 스키마 검증 |
| ASGI Server | Uvicorn | 로컬 실행 서버 |
| Auth Provider | Keycloak | OIDC 로그인, access token 발급, 최소 role/scope 관리 |
| JWT Validation | TBD | Keycloak JWKS 기반 Bearer token 검증 |
| HTTP Client | httpx | 후속 외부 API 검증 연동 시 사용 |
| Testing | pytest | 일정 생성 규칙 검증 |

현재 root `pyproject.toml`은 Travel Mate MVP 패키지 기준으로 정리되어 있다.

## 4. MVP Data Stack

| Area | Technology | MVP Role |
| --- | --- | --- |
| Place Seed | JSON or YAML files | 도쿄/오사카/교토 장소 seed 직접 관리 |
| Travel Time Seed | JSON or YAML files | 지역 태그 간 추정 이동시간 또는 단순 매트릭스 |
| Generated Itinerary Storage | None by default | 요청 즉시 생성 후 응답하는 stateless API |

MVP는 PostgreSQL, Redis, Elasticsearch를 필수로 사용하지 않는다. 일정 저장, 검색, 캐시가 실제 요구로 확정되면 후속 단계에서 추가한다.

## 5. MVP Planning Logic

MVP의 일정 생성은 LLM 호출을 필수로 하지 않는다.

초기 구현 후보는 deterministic planner이다.

- 관심사와 장소 태그 매칭
- 여행강도별 하루 방문지 수 조절
- 영업시간/휴무일 검증
- 권장 체류시간 반영
- seed 기반 이동시간 반영
- 숙소 또는 출발지 복귀 포함

LLM은 장소 설명 생성, 일정 대안 추천, 자연어 입력 파싱 같은 후속 기능에서 다시 검토한다.

## 6. External APIs

MVP 핵심 경로에서는 외부 장소/지도 API를 필수 의존성으로 두지 않는다.

| API | MVP Status | Reason |
| --- | --- | --- |
| Google Places | Deferred | 비용과 약관 리스크가 있으므로 주요 장소 데이터 소스로 사용하지 않음 |
| Google Directions | Deferred | MVP는 seed 기반 이동시간 추정으로 시작 |
| Google Calendar | Deferred | 캘린더 연동은 일정 생성 품질 검증 이후 검토 |
| OSM/Nominatim public API | Deferred | 핵심 장소 데이터 소스나 대량 조회 용도로 사용하지 않음 |
| OpenAI / Claude / other LLM | Deferred | 개인 프로젝트 비용 통제를 위해 MVP 필수 경로에서 제외 |

외부 API는 후속 단계에서 "선택적 검증 연동" 또는 "데이터 보강" 용도로 다시 평가한다.

## 7. MVP Architecture Stack

| Area | MVP Choice | Notes |
| --- | --- | --- |
| Deployment Unit | Single API app | MSA 분리 전 단일 앱으로 검증 |
| API Protocol | REST over HTTP JSON | gRPC는 후속 분리 단계에서 검토 |
| Auth | Keycloak OIDC | 로그인/인증/인가는 Keycloak까지만 포함 |
| Background Jobs | None for MVP | 배치 수집/스케줄링은 out of scope |
| Search Engine | None for MVP | seed 데이터 규모가 작으므로 메모리/파일 조회로 충분 |
| Cache | None for MVP | 성능 병목 확인 전 도입하지 않음 |

## 8. Deferred Stack

다음 기술은 MVP 확정 사항이 아니다.

| Technology | Later Use Case |
| --- | --- |
| PostgreSQL | 일정 저장, 사용자별 이력, 장소 데이터 관리 |
| SQLAlchemy / Alembic | DB 도입 이후 ORM/마이그레이션 |
| Redis | 응답 캐시, 외부 API 캐시 |
| Elasticsearch | 장소 수가 커진 뒤 검색/지리 검색 |
| Kong | API Gateway와 Rate Limiting |
| gRPC / Buf | 서비스 분리 이후 내부 통신 |
| Kafka | 비동기 이벤트 처리 |
| Temporal | 긴 배치/스케줄 워크플로우 |
| Docker | 로컬/배포 환경 표준화 |
| AWS EKS | 실제 운영 배포 |
| Istio | 서비스 메시, mTLS, 트래픽 관리 |
| ArgoCD | GitOps 배포 |
| FCM | 알림 기능 |

## 9. Development Quality

MVP 구현 단계에서 유지할 품질 기준:

- 일정 생성 규칙은 테스트로 검증한다.
- Keycloak token 누락/만료/권한 부족 케이스를 테스트한다.
- seed 데이터 스키마는 명시적으로 검증한다.
- 영업시간/휴무일 검증 실패 케이스를 테스트한다.
- 단일 도시와 다도시 요청을 모두 테스트한다.
- 샘플 요청/응답은 API 문서와 테스트 fixture가 일치해야 한다.

## 10. Commands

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

## 11. Tech Stack Decisions To Revisit

다음 설계 단계에서 확정할 항목:

- local Keycloak 실행 방식
- 일정 저장 여부
- Keycloak realm/client/role 이름
- 실제 seed 장소 목록 확장 기준
