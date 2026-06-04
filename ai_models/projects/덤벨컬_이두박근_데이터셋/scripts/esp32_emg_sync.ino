/*
 * ESP32 EMG 센서 + PC 시간 동기화
 *
 * === 핀 연결 ===
 * MyoWare EMG → ESP32
 * - SIG → GPIO34 (ADC1_CH6)
 * - +   → 3.3V
 * - -   → GND
 *
 * === 통신 프로토콜 ===
 * PC → ESP32: "SYNC:1706612345678\n"  (밀리초 단위 Unix timestamp)
 * ESP32 → PC: "EMG:1706612345680,512\n"  (동기화된 timestamp, EMG값)
 *
 * === 사용법 ===
 * 1. Arduino IDE에서 ESP32 보드 선택
 * 2. 이 코드 업로드
 * 3. Python 스크립트 실행
 */

#define EMG_PIN 34          // ADC 핀
#define SAMPLE_RATE 1000    // Hz
#define BAUD_RATE 115200

// 시간 동기화 변수
unsigned long pc_time_offset = 0;    // PC 시간과 ESP32 시간의 차이
unsigned long last_sync_time = 0;    // 마지막 동기화 시점
bool is_synced = false;

// 샘플링 변수
unsigned long last_sample_time = 0;
unsigned long sample_interval = 1000 / SAMPLE_RATE;  // 1ms for 1000Hz

void setup() {
  Serial.begin(BAUD_RATE);

  // ADC 설정
  analogReadResolution(12);  // 12비트 (0-4095)
  analogSetAttenuation(ADC_11db);  // 0-3.3V 범위

  Serial.println("ESP32 EMG Ready");
  Serial.println("Waiting for time sync...");
}

void loop() {
  // 1. PC로부터 시간 동기화 명령 확인
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim();

    if (command.startsWith("SYNC:")) {
      // "SYNC:1706612345678" 형식
      String timestamp_str = command.substring(5);
      unsigned long long pc_timestamp = strtoull(timestamp_str.c_str(), NULL, 10);

      // ESP32 현재 시간과의 차이 계산
      unsigned long esp_time = millis();
      pc_time_offset = pc_timestamp - esp_time;
      last_sync_time = esp_time;
      is_synced = true;

      Serial.print("SYNCED:");
      Serial.println(pc_timestamp);
    }
    else if (command == "START") {
      Serial.println("RECORDING");
    }
    else if (command == "STOP") {
      Serial.println("STOPPED");
    }
    else if (command == "STATUS") {
      Serial.print("STATUS:");
      Serial.print(is_synced ? "SYNCED" : "NOT_SYNCED");
      Serial.print(",OFFSET:");
      Serial.println(pc_time_offset);
    }
  }

  // 2. EMG 샘플링 (1000 Hz)
  unsigned long current_time = millis();

  if (current_time - last_sample_time >= sample_interval) {
    last_sample_time = current_time;

    // EMG 값 읽기
    int emg_value = analogRead(EMG_PIN);

    // 동기화된 타임스탬프 계산
    unsigned long long synced_timestamp = current_time + pc_time_offset;

    // 데이터 전송: "EMG:timestamp,value"
    Serial.print("EMG:");
    Serial.print((unsigned long)(synced_timestamp));  // 하위 32비트만 (충분함)
    Serial.print(",");
    Serial.println(emg_value);
  }

  // 3. 주기적 재동기화 요청 (10초마다)
  if (is_synced && (current_time - last_sync_time > 10000)) {
    Serial.println("RESYNC_REQUEST");
  }
}
