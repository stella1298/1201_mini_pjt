# 경량화 파이프라인 수행 기록

| 항목 | 내용 |
|---|---|
| 이름 | 권해나 |
| GitHub 저장소 | https://github.com/stella1298/1201_mini_pjt |
| 실행 환경 | Windows 11 + Docker Desktop, 교안 제공 `local_d71` 컨테이너의 JupyterLab (CPU) · pytest, pyyaml |
| 구현 · 검사한 범위 | Step 1에서 Step 6까지 모두 실행 : 결과 비교, 출시 게이트, 승인 · 중복 방지 · 상태 유지 · 복구, 경계 테스트, 로컬 CI 리허설, 배포 명세, 기준 변경 비교 |
| 미완성 · 미수행 범위 | 원격 GitHub Actions 실행, 실제 모델 서버 배포, GPU 실측 자료로의 `measured` 출시 |

<br>

## 실행 방법

```bash
cd work_d71
python -m pytest -q test_contracts.py test_my_boundary.py      # → 15 passed
python release_cli.py --pair cases/pass/pair.json --rules rules.json --check-only   # → {"ok": true, "reasons": []}
```

- 첫 줄 : 공개 테스트 14개 + 직접 만든 경계 테스트 1개
- 둘째 줄 : 저장된 `pass` 사례에 게이트만 적용 (참조 파일은 바꾸지 않음)
- 다른 사례는 `cases/slow/pair.json`처럼 경로만 바꾸면 차단 이유가 출력된다

<br>

---

## 1. 목표와 이전 코드의 변형

> 경량화 후보가 원본과 **같은 조건**에서 측정됐는지 먼저 확인하고, 품질 · 크기 · 속도 기준을 모두 지킨 후보만 **승인 후** 운영 참조로 올린다. 실패하면 운영 참조를 그대로 두고, 필요하면 직전 참조로 되돌린다.

| 작성한 함수 | 참고한 교안 | 가져온 동작 | 이번에 바꾼 부분 |
|---|---|---|---|
| `compare_results` | D66 Step 2 `count_flips()`<br>D69 1절 `answer_correct()` | 원본은 맞히고 후보는 틀린 문항(flip) 찾기<br>채점할 수 없는 입력은 채점하지 않기 | 공통 문항만 보지 않고, 조건 · 문항 ID · bool이 하나라도 다르면 **비교 자체를 거부**<br>flip을 개수가 아닌 **문항 ID 목록**으로 반환 |
| `evaluate_gate` | D68 1.1절 `gate`, `decide_promotion()` | 승격 전에 판정<br>빠진 값은 불합격 | Airflow 예외 대신 일반 함수로<br>첫 이유 하나가 아니라 **어긴 기준을 모두** 모음<br>판정 항목을 요청 실패 · 정답 감소 · 가중치 · 한자 비율 · 응답 시간까지 확장 |
| `release` / `rollback` | D68 3.3절 gate 실패 뒤 current 유지<br>D68 `promote()` 같은 번들 건너뛰기<br>D66 Step 6 `rollback()` | gate 실패 시 current 유지<br>같은 출시면 바꾸지 않음<br>운영 · 직전 두 참조 | MLflow 별칭 대신 `current.json` · `previous.json`<br>승인 · 자료 종류 검사 추가<br>D66은 운영 · 직전을 맞바꿨지만, 이번엔 **previous를 남겨 둔 채** 복원 |

<br>

---

## 2. 실행 결과와 스크린샷

### 결과 비교와 게이트

| 사례 | 비교 가능 | 정답 수 (원본 / 후보) | flips | 판정 | 차단 이유 |
|---|:---:|:---:|:---:|:---:|---|
| pass | O | 6 / 6 | | **통과** | |
| same_total_flip | O | 6 / 6 | Q1 | 차단 | 맞음→틀림 ['Q1'] > 허용 0개 |
| missing_weight | O | 6 / 6 | | 차단 | 후보 가중치 누락 (None) |
| different_questions | **X** | None | None | 차단 | 질문 해시 불일치 |
| slow | O | 6 / 6 | | 차단 | ttft_p99 3.0초 > 기준 2.0초 |
| next_pass | O | 6 / 6 | | **통과** | |

**실행 전 예상과 실제 결과**

`different_questions`는 예상대로 비교 단계에서 멈췄고, 정답 수와 flips가 `None`으로 남았다. 0이 아니라 None이므로 "후보가 다 틀렸다"로 잘못 읽힐 여지가 없다. 예상과 다른 사례는 없었다.

**정답 총수는 같지만 판정이 달라진 문항과 이유**

`same_total_flip`은 원본 · 후보 모두 6문항을 맞혔다. 하지만 문항별로 보면 Q1은 맞음 → 틀림, Q7은 틀림 → 맞음이다. 규정 안내에서는 **원래 맞히던 질문을 틀리게 된 것** 자체가 사고이므로, 총점이 아니라 flip으로 차단했다.

**측정 누락을 0으로 처리하면 생길 잘못된 판단**

| 빠진 값 | 0으로 채우면 | 결과 |
|---|---|---|
| 후보 가중치 | 비율 0 / 10 = 0 | 가장 잘 줄인 모델로 **통과** |
| 요청 실패 기록 | 실패 0건 | 실패 없는 모델로 **통과** |

측정하지 않은 것이 가장 좋은 값으로 바뀐다. 그래서 모든 측정값을 `finite_number()`로 확인하고, 없거나 음수 · 무한대 · 문자열이면 차단 이유로 기록했다.

**근거 파일** : [observations.json](work_d71/observations.json)

**스크린샷과 설명** : 여섯 사례의 판정과 차단 이유. 통과는 pass와 next_pass 둘뿐이고, `different_questions`만 비교 단계에서 멈춰 숫자가 `None`이다.

![결과 비교와 게이트 판정](screenshots/01-gate-observations.png)

<br>

### 실패 전후 상태와 복구

임시 폴더에서 아래 순서로 실행하고, 단계마다 `current.json`을 **파일에서 다시 읽어** 기록했다.

| 단계 | current의 모델 | release_id |
|---|---|---|
| 1. pass 승인 | candidate-v1 | `rehearsal-70fdb900ace2-185ffd90` |
| 2. next_pass 승인 | candidate-v2 | `rehearsal-856d7617cdf7-185ffd90` |
| └ 이때 previous | candidate-v1 | `rehearsal-70fdb900ace2-185ffd90` |
| 3. same_total_flip 시도 → **차단** | candidate-v2 (그대로) | `rehearsal-856d7617cdf7-185ffd90` |
| 4. rollback | candidate-v1 | `rehearsal-70fdb900ace2-185ffd90` |

**실패 전후 current가 유지됐는지**

유지됐다 (`3_실패_전후_같음: true`). `release()`는 판정을 `gate.json`에 남긴 뒤 실패면 바로 반환한다. current를 쓰는 코드는 승인 · 자료 종류 · 중복 검사를 모두 지난 **맨 마지막에만** 있다.

**복구 뒤 어떤 기록과 같아졌는지**

첫 출시(candidate-v1) 기록과 같아졌다 (`4_복구가_첫_출시와_같음: true`). `created_at`까지 같으므로 새로 만든 기록이 아니라 보관해 둔 바로 그 기록이다.

**같은 후보를 다시 실행했을 때 previous가 유지됐는지**

공개 테스트 `test_duplicate_and_rollback`으로 확인했다. 같은 후보를 다시 승인하면 `release_id`가 current와 같아 `changed: False`를 반환하고, previous 파일은 바이트 단위로 그대로다. 이 검사가 없으면 previous가 current 자신으로 덮여 진짜 직전 기록을 잃는다.

**근거 파일** : [rehearsal_evidence.json](work_d71/rehearsal_evidence.json) · [ci_test.log](work_d71/ci_test.log)

**스크린샷과 설명** : 단계별 current의 모델과 release_id. 마지막 두 줄의 `True`가 상태 유지와 복구의 판정이다.

![실패 차단 전후 current와 복구](screenshots/02-rehearsal-state.png)

<br>

### 테스트와 CI 리허설

**직접 추가한 경계 입력 · 기대 판정 · 실제 결과**

| 입력 (원본 10.0 GiB 기준) | 비율 | 기대 판정 | 실제 |
|---|:---:|---|:---:|
| 후보 4.5 GiB | 0.45 (기준과 같음) | 통과 | 통과 |
| 후보 4.51 GiB | 0.451 | 차단, 이유에 "가중치" 포함 | 차단 |

**이 테스트가 찾으려는 오류**

기준은 "0.45 **이하**"인데 코드에서 `<`로 비교하는 실수. 공개 테스트의 후보는 0.40이라 이 실수를 못 잡는다. 차단 이유까지 확인하는 건, 다른 칸이 깨져 엉뚱한 이유로 막혀도 테스트가 통과해 버리는 것을 막기 위해서다.

**로컬과 CI에 연결한 명령**

| 단계 | 명령 | 결과 |
|---|---|---|
| Regression | `python -m pytest -q test_contracts.py test_my_boundary.py` | 15 passed, 종료 코드 0 |
| Evaluate saved artifacts | `python release_cli.py --pair cases/pass/pair.json --rules rules.json --check-only` | `ok: true`, 종료 코드 0 |

두 명령을 [release.yml](work_d71/.github/workflows/release.yml)에 넣었다 (수동 실행, 자체 Linux CPU 러너, 읽기 전용 권한). 로컬 리허설은 앞 단계가 실패하면 다음 단계를 실행하지 않는다.

**근거 파일** : [test_my_boundary.py](work_d71/test_my_boundary.py) · [test_status.json](work_d71/test_status.json) · [ci_rehearsal.json](work_d71/ci_rehearsal.json)

**스크린샷과 설명** : 노트북 커널의 파이썬으로 테스트 15개 통과 / workflow의 두 단계를 순서대로 실행해 둘 다 종료 코드 0(성공).

![pytest 결과](screenshots/03-pytest.png)

![CI 리허설 두 단계](screenshots/04-ci-rehearsal.png)

<br>

---

## 3. 기준 변경과 나의 판단

**같은 자료에 적용한 원래 기준과 완화한 기준**

`same_total_flip` 자료에 flip 허용만 0개 → 1개로 바꿔 적용했다. 다른 기준은 그대로다.

| 기준 | 판정 |
|---|---|
| 원래 (`max_flips: 0`) | 차단 : 맞음→틀림 ['Q1'] > 허용 0개 |
| 완화 (`max_flips: 1`) | 통과 |

**판정이 달라진 이유**

자료와 모델은 하나도 바뀌지 않았다. 통과는 **품질이 좋아져서가 아니라 기준이 느슨해져서**다.

**내가 선택할 기준과 업무상 이유**

`max_flips: 0`을 유지한다. 완화하면 Q1을 틀리는 모델이 운영에 올라가 버린다. Q7을 새로 맞힌 것이 Q1의 오답을 상쇄하지 않는다. Q1이 왜 틀렸는지 확인하고, 양자화 방식이나 프롬프트를 고친 뒤 다시 측정하겠다.

**근거 파일** : [policy_comparison.json](work_d71/policy_comparison.json)

![같은 자료에 두 기준을 적용한 결과](screenshots/05-policy-comparison.png)

<br>

---

## 4. 배포 준비와 한계

**모델 경로 · 권한 · 준비 상태에서 확인할 조건**

| 항목 | 조건 |
|---|---|
| 모델 경로 | 컨테이너에 읽기 전용으로 마운트, `current.json`의 `candidate_sha256`과 대조 (실제 경로 미확인) |
| 이미지 | 사내 레지스트리에서 태그와 다이제스트를 확인해 고정, `latest` 사용 안 함 (미확인) |
| 키 | 이미지 · 저장소에 넣지 않고 실행할 때 환경 변수나 시크릿 저장소에서 주입 |
| 준비 상태 | `/health` → 모델 로드 완료 → 알려진 질문 1건의 실제 응답. 셋 다 통과해야 요청을 넘김 (D67의 생존 / 준비 구분) |

**참조 복구 후 실제 서비스에서 추가로 확인해야 할 일**

`rollback()`은 파일 참조만 바꾼다. 서버가 그 모델로 다시 떴는지, 준비 상태 세 가지와 회귀 문항(Q1 등)을 실제 응답으로 확인해야 서비스 복구라고 말할 수 있다.

**합성 입력 · 로컬 CI · 파일 참조 리허설만으로 확인하지 못한 범위**

| 범위 | 내용 |
|---|---|
| 실제 모델 품질 | 모든 수치는 교안의 합성 자료 |
| GPU 성능 | 응답 시간도 합성 값. 그래서 `measured` 출시는 양쪽 `mode`가 `gpu`인 자료만 받도록 막았다 |
| 원격 CI | GitHub Actions에서 실제로 돌리지 않음. 러너 등록 · 승인 · 인증 설정도 안 함 |
| 실제 배포 | 서버 기동과 트래픽 전환은 하지 않음 |

`measured` 차단의 근거 : 공개 테스트 `test_approval_and_source_boundaries`가 합성 자료(`mode: classroom-fixture`)인 `pass` 사례를 승인까지 붙여 `measured`로 출시하려 하고, `ValueError`가 나는지와 `current.json`이 만들어지지 않았는지를 확인한다. 이 테스트를 포함해 15개가 통과했다.

**미완성 부분이나 오류, 원인으로 추정한 내용과 다음 확인**

- Step 6에서 `NameError: name 'evaluate_gate' is not defined` → 앞 셀이 모듈째 import해서 함수 이름만으로는 부를 수 없었다. `release_policy.evaluate_gate(...)`로 고쳐 실행했다.
- `ci_test.log`에 pytest 색상 코드가 섞여 있다. 결과에는 영향이 없고, 다음에는 `--color=no`를 붙인다.

**근거 파일** : [onprem_deployment.json](work_d71/onprem_deployment.json)

<br>

---

## 제출 전 확인

- [x] 저장한 노트북, 작성 코드와 위 근거 파일을 저장소에 올렸습니다.
- [x] 스크린샷 경로가 맞고 GitHub의 README에서 실제로 표시됩니다.
- [ ] 서로 토의한 내용도 제 실행과 근거로 설명했습니다. (해당 없음 : 토의 없이 개인으로 수행)
- [x] 합성 입력을 실측 결과로 표시하지 않았고 미완성 · 미수행을 구분했습니다.
- [x] 평가자가 저장소에 접근할 수 있는지 확인하고 저장소 URL을 제출합니다.
