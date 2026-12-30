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
| CSV 가져오기 (잘못된 행만 건너뜀) | `python -m budget_app import --from sample_import.csv` |
| CSV 가져오기 (하나라도 잘못되면 전체 취소) | `python -m budget_app import --from sample_import.csv --strict` |
| CSV 내보내기 | `python -m budget_app export --out export.csv --month 2024-01` |
| 백업 | `python -m budget_app backup` |
| 반복 내역 | `python -m budget_app recurring add` / `recurring list` / `recurring remove --id RC-001` |
| 반복 내역 생성 | `python -m budget_app recurring apply --month 2024-02` |

### 동작 규칙

- **update는 옵션 방식으로 고정**합니다. `--id`는 필수이고, `--date --type --category --amount --memo --tags` 중 바꿀 것만 씁니다.
- 거래나 반복 내역에서 쓰고 있는 카테고리는 **삭제를 막습니다**.
- `export`는 `--month` 또는 `--from`/`--to` 조건이 꼭 필요합니다.
- `import`의 부분 성공과 롤백 기준은 [8번](#8-깨진-csv를-가져올-때-부분-성공과-롤백)에 정리했습니다. 같은 파일을 두 번 가져오면 거래도 두 번 등록됩니다.
- `recurring apply`는 같은 달에 여러 번 실행해도 중복으로 만들지 않습니다. 31일이 없는 달은 말일로 만듭니다.
- 각 명령의 세부 옵션은 `python -m budget_app <명령> --help`로 볼 수 있습니다.
- 정상 종료 코드는 0, 오류는 0이 아닌 값입니다. (일반 오류 1, 명령어 오류 2, 입력 중단 130)

### 옵션 전체

| 명령 | 옵션 |
| --- | --- |
| `list` | `--limit N` (기본값 10) |
| `search` | `--from` `--to` `--category` `--type` `--q`(메모 키워드) `--tag` |
| `summary` | `--month`(필수) `--top N` (기본값 5) |
| `update` | `--id`(필수) `--date` `--type` `--category` `--amount` `--memo` `--tags` |
| `delete` | `--id`(필수) |
| `import` | `--from`(필수) `--strict` |
| `export` | `--out`(필수) `--month` `--from` `--to` |
| 모든 명령 | `--data-dir 폴더` `--help` |

### 예산 설정이 요약에 연결되는 예시

`budget set`은 `budgets.jsonl`에 저장하고(`BudgetStore.set`), `summary`는 그 값을 읽어 사용률과 초과 여부를 계산합니다(`BudgetService.summarize`).

```text
$ python -m budget_app budget set --month 2024-01 --amount 100000
[저장 완료] 2024-01 예산 100,000원

$ python -m budget_app summary --month 2024-01 --top 2
[2024-01 요약]
총 수입: 300,000원
총 지출: 115,000원
잔액: 185,000원
예산: 100,000원 (사용률 115.0%)
[경고] 예산을 15,000원 초과했습니다!

지출 TOP 2
1) 구독  50,000원
2) 쇼핑  30,000원
```

### 사용 중인 카테고리 삭제를 막는 예시

```text
$ python -m budget_app category remove --name 식비
[오류] '식비' 카테고리를 사용하는 거래가 1건 있어 삭제할 수 없습니다.
[힌트] 해당 거래를 update 로 다른 카테고리로 바꾸거나 delete 로 지운 뒤 다시 시도하세요.
$ echo $?
1
```

## 3. 저장 파일 위치와 형식

기본 위치는 `./data`이고 `--data-dir 폴더`로 바꿀 수 있습니다. 형식은 JSONL(한 줄에 JSON 1개, UTF-8)입니다.

| 파일 | 내용 | 한 줄 예시 |
| --- | --- | --- |
| `transactions.jsonl` | 거래 | `{"id": "TX-000001", "type": "expense", "date": "2024-01-15", "amount": 15000, "category": "식비", "memo": "점심", "tags": ["학교"], "recurring_id": ""}` |
| `categories.jsonl` | 카테고리 | `{"name": "식비"}` |
| `budgets.jsonl` | 월 예산 | `{"month": "2024-01", "amount": 500000}` |
| `recurring.jsonl` | 반복 내역 규칙 | `{"id": "RC-001", "day": 5, "type": "expense", "amount": 50000, "category": "구독", "memo": "구독료", "tags": []}` |
| `app.log` | 실행 로그와 실행 시간 | |
| `import_report.txt` | 마지막 import에서 건너뛴 행과 이유 (잘못된 행이 있을 때만) | |
| `backups/` | 백업 zip 파일 | |

백업으로 복구하려면 `backups`의 zip 파일을 풀어 나온 `.jsonl` 파일을 저장 폴더에 덮어씁니다.

### JSONL을 선택한 이유 (CSV와 비교)

| 비교 | JSONL | CSV |
| --- | --- | --- |
| 태그처럼 값이 여러 개인 항목 | 목록(`["배달", "학교"]`) 그대로 저장 | 쉼표로 합치고 다시 나눠야 함 |
| 숫자와 글자 구분 | `15000`과 `"15000"`이 구분됨 | 전부 글자라서 읽을 때마다 바꿔야 함 |
| 항목 추가 | 예전 줄은 그대로 두고 기본값으로 읽음 | 헤더와 모든 줄의 칸 수를 맞춰야 함 |
| 한 줄씩 추가하고 읽기 | 쉬움 | 메모에 줄바꿈이 있으면 한 줄이 한 건이 아님 |
| 파일 크기 | 항목 이름이 줄마다 반복돼 큼 | 작음 |
| 엑셀로 열기 | 불편함 | 편함 |

거래에는 태그 목록이 있고, 추가(`add`)는 파일 끝에 한 줄만 붙이면 되며, 한 줄이 항상 한 건이라 제너레이터로 읽기 쉽습니다. 그래서 **내부 저장은 JSONL**로 정했습니다. 파일이 커지고 엑셀에서 보기 불편한 단점은 있지만, 사람이 엑셀로 볼 때는 `export`로 **CSV를 만들어** 보완합니다.

### 껐다 켜도 데이터가 남는지 확인한 기록

명령을 실행할 때마다 프로그램은 완전히 종료됩니다. 아래는 빈 폴더에서 시작해, 서로 다른 실행 사이에 데이터가 남는지 비교한 실제 출력입니다.

```text
# 첫 실행: 거래 없음
$ python -m budget_app list
[안내] 저장 파일을 준비했습니다: data
등록된 거래가 없습니다.

# 저장 (실행이 끝나면 프로그램 종료)
$ python -m budget_app add
날짜(YYYY-MM-DD): 2024-01-15
타입(income/expense): expense
등록된 카테고리: 식비, 교통, 쇼핑, 구독, 코디세이, 용돈, 기타
카테고리: 식비
금액(양수): 15000
메모(선택): 점심
태그(쉼표로 구분, 없으면 엔터): 학교
[저장 완료] id=TX-000001

$ python -m budget_app budget set --month 2024-01 --amount 500000
[저장 완료] 2024-01 예산 500,000원

# 다시 실행: 그대로 남아 있음
$ python -m budget_app list
ID        | 날짜       | 타입    | 카테고리 |   금액 | 메모 | 태그
----------+------------+---------+----------+--------+------+-----
TX-000001 | 2024-01-15 | expense | 식비     | 15,000 | 점심 | 학교

$ python -m budget_app budget list
- 2024-01: 500,000원
```

첫 실행에는 거래가 없었고, 저장한 뒤 다시 실행하면 거래와 예산이 그대로 나옵니다. 같은 확인을 `tests/test_budget_app.py`의 `test_data_survives_restart`가 자동으로 합니다.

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

`export`가 만드는 컬럼은 위 6개와 이름, 순서가 똑같습니다(`services.py`의 `CSV_COLUMNS` 하나를 함께 사용). 그래서 내보낸 파일을 고치지 않고 그대로 다시 `import`할 수 있고, `test_export_then_import_keeps_values`로 확인했습니다.

## 5. 구조

흐름: `cli` → `services` → `storage` → 파일

| 파일 | 책임 | `delete --id TX-000001`을 실행하면 |
| --- | --- | --- |
| `__main__.py` | 시작점, 종료 코드 전달 | `main()`을 부름 |
| `cli.py` | CLI: 명령어 해석, 입력, 출력 | 옵션을 읽고 `[삭제 완료]`를 출력 |
| `services.py` | 서비스: 가계부 규칙 | 그 id가 있는지 확인하고, 없으면 오류 |
| `storage.py` | 저장소: JSONL 파일 읽기/쓰기 | 그 거래만 빼고 파일을 다시 씀 |
| `models.py` | 모델: 데이터의 모양 | 파일의 한 줄을 `Transaction`으로 바꿈 |
| `validators.py` | 입력 검증 | (날짜, 금액 등을 받을 때 사용) |
| `formatter.py` | 표와 요약 출력 모양 | (목록, 요약을 출력할 때 사용) |
| `decorators.py` | 예외 처리, 로그, 시간 측정 | 시작, 완료, 걸린 시간을 기록 |
| `errors.py` | 오류 종류 | "없는 데이터" 오류를 정의 |

### 클래스별 책임과 경계

클래스를 나눈 기준은 **"무엇이 바뀌면 이 클래스를 고쳐야 하는가"** 입니다. 고칠 이유가 다르면 다른 클래스로 나눴습니다.

| 클래스 | 맡는 일 | 맡지 않는 일 | 고쳐야 하는 때 |
| --- | --- | --- | --- |
| `Transaction` | 거래 1건의 항목과 형식 | 파일, 화면 | 거래에 항목을 추가할 때 |
| `TransactionRepository` | 거래를 파일에서 읽고 쓰기 | 합계, 예산, 카테고리 규칙 | 저장 방식을 바꿀 때 |
| `CategoryStore` / `BudgetStore` / `RecurringStore` | 카테고리 / 예산 / 반복 규칙 파일 읽고 쓰기 | 서로의 데이터 | 그 파일의 형식을 바꿀 때 |
| `JsonlFile` | JSONL 한 줄 읽기, 추가, 안전한 교체 | 줄 안의 내용이 거래인지 예산인지 | JSONL 처리 방법을 바꿀 때 |
| `BudgetService` | 요약, 검색, 삭제 차단 같은 규칙 | 파일 열기(저장소), `print`(CLI) | 가계부 규칙을 바꿀 때 |

**경계 예시: 사용 중인 카테고리 삭제 막기.** `CategoryStore`는 카테고리만 알고 거래는 모릅니다. "거래에서 쓰는 중인가?"는 거래와 카테고리를 함께 봐야 하는 규칙이므로 `BudgetService.remove_category()`가 판단합니다. 저장을 JSONL에서 SQLite로 바꾼다면 저장소 클래스를 고치고, 요약이나 삭제 차단 규칙은 그대로 둘 수 있습니다.

## 6. 설계 설명

### 제너레이터

`storage.py`의 `stream()`이 파일을 한 줄씩 `yield`합니다. 한 건을 처리하고 나면 그 거래를 메모리에 남겨 둘 필요가 없어서, 파일이 커져도 메모리가 거의 늘지 않습니다. `list`는 읽으면서 최신 N건만 남기고, `search`는 조건에 맞는 거래만 모아 정렬합니다. 10만 건에서 최신 10건을 찾을 때 최대 메모리는 **스트리밍 0.05MB, 전부 읽기 67.0MB**였습니다.

### 데코레이터

명령 함수 18개에 똑같은 코드를 반복하지 않도록 공통 기능을 분리했습니다.

| 데코레이터 | 감싸는 곳 | 하는 일 |
| --- | --- | --- |
| `handle_errors` | `main()` | 오류를 원인 + 힌트로 출력하고 종료 코드를 돌려줌 |
| `log_call` | 모든 `cmd_` 함수 | 시작, 완료, 실패를 `app.log`에 기록 |
| `measure_time` | 모든 `cmd_` 함수 | 걸린 시간을 `app.log`에 기록 |

```python
@log_call
@measure_time
def cmd_delete(args: Args, service: BudgetService) -> None:
    service.delete_transaction(args.id)      # 삭제만 신경 쓰면 된다
    print(f"[삭제 완료] id={args.id}")
```

### 오류 처리와 종료 코드

- **콘솔**에는 사용자가 고칠 수 있도록 원인과 힌트만 보여 줍니다.
- **로그**(`app.log`)에는 개발자가 원인을 찾도록 실행 기록을 남깁니다. 예상하지 못한 오류의 스택트레이스도 여기에만 남깁니다.
- 종료 코드는 이렇게 전달됩니다: 오류 발생 → `handle_errors`가 `error.exit_code`를 반환 → `main()`의 반환값 → `__main__.py`의 `sys.exit(main())` → 터미널. 터미널에서 `echo $?`로 확인할 수 있습니다.

### 안전한 수정/삭제 (원자적 교체)

원본 파일에 바로 쓰다가 프로그램이 꺼지면 앞부분만 남은 깨진 파일이 됩니다. 그래서 `transactions.jsonl.tmp`에 전부 쓴 뒤 `os.replace`로 이름을 한 번에 바꿉니다. 언제 멈춰도 파일은 "바꾸기 전" 아니면 "바꾼 후"이고, 중간 상태가 없습니다. `test_original_kept_when_replace_fails`로 확인했습니다.

### 타입 힌트의 이점

**1) 가독성: 함수 안을 읽지 않아도 쓰는 법을 안다.**

```python
def latest(self, limit: int) -> list[Transaction]:
def filter(self, condition: SearchFilter) -> Iterator[Transaction]:
def find(self, tx_id: str) -> Transaction | None:
```

- `latest`는 완성된 **목록**을, `filter`는 한 건씩 꺼내는 **제너레이터**를 돌려준다는 차이가 첫 줄에서 보입니다.
- `find`의 `| None`은 "거래가 없을 수 있다"는 뜻입니다. 그래서 `_get_transaction()`은 `None`을 먼저 확인하고 "없는 데이터입니다" 오류를 냅니다.

**2) 검증: 실행하기 전에 실수를 찾는다.**

입력값은 모두 글자(`str`)라서 `parse_amount(text: str) -> int`처럼 숫자로 바꿔야 합니다. 바꾸는 것을 잊고 아래처럼 쓰면,

```python
service.latest("3")
service.budgets.set("2026-12", "350000")
```

타입 검사 도구 mypy가 실행 전에 알려 줍니다. (실제 출력)

```text
example.py:4: error: Argument 1 to "latest" of "BudgetService" has incompatible type "str"; expected "int"  [arg-type]
example.py:5: error: Argument 2 to "set" of "BudgetStore" has incompatible type "str"; expected "int"  [arg-type]
Found 2 errors in 1 file (checked 1 source file)
```

`mypy --strict budget_app` 검사 결과는 오류 0개입니다. mypy는 개발할 때만 쓴 도구이고, 프로그램 실행에는 필요하지 않습니다. 참고로 파이썬은 실행할 때 타입 힌트를 검사하지 않으므로, 사용자가 입력한 값은 `validators.py`가 따로 검증합니다.

## 7. 거래가 10만 건이면: 병목과 개선 방안

거래 10만 건(15.8MB)을 만들어 측정했습니다. (Python 3.13, Linux, 3번 중 가장 빠른 값)

| 작업 | 시간 | 이유 |
| --- | --- | --- |
| 목록 최신 10건 (`list`) | 0.66초 | 전체를 읽어야 최신 10건을 알 수 있음 |
| 한 달 검색 (`search`) | 0.67초 | 다른 달의 거래도 읽어서 걸러야 함 |
| 한 달 요약 (`summary`) | 0.68초 | 위와 같음 |
| 추가 (`add`) | 0.68초 | 새 id를 정하려고 전체를 한 번 읽음 |
| 수정 (`update`) | 1.74초 | 거래를 찾느라 읽고, 전체를 다시 읽어 새로 씀 |

**병목은 "매번 파일 전체를 읽고 해석하는 것"입니다.** 파일을 줄 단위로 읽기만 하면 0.03초인데, 각 줄의 JSON을 해석하면 0.28초, `Transaction`으로 바꾸며 검증까지 하면 약 0.66초가 됩니다. 디스크보다 줄마다 하는 해석과 검증이 오래 걸립니다. 수정은 여기에 전체를 다시 쓰는 시간이 더해져 가장 느립니다.

이미 적용한 것: 스트리밍으로 메모리를 줄였고, `list`는 전체를 정렬하지 않고 `heapq.nlargest`로 최신 N건만 남깁니다.

| 개선 방안 | 줄어드는 것 | 단점 |
| --- | --- | --- |
| 1. 마지막 id를 따로 저장 | `add`가 전체를 읽지 않고 한 줄만 추가 | 저장할 파일이 하나 늘어남 |
| 2. 월별로 파일 나누기 (`transactions-2026-12.jsonl`) | 한 달 요약과 검색이 읽는 양이 약 1/12 (1년 치가 고르게 있을 때) | id로 찾을 때 여러 파일을 봐야 함 |
| 3. SQLite로 바꾸고 날짜와 id에 인덱스 만들기 | 필요한 거래만 찾아 읽고 수정 | JSONL을 쓰는 이번 과제 조건과 맞지 않음 |

개인 가계부는 하루 10건씩 써도 10만 건까지 약 27년이 걸리므로 지금은 단순한 구조를 유지했습니다. 느려지면 1 → 2 → 3 순서로 적용합니다. 저장소 계층을 나눠 둬서 대부분 `storage.py` 안에서 고칠 수 있습니다.

## 8. 깨진 CSV를 가져올 때: 부분 성공과 롤백

| 상황 | 처리 | 저장되는 거래 |
| --- | --- | --- |
| 일부 행이 잘못됨 (날짜, 금액, 타입, 없는 카테고리) | **부분 성공**: 잘못된 행만 건너뜀 | 올바른 행만 |
| `--strict`인데 잘못된 행이 1개라도 있음 | **전체 롤백** | 0건 |
| 필수 컬럼이 없음, UTF-8이 아님 | **전체 롤백** | 0건 |
| 저장 도중 오류 발생 | **전체 롤백** | 0건 |

- **기준**: 행 하나의 문제는 다른 행에 영향이 없으므로 건너뛰고, 파일 전체를 믿을 수 없는 문제면 모두 취소합니다. 하나도 빠지면 안 되는 자료는 `--strict`를 씁니다.
- **롤백 방법**: 기존 거래와 새 거래를 임시 파일에 모두 쓴 뒤 마지막에 원본과 교체합니다. 교체 전에 오류가 나면 임시 파일만 지우므로 원본은 그대로입니다.
- **리포트**: 건너뛴 행의 줄 번호와 이유를 화면에 보여 주고(`--strict`는 파일 위치 안내), `import_report.txt`에도 저장합니다. 그 줄만 고쳐서 새 CSV로 다시 가져오면 됩니다.

3개 행 중 하나의 날짜가 잘못된 CSV로 실행한 실제 출력입니다.

```text
$ python -m budget_app import --from broken.csv --strict
[오류] 잘못된 행이 1개 있어 한 건도 저장하지 않았습니다(전체 롤백).
[힌트] 이유는 data/import_report.txt 에서 확인하고 고친 뒤 다시 실행하세요.

$ python -m budget_app list
등록된 거래가 없습니다.

$ python -m budget_app import --from broken.csv
[완료] imported=2, skipped=1
  - 건너뜀 3번째 줄: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
[리포트] data/import_report.txt

$ cat data/import_report.txt
파일: broken.csv
잘못된 행: 1개
3번째 줄: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
```

## 9. 테스트

```bash
python -m unittest -v
```

| 테스트 | 확인하는 것 |
| --- | --- |
| `test_data_survives_restart` | 껐다 켜도 거래, 카테고리, 예산이 남음 |
| `test_import_partial_success` | 올바른 행만 저장하고 리포트를 남김 |
| `test_import_strict_rolls_back` | `--strict`에서 전체 롤백 |
| `test_original_kept_when_replace_fails` | 삭제 도중 멈춰도 원본 유지 |
| `test_export_then_import_keeps_values` | 내보낸 CSV를 그대로 다시 가져옴 |
| `test_used_category_cannot_be_removed` | 사용 중인 카테고리 삭제 차단 |
| `test_error_has_hint_and_exit_code` | 스택트레이스 없이 힌트 출력, 종료 코드 0 아님 |
