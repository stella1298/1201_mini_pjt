# [설명 ④] current.json = 지금 운영 중인 기록(D66 '운영' 별칭), previous.json = 바로 전 기록(D66 '직전' 별칭)
#          current를 쓰는 건 맨 마지막(작성 4)뿐. 그 앞에서 걸리면 운영은 그대로
import time
from pathlib import Path
from lesson_io import read,write,sha,pair_paths   # write = 임시 파일에 쓴 뒤 바꿔치기(반쯤 쓴 파일이 안 남음)
from release_policy import evaluate_gate

def release(pair_file,rules_file,root,approved=False,purpose='rehearsal'):
    base_file,candidate_file=pair_paths(pair_file)
    base,candidate=read(base_file),read(candidate_file)
    # 작성 1: evaluate_gate를 호출하고 root/gate.json에 판정을 저장합니다.
    #   → 막혀도 '왜 막혔는지'가 파일로 남는다
    gate=evaluate_gate(base,candidate,read(rules_file))
    write(Path(root)/'gate.json',gate)
    # 작성 2: 실패이면 판정을 반환해 아래 참조 갱신을 중단합니다.
    #   → D68에서 gate가 실패하면 promote가 돌지 않아 current가 유지된 것과 같은 흐름
    if not gate['ok']:
        return gate

    # 승인을 받지 못하면 PermissionError를 발생시킵니다.
    #   → 게이트 통과는 품질 판단, 승인은 배포 책임. 둘은 다른 조건
    if not approved:
        raise PermissionError('게이트는 통과했지만 승인(approved=True)이 없습니다.')
    if purpose not in ['rehearsal','measured']:
        raise ValueError('purpose는 rehearsal 또는 measured입니다.')
    # measured는 양쪽 conditions.mode가 gpu인 자료만 허용합니다.
    # 합성 자료의 mode를 바꾸어 실측으로 표시하지 않습니다.
    #   → 오늘 자료는 mode가 classroom-fixture라 measured로는 항상 막힌다
    if purpose=='measured' and not (base['conditions'].get('mode')=='gpu'
                                    and candidate['conditions'].get('mode')=='gpu'):
        raise ValueError('measured 출시는 양쪽 mode가 gpu인 실측 자료만 허용합니다.')

    root=Path(root)
    # release_id = 목적 + 후보 파일 지문 12자 + 규칙 파일 지문 8자 → 같은 후보·같은 기준이면 항상 같은 ID
    record={'release_id':purpose+'-'+sha(candidate_file)[:12]+'-'+sha(rules_file)[:8],
            'purpose':purpose,'candidate_model':candidate['model'],
            'candidate_sha256':sha(candidate_file),'baseline_sha256':sha(base_file),
            'rules_sha256':sha(rules_file),'source_mode':candidate['conditions']['mode'],
            'created_at':time.time()}
    current=root/'current.json'
    existing=read(current) if current.exists() else None    # 지금 운영 중인 기록 (첫 출시면 None)
    # 작성 3: 같은 release_id가 이미 current라면 changed=False로 반환합니다.
    #   → 이걸 안 하면 previous가 current 자신으로 덮여 진짜 직전 기록을 잃는다 (D68 promote의 같은 번들 건너뛰기)
    if existing and existing.get('release_id')==record['release_id']:
        return {'ok':True,'changed':False,'release':existing}
    # 작성 4: 기존 current가 있으면 previous에 보관하고 새 기록과 current를 저장합니다.
    if existing:
        write(root/'previous.json',existing)
    write(root/'releases'/(record['release_id']+'.json'),record)   # 새 기록 (출시 이력)
    write(current,record)
    return {'ok':True,'changed':True,'release':record}

def rollback(root):
    """previous.json을 current.json으로 복원하고 복원한 기록을 반환합니다.
    previous가 없으면 FileNotFoundError를 발생시킵니다. previous는 유지합니다.
    """
    # 전체 작성. D66 Step 6의 rollback에서 MLflow 별칭을 파일 참조로 바꿉니다.
    #  - D66은 '운영'·'직전' 별칭을 맞바꿨다
    #  - 여기서는 previous를 current로 복원하고 previous는 지우지 않는다 (복구가 잘못됐을 때 다시 볼 근거)
    root=Path(root)
    previous=root/'previous.json'
    if not previous.exists():                       # 되돌릴 대상이 없으면 조용히 넘어가지 않고 오류
        raise FileNotFoundError(f'되돌릴 직전 기록이 없습니다: {previous}')
    record=read(previous)
    write(root/'current.json',record)
    return record
