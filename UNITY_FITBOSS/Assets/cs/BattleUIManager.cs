using UnityEngine;
using UnityEngine.SceneManagement; // 씬 이동을 위해 필수

public class BattleUIManager : MonoBehaviour
{
    [Header("팝업창 연결 (옵션)")]
    public GameObject menuPopupPanel; // 설정/나가기 팝업 패널

    void Start()
    {
        // 시작할 때 팝업이 있다면 꺼두기
        if (menuPopupPanel != null)
        {
            menuPopupPanel.SetActive(false);
        }
    }

    // =========================================================
    // 🔘 버튼 연결용 함수들
    // =========================================================

    // 1. 톱니바퀴(설정) 버튼을 눌렀을 때 팝업 열기
    public void OpenPopup()
    {
        if (menuPopupPanel != null) 
            menuPopupPanel.SetActive(true);
        
        // (선택사항) 팝업 열 때 게임 시간을 멈추고 싶다면 아래 주석 해제
        Time.timeScale = 0; 
    }

    // 2. 팝업 안의 '닫기' 또는 '계속하기' 버튼
    public void ClosePopup()
    {
        if (menuPopupPanel != null) 
            menuPopupPanel.SetActive(false);

        // (선택사항) 게임 시간을 다시 흐르게 하려면 아래 주석 해제
        Time.timeScale = 1; 
    }

    // 3. '메인으로 나가기' 버튼
    public void GoToMain()
    {
        // (선택사항) 시간 정지를 사용했다면 다시 정상으로 돌려놔야 함
        Time.timeScale = 1; 

        // 전투 BGM 끄기 (ResultPageManager와 동일한 로직)
        BattleBGMManager bgmManager = FindObjectOfType<BattleBGMManager>();
        if (bgmManager != null)
        {
            bgmManager.StopMusic();
        }

        // 메인 씬으로 이동
        SceneManager.LoadScene("MainScene"); 
    }
}