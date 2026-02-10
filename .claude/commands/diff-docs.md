# docs 변경점 요약

base branch와 현재 브랜치의 마크다운 파일(.md) 변경 사항을 분석하여 요약 리포트를 생성합니다.

## 실행 방법

$ARGUMENTS 가 비어있으면 base branch를 `develop`으로 간주합니다.
$ARGUMENTS 가 있으면 해당 값을 base branch로 사용합니다.

## 수행 절차

1. **base branch 결정**: $ARGUMENTS 가 있으면 그 값, 없으면 `develop`을 base branch로 사용합니다.

2. **변경된 .md 파일 목록 조회**: `git diff --name-status <base>...HEAD -- '*.md'` 명령으로 변경된 마크다운 파일 목록을 가져옵니다. 커밋되지 않은 변경(staged + unstaged)도 포함하기 위해 working tree 상태도 확인합니다.

3. **파일별 변경 내용 분석**: 변경된 각 .md 파일에 대해:
   - `git diff <base>...HEAD -- <file>` 로 커밋된 diff 확인
   - `git diff HEAD -- <file>` 로 uncommitted diff 확인
   - 추가된 섹션, 삭제된 섹션, 수정된 섹션을 식별
   - 변경의 의도와 영향을 분석

4. **요약 리포트 생성**: 아래 형식으로 출력합니다.

## 출력 형식

다음 형식의 마크다운 리포트를 **터미널에 직접 출력**합니다 (파일 생성 금지):

```markdown
# Docs 변경점 요약

> Base: `{base_branch}` → Current: `{current_branch}`
> 비교 시점: {현재 날짜}

## 변경 파일 목록

| 상태 | 파일 | 변경 라인 |
|------|------|----------|
| Modified | `docs/architecture.md` | +120 / -30 |
| Added | `docs/new-feature.md` | +80 / -0 |
| Deleted | `docs/old.md` | +0 / -45 |

## 파일별 변경 상세

### 📄 `docs/architecture.md`
**변경 요약:** (1~2줄 요약)

**주요 변경:**
- **[Section 2.1] 시스템 구성도**: Notification Service 추가
- **[Section 3.1] 멀티 모듈 테이블**: notification-domain, notification-service, notification-batch 행 추가
- **[Section 8.4] DB 스키마**: Notification Service DB 스키마 신규 (device_tokens, notification_logs 등 4개 테이블)

**영향 범위:** Place Service, Trip Service와의 Kafka 연동에 영향

### 📄 `CLAUDE.md`
...

## 전체 요약
(전체 변경의 목적과 의미를 3~5줄로 요약)
```

## 주의사항

- 파일을 새로 생성하지 않습니다. 리포트는 터미널에 직접 출력합니다.
- 변경된 .md 파일이 없으면 "변경된 마크다운 파일이 없습니다."를 출력합니다.
- diff가 너무 클 경우 (파일당 500줄 초과) 전체 diff 대신 `--stat`과 섹션 헤더(`## `, `### `) 변경만 분석합니다.
- 섹션 변경은 마크다운 헤더(`#`, `##`, `###`)를 기준으로 식별합니다.
- base branch가 존재하지 않으면 에러 메시지를 출력합니다.
