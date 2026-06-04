using UnityEngine;
using Cinemachine;

[ExecuteInEditMode]
public class CinemachinePerfectFix : MonoBehaviour
{
    private CinemachineVirtualCamera vcam;
    
    // 기준 해상도 비율 (16:9 = 1.77)
    public float targetAspect = 1.777f; 
    // 현재 인스펙터에 적혀있는 그 값!
    public float defaultFOV = 79.3168f; 

    void Start()
    {
        vcam = GetComponent<CinemachineVirtualCamera>();
    }

    void LateUpdate()
    {
        if (vcam == null) return;

        // 현재 실행 중인 창의 실제 비율
        float currentAspect = (float)Screen.width / (float)Screen.height;
        
        // 창이 가로로 너무 좁아지면 (비율이 기준보다 작아지면)
        if (currentAspect < targetAspect)
        {
            // 세로 FOV를 계산하여 가로 시야를 확보함
            float vFOVrad = defaultFOV * Mathf.Deg2Rad;
            float cameraHeightAt1 = Mathf.Tan(vFOVrad * 0.5f);
            float newFOVrad = Mathf.Atan(cameraHeightAt1 * (targetAspect / currentAspect));
            
            vcam.m_Lens.FieldOfView = newFOVrad * Mathf.Rad2Deg * 2f;
        }
        else
        {
            // 창이 충분히 넓으면 원래 설정한 FOV 유지
            vcam.m_Lens.FieldOfView = defaultFOV;
        }
    }
}