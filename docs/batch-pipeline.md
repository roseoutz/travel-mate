# Travel Mate - Deferred Batch Pipeline

## 1. Status

장소 데이터 배치 파이프라인은 MVP 범위가 아니다.

MVP는 도쿄, 오사카, 교토의 curated seed 데이터를 직접 관리하며, 외부 API 기반 대량 수집, 크롤링, 학습 파이프라인을 구현하지 않는다.

제품 범위는 [MVP PRD](./prd.md)를 기준으로 한다.

## 2. MVP Data Strategy

MVP의 장소 데이터 전략:

- 직접 관리하는 curated seed 데이터 사용
- 초기 지원 도시: Tokyo, Osaka, Kyoto
- seed 데이터에 영업시간과 휴무일을 반드시 포함
- 일정 생성 API는 seed 데이터를 읽어 실행 가능한 일정을 생성

MVP에서 배치 워커, 스케줄러, 메시지 브로커, 검색 인덱스는 필요하지 않다.

## 3. Explicitly Out Of Scope For MVP

다음 항목은 MVP에서 구현하지 않는다.

- OpenStreetMap/Overpass 기반 대량 장소 수집
- Google Places 기반 장소 보강
- Foursquare 기반 장소 보강
- 크롤링 기반 장소 수집
- 리뷰/평점/사진 자동 수집
- 매일/매주 장소 동기화
- PostgreSQL 원본 장소 DB
- Elasticsearch 인덱싱
- Redis 캐시
- Kafka 이벤트 발행
- Temporal Workflow
- 배치 워커 별도 배포
- CQRS Place Service/Place Batch 분리

## 4. When To Revisit

배치 파이프라인은 다음 조건 중 일부가 실제로 생긴 뒤 다시 설계한다.

- curated seed를 수동 관리하기 어려울 정도로 장소 수가 늘어난다.
- 지원 도시가 3개를 넘어 지속적으로 확장된다.
- 장소 영업시간/휴무일 최신성이 MVP 품질 병목이 된다.
- 외부 장소 API 비용과 약관을 검토한 뒤 허용 가능한 사용 방식이 정해진다.
- 장소 검색 API가 별도 제품 기능으로 확정된다.
- 일정 생성 요청이 많아져 seed 조회/검색 성능이 문제가 된다.

## 5. Later Pipeline Candidates

후속 단계에서 검토할 수 있는 방향:

| Candidate | Purpose | Notes |
| --- | --- | --- |
| Seed management CLI | 사람이 관리하는 seed 데이터 검증 | MVP 다음 단계에서 가장 먼저 검토 가능 |
| Admin seed editor | 장소 seed 수동 편집 UI | 사용자 기능이 아니라 운영 도구 |
| External API verifier | seed 장소의 영업시간/좌표 검증 | Google Places 등은 선택적 검증 용도 |
| Search index | 장소 수가 커진 뒤 검색 최적화 | Elasticsearch는 이 단계에서 검토 |
| Scheduled sync | 외부 데이터 동기화 | Temporal/Kafka는 이 단계에서야 후보 |

## 6. Non-Decision

이 문서는 특정 배치 기술을 확정하지 않는다.

Temporal, Kafka, PostgreSQL, Elasticsearch, Redis, Google Places, Foursquare, OSM/Overpass는 MVP 확정 기술이 아니라 후속 설계 후보이다.
