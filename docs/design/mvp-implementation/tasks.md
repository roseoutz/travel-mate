# Travel Mate MVP Implementation - Task Breakdown

## 1. Decomposition Strategy

작업은 문서/설정/인증/도메인 규칙/API 연결 순서로 나눈다.

각 task는 독립적으로 리뷰 가능한 논리 변경을 목표로 한다. 실제 커밋 전 Jira 키가 없으면 커밋 메시지의 `[NO-JIRA]`는 임시 표기로만 사용한다.

## 2. Parallel Work Decision

권장: Task 1 이후 제한적 병렬 진행.

이유:

- repo가 pre-bootstrap 상태라 초기 패키지 구조와 dependency 결정이 모든 후속 작업의 전제다.
- Task 1 완료 후에는 API schema, auth boundary, seed schema가 서로 다른 파일 영역을 소유한다.
- 현재 로컬 브랜치가 `develop`뿐이고 작업트리가 dirty이므로 git worktree 병렬 브랜치 생성은 보류한다.
- 같은 작업트리 안에서는 파일 소유권을 분리한 worker 병렬 작업만 허용한다.

병렬 lane:

| Lane | Task | Write Scope |
| --- | --- | --- |
| API Contract | Task 2 | `src/travel_mate/schemas/**`, `src/travel_mate/api/error_handlers.py`, `tests/api/**` |
| Auth | Task 3 | `src/travel_mate/auth/**`, `src/travel_mate/api/dependencies.py`, `tests/auth/**` |
| Seed | Task 4 | `src/travel_mate/seed/**`, `src/travel_mate/data/**`, `tests/seed/**` |

순차 lane:

```text
Task 1 -> (Task 2 || Task 3 || Task 4) -> Task 5 -> Task 6 -> Task 7 -> Task 8
```

## 3. Tasks

### Task 1. Project Bootstrap

- 목적: 템플릿 프로젝트를 Travel Mate API 프로젝트로 전환한다.
- 변경 파일 후보: `pyproject.toml`, `src/travel_mate/**`, `tests/**`, `README.md`
- 완료 기준: package name, Python version, core dependencies, test command가 정리된다.
- RED/GREEN: `pytest`가 빈 테스트 또는 smoke test로 실행된다.
- 의존 Task: 없음
- 병렬 가능 여부: 불가
- 예상 커밋 메시지: `[NO-JIRA]Travel Mate MVP 프로젝트 부트스트랩`
- rollback: `pyproject.toml`과 새 package 파일 되돌리기
- status: completed

### Task 2. API Schema And Error Contract

- 목적: itinerary generation request/response/error schema를 코드로 정의한다.
- 변경 파일 후보: `src/travel_mate/schemas/itinerary.py`, `src/travel_mate/api/error_handlers.py`, `tests/api/**`
- 완료 기준: `docs/api-specification.md`의 request/response/error code와 schema가 일치한다.
- RED/GREEN: invalid city, invalid stay days, invalid travel intensity schema tests
- 의존 Task: Task 1
- 병렬 가능 여부: 제한적 가능. Task 3과 파일 충돌이 없을 때만 가능
- 예상 커밋 메시지: `[NO-JIRA]일정 생성 API 스키마와 에러 계약 정의`
- rollback: schema/error handler 파일 되돌리기
- status: completed

### Task 3. Keycloak Auth Boundary

- 목적: Keycloak OIDC Bearer token 검증 boundary를 구현한다.
- 변경 파일 후보: `src/travel_mate/auth/**`, `src/travel_mate/api/dependencies.py`, `tests/auth/**`
- 완료 기준: token 누락, invalid, expired, missing scope가 401/403으로 매핑된다.
- RED/GREEN: JWKS/test key 기반 auth unit tests
- 의존 Task: Task 1
- 병렬 가능 여부: 제한적 가능. API dependency wiring 전까지 Task 2와 병렬 가능
- 예상 커밋 메시지: `[NO-JIRA]Keycloak Bearer token 인증 경계 추가`
- rollback: auth package와 dependency wiring 되돌리기
- status: completed

### Task 4. Curated Seed Schema And Data

- 목적: Tokyo/Osaka/Kyoto place seed와 travel time seed의 스키마를 만든다.
- 변경 파일 후보: `src/travel_mate/seed/**`, `src/travel_mate/data/**`, `tests/seed/**`
- 완료 기준: 필수 필드 누락, 잘못된 opening hours, closed days 검증 실패가 테스트된다.
- RED/GREEN: seed schema validation tests
- 의존 Task: Task 1
- 병렬 가능 여부: 제한적 가능. Planner 모델 확정 전까지 seed schema만 독립 가능
- 예상 커밋 메시지: `[NO-JIRA]일본 도시 curated seed 스키마 추가`
- rollback: seed/data 파일 되돌리기
- status: completed

### Task 5. Feasibility Rules

- 목적: 영업시간, 휴무일, 권장 체류시간 검증 규칙을 구현한다.
- 변경 파일 후보: `src/travel_mate/planner/feasibility.py`, `src/travel_mate/planner/models.py`, `tests/planner/test_feasibility.py`
- 완료 기준: 영업시간 밖 배치, 휴무일 배치, 체류시간 부족 케이스가 실패한다.
- RED/GREEN: feasibility unit tests
- 의존 Task: Task 4
- 병렬 가능 여부: 불가
- 예상 커밋 메시지: `[NO-JIRA]일정 실행 가능성 검증 규칙 추가`
- rollback: planner feasibility 파일 되돌리기
- status: completed

### Task 6. Deterministic Itinerary Planner

- 목적: 단일 도시/다도시 deterministic planner를 구현한다.
- 변경 파일 후보: `src/travel_mate/planner/planner.py`, `src/travel_mate/planner/travel_time.py`, `tests/planner/**`
- 완료 기준: 도쿄 3일 단일 도시 샘플과 도쿄+교토 다도시 샘플이 생성된다.
- RED/GREEN: single-city, multi-city, insufficient places tests
- 의존 Task: Task 4, Task 5
- 병렬 가능 여부: 불가
- 예상 커밋 메시지: `[NO-JIRA]단일 도시와 다도시 일정 생성기 구현`
- rollback: planner implementation 되돌리기
- status: completed

### Task 7. Generate Itinerary Endpoint

- 목적: auth, schema, seed catalog, planner를 `POST /api/v1/itineraries/generate`로 연결한다.
- 변경 파일 후보: `src/travel_mate/main.py`, `src/travel_mate/api/routes/itineraries.py`, `tests/api/test_generate_itinerary.py`
- 완료 기준: 인증된 요청은 일정 응답을 받고, 인증 실패/권한 실패/입력 실패는 문서화된 에러로 반환된다.
- RED/GREEN: API contract tests with auth dependency
- 의존 Task: Task 2, Task 3, Task 6
- 병렬 가능 여부: 불가
- 예상 커밋 메시지: `[NO-JIRA]일정 생성 API 엔드포인트 연결`
- rollback: route wiring 되돌리기
- status: completed

### Task 8. Documentation Sync

- 목적: 구현된 package 구조, 실행 명령, 테스트 명령을 README/CLAUDE/docs에 반영한다.
- 변경 파일 후보: `README.md`, `CLAUDE.md`, `docs/tech-stack.md`, `docs/api-specification.md`
- 완료 기준: 문서의 실행/테스트/구조 설명이 코드와 일치한다.
- RED/GREEN: 기존 테스트 GREEN, `git diff --check`
- 의존 Task: Task 7
- 병렬 가능 여부: 불가
- 예상 커밋 메시지: `[NO-JIRA]MVP 구현 문서 동기화`
- rollback: 문서 변경 되돌리기
- status: completed

## 4. Suggested PR Slice

첫 PR은 Task 1~4까지로 끊는 것을 권장한다.

이유:

- 프로젝트 부트스트랩, API 계약, 인증 boundary, seed schema까지는 planner 없이도 독립 검증 가능하다.
- Task 5~7은 실제 일정 생성 동작이 들어가므로 두 번째 PR로 나누는 편이 리뷰가 쉽다.

## 5. Dependency Order

```text
Task 1
  ├─ Task 2 (parallel)
  ├─ Task 3 (parallel)
  └─ Task 4 (parallel)
       └─ Task 5
            └─ Task 6
                 └─ Task 7
                      └─ Task 8
```
