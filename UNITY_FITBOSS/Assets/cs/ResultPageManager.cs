using UnityEngine; // 유니티 엔진 기본 기능
using TMPro; // 텍스트 UI(TextMeshPro) 기능
using UnityEngine.SceneManagement; // 씬 전환 관리 기능

public class ResultPageManager : MonoBehaviour
{
    [Header("UI 텍스트 연결")]
    public TextMeshProUGUI nameText; // 플레이어 아이디 표시 텍스트
    public TextMeshProUGUI scoreText; // 최종 점수 표시 텍스트
    public TextMeshProUGUI timeText; // 플레이 시간 표시 텍스트

    [Header("팝업창 연결")]
    public GameObject menuPopupPanel; // 메뉴 팝업 패널 객체

    void Start() // 객체 생성 시 최초 실행
    {
        // 초기 상태 설정
        if (menuPopupPanel != null)
        {
            menuPopupPanel.SetActive(false); // 팝업창 비활성화
        }

        SetResultData(); // 결과 데이터 출력 함수 호출
    }

    void SetResultData() // 게임 결과 데이터 반영 함수
    {
        if (FitBossNetworkManager.Instance != null) // 네트워크 매니저 존재 확인
        {
            // 유저 아이디 텍스트 할당
            nameText.text = $"PLAYER ID : {FitBossNetworkManager.Instance.currentUserId}";
            
            // 데미지 기반 최종 점수 계산 및 천 단위 콤마 형식 출력
            int finalScore = FitBossNetworkManager.Instance.totalDamageDealt * 100;
            scoreText.text = $"TOTAL SCORE : {finalScore:N0}";

            // 세션 시작 시간 기준 총 플레이 시간 계산
            float duration = Time.time - FitBossNetworkManager.Instance.sessionStartTime;
            int minutes = (int)duration / 60; // 분 계산
            int seconds = (int)duration % 60; // 초 계산
            // 00:00 형식으로 시간 텍스트 할당
            timeText.text = string.Format("TIME : {0:00}:{1:00}", minutes, seconds);
        }
    }

    // =========================================================
    // 🔘 버튼 기능 함수들
    // =========================================================

    // 결과 화면 설정 버튼용 팝업 활성화 함수
    public void OpenPopup()
    {
        menuPopupPanel.SetActive(true); // 패널 켜기
    }

    // 팝업 내부 닫기 버튼용 팝업 비활성화 함수
    public void ClosePopup()
    {
        menuPopupPanel.SetActive(false); // 패널 끄기
    }

    // 팝업 내부 종료 버튼용 메인 씬 이동 함수
    public void GoToMain()
    {
        // 현재 씬의 배경음악 관리 객체 탐색
        BattleBGMManager bgmManager = FindObjectOfType<BattleBGMManager>();
        if (bgmManager != null)
        {
            bgmManager.StopMusic(); // 음악 정지 및 객체 정리
        }

        // 메인 화면 씬 로드
        SceneManager.LoadScene("MainScene"); 
    }
}