using UnityEngine;

// 오브젝트가 어느 방향에서든 카메라를 정면으로 바라보게 만드는 빌보드 기능을 수행함
public class Billboard : MonoBehaviour
{
    // 씬에 존재하는 메인 카메라의 정보를 저장하기 위한 변수임
    private Camera mainCamera;

    // 게임이 시작될 때 초기 설정을 위해 한 번 호출됨
    void Start()
    {
        // 현재 활성화된 메인 카메라 객체를 찾아 변수에 할당함
        mainCamera = Camera.main;
    }

    // 일반 Update 연산이 모두 완료된 후 실행되어 카메라의 움직임을 정확히 반영함
    void LateUpdate()
    {
        // 카메라가 이동하거나 회전하더라도 UI가 항상 카메라 정면을 향하도록 회전값을 갱신함
        // 현재 위치에 카메라의 앞방향 벡터를 더해 카메라가 바라보는 방향과 평행하게 마주보도록 설정함
        if (mainCamera != null)
        {
            transform.LookAt(transform.position + mainCamera.transform.forward);
        }
    }
}