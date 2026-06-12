# Travel Mate - MVP API Specification

## 1. Purpose

이 문서는 Travel Mate MVP API 계약을 정의한다.

제품 범위는 [MVP PRD](./prd.md)를 기준으로 한다. MVP API는 일본 여행 일정 생성 하나에 집중한다. 로그인/인증/인가는 Keycloak까지만 포함한다. 사용자 프로필, 즐겨찾기, 알림, 캘린더 연동, API Gateway, Rate Limiting은 MVP 범위가 아니다.

## 2. Base URL

```text
Local: http://localhost:8000/api/v1
```

운영 URL은 MVP 구현 및 배포 방식이 정해진 뒤 확정한다.

## 3. Authentication

MVP API는 Keycloak OIDC access token을 요구한다.

클라이언트는 Keycloak 로그인 플로우를 통해 access token을 발급받고, Travel Mate API 요청에 다음 헤더를 포함한다.

```http
Authorization: Bearer <keycloak_access_token>
```

API 서버는 다음을 검증한다.

- token signature
- issuer
- audience 또는 client id
- expiry
- 일정 생성 API 호출에 필요한 role 또는 scope

MVP는 자체 회원가입, 비밀번호 관리, refresh token 발급, OAuth callback 처리를 구현하지 않는다. 해당 기능은 Keycloak이 담당한다.

### 3.1 Keycloak MVP Assumptions

| Item | Value |
| --- | --- |
| Realm | `travel-mate` |
| Client | `travel-mate-api` |
| Required role or scope | `itinerary:generate` |
| Token type | JWT access token |

정확한 realm/client 이름은 구현 설계 단계에서 변경할 수 있지만, API 계약은 Keycloak OIDC 기반 Bearer token 검증을 전제로 한다.

## 4. Common Response Format

### 4.1 Success

```json
{
  "success": true,
  "data": {}
}
```

### 4.2 Error

```json
{
  "success": false,
  "error": {
    "code": "INVALID_CITY",
    "message": "Unsupported city: sapporo",
    "details": {
      "supportedCities": ["tokyo", "osaka", "kyoto"]
    }
  }
}
```

### 4.3 Error Codes

| HTTP Status | Code | Description |
| --- | --- | --- |
| 400 | `INVALID_REQUEST` | 요청 구조가 유효하지 않음 |
| 400 | `INVALID_CITY` | 지원하지 않는 도시 |
| 400 | `INVALID_STAY_DAYS` | 도시별 체류일수가 유효하지 않음 |
| 400 | `INVALID_BASE` | 숙소 또는 출발지 정보가 유효하지 않음 |
| 400 | `INVALID_INTERESTS` | 지원하지 않는 관심사 |
| 400 | `INVALID_TRAVEL_INTENSITY` | 지원하지 않는 여행강도 |
| 401 | `AUTH_MISSING_TOKEN` | Authorization 헤더가 없음 |
| 401 | `AUTH_INVALID_TOKEN` | 토큰이 유효하지 않음 |
| 401 | `AUTH_EXPIRED_TOKEN` | 토큰이 만료됨 |
| 403 | `FORBIDDEN_SCOPE` | 일정 생성 권한이 없음 |
| 422 | `INSUFFICIENT_PLACES` | 조건에 맞는 장소가 부족함 |
| 422 | `NO_FEASIBLE_ITINERARY` | 영업시간/휴무일 제약상 실행 가능한 일정 생성 실패 |
| 500 | `INTERNAL_ERROR` | 서버 내부 오류 |

## 5. Endpoint Summary

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/itineraries/generate` | 일본 여행 일정 생성 |

## 6. Generate Itinerary

```http
POST /api/v1/itineraries/generate
Content-Type: application/json
Authorization: Bearer <keycloak_access_token>
```

### 6.1 Request Body

```json
{
  "cities": [
    {
      "code": "tokyo",
      "stayDays": 3,
      "base": {
        "name": "Shibuya accommodation",
        "areaTag": "shibuya",
        "latitude": 35.658,
        "longitude": 139.7016
      }
    }
  ],
  "interests": ["food", "shopping", "culture"],
  "travelIntensity": "normal"
}
```

### 6.2 Request Fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `cities` | array | Yes | 여행할 일본 도시 목록. 1개 이상 |
| `cities[].code` | string | Yes | 도시 코드. MVP: `tokyo`, `osaka`, `kyoto` |
| `cities[].stayDays` | number | Yes | 해당 도시 체류일수. 1 이상 |
| `cities[].base` | object | Yes | 해당 도시의 숙소 또는 일별 출발지 |
| `cities[].base.name` | string | Yes | 숙소/출발지 이름 |
| `cities[].base.areaTag` | string | Yes | seed 데이터와 매칭할 지역 태그 |
| `cities[].base.latitude` | number | No | 위도 |
| `cities[].base.longitude` | number | No | 경도 |
| `interests` | string[] | Yes | 관심사 목록 |
| `travelIntensity` | string | Yes | 여행강도 |

### 6.3 Supported Values

#### Cities

| Code | Name |
| --- | --- |
| `tokyo` | Tokyo |
| `osaka` | Osaka |
| `kyoto` | Kyoto |

#### Interests

초기 관심사 값:

- `food`
- `shopping`
- `culture`
- `landmark`
- `nature`

#### Travel Intensity

| Value | Meaning |
| --- | --- |
| `relaxed` | 여유로운 일정 |
| `normal` | 보통 강도 |
| `packed` | 촘촘한 일정 |

### 6.4 Response Body

```json
{
  "success": true,
  "data": {
    "itineraryId": "generated_20260612_001",
    "summary": {
      "totalDays": 3,
      "cities": ["tokyo"],
      "interests": ["food", "shopping", "culture"],
      "travelIntensity": "normal"
    },
    "days": [
      {
        "day": 1,
        "city": "tokyo",
        "base": {
          "name": "Shibuya accommodation",
          "areaTag": "shibuya"
        },
        "activities": [
          {
            "type": "place",
            "placeId": "tokyo_meiji_jingu",
            "name": "Meiji Jingu",
            "category": "culture",
            "areaTag": "harajuku",
            "startTime": "09:30",
            "endTime": "11:00",
            "stayMinutes": 90
          },
          {
            "type": "travel",
            "from": "Meiji Jingu",
            "to": "Omotesando",
            "estimatedMinutes": 15
          },
          {
            "type": "place",
            "placeId": "tokyo_omotesando",
            "name": "Omotesando",
            "category": "shopping",
            "areaTag": "omotesando",
            "startTime": "11:15",
            "endTime": "13:00",
            "stayMinutes": 105
          },
          {
            "type": "return",
            "from": "Omotesando",
            "to": "Shibuya accommodation",
            "estimatedMinutes": 20,
            "arrivalTime": "19:30"
          }
        ],
        "feasibility": {
          "openingHoursChecked": true,
          "closedDaysChecked": true,
          "travelTimesIncluded": true,
          "returnsToBase": true
        }
      }
    ]
  }
}
```

### 6.5 Response Fields

| Field | Type | Description |
| --- | --- | --- |
| `itineraryId` | string | 생성된 일정 식별자. MVP에서는 저장 보장을 의미하지 않음 |
| `summary.totalDays` | number | 전체 여행 일수 |
| `summary.cities` | string[] | 일정에 포함된 도시 |
| `summary.interests` | string[] | 반영된 관심사 |
| `summary.travelIntensity` | string | 반영된 여행강도 |
| `days[]` | array | 일자별 일정 |
| `days[].day` | number | 1부터 시작하는 일차 |
| `days[].city` | string | 해당 일자의 도시 |
| `days[].base` | object | 해당 일자의 숙소 또는 출발지 |
| `days[].activities[]` | array | 방문/이동/복귀 활동 목록 |
| `activities[].type` | string | `place`, `travel`, `return` |
| `activities[].placeId` | string | seed 장소 ID. `place` 타입에만 존재 |
| `activities[].startTime` | string | `HH:mm` 형식 |
| `activities[].endTime` | string | `HH:mm` 형식 |
| `activities[].estimatedMinutes` | number | 이동 예상 시간 |
| `feasibility` | object | 실행 가능성 검증 결과 |

## 7. Single-City Behavior

도시가 1개이면 전체 여행일을 해당 도시 안에서 구성한다.

요구사항:

- 숙소 또는 출발지에서 시작한다.
- 관심사와 일치하는 장소를 우선 배치한다.
- 여행강도에 따라 하루 방문지 수를 조절한다.
- 영업시간과 휴무일을 반영한다.
- 예상 이동시간을 포함한다.
- 하루 일정은 숙소 또는 출발지 복귀로 끝난다.

## 8. Multi-City Behavior

도시가 2개 이상이면 `cities` 배열 순서를 도시 간 이동 순서로 사용한다.

요구사항:

- 각 도시의 `stayDays`만큼 일정을 생성한다.
- 각 도시의 `base`를 해당 도시 일정의 시작/복귀 기준으로 사용한다.
- 도시 간 이동은 실시간 예약/가격 조회 없이 추정 이동 블록으로 표현할 수 있다.
- 도시 간 이동 블록의 정확한 표현은 상세 설계 단계에서 확정한다.

## 9. Feasibility Rules

생성된 일정은 다음을 만족해야 한다.

- 휴무일인 장소를 방문지로 배치하지 않는다.
- 영업시간 밖에 장소를 배치하지 않는다.
- 장소별 권장 체류시간을 확보한다.
- 방문지 간 이동시간을 시간표에 반영한다.
- 각 일자는 숙소 또는 출발지 복귀를 포함한다.

MVP는 하루 총 이동시간 상한이나 하루 총 도보거리 상한을 필수 검증으로 두지 않는다.

## 10. Out Of Scope API

다음 API는 MVP에서 제공하지 않는다.

- 사용자 프로필 API
- 즐겨찾기 API
- 장소 검색 API
- 장소 수집 API
- 항공권 조회 API
- 숙박 예약 조회 API
- 일정 저장/수정/삭제 API
- 일정 공유 API
- 캘린더 연동 API
- 알림 API

로그인 화면, OAuth redirect, token 발급/갱신은 Travel Mate API가 아니라 Keycloak이 제공한다.

## 11. Future API Candidates

MVP 이후 검토할 수 있는 API:

- `GET /api/v1/supported-cities`
- `GET /api/v1/place-seeds`
- `POST /api/v1/itineraries`
- `GET /api/v1/itineraries/{id}`
- `PATCH /api/v1/itineraries/{id}`
- `POST /api/v1/itineraries/{id}/share`
- `POST /api/v1/itineraries/{id}/calendar-sync`
