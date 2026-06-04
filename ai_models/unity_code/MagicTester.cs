using UnityEngine; // 유니티 엔진 기본 기능
using UnityEngine.Networking; // 서버 통신 기능
using System.Collections; // 코루틴 비동기 처리 기능
using System.Text; // 문자열 인코딩 및 바이트 변환
using UnityEngine.SceneManagement; // 씬 전환 관리
using PixPlays.ElementalVFX; // 이펙트 에셋 네임스페이스
using TMPro; // 텍스트 UI 기능

// [RequireComponent] 오디오 소스 컴포넌트 자동 추가 설정
[RequireComponent(typeof(AudioSource))]
public class MagicTester : MonoBehaviour
{
    // [테스트 모드 설정]
    public bool isDebugMode = true; // 키보드 입력 활성화 여부

    // [UI 및 운동 횟수 설정]
    public TextMeshProUGUI repCountText; // 점수판 텍스트 UI
    public int targetReps = 3;           // 공격 필요 목표 횟수
    private int currentReps = 0;         // 현재 누적 운동 횟수

    // [대상 및 위치 설정]
    public Transform bossObj;       // 공격 대상 보스 위치
    public Transform firePoint;     // 마법 발사 기점 위치

    // [필살기 관련 설정]
    public float dashInDistance = 2.2f;   // 보스 앞 정지 거리
    public float dashOutDistance = 3.0f;  // 보스 관통 이동 거리
    public float dashTime = 0.1f;         // 돌진 소요 시간
    public float explosionDelay = 0.5f;   // 폭발 대기 시간
    
    public GameObject hitEffectPrefab;    // 타격 이펙트 프리팹
    public GameObject explosionFXPrefab;  // 폭발 이펙트 프리팹
    public GameObject dashStartEffect;    // 돌진 시작 이펙트 프리팹

    // [이펙트 크기 및 오프셋]
    public float dashStartFxScale = 1.0f; // 돌진 이펙트 크기
    public float hitFxScale = 1.0f;       // 타격 이펙트 크기
    public float explosionFxScale = 1.0f; // 폭발 이펙트 크기
    public Vector3 explosionOffset = new Vector3(0, 0, 0); // 폭발 위치 조정값

    // [카메라 설정]
    public GameObject defaultCam; // 기본 시점 카메라
    public GameObject wideCamera; // 필살기 연출용 광각 카메라

    // [마법 공격 프리팹]
    public GameObject magicPrefab;       // 기본 마법 프리팹
    public GameObject magicHighPrefab;   // 강한 마법 프리팹
    public GameObject magicMediumPrefab; // 중간 마법 프리팹
    public GameObject magicLowPrefab;    // 약한 마법 프리팹

    [Header("🪄 등급별 마법 지속 시간")]
    public float highMagicDuration = 2.0f;   // High 등급 지속 시간
    public float mediumMagicDuration = 1.5f; // Medium 등급 지속 시간
    public float lowMagicDuration = 1.0f;    // Low 등급 지속 시간

    [Header("📏 등급별 마법 크기")]
    public float highMagicScale = 8.0f;      // High 등급 크기
    public float mediumMagicScale = 5.0f;    // Medium 등급 크기
    public float lowMagicScale = 3.0f;       // Low 등급 크기

    // [사운드 파일 및 볼륨]
    [Header("🎵 배경음악")]
    public AudioClip backgroundMusic;    // 배경음악 파일
    [Range(0f, 1f)] public float bgmVolume = 0.5f; // 배경음 볼륨

    [Header("🔊 효과음")]
    public AudioClip magicCastSound;     // 마법 시전음
    [Range(0f, 1f)] public float magicCastVolume = 1.0f; 
    public float magicCastDuration = 0f; // 시전음 재생 시간

    public AudioClip magicImpactSound;   // 마법 타격음
    [Range(0f, 1f)] public float magicImpactVolume = 1.0f; 
    public float magicImpactDuration = 0f; // 타격음 재생 시간

    public AudioClip dashSound;          // 돌진 효과음
    [Range(0f, 1f)] public float dashVolume = 1.0f; 
    public float dashSoundDuration = 0f; // 돌진음 재생 시간

    public AudioClip slashHitSound;      // 베기 효과음
    [Range(0f, 1f)] public float slashHitVolume = 1.0f; 
    public float slashHitDuration = 0f; // 베기음 재생 시간

    public AudioClip explosionSound;     // 폭발 효과음
    [Range(0f, 1f)] public float explosionVolume = 1.0f; 
    public float explosionSoundDuration = 0f; // 폭발음 재생 시간

    private AudioSource sfxAudioSource;   // 효과음 출력 컴포넌트
    private AudioSource bgmAudioSource;   // 배경음 출력 컴포넌트

    public float normalSpeed = 20.0f;     // 마법 비행 속도
    public float normalSize = 5.0f;       // 기본 마법 크기
    
    // [외부 스크립트 참조]
    private PlayerAnim playerAnim;          // 플레이어 애니메이션 제어
    private BossReaction bossScript;        // 보스 반응 제어
    private BossHealth bossHealthScript;    // 보스 체력 제어
    private Vector3 originalPosition;       // 초기 위치 저장 변수
    private bool isAttacking = false;       // 공격 진행 상태 확인
    private MonoBehaviour bossLookAtScript; // 보스 시선 고정 스크립트

    void Start() // 초기화 단계
    {
        sfxAudioSource = GetComponent<AudioSource>(); // 효과음 소스 할당
        
        bgmAudioSource = gameObject.AddComponent<AudioSource>(); // 배경음 전용 소스 추가
        bgmAudioSource.loop = true;          // 반복 재생 설정
        bgmAudioSource.playOnAwake = false;  // 자동 시작 비활성
        bgmAudioSource.volume = bgmVolume;   // 초기 볼륨 설정

        if (backgroundMusic != null) // 배경음악 파일 존재 시
        {
            bgmAudioSource.clip = backgroundMusic; // 클립 등록
            bgmAudioSource.Play(); // 재생 시작
        }

        playerAnim = GetComponentInChildren<PlayerAnim>(); // 자식 객체에서 애니메이션 스크립트 탐색

        if (bossObj != null) // 보스 설정 완료 시
        {
            bossScript = bossObj.GetComponent<BossReaction>(); // 반응 스크립트 할당
            bossHealthScript = bossObj.GetComponent<BossHealth>(); // 체력 스크립트 할당
            bossLookAtScript = bossObj.GetComponent("BossLookAt") as MonoBehaviour; // 시선 스크립트 할당
        }
        
        originalPosition = transform.position; // 복귀용 위치 저장

        UpdateRepUI(); // UI 초기 갱신
    }

    void Update() // 매 프레임 업데이트
    {
        if (bgmAudioSource != null)
        {
            bgmAudioSource.volume = bgmVolume; // 실시간 볼륨 동기화
        }

        if (isAttacking) return; // 공격 중 입력 차단

        if (bossObj != null) // 보스 방향 응시
        {
            Vector3 targetPos = new Vector3(bossObj.position.x, transform.position.y, bossObj.position.z);
            transform.LookAt(targetPos); // 타겟 바라보기
        }

        if (isDebugMode) // 디버그 입력 처리
        {
            if (Input.GetKeyDown(KeyCode.Space)) StartCoroutine(RangedAttackRoutine(10)); // 원거리 테스트
            
            if (Input.GetKeyDown(KeyCode.Z)) StartCoroutine(MeleeAttackSequence(9999)); // 필살기 테스트

            if (Input.GetKeyDown(KeyCode.T)) // AI 수신 데이터 테스트
            {
                Debug.Log("테스트: AI 데이터 수신 시뮬레이션 (데미지 85)");
                ProcessAIDamage(85);
            }

            if (Input.GetKeyDown(KeyCode.E)) // 운동 횟수 수동 증가 테스트
            {
                // [수정된 로직] 키를 누를 때마다 바로 ProcessAIDamage를 호출함
                ProcessAIDamage(10); 
            }
        }
    }

    // [로직 대폭 수정] AI가 자세 1회를 보낼 때마다 호출됨
    public void ProcessAIDamage(int finalDamage) 
    {
        if (isAttacking) return; // 공격 중복 방지

        // 1. 카운트 증가 및 UI 갱신 (0/3 -> 1/3)
        currentReps++; 
        UpdateRepUI(); 

        // 2. 보스 처치 가능 여부 확인
        bool isKillable = (bossHealthScript != null && bossHealthScript.currentHealth <= finalDamage);

        // 3. 1회 성공 시마다 즉시 공격 실행
        if (isKillable || finalDamage > 50) 
        {
            StartCoroutine(MeleeAttackSequence(finalDamage)); // 필살기 연출 실행
        }
        else
        {
            StartCoroutine(RangedAttackRoutine(finalDamage)); // 일반 마법 발사
        }
    }

    void UpdateRepUI() // 횟수 표시 UI 업데이트
    {
        if (repCountText != null)
        {
            repCountText.text = $"{currentReps} / {targetReps}"; // 텍스트 조합
            // 목표 달성(3회) 시 노란색으로 강조
            repCountText.color = (currentReps >= targetReps) ? Color.yellow : Color.white; 
        }
    }

    IEnumerator RangedAttackRoutine(int damage) // 원거리 공격 시퀀스
    {
        isAttacking = true; // 공격 상태 시작
        
        if (playerAnim != null) playerAnim.PlayMagicAnim(); // 모션 재생
        
        PlaySoundWithDuration(magicCastSound, magicCastDuration, magicCastVolume); // 시전음 출력

        yield return new WaitForSeconds(0.2f); // 발사 타이밍 대기
        
        ExecuteFire(damage); // 이펙트 생성 및 발사
        
        yield return new WaitForSeconds(0.5f); // 후딜레이 대기

        // [수정] 3회를 다 채웠다면 0으로 초기화
        if (currentReps >= targetReps)
        {
            currentReps = 0;
            UpdateRepUI();
        }

        isAttacking = false; // 공격 상태 해제
    }

    public void ExecuteFire(int damage) // 마법 실체 생성 및 발사
    {
        Transform spawnTrans = (firePoint != null) ? firePoint : transform; // 생성 위치 결정
        
        GameObject selectedPrefab; // 선택된 프리팹
        float currentDuration; // 지속 시간
        float currentScale; // 크기

        // 데미지 구간별 설정 분기
        if (damage >= 80)
        {
            selectedPrefab = magicHighPrefab;
            currentDuration = highMagicDuration;
            currentScale = highMagicScale;
        }
        else if (damage >= 50)
        {
            selectedPrefab = magicMediumPrefab;
            currentDuration = mediumMagicDuration;
            currentScale = mediumMagicScale;
        }
        else
        {
            selectedPrefab = magicLowPrefab;
            currentDuration = lowMagicDuration;
            currentScale = lowMagicScale;
        }

        if (selectedPrefab == null) // 예외 상황 대비 기본값
        {
            selectedPrefab = magicPrefab;
            currentDuration = lowMagicDuration;
            currentScale = normalSize;
        }

        if (selectedPrefab != null) // 최종 생성
        {
            GameObject vfxObj = Instantiate(selectedPrefab, spawnTrans.position, Quaternion.identity); 
            vfxObj.transform.localScale = Vector3.one * currentScale; // 스케일 적용

            Destroy(vfxObj, currentDuration); // 지속 시간 후 삭제

            var script = vfxObj.GetComponent<BaseVfx>(); // 비행 스크립트 참조
            if (script != null && bossObj != null)
            {
                VfxData data = new VfxData(spawnTrans, bossObj, normalSpeed, currentScale);
                script.Play(data); // 보스 향해 발사
            }
        }

        StartCoroutine(HitBossRoutine(0.3f, "원거리 마법", damage)); // 피격 판정 예약
    }

    IEnumerator MeleeAttackSequence(int damage) // 근접 필살기 연출 시퀀스
    {
        if (bossObj == null) yield break; 
        isAttacking = true;

        if (bossLookAtScript != null) bossLookAtScript.enabled = false; // 보스 시선 고정 해제

        Vector3 startPos = transform.position; // 시작 위치
        Vector3 bossPos = bossObj.position; // 보스 위치
        Vector3 dir = (bossPos - startPos).normalized; // 돌진 방향

        Vector3 frontPos = bossPos - dir * dashInDistance; // 정지 지점
        Vector3 backPos = bossPos + dir * dashOutDistance; // 관통 지점

        if (dashStartEffect != null) SpawnFX(dashStartEffect, startPos, dashStartFxScale); // 돌진 이펙트
        PlaySoundWithDuration(dashSound, dashSoundDuration, dashVolume); // 돌진음

        yield return MoveFast(startPos, frontPos); // 전방 돌진
        
        SpawnFX(hitEffectPrefab, bossPos + Vector3.up * 1.5f, hitFxScale); // 타격 이펙트
        PlaySoundWithDuration(slashHitSound, slashHitDuration, slashHitVolume); // 베기음
        if (playerAnim != null) playerAnim.PlayMeleeAnim(); // 베기 모션

        yield return MoveFast(frontPos, backPos); // 관통 이동

        if (defaultCam != null) defaultCam.SetActive(false); // 기본 카메라 전환
        if (wideCamera != null) wideCamera.SetActive(true);  // 광각 시점 전환

        yield return new WaitForSeconds(explosionDelay); // 폭발 타이밍 대기
        SpawnFX(explosionFXPrefab, bossPos + explosionOffset, explosionFxScale); // 폭발 이펙트
        PlaySoundWithDuration(explosionSound, explosionSoundDuration, explosionVolume); // 폭발음
        
        ApplyDamage("피니시 무브", damage); // 데미지 최종 적용

        yield return new WaitForSeconds(1.5f); // 연출 감상 대기

        if (wideCamera != null) wideCamera.SetActive(false); // 카메라 복구
        if (defaultCam != null) defaultCam.SetActive(true);  // 원래 시점 복구

        transform.position = startPos; // 플레이어 위치 복귀
        
        if (bossLookAtScript != null) bossLookAtScript.enabled = true; // 보스 시선 복구

        // 3회 달성 시 리셋
        if (currentReps >= targetReps)
        {
            currentReps = 0;
            UpdateRepUI();
        }

        isAttacking = false; // 공격 상태 종료
    }

    IEnumerator MoveFast(Vector3 from, Vector3 to) // 고속 이동 로직
    {
        float t = 0f;
        while (t < dashTime)
        {
            t += Time.deltaTime;
            float ease = Mathf.Sin((t / dashTime) * Mathf.PI * 0.5f); // 보간 곡선 적용
            transform.position = Vector3.Lerp(from, to, ease); // 선형 보간 이동
            yield return null; 
        }
        transform.position = to; // 최종 위치 강제 보정
    }

    void SpawnFX(GameObject prefab, Vector3 pos, float scale) // FX 생성 유틸리티
    {
        if (prefab == null) return;
        GameObject fxObj = Instantiate(prefab, pos, Quaternion.identity); // 객체 생성
        fxObj.transform.localScale = Vector3.one * scale; // 스케일 설정
        Destroy(fxObj, 2.0f); // 자동 파괴 설정
    }

    IEnumerator HitBossRoutine(float delay, string magicName, int damage) // 지연 피격 처리
    {
        yield return new WaitForSeconds(delay); // 지연 시간 대기
        
        PlaySoundWithDuration(magicImpactSound, magicImpactDuration, magicImpactVolume); // 타격음
        
        ApplyDamage(magicName, damage); // 실제 데미지 적용
    }

    private void ApplyDamage(string attackName, int damage) // 데미지 및 통계 최종 적용
    {
        if (bossObj == null) return;

        int finalScore = damage * 100; // 점수 환산
        if (ScoreManager.Instance != null) ScoreManager.Instance.AddScore(finalScore); // 점수 기록
        
        if (FitBossNetworkManager.Instance != null) // 네트워크 데이터 누적
        {
            FitBossNetworkManager.Instance.totalDamageDealt += damage; //
            FitBossNetworkManager.Instance.attackCount++; //
        }

        if (bossHealthScript != null) // 체력 차감
        {
            bossHealthScript.TakeDamage(damage); // 체력 감소 실행
            
            if (bossHealthScript.currentHealth > 0 && bossScript != null) // 생존 시 피격 반응
            {
                bossScript.TakeDamage(attackName); // 보스 피격 애니메이션
            }
        }
    }

    void PlaySoundWithDuration(AudioClip clip, float duration, float volume) // 사운드 재생 제어
    {
        if (clip != null && sfxAudioSource != null)
        {
            if (duration <= 0f) // 일반 재생 방식
            {
                sfxAudioSource.PlayOneShot(clip, volume);
            }
            else // 시간 제한 재생 방식
            {
                StartCoroutine(PlayClipTimed(clip, duration, volume));
            }
        }
    }

    IEnumerator PlayClipTimed(AudioClip clip, float time, float volume) // 임시 오디오 객체 재생
    {
        GameObject tempAudioObj = new GameObject("TempAudio"); // 임시 객체 생성
        tempAudioObj.transform.parent = transform; // 자식 객체로 지정
        
        AudioSource tempSource = tempAudioObj.AddComponent<AudioSource>(); // 소스 추가
        tempSource.clip = clip; // 클립 지정
        tempSource.volume = volume; // 볼륨 적용
        tempSource.Play(); // 재생
        
        yield return new WaitForSeconds(time); // 시간 대기
        
        Destroy(tempAudioObj); // 객체 파괴
    }
}