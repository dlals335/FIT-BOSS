using UnityEngine; // 유니티 엔진 기본 기능
using System.Collections; // 컬렉션 인터페이스 활용 기능
using System.Collections.Generic; // 제네릭 큐(Queue) 활용 기능
using System; // 액션(Action) 대리자 활용 기능

public class UnityMainThreadDispatcher : MonoBehaviour
{
    // 실행할 작업들을 저장하는 스레드 안전 대기열(큐)
    private static readonly Queue<Action> _executionQueue = new Queue<Action>();

    // 외부 스레드에서 메인 스레드 작업을 예약하는 함수
    public void Enqueue(Action action)
    {
        // 큐 접근 시 충돌 방지를 위한 동기화 잠금
        lock (_executionQueue)
        {
            _executionQueue.Enqueue(action); // 대기열에 작업 추가
        }
    }

    // 매 프레임 업데이트 시 호출
    void Update()
    {
        // 큐 접근 시 충돌 방지를 위한 동기화 잠금
        lock (_executionQueue)
        {
            // 대기열에 작업이 남아있는 동안 반복 실행
            while (_executionQueue.Count > 0)
            {
                // 대기열에서 작업을 꺼내 즉시 실행(인보크)
                _executionQueue.Dequeue().Invoke();
            }
        }
    }

    // 싱글톤 패턴 인스턴스 저장 변수
    private static UnityMainThreadDispatcher _instance = null;

    // 어디서든 접근 가능한 전역 인스턴스 반환 함수
    public static UnityMainThreadDispatcher Instance()
    {
        // 인스턴스가 없을 경우 처리 로직
        if (!_instance)
        {
            // 현재 씬에서 기존 디스패처 검색
            _instance = FindObjectOfType<UnityMainThreadDispatcher>();

            // 검색 결과가 없을 경우 새로 생성
            if (!_instance)
            {
                // 새로운 게임 오브젝트 생성 및 컴포넌트 추가
                var obj = new GameObject("UnityMainThreadDispatcher");
                _instance = obj.AddComponent<UnityMainThreadDispatcher>();
            }
        }
        return _instance; // 인스턴스 반환
    }

    // 객체 활성화 시 최초 실행
    void Awake()
    {
        // 싱글톤 중복 생성 방지 확인
        if (_instance == null)
        {
            _instance = this; // 인스턴스 할당
            DontDestroyOnLoad(this.gameObject); // 씬 전환 시 파괴 방지
        }
    }
}