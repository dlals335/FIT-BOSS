using UnityEngine; // 유니티 엔진 기본 기능

public class PlayerAnim : MonoBehaviour
{
    private Animator anim; // 애니메이터 컴포넌트 참조 변수

    void Start() // 객체 생성 시 최초 실행
    {
        anim = GetComponent<Animator>(); // 현재 객체의 애니메이터 컴포넌트 할당
    }

    // 1. 원거리 마법 공격 시 외부 호출 함수
    public void PlayMagicAnim()
    {
        if (anim != null) // 애니메이터 존재 확인
        {
            // Attack 트리거 활성화로 마법 모션 재생
            anim.SetTrigger("Attack"); 
        }
    }

    // 2. 근접 돌격 공격 시 외부 호출 함수
    public void PlayMeleeAnim()
    {
        if (anim != null) // 애니메이터 존재 확인
        {
            // Melee 트리거 활성화로 근접 공격 모션 재생
            anim.SetTrigger("Melee"); 
        }
    }
}