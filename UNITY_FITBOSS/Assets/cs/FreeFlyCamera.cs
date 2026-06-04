using UnityEngine;

public class FreeFlyCamera : MonoBehaviour
{
    public float movementSpeed = 10f;
    public float freeLookSensitivity = 3f;

    void Update()
    {
        // 마우스 우클릭을 누르고 있을 때만 작동
        if (Input.GetMouseButton(1))
        {
            // 마우스 회전 처리
            float newRotationX = transform.localEulerAngles.y + Input.GetAxis("Mouse X") * freeLookSensitivity;
            float newRotationY = transform.localEulerAngles.x - Input.GetAxis("Mouse Y") * freeLookSensitivity;
            transform.localEulerAngles = new Vector3(newRotationY, newRotationX, 0f);

            // 키보드 이동 처리 (WASD + Q/E 상승하강)
            float moveX = Input.GetAxis("Horizontal") * movementSpeed * Time.deltaTime; // A, D
            float moveZ = Input.GetAxis("Vertical") * movementSpeed * Time.deltaTime;   // W, S
            float moveY = 0f;

            if (Input.GetKey(KeyCode.E)) moveY = movementSpeed * Time.deltaTime;       // E: 위로
            if (Input.GetKey(KeyCode.Q)) moveY = -movementSpeed * Time.deltaTime;      // Q: 아래로

            transform.Translate(new Vector3(moveX, moveY, moveZ));
        }
    }
}