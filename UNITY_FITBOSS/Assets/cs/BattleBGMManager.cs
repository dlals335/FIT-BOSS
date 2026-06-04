using UnityEngine;

// 이 스크립트를 컴포넌트로 추가하면 AudioSource 컴포넌트가 자동으로 함께 추가되도록 설정함
[RequireComponent(typeof(AudioSource))]
public class BattleBGMManager : MonoBehaviour
{
    // 싱글톤 패턴을 구현하기 위한 변수로 중복 생성을 방지하고 유일한 인스턴스를 유지함
    private static BattleBGMManager instance; 

    [Header("전투 BGM 설정")]
    // 재생할 배경음악 오디오 클립을 연결하는 변수임
    public AudioClip battleMusic;
    
    // 배경음악의 볼륨을 0.0에서 1.0 사이의 값으로 조절함
    [Range(0f, 1f)] public float volume = 0.5f;

    // 실제 음악을 재생할 오디오 소스 컴포넌트를 저장할 변수임
    private AudioSource audioSource;

    void Awake()
    {
        // 1. 이미 실행 중인 배경음악 매니저가 존재하는지 확인함 (예: 결과 화면에서 다시 전투로 돌아온 경우 등)
        if (instance != null && instance != this)
        {
            // 이미 매니저가 있다면 새로 생성된 이 객체를 파괴하여 기존 음악이 끊기지 않고 유지되도록 함
            Destroy(gameObject);
            return;
        }

        // 2. 현재 객체가 유일한 매니저라면 정적 변수에 자신을 할당하여 등록함
        instance = this;
        
        // 씬(Scene)이 변경되어도 이 오브젝트가 파괴되지 않도록 설정하여 음악이 계속 재생되게 함
        DontDestroyOnLoad(gameObject); 

        // 3. AudioSource 컴포넌트를 가져와서 설정을 초기화함
        audioSource = GetComponent<AudioSource>();
        
        // 음악이 끝나면 다시 처음부터 재생되도록 반복 모드를 활성화함
        audioSource.loop = true;
        
        // 설정된 볼륨 값을 오디오 소스에 적용함
        audioSource.volume = volume;
        
        // 인스펙터에서 오디오 클립이 지정되어 있다면 음악 재생을 시작함
        if (battleMusic != null)
        {
            audioSource.clip = battleMusic;
            audioSource.Play();
        }
    }

    void Update()
    {
        // 게임 실행 중에 인스펙터 창에서 볼륨을 조절할 경우 실시간으로 반영되도록 함
        if (audioSource != null)
        {
            audioSource.volume = volume;
        }
    }

    // 메인 메뉴로 돌아가는 등 음악을 완전히 꺼야 할 때 외부에서 호출하는 함수임
    public void StopMusic()
    {
        // 오브젝트 자체를 파괴하여 음악 재생을 완전히 종료하고 메모리에서 제거함
        Destroy(gameObject);
    }
}