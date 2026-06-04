using UnityEngine; // 유니티 엔진 기본 기능
using UnityEngine.SceneManagement; // 씬 전환 관리 기능

public class MainMenuHandler : MonoBehaviour
{
    [Header("UI Panels")]
    // 시작 화면 그룹 (StartButton, ExitButton 포함)
    public GameObject startPanel;           // 메인 시작 패널 객체
    // 모드 선택 그룹 (SoloButton, TeamButton 포함)
    public GameObject modeSelectionPopup;   // 모드 선택 팝업 객체

    private void Start()
    {
        // 초기 상태 설정
        if (startPanel != null) startPanel.SetActive(true); // 시작 패널 활성화
        if (modeSelectionPopup != null) modeSelectionPopup.SetActive(false); // 선택 팝업 비활성화
    }

    // [StartButton] 클릭 시 실행함
    public void OpenModeSelection()
    {
        if (startPanel != null) startPanel.SetActive(false); // 시작 패널 숨김
        if (modeSelectionPopup != null) modeSelectionPopup.SetActive(true); // 선택 팝업 표시
    }

    // [SoloButton] 또는 [TeamButton] 클릭 시 실행함
    public void StartGame()
    {
        // 인게임 전투 씬 로드
        SceneManager.LoadScene("BattleScene"); // 실제 씬 이름으로 전환
    }

    public void StartNormalGame()
    {
        SceneManager.LoadScene("BattleNormalScene");
    }

    public void StartHardGame()
    {
        SceneManager.LoadScene("BattleHardScene");
    }

    // [ExitButton] 클릭 시 실행함
    public void QuitGame()
    {
        Debug.Log("게임 종료"); // 로그 출력
        Application.Quit(); // 애플리케이션 종료
    }
}