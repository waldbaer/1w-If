#include "ota/ota.h"

#include "config/persistency.h"
#include "ethernet/ethernet.h"

namespace owif {
namespace ota {

auto OtaSystem::Begin() -> bool {
  bool result{true};
  logger_.Debug(F("[OTA] Setup..."));

  ethernet::ethernet_g.OnConnectionStateChange(
      [this](ethernet::ConnectionState connection_state) { SetupOta(connection_state); });

  return result;
}

auto OtaSystem::Loop() -> void { ArduinoOTA.handle(); }

// ---- Private APIs ---------------------------------------------------------------------------------------------------

auto OtaSystem::SetupOta(ethernet::ConnectionState connection_state) -> void {
  if (connection_state == ethernet::ConnectionState::kConnected) {
    config::OtaConfig const& ota_config{config::persistency_g.LoadOtaConfig()};
    // Announce OTA under the configured hostname (same name as sent to the DHCP server)
    config::EthernetConfig const& ethernet_config{config::persistency_g.LoadEthernetConfig()};

    logger_.Debug(F("[OTA] Ethernet connected. Setup OTA... | Port: %u Hostname: %s"), ota_config.GetPort(),
                  ethernet_config.GetHostname().c_str());

    // OTA Configuration
    ArduinoOTA.setHostname(ethernet_config.GetHostname().c_str());
    ArduinoOTA.setPassword(ota_config.GetPassword().c_str());
    ArduinoOTA.setPort(ota_config.GetPort());

    ArduinoOTA.onStart([this]() { logger_.Info(F("[OTA] Starting update...")); });

    ArduinoOTA.setRebootOnSuccess(false);  // Handled by onEnd()
    ArduinoOTA.onEnd([this]() {
      logger_.Info(F("[OTA] Update finished. Restarting ..."));
      logger_.Info(F("[OTA] >> RESTART Hardware <<"));
      ESP.restart();
    });

    ArduinoOTA.onProgress([this](unsigned int progress, unsigned int total) {
      static std::uint8_t progress_percent{0};  // static status for compare

      status_led_.Toggle();

      std::uint8_t const new_progress_percent{static_cast<std::uint8_t>((progress * 100 + total / 2) / total)};
      if (new_progress_percent != progress_percent) {
        progress_percent = new_progress_percent;

        logger_.InfoNoLn(F("[OTA] Update in progress: %u%%\n"), progress_percent);
      }
    });

    ArduinoOTA.onError([this](ota_error_t error) { logger_.Error(F("[OTA] Error occurred: %X"), error); });

    ArduinoOTA.begin();

  } else if (connection_state == ethernet::ConnectionState::kDisconnected) {
    logger_.Info(F("[OTA] Ethernet disconnected. Stopping OTA..."));
    ArduinoOTA.end();
  }
}

/*!
 * \brief Definition of global Ethernet instance.
 */
OtaSystem ota_system_g{};

}  // namespace ota
}  // namespace owif
