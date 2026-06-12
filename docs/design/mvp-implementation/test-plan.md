# Travel Mate MVP Implementation - Test Plan

## 1. Purpose

이 문서는 Travel Mate MVP 구현의 테스트 전략을 정의한다.

목표는 인증/인가, seed 데이터, 일정 생성 규칙, API 계약을 구현 초기에 테스트로 고정하는 것이다.

## 2. Test Levels

| Level | Target | Purpose |
| --- | --- | --- |
| Unit | auth, seed, planner | 순수 규칙과 실패 케이스 검증 |
| API Contract | FastAPI route | request/response/error contract 검증 |
| Integration-lite | route + fake auth + fixture seed | MVP happy path 검증 |

실제 Keycloak 서버를 띄우는 end-to-end 테스트는 MVP 첫 구현의 필수 조건으로 두지 않는다. 대신 JWKS/test key 기반 token 검증을 우선한다.

## 3. Auth Tests

### 3.1 Required Cases

- Authorization header 없음 -> 401 `AUTH_MISSING_TOKEN`
- Bearer 형식 아님 -> 401 `AUTH_INVALID_TOKEN`
- signature invalid -> 401 `AUTH_INVALID_TOKEN`
- token expired -> 401 `AUTH_EXPIRED_TOKEN`
- issuer mismatch -> 401 `AUTH_INVALID_TOKEN`
- audience/client mismatch -> 401 `AUTH_INVALID_TOKEN`
- required scope 없음 -> 403 `FORBIDDEN_SCOPE`
- `itinerary:generate` scope 있음 -> principal 생성 성공

### 3.2 Test Strategy

- 외부 Keycloak 서버에 의존하지 않는다.
- 테스트용 RSA key/JWKS fixture를 사용한다.
- JWKS provider는 테스트에서 fake로 주입한다.
- token 원문을 로그에 남기지 않는지 확인한다.

## 4. Seed Data Tests

### 4.1 Place Seed Schema

필수 검증:

- `id` 누락 실패
- `city` 누락 실패
- `name` 누락 실패
- `category` 누락 실패
- `interests` 빈 배열 실패
- `latitude`/`longitude` 범위 오류 실패
- `areaTag` 누락 실패
- `recommendedStayMinutes <= 0` 실패
- `openingHours` 누락 실패
- `closedDays` 형식 오류 실패

### 4.2 Supported Cities

- `tokyo` seed load 성공
- `osaka` seed load 성공
- `kyoto` seed load 성공
- unsupported city는 400 `INVALID_CITY`로 매핑 가능해야 한다.

## 5. Feasibility Tests

필수 검증:

- 영업시간 안 방문은 가능
- 영업시간 밖 방문은 불가능
- 휴무일 방문은 불가능
- 권장 체류시간이 영업 종료 시간을 넘으면 불가능
- 이동시간을 넣으면 다음 장소 시작 시간이 밀린다.
- 하루 마지막에는 base return block이 포함된다.

MVP에서 테스트하지 않는 항목:

- 하루 총 도보거리 상한
- 하루 총 이동시간 상한
- 실시간 대중교통 시간표
- 실시간 영업시간 변동

## 6. Planner Tests

### 6.1 Single City

샘플:

- city: `tokyo`
- stayDays: `3`
- base: `shibuya`
- interests: `food`, `shopping`, `culture`
- intensity: `normal`

기대:

- 총 3일 일정 생성
- 각 day city는 `tokyo`
- 각 day는 base에서 시작하고 return block으로 끝난다.
- activities는 영업시간/휴무일 검증을 통과한다.
- place activities 사이에 travel block이 포함된다.

### 6.2 Multi City

샘플:

- cities: `tokyo` 2일, `kyoto` 2일
- interests: `culture`, `food`
- intensity: `normal`

기대:

- 총 4일 일정 생성
- day 1~2는 `tokyo`, day 3~4는 `kyoto`
- 도시 전환 지점에 inter-city travel block 또는 전환 metadata가 포함된다.
- 각 도시의 base를 해당 도시 일정에 사용한다.

### 6.3 Failure Cases

- 관심사에 맞는 장소 부족 -> 422 `INSUFFICIENT_PLACES`
- 영업시간/휴무일 때문에 배치 불가 -> 422 `NO_FEASIBLE_ITINERARY`
- stayDays가 0 -> 400 `INVALID_STAY_DAYS`
- unsupported city -> 400 `INVALID_CITY`

## 7. API Contract Tests

`POST /api/v1/itineraries/generate` 검증:

- valid token + valid request -> 200 success
- missing token -> 401
- invalid token -> 401
- missing scope -> 403
- invalid body -> 400
- unsupported city -> 400
- insufficient places -> 422
- response shape matches `docs/api-specification.md`

## 8. Regression Fixtures

초기 fixture:

- `tokyo_3d_shibuya_food_shopping_culture_normal.json`
- `tokyo_kyoto_4d_culture_food_normal.json`
- `invalid_missing_auth.json`
- `invalid_unsupported_city.json`
- `invalid_closed_day_only_places.json`

Fixture는 테스트를 구현 세부에 고정하지 않고 API 입력/출력 계약을 고정하는 용도로만 사용한다.

## 9. Security Checklist

- JWT signature 검증 생략 없음
- issuer/audience/expiry 검증 포함
- required scope/role 검증 포함
- token 원문 로그 출력 없음
- test-only auth bypass가 production settings에서 활성화되지 않음
- CORS/open endpoint 정책은 구현 설계에서 명시

## 10. Verification Commands

정확한 명령은 project bootstrap 이후 확정한다.

초기 후보:

```bash
pytest
```

문서 변경 검증:

```bash
git diff --check
```
