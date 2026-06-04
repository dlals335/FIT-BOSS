using UnityEngine;

public class AIDataSimulator : MonoBehaviour
{
    public static AIDataSimulator Instance;

    [Header("테스트용 가짜 정확도 (0.0 ~ 1.0)")]
    [Range(0f, 1f)]
    public float currentAccuracy = 0.9f; // 기본 90%

    void Awake()
    {
        Instance = this;
    }

    // ▼▼▼ 이 부분이 차이점입니다! (게임 중 숫자키로 변경 가능) ▼▼▼
    void Update()
    {
        if (Input.GetKeyDown(KeyCode.Alpha1)) 
        { 
            currentAccuracy = 0.5f; 
            Debug.Log("🧪 테스트: AI 정확도를 50%로 변경했습니다."); 
        }
        if (Input.GetKeyDown(KeyCode.Alpha2)) 
        { 
            currentAccuracy = 0.9f; 
            Debug.Log("🧪 테스트: AI 정확도를 90%로 변경했습니다."); 
        }
        if (Input.GetKeyDown(KeyCode.Alpha3)) 
        { 
            currentAccuracy = 1.0f; 
            Debug.Log("🧪 테스트: AI 정확도를 100%로 변경했습니다."); 
        }
    }
    // ▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲▲

    public float GetAccuracy()
    {
        return currentAccuracy;
    }
}