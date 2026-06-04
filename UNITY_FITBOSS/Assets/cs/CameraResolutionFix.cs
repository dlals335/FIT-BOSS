using UnityEngine;

// 카메라 컴포넌트가 반드시 필요하므로 자동으로 추가되도록 설정함
[RequireComponent(typeof(Camera))]
public class CameraResolutionFix : MonoBehaviour
{
    // PC 환경을 기준으로 한 16:9 해상도 비율을 설정함
    public float targetAspectRatio = 16.0f / 9.0f;
    
    private Camera cam;
    private float initialFov;
    private float initialHorizontalFov;

    void Start()
    {
        cam = GetComponent<Camera>();
        initialFov = cam.fieldOfView;

        // 게임이 시작될 때 현재 설정된 가로 시야각(Horizontal FOV)을 계산하여 저장해둠
        float radAngle = cam.fieldOfView * Mathf.Deg2Rad;
        float radHFOV = 2 * Mathf.Atan(Mathf.Tan(radAngle / 2) * targetAspectRatio);
        initialHorizontalFov = radHFOV;
    }

    void Update()
    {
        // 현재 실행 중인 화면의 가로 세로 비율을 실시간으로 계산함
        float currentAspect = (float)Screen.width / Screen.height;

        // 1 현재 화면이 기준 비율(16:9)보다 가로로 더 긴 와이드 모니터 등의 환경일 경우임
        // 세로 시야각(Vertical FOV)을 기존 값 그대로 유지하여 화면이 잘리지 않게 함
        if (currentAspect >= targetAspectRatio)
        {
            cam.fieldOfView = initialFov;
        }
        // 2 현재 화면이 기준 비율보다 좁은 창 모드나 모바일 세로 모드 등의 환경일 경우임
        // 가로 영역이 잘려나가지 않도록 카메라의 시야각(FOV)을 강제로 넓혀서 보여줌
        else
        {
            float constantWidthFov = 2 * Mathf.Atan(Mathf.Tan(initialHorizontalFov / 2) / currentAspect);
            cam.fieldOfView = Mathf.Rad2Deg * constantWidthFov;
        }
    }
}