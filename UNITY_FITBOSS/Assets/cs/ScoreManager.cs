using UnityEngine; // 유니티 엔진 기본 기능
using TMPro; // 텍스트 UI(TextMeshPro) 기능

public class ScoreManager : MonoBehaviour
{
    // 외부에서 접근 가능한 공유 인스턴스 (싱글톤)
    public static ScoreManager Instance;

    public TextMeshProUGUI scoreText; // 점수 표시용 UI 텍스트 컴포넌트
    private int currentScore = 0;     // 현재 누적 점수 데이터

    void Awake() // 객체 생성 시 최초 실행 (초기화 단계)
    {
        // 싱글톤 인스턴스 할당 프로세스
        if (Instance == null) Instance = this; // 인스턴스 부재 시 자신을 할당
    }

    // 외부 스크립트에서 점수 가산을 위해 호출하는 함수
    public void AddScore(int amount)
    {
        currentScore += amount; // 입력받은 양만큼 현재 점수 합산
        
        // 점수 텍스트 UI 실시간 갱신 처리
        if (scoreText != null) // 텍스트 오브젝트 연결 확인
        {
            // 점수 문자열 변환 및 화면 출력
            scoreText.text = "Score: " + currentScore.ToString();
        }
    }
}