/**
 * Face Attendance System — ESP32-CAM Firmware v3
 *
 * Flow:
 *   1. Press BTN_CAPTURE to take a photo → send to server
 *   2. Server returns top 5 candidates
 *   3. OLED shows candidate #1 (last 4 digits big + name + confidence)
 *   4. Press BTN_NEXT  to scroll through candidates 1→2→3→4→5→1…
 *   5. Press BTN_OK    to confirm the currently shown candidate
 *   6. Press BTN_CAPTURE again to retake (cancel & re-photograph)
 *
 * Wiring (ESP32-CAM AI-Thinker):
 *   OLED VCC  → 3.3 V
 *   OLED GND  → GND
 *   OLED SDA  → GPIO 14
 *   OLED SCL  → GPIO 15
 *   BTN_CAPTURE → GPIO 13  (other leg → GND)
 *   BTN_NEXT    → GPIO 12  (other leg → GND)
 *   BTN_OK      → GPIO 2   (other leg → GND)
 */

#include "esp_camera.h"
#include <Arduino.h>
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "mbedtls/base64.h"

// ==================== CONFIG ====================
const char *WIFI_SSID     = "osc";
const char *WIFI_PASSWORD = "1212312121";

const char *SERVER_HOST = "192.168.81.161";
const int   SERVER_PORT = 8000;
const char *CAMERA_ID   = "CAM-01";

// ==================== PIN DEFINITIONS ====================
#define FLASH_LED_PIN 4

// I2C for OLED
#define I2C_SDA 14
#define I2C_SCL 15

// 3 Buttons — active LOW (internal pull-up, press → GND)
#define BTN_CAPTURE 13   // ถ่ายรูป / ถ่ายใหม่
#define BTN_NEXT    12   // เลื่อนดู candidate ถัดไป
#define BTN_OK       2   // ยืนยัน

// ==================== OLED ====================
#define SCREEN_WIDTH  128
#define SCREEN_HEIGHT  64
#define OLED_ADDR    0x3C
Adafruit_SSD1306 oled(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

// ==================== AI-THINKER CAMERA PINS ====================
#define PWDN_GPIO_NUM  32
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM   0
#define SIOD_GPIO_NUM  26
#define SIOC_GPIO_NUM  27
#define Y9_GPIO_NUM    35
#define Y8_GPIO_NUM    34
#define Y7_GPIO_NUM    39
#define Y6_GPIO_NUM    36
#define Y5_GPIO_NUM    21
#define Y4_GPIO_NUM    19
#define Y3_GPIO_NUM    18
#define Y2_GPIO_NUM     5
#define VSYNC_GPIO_NUM 25
#define HREF_GPIO_NUM  23
#define PCLK_GPIO_NUM  22

// ==================== GLOBALS ====================
String serverUrl    = "";
String confirmUrl   = "";

// Debounce
unsigned long lastBtnTime = 0;
const unsigned long DEBOUNCE_MS = 300;

// ---- Candidate list from server ----
#define MAX_CANDIDATES 5

struct Candidate {
  String student_id;
  String name;
  float  confidence;
};

Candidate candidates[MAX_CANDIDATES];
int candidateCount  = 0;
int selectedIndex   = 0;     // which candidate is shown
bool selectingMode  = false; // true = showing candidate list, waiting for NEXT/OK

// ==================== OLED HELPERS ====================
void oledShowLines(const char *l1, const char *l2 = nullptr,
                   const char *l3 = nullptr, const char *l4 = nullptr) {
  oled.clearDisplay();
  oled.setTextSize(1);
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor(0, 0);
  if (l1) oled.println(l1);
  if (l2) oled.println(l2);
  if (l3) oled.println(l3);
  if (l4) oled.println(l4);
  oled.display();
}

// Show a candidate on the OLED
void oledShowCandidate(int idx, int total, const char *sid,
                       const char *name, float conf) {
  oled.clearDisplay();

  // Header: index / total
  oled.setTextSize(1);
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor(0, 0);
  char hdr[32];
  snprintf(hdr, sizeof(hdr), "Select ID  [%d/%d]", idx + 1, total);
  oled.println(hdr);

  // Big last 4 digits
  String sidStr(sid ? sid : "----");
  String last4 = sidStr.length() >= 4
                     ? sidStr.substring(sidStr.length() - 4)
                     : sidStr;
  oled.setTextSize(3);
  int xOff = (SCREEN_WIDTH - (int)last4.length() * 18) / 2;
  if (xOff < 0) xOff = 0;
  oled.setCursor(xOff, 14);
  oled.println(last4);

  // Name + confidence
  oled.setTextSize(1);
  oled.setCursor(0, 42);
  char info[48];
  snprintf(info, sizeof(info), "%s  %.0f%%", name ? name : "?", conf);
  oled.println(info);

  // Button hints
  oled.setCursor(0, 56);
  oled.print("[CAP]Re");
  oled.setCursor(44, 56);
  oled.print("[>]Next");
  oled.setCursor(92, 56);
  oled.print("[OK]");

  oled.display();
}

// Show confirmed result
void oledShowConfirmed(const char *sid, const char *name) {
  oled.clearDisplay();
  oled.setTextSize(1);
  oled.setTextColor(SSD1306_WHITE);
  oled.setCursor(0, 0);
  oled.println("== CONFIRMED ==");

  String sidStr(sid ? sid : "----");
  String last4 = sidStr.length() >= 4
                     ? sidStr.substring(sidStr.length() - 4)
                     : sidStr;
  oled.setTextSize(3);
  int xOff = (SCREEN_WIDTH - (int)last4.length() * 18) / 2;
  if (xOff < 0) xOff = 0;
  oled.setCursor(xOff, 16);
  oled.println(last4);

  oled.setTextSize(1);
  oled.setCursor(0, 48);
  oled.println(name ? name : "");

  oled.display();
}

// ==================== CAMERA INIT ====================
bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.grab_mode    = CAMERA_GRAB_LATEST;

  if (psramFound()) {
    config.frame_size  = FRAMESIZE_VGA;
    config.jpeg_quality = 12;
    config.fb_count    = 2;
    config.fb_location = CAMERA_FB_IN_PSRAM;
    Serial.println("[CAM] PSRAM — VGA");
  } else {
    config.frame_size  = FRAMESIZE_CIF;
    config.jpeg_quality = 15;
    config.fb_count    = 1;
    config.fb_location = CAMERA_FB_IN_DRAM;
    Serial.println("[CAM] No PSRAM — CIF");
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[CAM] Init failed: 0x%x\n", err);
    return false;
  }

  sensor_t *s = esp_camera_sensor_get();
  if (s) {
    s->set_brightness(s, 1);
    s->set_contrast(s, 1);
    s->set_saturation(s, 0);
    s->set_whitebal(s, 1);
    s->set_awb_gain(s, 1);
    s->set_wb_mode(s, 0);
    s->set_exposure_ctrl(s, 1);
    s->set_aec2(s, 1);
    s->set_gain_ctrl(s, 1);
    s->set_agc_gain(s, 0);
    s->set_gainceiling(s, (gainceiling_t)6);
    s->set_bpc(s, 1);
    s->set_wpc(s, 1);
    s->set_raw_gma(s, 1);
    s->set_lenc(s, 1);
    s->set_hmirror(s, 0);
    s->set_vflip(s, 0);
  }

  Serial.println("[CAM] Camera OK");
  return true;
}

// ==================== WIFI ====================
void connectWiFi() {
  Serial.printf("[WiFi] Connecting to %s", WIFI_SSID);
  oledShowLines("Connecting WiFi...", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 30) {
    delay(500);
    Serial.print(".");
    attempts++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WiFi] IP: %s\n", WiFi.localIP().toString().c_str());
    oledShowLines("WiFi OK!", WiFi.localIP().toString().c_str());
  } else {
    Serial.println("\n[WiFi] FAILED");
    oledShowLines("WiFi FAILED!");
  }
}

// ==================== SERVER URLs ====================
void resolveServer() {
  serverUrl  = String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/attendance";
  confirmUrl = String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/attendance/confirm";
  Serial.printf("[Server] %s\n", serverUrl.c_str());
}

// ==================== FLASH LED ====================
void flashLED(int times, int ms = 100) {
  for (int i = 0; i < times; i++) {
    digitalWrite(FLASH_LED_PIN, HIGH);
    delay(ms);
    digitalWrite(FLASH_LED_PIN, LOW);
    if (i < times - 1) delay(ms);
  }
}

// ==================== SEND CONFIRM ====================
void sendConfirm(const char *studentId) {
  Serial.printf("[HTTP] Confirming %s\n", studentId);
  oledShowLines("Confirming...");

  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    if (WiFi.status() != WL_CONNECTED) {
      oledShowLines("WiFi Lost!");
      return;
    }
  }

  HTTPClient http;
  http.begin(confirmUrl);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(10000);

  JsonDocument doc;
  doc["student_id"] = studentId;
  doc["camera_id"]  = CAMERA_ID;
  String body;
  serializeJson(doc, body);

  int code = http.POST(body);
  if (code > 0) {
    String resp = http.getString();
    Serial.printf("[HTTP] Confirm resp %d: %s\n", code, resp.c_str());

    JsonDocument resDoc;
    if (!deserializeJson(resDoc, resp)) {
      bool ok = resDoc["success"] | false;
      const char *status = resDoc["status"] | "?";
      if (ok) {
        const char *name = resDoc["name"] | "?";
        oledShowConfirmed(studentId, name);
        flashLED(2, 200);
      } else if (String(status) == "cooldown") {
        oledShowLines("COOLDOWN", "", "Already checked in");
      } else {
        oledShowLines("Confirm failed", resp.c_str());
      }
    }
  } else {
    Serial.printf("[HTTP] Error: %s\n", http.errorToString(code).c_str());
    oledShowLines("Server error!");
  }
  http.end();
}

// ==================== CAPTURE & RECOGNIZE ====================
void captureAndRecognize() {
  Serial.println("\n[CAPTURE] Taking photo...");
  oledShowLines("Capturing...", "", "Hold still...");

  // Discard 2 frames
  for (int i = 0; i < 2; i++) {
    camera_fb_t *tmp = esp_camera_fb_get();
    if (tmp) esp_camera_fb_return(tmp);
    delay(100);
  }

  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    oledShowLines("Capture FAILED!", "", "Try again");
    flashLED(5, 50);
    return;
  }

  Serial.printf("[CAPTURE] %d bytes\n", fb->len);
  oledShowLines("Sending...", "", "Please wait");

  // Base64 encode
  size_t b64Len = 0;
  mbedtls_base64_encode(NULL, 0, &b64Len, fb->buf, fb->len);
  uint8_t *b64Buf = (uint8_t *)malloc(b64Len + 1);
  if (!b64Buf) {
    esp_camera_fb_return(fb);
    oledShowLines("Memory error!");
    return;
  }
  size_t written = 0;
  mbedtls_base64_encode(b64Buf, b64Len, &written, fb->buf, fb->len);
  b64Buf[written] = '\0';
  esp_camera_fb_return(fb);
  String b64Image = String((char *)b64Buf);
  free(b64Buf);

  // JSON payload
  JsonDocument doc;
  doc["image"]     = b64Image;
  doc["camera_id"] = CAMERA_ID;
  String payload;
  serializeJson(doc, payload);

  // WiFi check
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    if (WiFi.status() != WL_CONNECTED) {
      oledShowLines("WiFi Lost!");
      flashLED(5, 50);
      return;
    }
  }

  // POST
  HTTPClient http;
  http.begin(serverUrl);
  http.addHeader("Content-Type", "application/json");
  http.setTimeout(15000);

  int httpCode = http.POST(payload);
  if (httpCode <= 0) {
    Serial.printf("[HTTP] Error: %s\n", http.errorToString(httpCode).c_str());
    oledShowLines("Server error!", http.errorToString(httpCode).c_str());
    flashLED(5, 50);
    http.end();
    return;
  }

  String response = http.getString();
  http.end();
  Serial.printf("[HTTP] %d: %s\n", httpCode, response.c_str());

  // Parse response
  JsonDocument resDoc;
  DeserializationError jsonErr = deserializeJson(resDoc, response);
  if (jsonErr) {
    oledShowLines("JSON parse error");
    return;
  }

  const char *status = resDoc["status"] | "unknown";
  Serial.printf("[STATUS] %s\n", status);

  // ---- CONFIRMED (auto) ----
  if (String(status) == "confirmed") {
    const char *sid  = resDoc["student_id"] | "";
    const char *name = resDoc["name"]       | "?";
    float conf       = resDoc["confidence"] | 0.0f;
    oledShowConfirmed(sid, name);
    flashLED(2, 200);
    delay(3000);
    oledShowLines("Ready", "", "Press [CAP] to scan");
    return;
  }

  // ---- COOLDOWN ----
  if (String(status) == "cooldown") {
    const char *name = resDoc["name"] | "?";
    oledShowLines("COOLDOWN", "", name, "Already checked in");
    delay(3000);
    oledShowLines("Ready", "", "Press [CAP] to scan");
    return;
  }

  // ---- NO FACE ----
  if (String(status) == "no_face") {
    oledShowLines("No face found!", "", "Try again", "Press [CAP]");
    flashLED(3, 100);
    return;
  }

  // ---- SELECT (show candidates) ----
  if (String(status) == "select" || String(status) == "uncertain") {
    JsonArray arr = resDoc["candidates"].as<JsonArray>();
    candidateCount = 0;
    for (JsonObject c : arr) {
      if (candidateCount >= MAX_CANDIDATES) break;
      candidates[candidateCount].student_id = String(c["student_id"] | "");
      candidates[candidateCount].name       = String(c["name"] | "?");
      candidates[candidateCount].confidence = c["confidence"] | 0.0f;
      candidateCount++;
    }

    if (candidateCount == 0) {
      oledShowLines("No candidates", "", "Press [CAP] to retry");
      return;
    }

    selectedIndex  = 0;
    selectingMode  = true;
    oledShowCandidate(
      selectedIndex, candidateCount,
      candidates[selectedIndex].student_id.c_str(),
      candidates[selectedIndex].name.c_str(),
      candidates[selectedIndex].confidence
    );
    Serial.printf("[SELECT] Showing %d candidates\n", candidateCount);
    return;
  }

  // ---- UNKNOWN / other ----
  oledShowLines("Unknown face", "", "Press [CAP] to retry");
  flashLED(5, 50);
}

// ==================== BUTTON HANDLER (in loop) ====================
bool btnPressed(int pin) {
  if (digitalRead(pin) == LOW) {
    unsigned long now = millis();
    if (now - lastBtnTime >= DEBOUNCE_MS) {
      lastBtnTime = now;
      // Wait for release (simple blocking debounce)
      while (digitalRead(pin) == LOW) delay(10);
      return true;
    }
  }
  return false;
}

// ==================== SETUP ====================
void setup() {
  Serial.begin(115200);
  Serial.println("\n\n=== Face Attendance v3 — ESP32-CAM ===\n");

  pinMode(FLASH_LED_PIN, OUTPUT);
  digitalWrite(FLASH_LED_PIN, LOW);

  // 3 Buttons
  pinMode(BTN_CAPTURE, INPUT_PULLUP);
  pinMode(BTN_NEXT,    INPUT_PULLUP);
  pinMode(BTN_OK,      INPUT_PULLUP);

  // OLED
  Wire.begin(I2C_SDA, I2C_SCL);
  if (!oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR)) {
    Serial.println("[OLED] FAILED");
  } else {
    Serial.println("[OLED] OK");
    oledShowLines("Booting...", "Face Attendance", "v3.0");
  }

  // Camera
  if (!initCamera()) {
    oledShowLines("CAMERA FAIL!");
    while (true) { flashLED(1, 1000); delay(1000); }
  }

  // WiFi
  connectWiFi();
  resolveServer();

  flashLED(3, 300);
  oledShowLines("Ready!", "", "Press [CAP] to scan");
  Serial.println("[READY]\n");
}

// ==================== LOOP ====================
void loop() {
  // ── STATE: Selecting from candidates ──
  if (selectingMode) {
    // BTN_CAPTURE → cancel & retake
    if (btnPressed(BTN_CAPTURE)) {
      Serial.println("[BTN] Retake");
      selectingMode = false;
      captureAndRecognize();
      return;
    }

    // BTN_NEXT → show next candidate
    if (btnPressed(BTN_NEXT)) {
      selectedIndex = (selectedIndex + 1) % candidateCount;
      Serial.printf("[BTN] Next → candidate %d\n", selectedIndex);
      oledShowCandidate(
        selectedIndex, candidateCount,
        candidates[selectedIndex].student_id.c_str(),
        candidates[selectedIndex].name.c_str(),
        candidates[selectedIndex].confidence
      );
    }

    // BTN_OK → confirm selected candidate
    if (btnPressed(BTN_OK)) {
      Serial.printf("[BTN] Confirm %s\n",
                    candidates[selectedIndex].student_id.c_str());
      sendConfirm(candidates[selectedIndex].student_id.c_str());
      selectingMode = false;
      delay(3000);
      oledShowLines("Ready!", "", "Press [CAP] to scan");
    }

    delay(30);
    return;
  }

  // ── STATE: Idle — waiting for capture ──
  if (btnPressed(BTN_CAPTURE)) {
    captureAndRecognize();
  }

  delay(30);
}