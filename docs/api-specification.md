# Travel Mate - API Specification

## Base URL
```
개발: http://localhost:8000/api/v1
운영: https://api.travel-mate.io/api/v1
```

## 인증

모든 API 요청은 `Authorization: Bearer {token}` 헤더 필요 (인증 API 제외).

### 공개 엔드포인트 (인증 불필요)
| 엔드포인트 | 설명 |
|-----------|------|
| `GET /auth/google/login` | OAuth 로그인 |
| `GET /auth/google/callback` | OAuth 콜백 |
| `POST /auth/refresh` | 토큰 갱신 |

나머지 모든 엔드포인트는 Bearer 토큰이 필요하며, 리소스 소유권 검증을 수행한다:
- Trip: `trip.user_id == 요청자 user_id`
- User: 본인 프로필만 접근 (`/users/me`)
- Notification: 본인 알림만 접근

### Rate Limiting
Kong Gateway에서 사용자별 요청 제한을 적용한다.

| 엔드포인트 그룹 | 제한 | Burst |
|----------------|------|-------|
| 인증 API | 10 req/min | 5 |
| AI 일정 생성 | 5 req/min | 2 |
| 일반 API (읽기) | 100 req/min | 50 |
| 일반 API (쓰기) | 30 req/min | 15 |

**Rate Limit 응답 헤더:**
```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 95
X-RateLimit-Reset: 1709251200
```

## 공통 응답 형식

### 성공 (단일 리소스)
```json
{
  "success": true,
  "data": { ... }
}
```

### 성공 (목록 - Offset 기반 페이지네이션)
CRUD 목록 조회에 사용 (Trip 목록, 즐겨찾기 등).
```json
{
  "success": true,
  "data": [ ... ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 100,
    "total_pages": 5
  }
}
```

### 성공 (목록 - Cursor 기반 페이지네이션)
시간순 스트림 데이터에 사용 (알림 이력 등).
```json
{
  "success": true,
  "data": [ ... ],
  "meta": {
    "next_cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi...",
    "has_more": true
  }
}
```

### 페이지네이션 적용 기준
| 방식 | 적용 대상 | 이유 |
|------|----------|------|
| **Offset** | Trip 목록, 즐겨찾기, Calendar 이벤트, Place 검색 | 총 개수 파악 필요, 페이지 이동 가능 |
| **Cursor** | 알림 이력 | 실시간 데이터, 삽입 빈도 높음, 정확한 총 개수 불필요 |

### 에러
```json
{
  "success": false,
  "error": {
    "code": "TRIP_NOT_FOUND",
    "message": "Trip with id 'xxx' not found",
    "details": null
  }
}
```

### 에러 코드 체계
| HTTP Status | 에러 코드 패턴 | 설명 |
|-------------|---------------|------|
| 400 | `INVALID_*` | 요청 유효성 실패 |
| 401 | `AUTH_*` | 인증 실패 |
| 403 | `FORBIDDEN_*` | 권한 없음 |
| 404 | `*_NOT_FOUND` | 리소스 없음 |
| 409 | `CONFLICT_*` | 충돌 |
| 429 | `RATE_LIMIT_*` | 요청 제한 초과 |
| 500 | `INTERNAL_*` | 서버 에러 |
| 502 | `EXTERNAL_*` | 외부 API 에러 |

---

## 1. 인증 API (Gateway)

### 1.1 Google OAuth 로그인
```
GET /auth/google/login
```
Google OAuth 동의 화면으로 리다이렉트. `state` 파라미터로 CSRF 방지.

**Response**: `302 Redirect` → Google OAuth URL

**에러:**
| 코드 | 설명 |
|------|------|
| `AUTH_PROVIDER_UNAVAILABLE` | Google OAuth 서버 접근 불가 |

### 1.2 OAuth 콜백
```
GET /auth/google/callback?code={code}&state={state}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "access_token": "eyJhbG...",
    "refresh_token": "eyJhbG...",
    "token_type": "bearer",
    "expires_in": 3600,
    "user": {
      "id": "user_abc123",
      "email": "user@gmail.com",
      "name": "홍길동",
      "picture": "https://..."
    }
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `AUTH_INVALID_CODE` | 유효하지 않은 authorization code |
| `AUTH_STATE_MISMATCH` | state 파라미터 불일치 (CSRF 의심) |
| `AUTH_PROVIDER_ERROR` | Google OAuth 서버 에러 |

### 1.3 토큰 갱신
```
POST /auth/refresh
```
**Body**:
```json
{
  "refresh_token": "eyJhbG..."
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "access_token": "eyJhbG...",
    "refresh_token": "eyJhbG...",
    "token_type": "bearer",
    "expires_in": 3600
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `AUTH_INVALID_REFRESH_TOKEN` | 만료되거나 유효하지 않은 refresh token |

---

## 2. User API (User Service)

### 2.1 내 프로필 조회
```
GET /api/v1/users/me
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "user_id": "user_abc123",
    "email": "user@gmail.com",
    "name": "홍길동",
    "picture": "https://...",
    "provider": "google",
    "locale": "ko",
    "created_at": "2026-02-10T10:00:00Z"
  }
}
```

### 2.2 프로필 수정
```
PUT /api/v1/users/me
```
**Body**:
```json
{
  "name": "길동홍",
  "locale": "en"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "user_id": "user_abc123",
    "email": "user@gmail.com",
    "name": "길동홍",
    "picture": "https://...",
    "provider": "google",
    "locale": "en",
    "created_at": "2026-02-10T10:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_LOCALE` | 지원하지 않는 locale 값 |

### 2.3 여행 선호 설정 조회
```
GET /api/v1/users/me/preferences
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "default_budget_level": "medium",
    "default_pace": "moderate",
    "preferred_transport": ["public_transit", "walking"],
    "meal_preference": "local",
    "default_start_time": "09:00",
    "default_end_time": "22:00"
  }
}
```

### 2.4 여행 선호 설정 수정
```
PUT /api/v1/users/me/preferences
```
**Body**:
```json
{
  "default_budget_level": "high",
  "default_pace": "relaxed",
  "preferred_transport": ["taxi", "walking"],
  "meal_preference": "local",
  "default_start_time": "10:00",
  "default_end_time": "21:00"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "default_budget_level": "high",
    "default_pace": "relaxed",
    "preferred_transport": ["taxi", "walking"],
    "meal_preference": "local",
    "default_start_time": "10:00",
    "default_end_time": "21:00"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_BUDGET_LEVEL` | 유효하지 않은 예산 레벨 (low, medium, high) |
| `INVALID_PACE` | 유효하지 않은 여행 속도 (relaxed, moderate, intensive) |

### 2.5 즐겨찾기 장소 목록
```
GET /api/v1/users/me/favorites?page=1&per_page=20
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 페이지 크기 (기본: 20, 최대: 100) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "place_id": "ChIJ...",
      "place_name": "츠키지 아우터 마켓",
      "city_name": "Tokyo",
      "category": "restaurant",
      "added_at": "2026-02-10T10:00:00Z"
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 3,
    "total_pages": 1
  }
}
```

### 2.6 즐겨찾기 추가
```
POST /api/v1/users/me/favorites
```
**Body**:
```json
{
  "place_id": "ChIJ...",
  "place_name": "츠키지 아우터 마켓",
  "city_name": "Tokyo",
  "category": "restaurant"
}
```
**Response** `201`:
```json
{
  "success": true,
  "data": {
    "place_id": "ChIJ...",
    "place_name": "츠키지 아우터 마켓",
    "city_name": "Tokyo",
    "category": "restaurant",
    "added_at": "2026-02-10T10:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `CONFLICT_FAVORITE_EXISTS` | 이미 즐겨찾기에 추가된 장소 |
| `PLACE_NOT_FOUND` | 존재하지 않는 장소 ID |

### 2.7 즐겨찾기 삭제
```
DELETE /api/v1/users/me/favorites/{place_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": null
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `FAVORITE_NOT_FOUND` | 즐겨찾기에 없는 장소 |

---

## 3. Trip API (Trip Service)

### 3.1 여행 생성
```
POST /api/v1/trips
```
**Body**:
```json
{
  "title": "도쿄 맛집 투어",
  "country": "Japan",
  "city": "Tokyo",
  "concept": "food_tour",
  "start_date": "2026-04-01",
  "end_date": "2026-04-05",
  "preferences": {
    "budget_level": "medium",
    "pace": "moderate",
    "transport_modes": ["public_transit", "walking"],
    "meal_preference": "local",
    "start_time": "09:00",
    "end_time": "22:00"
  }
}
```
**Response** `201`:
```json
{
  "success": true,
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "도쿄 맛집 투어",
    "country": "Japan",
    "city": "Tokyo",
    "concept": "food_tour",
    "start_date": "2026-04-01",
    "end_date": "2026-04-05",
    "status": "DRAFT",
    "preferences": { ... },
    "itinerary": null,
    "created_at": "2026-02-10T10:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_DATE_RANGE` | start_date가 end_date 이후이거나 과거 날짜 |
| `INVALID_CONCEPT` | 지원하지 않는 여행 컨셉 |

### 3.2 여행 목록 조회
```
GET /api/v1/trips?page=1&per_page=20&status=PLANNED&country=Japan
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 페이지 크기 (기본: 20, 최대: 100) |
| status | string | N | 상태 필터 (DRAFT, PLANNED, CONFIRMED, COMPLETED) |
| country | string | N | 국가 필터 |
| concept | string | N | 컨셉 필터 |
| keyword | string | N | 키워드 검색 (제목, 국가, 도시) |
| sort_by | string | N | 정렬 기준 (created_at, start_date) |
| sort_order | string | N | 정렬 순서 (asc, desc) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "id": "550e8400-...",
      "title": "도쿄 맛집 투어",
      "country": "Japan",
      "city": "Tokyo",
      "concept": "food_tour",
      "start_date": "2026-04-01",
      "end_date": "2026-04-05",
      "status": "PLANNED",
      "created_at": "2026-02-10T10:00:00Z"
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 5,
    "total_pages": 1
  }
}
```

### 3.3 여행 상세 조회
```
GET /api/v1/trips/{trip_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "id": "550e8400-...",
    "title": "도쿄 맛집 투어",
    "country": "Japan",
    "city": "Tokyo",
    "concept": "food_tour",
    "start_date": "2026-04-01",
    "end_date": "2026-04-05",
    "status": "PLANNED",
    "preferences": { ... },
    "itinerary": {
      "day_plans": [
        {
          "day_number": 1,
          "date": "2026-04-01",
          "theme": "시부야 & 하라주쿠 미식 탐험",
          "total_distance_km": 5.2,
          "total_duration_minutes": 720,
          "activities": [
            {
              "order": 1,
              "place": {
                "place_id": "ChIJ...",
                "name": "츠키지 아우터 마켓",
                "address": "Tokyo, Chuo City, Tsukiji",
                "location": { "lat": 35.6654, "lng": 139.7707 },
                "category": "restaurant",
                "rating": 4.5,
                "price_level": 2
              },
              "start_time": "2026-04-01T09:00:00+09:00",
              "end_time": "2026-04-01T11:00:00+09:00",
              "duration_minutes": 120,
              "category": "RESTAURANT",
              "notes": "신선한 해산물 아침식사. 참치 덮밥 추천.",
              "travel_to_next": {
                "distance_meters": 1200,
                "duration_seconds": 900,
                "transport_mode": "walking",
                "summary": "도보 15분"
              }
            },
            {
              "order": 2,
              "place": {
                "place_id": "ChIJ...",
                "name": "센소지",
                "address": "2 Chome-3-1 Asakusa, Taito City",
                "location": { "lat": 35.7148, "lng": 139.7967 },
                "category": "tourist_attraction",
                "rating": 4.6
              },
              "start_time": "2026-04-01T11:15:00+09:00",
              "end_time": "2026-04-01T13:00:00+09:00",
              "duration_minutes": 105,
              "category": "ATTRACTION",
              "notes": "나카미세 거리에서 전통 간식 체험"
            }
          ]
        }
      ]
    },
    "created_at": "2026-02-10T10:00:00Z",
    "updated_at": "2026-02-10T10:30:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `TRIP_NOT_FOUND` | 존재하지 않는 여행 |
| `FORBIDDEN_TRIP_ACCESS` | 본인의 여행이 아님 |

### 3.4 여행 수정
```
PUT /api/v1/trips/{trip_id}
```
DRAFT 또는 PLANNED 상태에서만 수정 가능.

**Body**:
```json
{
  "title": "도쿄 미식 & 문화 투어",
  "concept": "culture_food",
  "start_date": "2026-04-02",
  "end_date": "2026-04-06",
  "preferences": {
    "budget_level": "high",
    "pace": "relaxed"
  }
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "id": "550e8400-...",
    "title": "도쿄 미식 & 문화 투어",
    "country": "Japan",
    "city": "Tokyo",
    "concept": "culture_food",
    "start_date": "2026-04-02",
    "end_date": "2026-04-06",
    "status": "DRAFT",
    "preferences": { ... },
    "itinerary": null,
    "created_at": "2026-02-10T10:00:00Z",
    "updated_at": "2026-02-10T11:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `TRIP_NOT_FOUND` | 존재하지 않는 여행 |
| `FORBIDDEN_TRIP_ACCESS` | 본인의 여행이 아님 |
| `INVALID_TRIP_STATUS` | CONFIRMED/COMPLETED 상태에서는 수정 불가 |
| `INVALID_DATE_RANGE` | 유효하지 않은 날짜 범위 |

### 3.5 여행 삭제
```
DELETE /api/v1/trips/{trip_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": null
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `TRIP_NOT_FOUND` | 존재하지 않는 여행 |
| `FORBIDDEN_TRIP_ACCESS` | 본인의 여행이 아님 |

### 3.6 여행 상태 변경
```
PATCH /api/v1/trips/{trip_id}/status
```
상태 전이: `DRAFT` → `PLANNED` → `CONFIRMED` → `COMPLETED`

**Body**:
```json
{
  "status": "CONFIRMED"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "id": "550e8400-...",
    "status": "CONFIRMED",
    "updated_at": "2026-02-10T12:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_STATUS_TRANSITION` | 허용되지 않는 상태 전이 (예: DRAFT → COMPLETED) |
| `INVALID_TRIP_STATUS` | PLANNED 상태가 아닌 여행을 CONFIRMED로 변경 시도 |

### 3.7 일정 활동 수정
```
PUT /api/v1/trips/{trip_id}/day-plans/{day_number}/activities/{activity_order}
```
PLANNED 상태에서 개별 활동의 시간/메모를 수정한다.

**Body**:
```json
{
  "start_time": "2026-04-01T10:00:00+09:00",
  "end_time": "2026-04-01T12:00:00+09:00",
  "duration_minutes": 120,
  "notes": "오전 10시에 방문. 예약 필요."
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "order": 1,
    "place": { ... },
    "start_time": "2026-04-01T10:00:00+09:00",
    "end_time": "2026-04-01T12:00:00+09:00",
    "duration_minutes": 120,
    "notes": "오전 10시에 방문. 예약 필요."
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `TRIP_NOT_FOUND` | 존재하지 않는 여행 |
| `INVALID_TRIP_STATUS` | PLANNED/CONFIRMED 상태가 아님 |
| `ACTIVITY_NOT_FOUND` | 해당 day_number/activity_order에 활동 없음 |

### 3.8 일정 일차 재정렬
```
POST /api/v1/trips/{trip_id}/day-plans/{day_number}/reorder
```
하루 일정 내 활동 순서를 변경한다.

**Body**:
```json
{
  "activity_orders": [3, 1, 2]
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "day_number": 1,
    "activities": [ ... ]
  }
}
```

### 3.9 AI 일정 생성
```
POST /api/v1/trips/{trip_id}/generate
```
DRAFT 상태의 여행에 대해 AI 기반 일정을 생성한다.

**Body** (선택):
```json
{
  "additional_constraints": [
    "첫째 날은 공항 근처에서 시작",
    "매일 점심은 라멘 맛집으로",
    "마지막 날 오후는 쇼핑 시간"
  ]
}
```

**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_id": "550e8400-...",
    "status": "PLANNED",
    "itinerary": {
      "day_plans": [ ... ],
      "ai_reasoning": "맛집 투어 컨셉에 맞춰 각 지역의 대표 음식점을 중심으로 구성했습니다. 이동 거리를 최소화하기 위해 같은 구역의 장소를 묶었습니다.",
      "alternatives": [ ... ]
    }
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_TRIP_STATUS` | DRAFT 상태가 아닌 여행 |
| `EXTERNAL_AI_ERROR` | AI 서비스 호출 실패 |
| `EXTERNAL_PLACE_ERROR` | Place Service에서 장소 조회 실패 |

### 3.10 Google Calendar 동기화
```
POST /api/v1/trips/{trip_id}/sync-calendar
```
PLANNED 또는 CONFIRMED 상태의 여행 일정을 Google Calendar에 동기화한다.
Google Calendar API 스코프: `https://www.googleapis.com/auth/calendar`

**Body** (선택):
```json
{
  "calendar_id": "primary",
  "reminder_minutes": [60, 15],
  "color_scheme": {
    "attraction": "9",
    "restaurant": "6",
    "transport": "8"
  }
}
```

**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_id": "550e8400-...",
    "calendar_id": "primary",
    "events_created": 15,
    "calendar_link": "https://calendar.google.com/calendar/r/...",
    "status": "CONFIRMED"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_TRIP_STATUS` | PLANNED/CONFIRMED 상태가 아님 |
| `AUTH_GOOGLE_TOKEN_EXPIRED` | Google OAuth 토큰 만료 |
| `EXTERNAL_CALENDAR_ERROR` | Google Calendar API 호출 실패 |

---

## 4. Place API (Place Service)

> Place Service는 Elasticsearch에서 검색하며 (CQRS Read), PostgreSQL에 직접 접근하지 않는다.

### 4.1 장소 텍스트 검색
```
GET /api/v1/places/search?query=도쿄+라멘&category=restaurant&page=1&per_page=20
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| query | string | Y | 검색어 (다국어 형태소 분석 지원) |
| category | string | N | 카테고리 필터 (restaurant, tourist_attraction, cafe, shopping, accommodation) |
| city | string | N | 도시 필터 |
| price_level | int | N | 가격대 필터 (1~4) |
| rating_min | float | N | 최소 평점 필터 |
| sort_by | string | N | 정렬 (relevance, rating, review_count). 기본: relevance |
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 결과 수 (기본: 20, 최대: 100) |
| language | string | N | 결과 언어 (기본: ko) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "place_id": "uuid-place-001",
      "name": "이치란 라멘 시부야점",
      "name_local": "一蘭 渋谷店",
      "address": "1-22-7 Jinnan, Shibuya City, Tokyo",
      "location": { "lat": 35.6614, "lng": 139.6993 },
      "category": "restaurant",
      "sub_categories": ["라멘", "일식"],
      "rating": 4.3,
      "review_count": 2847,
      "price_level": 2,
      "tags": ["줄서는곳", "관광객맛집"],
      "composite_score": 8.7,
      "data_sources": ["google", "foursquare"]
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 156,
    "total_pages": 8
  }
}
```

### 4.2 주변 장소 검색
```
GET /api/v1/places/nearby?lat=35.6762&lng=139.6503&radius=1000&category=restaurant&page=1&per_page=20
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| lat | float | Y | 위도 |
| lng | float | Y | 경도 |
| radius | int | N | 반경 미터 (기본: 1000, 최대: 5000) |
| category | string | N | 카테고리 필터 |
| sort_by | string | N | 정렬 (distance, rating). 기본: distance |
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 결과 수 (기본: 20, 최대: 100) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "place_id": "uuid-place-002",
      "name": "하치코 동상",
      "address": "1 Chome Dogenzaka, Shibuya City",
      "location": { "lat": 35.6590, "lng": 139.7006 },
      "category": "tourist_attraction",
      "rating": 4.4,
      "review_count": 15230,
      "distance_meters": 350,
      "tags": ["랜드마크", "무료"]
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 42,
    "total_pages": 3
  }
}
```

### 4.3 장소 상세 조회
```
GET /api/v1/places/{place_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "place_id": "uuid-place-001",
    "name": "이치란 라멘 시부야점",
    "name_local": "一蘭 渋谷店",
    "address": "1-22-7 Jinnan, Shibuya City, Tokyo 150-0041",
    "location": { "lat": 35.6614, "lng": 139.6993 },
    "category": "restaurant",
    "sub_categories": ["라멘", "일식"],
    "rating": 4.3,
    "review_count": 2847,
    "price_level": 2,
    "opening_hours": [
      { "day": "monday", "open": "10:00", "close": "04:00" },
      { "day": "tuesday", "open": "10:00", "close": "04:00" }
    ],
    "photos": [
      "https://places.googleapis.com/v1/places/xxx/photos/yyy"
    ],
    "reviews_summary": "진한 돈코츠 육수가 특징인 라멘 체인. 칸막이 좌석으로 혼밥에 최적화.",
    "tags": ["줄서는곳", "관광객맛집", "혼밥"],
    "composite_score": 8.7,
    "data_sources": ["osm", "google", "foursquare"],
    "last_updated_at": "2026-02-09T02:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `PLACE_NOT_FOUND` | 존재하지 않는 장소 ID |

### 4.4 관광지 검색
```
GET /api/v1/places/attractions?city=Tokyo&page=1&per_page=30
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| city | string | Y | 도시명 |
| sort_by | string | N | 정렬 (rating, popularity). 기본: popularity |
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 결과 수 (기본: 30, 최대: 100) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "place_id": "uuid-place-003",
      "name": "센소지",
      "name_local": "浅草寺",
      "address": "2-3-1 Asakusa, Taito City",
      "location": { "lat": 35.7148, "lng": 139.7967 },
      "category": "tourist_attraction",
      "rating": 4.6,
      "review_count": 45230,
      "tags": ["사찰", "역사", "무료"],
      "composite_score": 9.2
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 30,
    "total": 89,
    "total_pages": 3
  }
}
```

### 4.5 맛집 검색
```
GET /api/v1/places/restaurants?city=Tokyo&cuisine=ramen&price_level=2&page=1&per_page=20
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| city | string | Y | 도시명 |
| cuisine | string | N | 요리 종류 (ramen, sushi, izakaya, cafe 등) |
| price_level | int | N | 가격대 (1~4) |
| rating_min | float | N | 최소 평점 |
| sort_by | string | N | 정렬 (rating, review_count, composite_score). 기본: composite_score |
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 결과 수 (기본: 20, 최대: 100) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "place_id": "uuid-place-001",
      "name": "이치란 라멘 시부야점",
      "name_local": "一蘭 渋谷店",
      "address": "1-22-7 Jinnan, Shibuya City",
      "location": { "lat": 35.6614, "lng": 139.6993 },
      "category": "restaurant",
      "sub_categories": ["라멘", "일식"],
      "rating": 4.3,
      "review_count": 2847,
      "price_level": 2,
      "composite_score": 8.7
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 234,
    "total_pages": 12
  }
}
```

### 4.6 국가별 인기 장소
```
GET /api/v1/places/countries/{country_code}/popular?category=restaurant&page=1&per_page=10
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| category | string | N | 카테고리 필터 |
| page | int | N | 페이지 번호 (기본: 1) |
| per_page | int | N | 결과 수 (기본: 10, 최대: 50) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "place_id": "uuid-place-004",
      "name": "스시 다이 도쿄",
      "address": "5-2-1 Tsukiji, Chuo City",
      "location": { "lat": 35.6654, "lng": 139.7707 },
      "category": "restaurant",
      "city_name": "Tokyo",
      "rating": 4.7,
      "review_count": 8920,
      "composite_score": 9.5
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 10,
    "total": 50,
    "total_pages": 5
  }
}
```

---

## 5. Route API (Route Service)

> Route Service는 Stateless. DB 없이 Google Directions API + Redis 캐시만 사용.

### 5.1 경로 계산
```
POST /api/v1/routes/calculate
```
**Body**:
```json
{
  "origin": { "lat": 35.6762, "lng": 139.6503 },
  "destination": { "lat": 35.7148, "lng": 139.7967 },
  "mode": "transit",
  "departure_time": "2026-04-01T09:00:00+09:00"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "distance_meters": 8500,
    "duration_seconds": 1800,
    "transport_mode": "transit",
    "summary": "JR 야마노테선 → 도쿄 메트로 긴자선",
    "steps": [
      {
        "instruction": "시부야역에서 JR 야마노테선 탑승",
        "distance_meters": 5000,
        "duration_seconds": 720,
        "travel_mode": "transit"
      }
    ]
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_LOCATION` | 유효하지 않은 좌표 |
| `INVALID_TRANSPORT_MODE` | 지원하지 않는 이동 수단 (walking, transit, driving) |
| `EXTERNAL_DIRECTIONS_ERROR` | Google Directions API 호출 실패 |

### 5.2 다중 경유지 최적화
```
POST /api/v1/routes/optimize
```
**Body**:
```json
{
  "waypoints": [
    { "lat": 35.6762, "lng": 139.6503, "name": "시부야" },
    { "lat": 35.7148, "lng": 139.7967, "name": "아사쿠사" },
    { "lat": 35.6586, "lng": 139.7454, "name": "도쿄타워" },
    { "lat": 35.6894, "lng": 139.6917, "name": "신주쿠" }
  ],
  "mode": "transit",
  "optimize": true
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "optimized_order": [0, 3, 2, 1],
    "waypoints": [
      { "lat": 35.6762, "lng": 139.6503, "name": "시부야" },
      { "lat": 35.6894, "lng": 139.6917, "name": "신주쿠" },
      { "lat": 35.6586, "lng": 139.7454, "name": "도쿄타워" },
      { "lat": 35.7148, "lng": 139.7967, "name": "아사쿠사" }
    ],
    "total_distance_meters": 18000,
    "total_duration_seconds": 4200,
    "legs": [ ... ]
  }
}
```

### 5.3 거리 매트릭스
```
POST /api/v1/routes/matrix
```
**Body**:
```json
{
  "origins": [
    { "lat": 35.6762, "lng": 139.6503 },
    { "lat": 35.6894, "lng": 139.6917 }
  ],
  "destinations": [
    { "lat": 35.7148, "lng": 139.7967 },
    { "lat": 35.6586, "lng": 139.7454 }
  ],
  "mode": "transit"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "rows": [
      {
        "elements": [
          { "distance_meters": 8500, "duration_seconds": 1800 },
          { "distance_meters": 3200, "duration_seconds": 900 }
        ]
      },
      {
        "elements": [
          { "distance_meters": 6800, "duration_seconds": 1500 },
          { "distance_meters": 4100, "duration_seconds": 1100 }
        ]
      }
    ]
  }
}
```

---

## 6. Calendar API (Calendar Service)

> Google Calendar API 스코프: `https://www.googleapis.com/auth/calendar`

### 6.1 일정 동기화
```
POST /api/v1/calendar/sync
```
**Body**:
```json
{
  "trip_id": "550e8400-...",
  "calendar_id": "primary",
  "reminder_minutes": [60, 15]
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_id": "550e8400-...",
    "calendar_id": "primary",
    "events_created": 15,
    "calendar_link": "https://calendar.google.com/calendar/r/..."
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `TRIP_NOT_FOUND` | 존재하지 않는 여행 |
| `AUTH_GOOGLE_TOKEN_EXPIRED` | Google OAuth 토큰 만료 |
| `EXTERNAL_CALENDAR_ERROR` | Google Calendar API 에러 |

### 6.2 동기화 상태 조회
```
GET /api/v1/calendar/sync-status?trip_id={trip_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_id": "550e8400-...",
    "synced": true,
    "calendar_id": "primary",
    "events_count": 15,
    "last_synced_at": "2026-04-01T10:00:00Z",
    "calendar_link": "https://calendar.google.com/calendar/r/..."
  }
}
```

### 6.3 동기화 해제
```
DELETE /api/v1/calendar/sync/{trip_id}
```
Google Calendar에서 동기화된 이벤트를 삭제하고 연동을 해제한다.

**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_id": "550e8400-...",
    "events_deleted": 15
  }
}
```

### 6.4 이벤트 목록
```
GET /api/v1/calendar/events?start=2026-04-01&end=2026-04-05&trip_id={trip_id}
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| start | date | Y | 시작일 (ISO 8601) |
| end | date | Y | 종료일 (ISO 8601) |
| trip_id | string | N | 여행별 필터 |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "event_id": "google-event-xxx",
      "trip_id": "550e8400-...",
      "title": "츠키지 아우터 마켓",
      "start_time": "2026-04-01T09:00:00+09:00",
      "end_time": "2026-04-01T11:00:00+09:00",
      "location": "Tokyo, Chuo City, Tsukiji",
      "category": "RESTAURANT",
      "calendar_link": "https://calendar.google.com/calendar/event?eid=..."
    }
  ]
}
```

### 6.5 이벤트 수정
```
PUT /api/v1/calendar/events/{event_id}
```
**Body**:
```json
{
  "title": "츠키지 아우터 마켓 (변경)",
  "start_time": "2026-04-01T10:00:00+09:00",
  "end_time": "2026-04-01T12:00:00+09:00",
  "notes": "오전 10시로 변경"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "event_id": "google-event-xxx",
    "title": "츠키지 아우터 마켓 (변경)",
    "start_time": "2026-04-01T10:00:00+09:00",
    "end_time": "2026-04-01T12:00:00+09:00",
    "updated_at": "2026-02-10T12:00:00Z"
  }
}
```

### 6.6 이벤트 삭제
```
DELETE /api/v1/calendar/events/{event_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": null
}
```

---

## 7. Notification API (Notification Service)

### 7.1 디바이스 토큰 등록
```
POST /api/v1/notifications/devices
```
**Body**:
```json
{
  "fcm_token": "dGhpcyBpcyBhIGZjbSB0b2tlbg...",
  "platform": "android",
  "device_name": "Galaxy S25"
}
```
**Response** `201`:
```json
{
  "success": true,
  "data": {
    "token_id": "uuid-xxx",
    "fcm_token": "dGhpcyBpcyBhIGZjbSB0b2tlbg...",
    "platform": "android",
    "device_name": "Galaxy S25",
    "created_at": "2026-04-01T10:00:00Z"
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `INVALID_FCM_TOKEN` | 유효하지 않은 FCM 토큰 형식 |
| `INVALID_PLATFORM` | 지원하지 않는 플랫폼 (ios, android, web) |
| `CONFLICT_TOKEN_EXISTS` | 동일 FCM 토큰이 이미 등록됨 |

### 7.2 디바이스 토큰 목록
```
GET /api/v1/notifications/devices
```
**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "token_id": "uuid-xxx",
      "platform": "android",
      "device_name": "Galaxy S25",
      "created_at": "2026-04-01T10:00:00Z",
      "last_used_at": "2026-04-10T08:30:00Z"
    }
  ]
}
```

### 7.3 디바이스 토큰 삭제
```
DELETE /api/v1/notifications/devices/{token_id}
```
**Response** `200`:
```json
{
  "success": true,
  "data": null
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `DEVICE_TOKEN_NOT_FOUND` | 존재하지 않는 토큰 ID |

### 7.4 알림 설정 조회
```
GET /api/v1/notifications/preferences
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_reminder_enabled": true,
    "daily_briefing_enabled": true,
    "activity_reminder_enabled": true,
    "activity_reminder_minutes": 30,
    "ai_completion_enabled": true,
    "favorite_update_enabled": true,
    "quiet_start_time": "23:00",
    "quiet_end_time": "07:00"
  }
}
```

### 7.5 알림 설정 수정
```
PUT /api/v1/notifications/preferences
```
**Body**:
```json
{
  "trip_reminder_enabled": true,
  "daily_briefing_enabled": false,
  "activity_reminder_minutes": 15,
  "quiet_start_time": "22:00",
  "quiet_end_time": "08:00"
}
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "trip_reminder_enabled": true,
    "daily_briefing_enabled": false,
    "activity_reminder_enabled": true,
    "activity_reminder_minutes": 15,
    "ai_completion_enabled": true,
    "favorite_update_enabled": true,
    "quiet_start_time": "22:00",
    "quiet_end_time": "08:00"
  }
}
```

### 7.6 알림 이력 조회
```
GET /api/v1/notifications?limit=20&cursor={cursor}&type={type}
```
**Query Parameters**:
| 파라미터 | 타입 | 필수 | 설명 |
|---------|------|------|------|
| limit | int | N | 조회 개수 (기본 20, 최대 50) |
| cursor | string | N | 페이지네이션 커서 (created_at 기반 Base64) |
| type | string | N | 필터: trip_reminder, daily_briefing, activity_reminder, ai_completion, favorite_update |
| unread_only | bool | N | true이면 읽지 않은 알림만 (기본: false) |

**Response** `200`:
```json
{
  "success": true,
  "data": [
    {
      "notification_id": "uuid-xxx",
      "type": "trip_reminder",
      "title": "내일 도쿄 여행이 시작됩니다!",
      "body": "여행 준비는 다 되셨나요? 첫째 날 일정을 확인해보세요.",
      "data": { "trip_id": "uuid-trip", "deep_link": "/trips/uuid-trip" },
      "is_read": false,
      "created_at": "2026-04-01T09:00:00Z"
    }
  ],
  "meta": {
    "next_cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi...",
    "has_more": true
  }
}
```

### 7.7 알림 읽음 처리
```
PUT /api/v1/notifications/{notification_id}/read
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "notification_id": "uuid-xxx",
    "is_read": true
  }
}
```

**에러:**
| 코드 | 설명 |
|------|------|
| `NOTIFICATION_NOT_FOUND` | 존재하지 않는 알림 |

### 7.8 전체 알림 읽음 처리
```
PUT /api/v1/notifications/read-all
```
**Response** `200`:
```json
{
  "success": true,
  "data": {
    "updated_count": 5
  }
}
```

---

## 8. AI API (AI Service) - 내부 전용

> Trip Service에서만 호출. Gateway를 통한 외부 접근 불가. Stateless (DB 없음, Redis 캐시만 사용).

### 8.1 일정 생성
```
POST /api/v1/ai/generate-itinerary
```
**Body**:
```json
{
  "country": "Japan",
  "city": "Tokyo",
  "concept": "food_tour",
  "start_date": "2026-04-01",
  "end_date": "2026-04-05",
  "preferences": { ... },
  "available_places": [
    {
      "place_id": "ChIJ...",
      "name": "츠키지 아우터 마켓",
      "category": "restaurant",
      "rating": 4.5,
      "location": { "lat": 35.6654, "lng": 139.7707 }
    }
  ],
  "constraints": ["첫째 날은 공항 근처에서 시작"]
}
```

### 8.2 특정 일자 재생성
```
POST /api/v1/ai/regenerate-day
```

### 8.3 대안 추천
```
POST /api/v1/ai/suggest-alternatives
```
