using UnityEngine; // 유니티 엔진 기본 기능

public class SimpleExit : MonoBehaviour
{
    // 버튼 이벤트 연결용 공용 함수
    public void OnClickExitButton()
    {
        Debug.Log("종료 버튼 클릭! 게임 종료 프로세스 시작"); // 콘솔 로그 기록

#if UNITY_EDITOR
        // 유니티 에디터 환경 내 테스트 종료 로직
        UnityEditor.EditorApplication.isPlaying = false; // 플레이 모드 중지
#else
        // 실제 설치 파일(빌드본) 실행 종료 로직
        Application.Quit(); // 애플리케이션 완전 종료
#endif
    }
}