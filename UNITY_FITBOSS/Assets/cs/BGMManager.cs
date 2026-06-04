using UnityEngine;

// 이 스크립트를 컴포넌트로 추가하면 AudioSource 컴포넌트가 자동으로 함께 추가되도록 설정함
[RequireComponent(typeof(AudioSource))]
public class BGMManager : MonoBehaviour
{
    [Header("배경음악 설정")]
    // 재생할 배경음악 오디오 클립을 연결하는 변수임
    public AudioClip backgroundMusic;
    
    // 배경음악의 볼륨을 0.0에서 1.0 사이의 값으로 조절함
    [Range(0f, 1f)] 
    public float bgmVolume = 0.5f;

    // 실제 음악을 재생할 오디오 소스 컴포넌트를 저장할 변수임
    private AudioSource audioSource;

    // 게임이 시작될 때 초기화를 위해 한 번 실행됨
    void Start()
    {
        // AudioSource 컴포넌트를 가져와서 변수에 저장함
        audioSource = GetComponent<AudioSource>();
        
        // 음악이 끝나면 다시 처음부터 재생되도록 반복 모드를 활성화함
        audioSource.loop = true;

        // 씬이 시작되자마자 자동으로 재생되도록 설정함
        audioSource.playOnAwake = true;

        // 설정된 볼륨 값을 오디오 소스에 적용함
        audioSource.volume = bgmVolume;

        // 인스펙터에서 오디오 클립이 지정되어 있다면 음악 재생을 시작함
        if (backgroundMusic != null)
        {
            audioSource.clip = backgroundMusic;
            audioSource.Play();
        }
    }

    // 매 프레임마다 실행되어 볼륨 변화를 감지함
    void Update()
    {
        // 게임 실행 중에 인스펙터 창에서 볼륨을 조절할 경우 실시간으로 반영되도록 함
        if (audioSource != null)
        {
            audioSource.volume = bgmVolume;
        }
    }
}