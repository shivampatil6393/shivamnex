// ShivamNex Ultra / ESP32 USB serial OLED task console
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

constexpr int BUTTON_PIN = 27; // active-low button
constexpr int BUZZER_PIN = 25; // optional passive piezo
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
bool displayOK = false;
String state = "WAITING", mode = "FAST", count = "0";
String incoming;
unsigned long lastHost = 0, pressedAt = 0, changedAt = 0, lastHello = 0;
bool stablePressed = false, rawPressed = false, overflowed = false, connected = false;

void draw() {
  if (!displayOK) return;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1); oled.setCursor(0, 0); oled.print("SHIVAMNEX ULTRA");
  oled.drawLine(0, 10, 127, 10, SSD1306_WHITE);
  oled.setTextSize(2); oled.setCursor(0, 15); oled.print(state);
  oled.setTextSize(1); oled.setCursor(0, 37);
  oled.print(mode); oled.print(" | "); oled.print(count); oled.print(" chars");
  oled.setCursor(0, 51);
  if (!connected) oled.print("Connect PC bridge");
  else if (state == "ARMED") oled.print("Tap: start task");
  else if (state == "THINKING" || state == "STREAMING") oled.print("Hold: cancel");
  else if (state == "LISTENING" || state == "VERIFY" || state == "SPEAKING") oled.print("PC voice service");
  else oled.print("Hold: switch mode");
  oled.display();
}
bool validState(const String &s) {
  return s == "READY" || s == "ARMED" || s == "THINKING" ||
         s == "STREAMING" || s == "DONE" || s == "CANCELLED" || s == "ERROR" ||
         s == "LISTENING" || s == "VERIFY" || s == "SPEAKING";
}
void handleLine(const String &line) {
  if (!line.startsWith("STATE|")) return;
  int a = line.indexOf('|', 6), b = line.indexOf('|', a + 1);
  if (a < 0 || b < 0 || line.indexOf('|', b + 1) >= 0) return;
  String st = line.substring(6, a), md = line.substring(a + 1, b), n = line.substring(b + 1);
  if (!validState(st) || !(md == "FAST" || md == "BALANCED" || md == "DEEP") || n.length() < 1 || n.length() > 6) return;
  for (unsigned int i = 0; i < n.length(); ++i) if (!isDigit(n[i])) return;
  if (st == "DONE" && state != "DONE") tone(BUZZER_PIN, 1200, 160);
  state = st; mode = md; count = n; connected = true; lastHost = millis();
  draw();
}
void setup() {
  Serial.begin(115200);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(BUZZER_PIN, OUTPUT);
  Wire.begin(21, 22);
  Wire.beginTransmission(0x3C);
  if (Wire.endTransmission() == 0) displayOK = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  else {
    Wire.beginTransmission(0x3D);
    if (Wire.endTransmission() == 0) displayOK = oled.begin(SSD1306_SWITCHCAPVCC, 0x3D);
  }
  incoming.reserve(64); draw();
  Serial.println("HELLO");
}
void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (!overflowed) { incoming.trim(); handleLine(incoming); }
      incoming = ""; overflowed = false;
    } else if (c != '\r') {
      if (incoming.length() < 63 && !overflowed) incoming += c;
      else overflowed = true;
    }
  }
  unsigned long now = millis();
  if (now - lastHello >= 3000) {
    lastHello = now; Serial.println("HELLO");
  }
  if (connected && now - lastHost > 10000) {
    connected = false; state = "WAITING"; count = "0"; draw();
  }
  bool raw = digitalRead(BUTTON_PIN) == LOW;
  if (raw != rawPressed) { rawPressed = raw; changedAt = now; }
  if (raw != stablePressed && now - changedAt >= 35) {
    stablePressed = raw;
    if (raw) pressedAt = now;
    else if (connected) {
      if (now - pressedAt >= 800) Serial.println("HOLD");
      else Serial.println("PRESS");
    }
  }
  delay(5);
}
