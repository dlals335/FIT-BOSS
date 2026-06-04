using UnityEngine;
using UnityEngine.Networking;
using System.Collections;
using System.Text;
using UnityEngine.SceneManagement;

// =========================================================
// [DTO] 서버 통신용 데이터 규격 정의 (기존 유지)
// =========================================================

[System.Serializable]
public class GameStartRequest {
    public int user_id;
    public int boss_id;
    public int sports_id;
}

[System.Serializable]
public class GameStartResponse {
    public int log_id;
    public int session_id;
    public string message;
}

[System.Serializable]
public class GameStats {
    public int score;
    public int total_damage;
}

[System.Serializable]
public class ExerciseStats {
    public int count;
    public float burned_calories;
}

[System.Serializable]
public class GameEndRequest {
    public int log_id;
    public int session_id;
    public int user_id;
    public int boss_id;
    public int sports_id;
    public bool is_clear;
    public int play_time;
    public GameStats game_stats;
    public ExerciseStats exercise_stats;
}

// =========================================================
// [Manager] 네트워크 및 게임 흐름 관리 매니저
// =========================================================
public class FitBossNetworkManager : MonoBehaviour { 
    public static FitBossNetworkManager Instance;

    public bool isLocalTest = false;

    private string baseUrl => isLocalTest 
        ? "http://localhost:8000/api/v1/game" 
        : "https://i14e102.p.ssafy.io/api/v1/game";

    public int currentUserId = 0;
    public string currentUserToken = "";

    public int currentLogId = 0;
    public float sessionStartTime;

    public int totalDamageDealt = 0;
    public int attackCount = 0;
    public float totalAccuracy = 0f;

    private const int TEST_BOSS_ID = 1;
    private const int TEST_SPORTS_ID = 1;

    // [추가된 변수] 외부에서 받은 Redis 주소 저장용
    private string webRedisAddr = "";
    private string webChannel = "";

    void Awake() { 
        if (Instance == null) { 
            Instance = this; 
            DontDestroyOnLoad(gameObject); 
        } else { 
            Destroy(gameObject); 
            return; 
        }

        ParseCommandLineArgs(); // 실행 시 인자 분석 (Redis 정보 추출 포함)
    }

    void Start() { 
        // 1. Redis 연결 처리 (추가됨)
        InitializeRedisConnection();

        // 2. 기존 게임 시작 로직 (기존 유지)
        if (currentUserId != 0) { 
            StartCoroutine(CallGameStart(TEST_BOSS_ID, TEST_SPORTS_ID, currentUserId));
        } else { 
            if (isLocalTest) { 
                currentUserId = 3;
                StartCoroutine(CallGameStart(TEST_BOSS_ID, TEST_SPORTS_ID, 3));
            }
        }
    }

    // [수정됨] Redis 접속 정보 파싱 로직 추가
    private void ParseCommandLineArgs() {
        string[] args = System.Environment.GetCommandLineArgs();
        
        foreach (string arg in args) { 
            if (arg.Contains("fitboss://")) { 
                string[] splitUrl = arg.Split('?'); 
                if (splitUrl.Length > 1) { 
                    string queryString = splitUrl[1];
                    string[] paramsPairs = queryString.Split('&');

                    foreach (string pair in paramsPairs) { 
                        // 기존 유저 정보 파싱
                        if (pair.StartsWith("token=")) { 
                            currentUserToken = UnityWebRequest.UnEscapeURL(pair.Substring("token=".Length)).TrimEnd('/');
                            PlayerPrefs.SetString("UserToken", currentUserToken); 
                        }
                        else if (pair.StartsWith("userId=")) { 
                            string idStr = pair.Substring("userId=".Length).TrimEnd('/');
                            if (int.TryParse(idStr, out int parsedId)) { 
                                currentUserId = parsedId; 
                            }
                        }
                        // [신규] Redis 주소 및 채널 파싱 추가
                        else if (pair.StartsWith("redisAddr=")) {
                            webRedisAddr = UnityWebRequest.UnEscapeURL(pair.Substring("redisAddr=".Length)).TrimEnd('/');
                        }
                        else if (pair.StartsWith("channel=")) {
                            webChannel = UnityWebRequest.UnEscapeURL(pair.Substring("channel=".Length)).TrimEnd('/');
                        }
                    }
                }
            }
        }
    }

    // [추가됨] Redis 연결 초기화 함수
    private void InitializeRedisConnection() {
        var redisReceiver = FindObjectOfType<RedisDamageReceiver>();
        if (redisReceiver == null) return;

        // 1순위: 웹 딥링크를 통해 받은 주소가 있다면 사용 (배포 환경)
        if (!string.IsNullOrEmpty(webRedisAddr) && !string.IsNullOrEmpty(webChannel)) {
            Debug.Log($"[NetworkManager] 웹 인자로 Redis 연결 시도: {webRedisAddr}");
            redisReceiver.InitializeAndConnect(webRedisAddr, webChannel);
        } 
        // 2순위: 인자가 없지만 로컬 테스트 모드라면 인스펙터 기본값 사용 (로컬 환경)
        else if (isLocalTest) {
            Debug.Log("[NetworkManager] 로컬 테스트 모드로 Redis 기본값 연결");
            redisReceiver.InitializeAndConnect(redisReceiver.redisAddress, redisReceiver.channelName);
        }
    }

    // =========================================================
    // 서버 통신 API 함수들 (기존 로직 유지 - 수정 없음)
    // =========================================================

    public IEnumerator CallGameStart(int bossId, int sportsId, int userId) {
        sessionStartTime = Time.time;
        GameStartRequest startData = new GameStartRequest { 
            boss_id = bossId, 
            sports_id = sportsId, 
            user_id = userId 
        };
        string json = JsonUtility.ToJson(startData);

        using (UnityWebRequest req = new UnityWebRequest(baseUrl + "/start", "POST")) { 
            SetupRequest(req, json);
            yield return req.SendWebRequest();

            if (req.result == UnityWebRequest.Result.Success) { 
                GameStartResponse res = JsonUtility.FromJson<GameStartResponse>(req.downloadHandler.text);
                currentLogId = (res.log_id != 0) ? res.log_id : res.session_id;
                Debug.Log($"게임 시작 성공! LogID: {currentLogId}");
            } else { 
                Debug.LogError($"서버 연결 실패! 에러: {req.error} / 응답내용: {req.downloadHandler.text}"); 
            }
        }
    }

    public IEnumerator CallGameEnd(bool clear) {
        if (currentLogId == 0) {
            SceneManager.LoadScene("ResultScene");
            yield break; 
        }

        GameEndRequest endData = new GameEndRequest {
            log_id = currentLogId,
            session_id = currentLogId,
            user_id = currentUserId,
            boss_id = TEST_BOSS_ID,
            sports_id = TEST_SPORTS_ID,
            is_clear = clear,
            play_time = (int)(Time.time - sessionStartTime),
            game_stats = new GameStats {
                score = totalDamageDealt * 10,
                total_damage = totalDamageDealt
            },
            exercise_stats = new ExerciseStats {
                count = attackCount,
                burned_calories = attackCount * 0.5f
            }
        };

        string json = JsonUtility.ToJson(endData);

        using (UnityWebRequest req = new UnityWebRequest(baseUrl + "/end", "POST")) { 
            SetupRequest(req, json);
            yield return req.SendWebRequest();
            SceneManager.LoadScene("ResultScene");
        }
    }

    private void SetupRequest(UnityWebRequest req, string json) {
        byte[] bodyRaw = Encoding.UTF8.GetBytes(json);
        req.uploadHandler = new UploadHandlerRaw(bodyRaw);
        req.downloadHandler = new DownloadHandlerBuffer();
        req.SetRequestHeader("Content-Type", "application/json");

        string token = !string.IsNullOrEmpty(currentUserToken) 
            ? currentUserToken 
            : PlayerPrefs.GetString("UserToken", ""); 

        if (!string.IsNullOrEmpty(token)) { 
            if (!token.StartsWith("Bearer ")) { 
                token = "Bearer " + token;
            }
            req.SetRequestHeader("Authorization", token);
        }
    }
}