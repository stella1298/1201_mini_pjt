from lesson_io import finite_number     # 진짜 숫자만 True. None·문자열·bool·inf·NaN은 False
from result_checks import compare_results

def evaluate_gate(base,candidate,rules):
    """통과하면 {'ok': True, 'reasons': []}, 실패하면 이유 목록을 반환합니다.

    비교 불가, 요청 실패/누락, 정답 감소, flip, 가중치/언어/응답 시간 기준을 검사합니다.
    빠진 측정값을 0으로 바꾸지 않습니다. 이번 단계는 파일을 변경하지 않습니다.
    """
    # 전체 작성. D68 1.1절 gate와 3.3절 실패 흐름을 일반 함수로 바꿉니다.
    #  - D68에서 가져온 것 : 승격 전에 판정, 읽을 수 없거나 빠진 값은 불합격(불합격이 기본값)
    #  - 바꾼 것 : AirflowFailException으로 멈추는 대신 {'ok','reasons'}를 반환,
    #             첫 이유 하나가 아니라 어긴 기준을 모두 reasons에 모은다
    #  - 빠진 값을 0으로 채우면 '가장 좋은 값'으로 통과해 버린다  [설명 ③]

    # ── 1. 비교 불가 → Step 1의 이유 그대로 반환 (다른 시험이면 아래 계산이 무의미) ──
    comparison = compare_results(base, candidate)
    if not comparison['comparable']:
        return {'ok': False, 'reasons': comparison['reasons']}

    reasons = []

    # ── 2. 요청 실패/누락 : 양쪽 모두 '기록이 있고' 0이어야 통과 ──  [설명 ③]
    for name, data in [('원본', base), ('후보', candidate)]:
        failed = data.get('요청 실패')               # 없으면 None → 0으로 바꾸지 않고 실패로 기록
        if not finite_number(failed):
            reasons.append(f'{name} 요청 실패 기록 누락 또는 잘못된 값: {failed!r}')
        elif failed != 0:
            reasons.append(f'{name} 요청 실패 {failed}건')

    # ── 3. 정답 감소, flip ──  [설명 ②] 사례 same_total_flip
    drop = comparison['base_correct'] - comparison['candidate_correct']
    if drop > rules['max_correct_drop']:
        reasons.append(f'정답 수 감소 {drop}개 > 허용 {rules["max_correct_drop"]}')
    if len(comparison['flips']) > rules['max_flips']:      # 총점이 같아도 flip이 있으면 차단
        reasons.append(f'맞음→틀림 {comparison["flips"]} > 허용 {rules["max_flips"]}개')

    # ── 4. 가중치 : 후보/원본 비율이 양의 유한한 수이고 0.45 이하 ──  [설명 ③] 사례 missing_weight
    bw = (base.get('startup') or {}).get('weights_gib')      # `or {}` : startup 자체가 없어도 안 터짐
    cw = (candidate.get('startup') or {}).get('weights_gib')
    if not (finite_number(bw) and bw > 0 and finite_number(cw) and cw > 0):
        reasons.append(f'가중치 크기 누락 또는 잘못된 값: 원본 {bw!r}, 후보 {cw!r}')
    else:
        ratio = cw / bw
        if ratio > rules['max_weight_ratio']:        # '이하'가 통과이므로 > 일 때만 차단 (내 경계 테스트)
            reasons.append(f'가중치 비율 {ratio:.3f} > 기준 {rules["max_weight_ratio"]}')

    # ── 5. 언어 : 한자 섞인 답 비율 0.0 이하. 음수·누락은 잘못된 입력 ──
    cjk = (candidate.get('output') or {}).get('한자 섞인 답 비율')
    if not finite_number(cjk) or cjk < 0:
        reasons.append(f'한자 비율 누락 또는 잘못된 값: {cjk!r}')
    elif cjk > rules['max_cjk']:
        reasons.append(f'한자 비율 {cjk} > 기준 {rules["max_cjk"]}')

    # ── 6. 응답 시간 : 기준을 모두 지킨 운용 조건(동시 사용자 단계)이 하나 이상 ──  사례 slow
    def good_point(p):
        # 실패 0, 첫 응답 청크 p99(ttft_p99) ≤ 2.0초, 청크 간격 p99(chunk_gap_p99) ≤ 0.1초
        return (isinstance(p, dict)
                and finite_number(p.get('실패')) and p['실패'] == 0
                and finite_number(p.get('ttft_p99')) and p['ttft_p99'] <= rules['slo_ttft']
                and finite_number(p.get('chunk_gap_p99')) and p['chunk_gap_p99'] <= rules['slo_itl'])
    curve = candidate.get('curve')
    if not isinstance(curve, list) or not any(good_point(p) for p in curve):
        reasons.append(f'응답 시간 기준(실패 0, ttft_p99 ≤ {rules["slo_ttft"]}, '
                       f'chunk_gap_p99 ≤ {rules["slo_itl"]})을 만족하는 운용점 없음')

    # 이유가 하나도 없을 때만 통과. 이 함수는 파일을 쓰지 않는다 (저장은 Step 3 release가 담당)
    return {'ok': not reasons, 'reasons': reasons}
