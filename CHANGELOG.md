# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Features
* Add date/time to dashboard system info.
* Add RAM statistics to dashboard system info and the `SysInfo` response.

### Fixes / Improvements
* PCB: Update to KiCad 10 and improved automated export.
* OTA: the device announces its OTA service under its configured hostname.
* Web interface: security fixes.
* Logging: output fixes.

### Dependencies
* Replace the ESP8266 library ESPAsyncTCP with AsyncTCP for the ESP32
* Bump platform espressif32 from 6.12.0 to 8.0.0 (Arduino core 3.3, ESP-IDF 5): about 300 KiB smaller firmware, as the Wi-Fi stack is no longer linked
* Bump ArduinoJson from 7.4.2 to 7.4.3
* Bump ESPAsyncWebServer from 3.10.1 to 3.11.1
* Bump AsyncTCP from 3.4.10 to 3.6.1


## [1.1.0] - 2026-03-15

### Features
* Support MQTT Last Will and Testament (LWT) ([#21](https://github.com/waldbaer/1w-If/pull/21))
* Support action `sysinfo` ([#24](https://github.com/waldbaer/1w-If/pull/24))

### Fixes / Improvements
* Improve housing WAGO connector cuts

### Dependencies
* Bump ESPAsyncWebServer from 3.9.5 to 3.10.1 ([#22](https://github.com/waldbaer/1w-If/pull/22), [#23](https://github.com/waldbaer/1w-If/pull/23))


## [1.0.0] - 2026-02-06

**Initial release**

### Features
* Access 1-wire devices via ethernet / MQTT protocol
* 4 independent 1-Wire channels with hardware bus masters
* Over-the-air (OTA) updates (web interface and espota protocol)
* Responsive web interface for configuration
* NTP for clock synchronization
* 3D printed housing

### Supported 1-Wire devices

* DS2401 / DS2411 (Silicon Serial Number)
  * Unique Unique 64-Bit Serial Code

* DS18B20 (Temperature sensor)
  * Configurable resolution temperature

* DS2438  (Smart Battery Monitor)
  * Temperature, VAD, VDD
