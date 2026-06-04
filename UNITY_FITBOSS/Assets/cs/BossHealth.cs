using UnityEngine;
using UnityEngine.UI; // Image 등 기존 UI 기능을 위해 유지
using System.Collections;
using TMPro; // [중요] TextMeshPro를 사용하기 위해 필수 추가

public class BossHealth : MonoBehaviour
{
    [Header("보스 상태 설정")]
    // 보스의 최대 체력 수치를 설정함
    public float maxHealth = 100f;
    
    // 현재 보스의 남은 체력을 저장하는 변수임
    public float currentHealth;
    
    // 현재 스테이지에서 획득한 점수를 누적하는 변수임
    public int currentScore = 0;

    [Header("UI 연결")]
    // 화면에 표시될 체력바 이미지를 연결함 (Fill Amount로 조절)
    public Image hpBarImage;
    
    // 화면에 점수를 표시할 텍스트 UI를 연결함 (기존 Text 유지)
    // 만약 점수판도 TextMeshPro라면 여기도 TextMeshProUGUI로 바꿔야 합니다.
    public Text scoreText; 

    // [수정됨] TextMeshPro UI를 연결하기 위해 타입 변경 (Text -> TextMeshProUGUI)
    public TextMeshProUGUI hpText; 
    
    // 보스 처치 후 나타날 결과(클리어) 패널 오브젝트임
    public GameObject gameClearPanel; 

    // 보스가 이미 사망했는지 상태를 확인하는 플래그 변수임
    private bool isDead = false; 
    
    // 보스의 피격 및 사망 애니메이션을 제어하는 스크립트 참조 변수임
    private BossReaction reactionScript; 

    // 게임이 시작될 때 초기화를 위해 실행됨
    void Start()
    {
        // 체력과 점수를 초기 상태로 설정함
        currentHealth = maxHealth;
        currentScore = 0;

        // 같은 오브젝트에 부착된 BossReaction 스크립트 컴포넌트를 가져옴
        reactionScript = GetComponent<BossReaction>();

        // UI를 초기 상태로 갱신함
        UpdateHealthUI();
        UpdateScoreUI();

        // ==================================================================================
        // [수정된 부분] 전투 씬 진입 시 시작 시간을 초기화하는 로직 추가
        // ==================================================================================
        if (FitBossNetworkManager.Instance != null)
        {
            StartCoroutine(FitBossNetworkManager.Instance.CallGameStart(1, 1, FitBossNetworkManager.Instance.currentUserId));
        }
    }

    // 외부에서 보스에게 데미지를 줄 때 호출하는 함수임
    public void TakeDamage(float damage)
    {
        // 이미 보스가 죽었거나 체력이 0 이하라면 로직을 실행하지 않음
        if (isDead || currentHealth <= 0) return;

        // 체력을 깎고 점수를 100점 추가함
        currentHealth -= damage;
        currentScore += 100;
        
        Debug.Log($"보스 피격! 남은 체력: {currentHealth}");

        // 체력이 0 이하가 되면 사망 처리를 시작함
        if (currentHealth <= 0)
        {
            currentHealth = 0;
            isDead = true; // 사망 상태로 변경함
            UpdateHealthUI();

            // BossReaction 스크립트가 있다면 죽는 애니메이션을 재생함
            if (reactionScript != null)
            {
                reactionScript.PlayDeathAnim();
            }
            else
            {
                Debug.LogWarning("BossReaction 스크립트가 연결되지 않아 죽는 모션을 재생할 수 없습니다");
            }

            // 사망 후 연출 및 종료 처리를 위한 코루틴을 시작함
            StartCoroutine(DieRoutine()); 
        }
        else
        {
            // 아직 살아있다면 체력바 UI만 갱신함
            UpdateHealthUI();
        }

        // 점수가 변경되었으므로 UI를 갱신함
        UpdateScoreUI();
    }

    // 체력바 UI의 채워짐 정도(Fill Amount)를 현재 체력 비율에 맞춰 갱신함
    void UpdateHealthUI()
    {
        // 1. 이미지(게이지) 갱신
        if (hpBarImage != null)
        {
            hpBarImage.fillAmount = currentHealth / maxHealth;
        }

        // 2. [수정됨] TextMeshPro 텍스트 갱신
        if (hpText != null)
        {
            // 소수점은 버리고 정수 형태로 표시 (예: 85 / 100)
            hpText.text = $"{(int)currentHealth} / {(int)maxHealth}";
        }
    }

    // 점수 텍스트 UI를 현재 점수 값으로 갱신함
    void UpdateScoreUI()
    {
        if (scoreText != null)
        {
            scoreText.text = "SCORE : " + currentScore;
        }
    }

    // 보스 사망 시 연출과 게임 종료를 처리하는 시간차 로직임
    IEnumerator DieRoutine()
    {
        Debug.Log("보스 처치! 5초 대기를 시작합니다");
        
        // 보스 처치 보너스 점수 1000점을 추가하고 UI를 갱신함
        currentScore += 1000;
        UpdateScoreUI();

        // 1. 보스가 쓰러지는 애니메이션을 충분히 볼 수 있도록 2초간 대기함
        yield return new WaitForSeconds(2.0f);

        // 2. 게임 클리어 패널을 활성화하여 화면에 표시함
        if (gameClearPanel != null)
        {
            gameClearPanel.SetActive(true);
        }

        // 3. 패널을 띄워놓고 결과 화면으로 넘어가기 전까지 3초간 더 대기함
        yield return new WaitForSeconds(3.0f);

        // 4. 네트워크 매니저를 통해 게임 종료 신호를 보내고 결과 화면으로 이동함
        Debug.Log("5초 경과, 결과 화면으로 이동합니다");
        if (FitBossNetworkManager.Instance != null)
        {
            yield return FitBossNetworkManager.Instance.StartCoroutine(
                FitBossNetworkManager.Instance.CallGameEnd(true)
            );
        }
    }
}