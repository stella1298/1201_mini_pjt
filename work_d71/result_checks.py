from lesson_io import read,pair_paths

# 같아야 하는 측정 조건 (docstring의 '필요한 조건'). 하나라도 없으면 같은 시험인지 증명할 수 없다
REQUIRED = ['mode', 'question_hash', 'questions', 'levels', 'output_tokens']

def compare_results(base,candidate):
    """조건·문항을 검증한 뒤 정답 수와 맞음→틀림 문항을 반환합니다.

    반환 키: comparable, reasons, base_correct, candidate_correct, flips
    비교할 수 없으면 두 정답 수와 flips는 None으로 반환합니다.
    필요한 조건: mode, question_hash, questions, levels, output_tokens
    fp는 모델마다 다르므로 비교에서 제외합니다. 다른 조건은 같아야 합니다.
    correct는 같은 문항 ID를 가진 비어 있지 않은 bool 사전이어야 합니다.
    """
    # 전체 작성. D66 Step 2의 count_flips와 D69 1절의 평가 판정을 변형합니다.
    #  - count_flips에서 가져온 것 : 원본 True·후보 False인 문항(flip) 찾기
    #  - 바꾼 것 : 공통 문항만 보지 않고, 조건·문항 ID·bool이 하나라도 어긋나면 비교 자체를 거부
    #  - D69 answer_correct에서 가져온 것 : 채점할 수 없는 입력은 채점하지 않는다 (→ None)
    reasons = []    # 비교할 수 없는 이유를 모두 모은다 (첫 문제에서 멈추지 않음)

    # ── 1. 필요한 조건 : 양쪽에 다 있는가 ──  [설명 ①] 테스트 missing_condition
    bc = base.get('conditions')          # bc = 원본 조건, cc = 후보 조건
    cc = candidate.get('conditions')
    if not isinstance(bc, dict) or not isinstance(cc, dict):
        reasons.append('conditions가 없거나 사전이 아님')
        bc, cc = {}, {}
    for key in REQUIRED:
        if key not in bc or key not in cc:
            reasons.append(f'필수 조건 누락: {key}')

    # ── 2. fp는 비교에서 제외, 다른 조건은 같아야 함 ──  [설명 ①] 사례 different_questions
    #      fp = 모델 지문. 원본·후보는 다른 모델이라 원래 달라야 정상
    for key in sorted((set(bc) | set(cc)) - {'fp'}):        # | = 양쪽 키 합치기
        if key in bc and key in cc and bc[key] != cc[key]:
            reasons.append(f'조건 불일치: {key} ({bc[key]!r} vs {cc[key]!r})')
        elif (key in bc) != (key in cc) and key not in REQUIRED:   # 필수 키는 1에서 이미 기록
            reasons.append(f'한쪽에만 있는 조건: {key}')

    # ── 3. correct는 같은 문항 ID를 가진 비어 있지 않은 bool 사전 ──
    bcorr = base.get('correct')          # {'Q1': True, 'Q2': True, ...}
    ccorr = candidate.get('correct')
    if not isinstance(bcorr, dict) or not isinstance(ccorr, dict) or not bcorr or not ccorr:
        reasons.append('correct가 비었거나 사전이 아님')
    else:
        # 같은 문항 ID인가. 공통 문항만 남겨 통과시키지 않는다  (테스트 missing_question)
        if set(bcorr) != set(ccorr):
            reasons.append(f'문항 ID 불일치: {sorted(set(bcorr) ^ set(ccorr))}')   # ^ = 한쪽에만 있는 ID
        # 진짜 bool인가. 문자열 'False'는 파이썬에서 참이라 정답으로 세어진다  (테스트 bad_bool)
        bad = {q for d in (bcorr, ccorr) for q, v in d.items() if not isinstance(v, bool)}
        if bad:
            reasons.append(f'bool이 아닌 채점값: {sorted(bad)}')

    # ── 4. 비교할 수 없으면 두 정답 수와 flips는 None ──
    #      0은 "다 틀렸다"는 측정값처럼 보이므로 None(=잴 수 없음)
    if reasons:
        return {'comparable': False, 'reasons': reasons,
                'base_correct': None, 'candidate_correct': None, 'flips': None}

    # ── 5. 비교 가능할 때만 정답 수와 맞음→틀림 문항 ──  [설명 ②] 사례 same_total_flip
    #      flip은 개수가 아니라 문항 ID 목록. 총점이 같아도 무엇이 망가졌는지 남긴다
    flips = sorted(q for q in bcorr if bcorr[q] and not ccorr[q])
    return {'comparable': True, 'reasons': [],
            'base_correct': sum(bcorr.values()),          # True=1, False=0으로 더해짐
            'candidate_correct': sum(ccorr.values()),
            'flips': flips}
