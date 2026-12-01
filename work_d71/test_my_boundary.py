import copy
from lesson_data import example_pair,DEFAULT_RULES
from release_policy import evaluate_gate

def test_my_boundary():
    """공개 테스트와 다른 경계 사례 하나를 만들고 기대 판정을 assert로 확인합니다."""
    # 전체 작성. 예: 가중치 비율이 기준과 정확히 같은 경우 또는 측정값이 음수인 경우.
    # 입력을 어떻게 바꿨는지, 기대 판정이 왜 타당한지 주석으로 설명합니다.
    #
    # 고른 경계 : 가중치 비율이 기준(0.45 이하)과 '정확히 같을 때'와 '조금 넘을 때'
    # 잡으려는 버그 : 기준 비교를 <= 대신 < 로 쓰는 실수. 공개 테스트 후보는 0.40이라 이 실수를 못 잡는다
    base,candidate=example_pair()          # 원본 가중치 10.0 GiB, 나머지는 모두 통과하는 값

    # 입력 1 : 후보 4.5 GiB → 4.5 / 10.0 = 0.45 (기준과 같음)
    # 기대 : 통과. 기준이 '0.45 이하'이므로
    exact=copy.deepcopy(candidate)         # deepcopy : 원본 사전을 건드리지 않고 복사본만 바꿈
    exact['startup']['weights_gib']=4.5
    r=evaluate_gate(base,exact,DEFAULT_RULES)
    assert r['ok'], r['reasons']

    # 입력 2 : 후보 4.51 GiB → 0.451 (기준을 아주 조금 넘음)
    # 기대 : 차단. 그리고 다른 칸이 아니라 '가중치' 때문에 막혀야 한다
    over=copy.deepcopy(candidate)
    over['startup']['weights_gib']=4.51
    r=evaluate_gate(base,over,DEFAULT_RULES)
    assert not r['ok']
    assert any('가중치' in x for x in r['reasons'])
