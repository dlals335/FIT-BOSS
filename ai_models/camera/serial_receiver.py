import serial
import json

PORT = 'COM1'
BAUD_RATE = 115200

def simple_json_receiver():
    """가장 간단한 JSON 수신"""
    ser = serial.Serial(PORT, BAUD_RATE, timeout=1)

    print("JSON 수신 중... (Ctrl+C로 종료)\n")

    try:
        while True:
            if ser.in_waiting > 0:
                line = ser.readline().decode('utf-8').strip()
                try:
                    data = json.loads(line)
                    print(json.dumps(data))  # JSON 그대로 출력
                except:
                    pass
    except KeyboardInterrupt:
        print("\n종료")
    finally:
        ser.close()

if __name__ == "__main__":
    simple_json_receiver()