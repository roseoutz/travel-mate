# Travel Mate - MVP PRD

## 1. Goal

Travel Mate의 첫 MVP는 일본 여행 일정을 자동 생성하는 API이다.

사용자가 일본 내 도시, 도시별 체류일수, 숙소 또는 일별 출발지, 관심사, 여행 강도를 입력하면 API는 일자별 시간대, 방문 순서, 예상 이동시간, 숙소 또는 출발지 복귀까지 포함한 실행 가능한 일정을 생성한다.

이번 PRD는 기존 대형 MSA 구상을 개인 프로젝트 MVP 기준으로 축소하고, 이후 상세 설계의 기준이 되는 제품 범위를 고정한다.

## 2. Background

초기 아이디어는 관광명소 데이터 수집, AI 일정 생성, GIS, Google Maps 최적 경로, 항공권/숙박 조회, 일정 공유까지 포함하는 넓은 여행 서비스였다.

하지만 개인 프로젝트에서는 비용, 데이터 확보, 외부 API 약관, 구현 복잡도가 큰 리스크다. 따라서 첫 번째 목표는 외부 유료 API나 대규모 수집 파이프라인보다 작은 curated seed 데이터를 직접 관리하면서 실제 일본 여행 계획에 쓸 수 있는 API를 검증하는 것이다.

## 3. Target Scenario

대표 검증 시나리오:

- 사용자는 일본 여행을 계획한다.
- 사용자는 일본 내 도시를 1개 이상 선택한다.
- 예시 요청은 도쿄 3일, 숙소 시부야, 관심사 맛집/쇼핑/문화, 여행강도 보통이다.
- API는 영업시간과 휴무일을 반영해 하루별 실행 가능한 일정을 반환한다.

## 4. MVP Scope

### 4.1 In Scope

- 일본 여행 일정 생성
- 단일 도시 일정 생성
- 다도시 일정 생성
- 도시별 체류일수 반영
- 숙소 또는 일별 출발지 기준 일정 시작
- 숙소 또는 일별 출발지 복귀 포함
- 관심사 기반 장소 후보 선택
- 여행강도 기반 하루 방문지 수 조절
- 장소별 권장 체류시간 반영
- 장소별 영업시간 및 휴무일 반영
- 방문지 간 예상 이동시간 반영
- curated seed 장소 데이터 직접 관리
- 초기 지원 도시: 도쿄, 오사카, 교토
- Keycloak 기반 로그인
- Keycloak OIDC access token 기반 API 인증
- 일정 생성 API 호출 권한 확인

### 4.2 Out of Scope

- 항공권 조회
- 숙박 예약 조회
- 일정 공유
- 실시간 교통편 예약 또는 가격 조회
- 도시 간 교통편 실시간 검색
- Google Places/Maps를 MVP의 주요 장소 데이터 소스로 사용
- OSM/Nominatim 공개 API를 MVP의 핵심 장소 데이터 소스로 사용
- 외부 API 기반 대량 장소 수집
- 크롤링 기반 장소 수집
- 학습 파이프라인
- 대형 MSA 구현
- Kafka, Temporal, EKS/Istio, API Gateway 도입
- 자체 사용자 프로필/선호 설정 관리
- 복잡한 RBAC/관리자 권한 체계

## 5. Users

초기 사용자는 Keycloak으로 로그인한 일본 여행 준비 사용자다.

MVP는 다중 사용자 운영보다 개인이 실제 여행 준비 과정에서 일정을 생성해보고 품질을 검증하는 데 초점을 둔다. 사용자 프로필, 즐겨찾기, 일정 저장 이력은 MVP 범위가 아니다.

## 6. Auth Scope

MVP는 Keycloak까지만 인증/인가를 포함한다.

필수 범위:

- Keycloak OIDC 로그인 플로우 사용
- 클라이언트는 Keycloak에서 access token을 발급받는다.
- API는 `Authorization: Bearer <access_token>` 헤더를 요구한다.
- API는 token issuer, audience/client, expiry, signature를 검증한다.
- API는 일정 생성 API를 호출할 수 있는 최소 role 또는 scope를 확인한다.

MVP에서 직접 구현하지 않는 범위:

- 자체 회원가입/비밀번호 관리
- 자체 OAuth provider 구현
- 사용자 프로필 CRUD
- 여행 선호 설정 저장
- 관리자 콘솔
- 복잡한 역할/권한 매트릭스
- API Gateway 기반 인증 위임

## 7. API Input

MVP 생성 API의 필수 입력:

| Field | Required | Description |
| --- | --- | --- |
| `cities` | Yes | 일본 내 선택 도시 목록. 각 도시는 체류일수와 숙소/출발지를 함께 가진다. |
| `cities[].stayDays` | Yes | 도시별 체류일수 |
| `cities[].base` | Yes | 해당 도시의 숙소 또는 일별 출발지 |
| `interests` | Yes | 관심사. 예: 맛집, 쇼핑, 문화 |
| `travelIntensity` | Yes | 여행강도. 예: 여유, 보통, 빡빡 |

## 8. API Output

MVP 응답은 다음을 보장해야 한다.

- 일자별 일정
- 시간대별 활동
- 방문지 순서
- 각 장소의 시작/종료 시간
- 장소별 예상 체류시간
- 방문지 간 예상 이동시간
- 숙소 또는 출발지 복귀 일정
- 영업시간/휴무일을 고려한 장소 배치

장소 선정 이유, 대체 후보, 무리한 동선 경고는 MVP 필수 응답이 아니다.

## 9. Single-City And Multi-City Behavior

### 9.1 Single-City Trip

도시가 1개이면 같은 도시 안에서 숙소 또는 출발지를 기준으로 하루 일정을 구성한다.

일정 생성은 도시 내 지역 태그, 장소 카테고리, 권장 체류시간, 영업시간, 휴무일, 예상 이동시간을 고려한다.

### 9.2 Multi-City Trip

도시가 2개 이상이면 도시별 체류일수와 도시 간 이동 순서를 일정에 반영한다.

MVP는 도시 간 교통편의 실시간 예약/가격을 조회하지 않는다. 도시 간 이동은 고정된 추정 이동시간 또는 seed 데이터로 관리되는 이동시간을 사용한다.

## 10. Curated Seed Data

MVP는 외부 API 대량 수집 대신 직접 관리하는 curated seed 데이터를 사용한다.

### 10.1 Initial Cities

초기 지원 도시는 다음으로 시작한다.

- 도쿄
- 오사카
- 교토

### 10.2 Place Seed Schema

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `id` | string | Yes | 내부 장소 ID |
| `city` | string | Yes | 소속 도시 |
| `name` | string | Yes | 장소명 |
| `category` | string | Yes | 장소 카테고리. 예: food, shopping, culture, landmark |
| `interests` | string[] | Yes | 매칭 가능한 관심사 태그 |
| `latitude` | number | Yes | 위도 |
| `longitude` | number | Yes | 경도 |
| `areaTag` | string | Yes | 도시 내 대략적 지역. 예: shibuya, shinjuku |
| `recommendedStayMinutes` | number | Yes | 권장 체류시간 |
| `openingHours` | object | Yes | 요일별 영업시간 |
| `closedDays` | string[] | Yes | 휴무 요일 또는 특정 휴무 규칙 |
| `priority` | number | No | 같은 조건에서 우선 선택할 정도 |
| `notes` | string | No | 사람이 관리하는 보조 설명 |

## 11. Feasibility Rules

MVP 일정은 다음 기준을 만족해야 한다.

- 영업시간 밖에는 장소를 배치하지 않는다.
- 휴무일에는 장소를 배치하지 않는다.
- 장소별 권장 체류시간을 확보한다.
- 방문지 간 예상 이동시간을 일정 시간표에 반영한다.
- 하루 일정은 숙소 또는 출발지에서 시작한다.
- 하루 일정은 숙소 또는 출발지 복귀로 끝난다.
- 여행강도에 따라 하루 방문지 수를 조절한다.

하루 총 이동시간 상한과 하루 총 도보거리 상한은 MVP 필수 기준이 아니다.

## 12. Sample Request

```json
{
  "cities": [
    {
      "code": "tokyo",
      "stayDays": 3,
      "base": {
        "name": "Shibuya accommodation",
        "areaTag": "shibuya",
        "latitude": 35.6580,
        "longitude": 139.7016
      }
    }
  ],
  "interests": ["food", "shopping", "culture"],
  "travelIntensity": "normal"
}
```

## 13. Sample Response

```json
{
  "success": true,
  "data": {
    "itineraryId": "sample_tokyo_3d",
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

## 14. Acceptance Criteria

- PRD는 curated seed 기반 일본 여행 일정 생성 MVP의 목표와 범위를 설명한다.
- PRD는 Keycloak 기반 로그인/인증/인가가 MVP 범위임을 설명한다.
- PRD는 필수 입력과 필수 출력을 정의한다.
- PRD는 단일 도시와 다도시 여행 동작을 구분한다.
- PRD는 초기 지원 도시를 도쿄, 오사카, 교토로 명시한다.
- PRD는 curated place seed 스키마를 정의한다.
- PRD는 영업시간과 휴무일 검증을 필수 조건으로 둔다.
- PRD는 샘플 요청과 샘플 응답을 포함한다.
- PRD는 항공권, 숙박 예약, 공유, 실시간 가격/예약, 외부 API 대량 수집, 크롤링, 대형 MSA, 자체 사용자 프로필, 복잡한 RBAC를 MVP 제외 범위로 명시한다.

## 15. Roadmap After MVP

MVP 이후에 검토할 수 있는 항목:

- 장소 데이터 확장
- 외부 장소 API의 선택적 검증 연동
- 실제 대중교통/도보 경로 계산
- 일정 공유
- 사용자 프로필/선호 설정
- 세분화된 권한 모델
- 숙박/항공권 조회
- 캘린더 연동
- Elasticsearch 기반 검색
- 배치 수집 파이프라인
- MSA 분리
- Kafka/Temporal 기반 비동기 처리
- EKS/Istio 운영 인프라
