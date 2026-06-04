using UnityEngine;

// 보스가 특정 대상을 지속적으로 바라보게 하는 기능을 수행함
public class BossLookAt : MonoBehaviour 
{
    // 보스가 바라볼 대상(플레이어 등)의 위치 정보를 저장하는 변수임
    // 인스펙터 창에서 대상을 드래그하여 연결해야 함
    public Transform target; 

    // 매 프레임마다 실행되어 실시간으로 보스의 회전을 갱신함
    void Update() 
    {
        // 타겟이 연결되어 있을 때만 코드를 실행하여 오류를 방지함
        if (target != null) 
        {
            // 보스의 정면(Z축)이 타겟을 향하도록 회전값을 조절함
            transform.LookAt(target);
        }
    }
}