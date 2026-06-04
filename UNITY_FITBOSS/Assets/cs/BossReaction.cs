using UnityEngine;

public class BossReaction : MonoBehaviour
{
    private Animator anim;
    
    // 보스의 사망 여부를 확인하는 변수임
    private bool isDead = false; 

    void Start()
    {
        // 자식 오브젝트에 포함된 Animator 컴포넌트를 가져와서 할당함
        anim = GetComponentInChildren<Animator>();
    }

    // 외부에서 데미지를 입었을 때 호출되어 피격 모션을 재생하는 함수임
    // damageType 매개변수를 통해 어떤 종류의 공격인지 구분할 수 있음
    public void TakeDamage(string damageType)
    {
        // 이미 사망한 상태라면 누워있어야 하므로 피격 모션을 재생하지 않고 종료함
        if (isDead) return;

        Debug.Log($"[명중] 보스가 {damageType}에 맞았습니다");

        if (anim != null)
        {
            // 피격 애니메이션(Hit_A)을 0초부터 다시 재생하여 타격감을 줌
            // 추후 강력한 공격의 경우 다른 모션을 재생하도록 확장할 수 있음
            anim.Play("Hit_A", 0, 0f);
        }
    }

    // BossHealth 스크립트에서 체력이 0이 되었을 때 호출하는 사망 모션 실행 함수임
    public void PlayDeathAnim()
    {
        // 이미 사망 처리되었다면 중복 실행을 방지하기 위해 종료함
        if (isDead) return; 

        // 사망 상태를 true로 변경하여 이후에는 TakeDamage 함수가 동작하지 않도록 함
        isDead = true; 

        if (anim != null)
        {
            Debug.Log("[사망] 보스 사망 모션 재생 쓰러집니다");
            
            // Animator에 설정된 Die 트리거를 활성화하여 사망 애니메이션을 재생함
            anim.SetTrigger("Die"); 
        }
    }
}