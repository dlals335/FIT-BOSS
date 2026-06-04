using UnityEngine;
using StackExchange.Redis;
using System;

public class RedisDamageReceiver : MonoBehaviour
{
    private ConnectionMultiplexer redis;
    private ISubscriber sub;

    [Header("🔗 Redis 설정")]
    public string redisAddress = "127.0.0.1:6379"; // 기본값
    public string channelName = "exercise:session:1"; // 기본값

    [Header("⚔️ 참조 객체")]
    public MagicTester magicTester;

    // [핵심 추가] 이 함수가 있어야 NetworkManager의 에러가 사라집니다.
    public void InitializeAndConnect(string address, string channel)
    {
        this.redisAddress = address;
        this.channelName = channel;
        
        Debug.Log($"[Redis] 설정 로드 완료: {redisAddress}, 채널: {channelName}");
        
        // 기존 연결이 있다면 닫기
        if (redis != null) redis.Close();
        
        ConnectToRedis();
    }

    void Start()
    {
        // 이제 NetworkManager가 호출해주므로 Start는 비워둡니다.
    }

    void ConnectToRedis()
    {
        try
        {
            redis = ConnectionMultiplexer.Connect(redisAddress + ",abortConnect=false");
            sub = redis.GetSubscriber();

            sub.Subscribe(RedisChannel.Literal(channelName), (channel, message) => {
                string msgStr = message.ToString();
                int damage = 0;
                string msgType = "UNKNOWN";

                try {
                    var baseMsg = JsonUtility.FromJson<BaseMessage>(msgStr);
                    msgType = baseMsg.type ?? "UNKNOWN";

                    if (msgType == "REP_COMPLETE")
                    {
                        var repData = JsonUtility.FromJson<RepCompleteData>(msgStr);
                        damage = repData.rep_damage;
                    }
                    else if (msgType == "SET_COMPLETE")
                    {
                        damage = 0; 
                    }
                    else
                    {
                        int.TryParse(msgStr, out damage);
                    }
                } catch {
                    int.TryParse(msgStr, out damage);
                }

                if (UnityMainThreadDispatcher.Instance() != null && damage > 0)
                {
                    UnityMainThreadDispatcher.Instance().Enqueue(() => {
                        if (magicTester != null) magicTester.ProcessAIDamage(damage);
                    });
                }
            });

            Debug.Log($"✅ Redis 구독 성공! 채널: {channelName}");
        }
        catch (Exception e)
        {
            Debug.LogError($"❌ Redis 연결 실패: {e.Message}");
        }
    }

    private void OnApplicationQuit()
    {
        if (redis != null) redis.Close();
    }
}

// 메시지 파싱을 위한 클래스들
[Serializable] public class BaseMessage { public string type; }
[Serializable] public class RepCompleteData { public int rep_damage; }