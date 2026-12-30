# 나만의 용돈 기입장

터미널에서 쓰는 파일 기반 가계부 프로그램입니다. (코디세이 미션 2-1)

- Python 3.10 이상
- 표준 라이브러리만 사용 (설치할 것 없음)

## 1. 실행 방법

이 저장소 폴더에서 실행합니다. Mac에서는 `python` 대신 `python3`를 씁니다.

```bash
python -m budget_app <명령> [옵션]
python -m budget_app --help          # 전체 명령 보기
python -m budget_app search --help   # 명령별 사용 방법 보기
```

처음 실행하면 저장 파일과 기본 카테고리(`식비`, `교통`, `쇼핑`, `구독`, `코디세이`, `용돈`, `기타`)를 자동으로 만듭니다.

## 2. 주요 명령 예시

| 기능 | 명령 |
| --- | --- |
| 거래 추가 (대화형) | `python -m budget_app add` |
| 목록 (최신순, 기본 10건) | `python -m budget_app list --limit 3` |
| 검색 | `python -m budget_app search --from 2024-01-01 --to 2024-01-31 --category 식비 --type expense --q 점심 --tag 학교` |
| 월별 요약 | `python -m budget_app summary --month 2024-01 --top 3` |
| 수정 (옵션 방식) | `python -m budget_app update --id TX-000001 --amount 20000 --memo 저녁` |
| 삭제 | `python -m budget_app delete --id TX-000001` |
| 예산 설정 / 조회 | `python -m budget_app budget set --month 2024-01 --amount 500000` / `budget list` |
| 카테고리 | `python -m budget_app category add` / `category list` / `category remove` |
| CSV 가져오기 | `python -m budget_app import --from sample_import.csv` |
| CSV 내보내기 | `python -m budget_app export --out export.csv --month 2024-01` |
| 백업 | `python -m budget_app backup` |
| 반복 내역 | `python -m budget_app recurring add` / `recurring list` / `recurring remove --id RC-001` |
| 반복 내역 생성 | `python -m budget_app recurring apply --month 2024-02` |

### 동작 규칙

- **update는 옵션 방식으로 고정**합니다. `--id`는 필수이고, `--date --type --category --amount --memo --tags` 중 바꿀 것만 씁니다.
- 거래나 반복 내역에서 쓰고 있는 카테고리는 **삭제를 막습니다**.
- `export`는 `--month` 또는 `--from`/`--to` 조건이 꼭 필요합니다.
- `import`는 잘못된 행만 건너뛰고 이유를 보여 줍니다. 같은 파일을 두 번 가져오면 거래도 두 번 등록됩니다.
- `recurring apply`는 같은 달에 여러 번 실행해도 중복으로 만들지 않습니다. 31일이 없는 달은 말일로 만듭니다.
- 정상 종료 코드는 0, 오류는 0이 아닌 값입니다. (일반 오류 1, 명령어 오류 2, 입력 중단 130)

## 3. 저장 파일 위치와 형식

기본 위치는 `./data`이고 `--data-dir 폴더`로 바꿀 수 있습니다. 형식은 JSONL(한 줄에 JSON 1개, UTF-8)입니다.

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "식비", "memo": "점심", "tags": ["학교"], "recurring_id": ""}` |
| `categories.jsonl` | 카테고리 | `{"name": "식비"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `recurring.jsonl` | 반복 내역 규칙 | `{"id": "RC-001", "day": 5, "type": "expense", "amount": 50000, "category": "구독", "memo": "구독료", "tags": []}` |
| `app.log` | 실행 로그와 실행 시간 | |
| `backups/` | 백업 zip 파일 | |

백업으로 복구하려면 `backups`의 zip 파일을 풀어 나온 `.jsonl` 파일을 저장 폴더에 덮어씁니다.

## 4. import/export CSV 스키마

UTF-8 인코딩이고 첫 줄은 헤더입니다. 예시는 `sample_import.csv`에 있습니다.

| column | required | 설명 |
| --- | --- | --- |
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열. 여러 개면 `"학교,친구"`처럼 큰따옴표로 묶음 |

## 5. 구조

| 파일 | 책임 |
| --- | --- |
| `cli.py` | CLI: 명령어 해석, 입력, 출력 |
| `services.py` | 서비스: 가계부 규칙 (검색, 요약, 예산, 반복 내역 등) |
| `storage.py` | 저장소: JSONL 파일 읽기/쓰기 |
| `models.py` | 모델: 거래 등 데이터의 모양 |
| `validators.py` | 입력 검증 |
| `formatter.py` | 표와 요약 출력 모양 |
| `decorators.py` | 예외 처리, 로그, 시간 측정 |
| `errors.py` | 오류 종류 |
| `__main__.py` | 시작점 |

흐름: `cli` → `services` → `storage` → 파일

- **제너레이터**: `storage.py`의 `stream()`이 파일을 한 줄씩 `yield`합니다. `list`는 읽으면서 최신 N건만 남기고, `search`는 조건에 맞는 거래만 모아 정렬합니다.
- **원자적 교체**: 수정/삭제는 임시 파일에 모두 쓴 뒤 `os.replace`로 이름을 바꿔, 중간에 꺼져도 원본이 남습니다.
- **데코레이터**: `handle_errors`, `log_call`, `measure_time`으로 공통 기능을 분리했습니다.
