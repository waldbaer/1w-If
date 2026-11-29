#include "cmd/command_handler.h"

#include <ArduinoJson.h>

#include <cstdint>
#include <type_traits>

#include "cmd/ds18b20_command_handler.h"
#include "cmd/ds2438_command_handler.h"
#include "cmd/json_builder.h"
#include "cmd/json_constants.h"
#include "ethernet/ethernet.h"
#include "logging/status_led.h"
#include "time/time_util.h"
#include "version_info.h"

namespace owif {
namespace cmd {

// ---- Public APIs ----------------------------------------------------------------------------------------------------

auto CommandHandler::Begin(one_wire::OneWireSystem* one_wire_system, std::uint32_t command_queue_size) -> bool {
  bool result{true};

  logger_.Debug(F("[CmdHandler] Setup..."));
  one_wire_system_ = one_wire_system;
  command_queue_ = xQueueCreate(command_queue_size, sizeof(cmd::Command));

  presence_command_handler_ = PresenceCommandHandler{this, one_wire_system_};
  ds18b20_command_handler_ = Ds18b20CommandHandler{this, one_wire_system_};
  ds2438_command_handler_ = Ds2438CommandHandler{this, one_wire_system_};
  subscriptions_manager_ = SubscriptionsManager{this};

  return result;
}

auto CommandHandler::Loop() -> void {
  ProcessCommandQueue();
  subscriptions_manager_.Loop();
}

auto CommandHandler::EnqueueCommand(Command const& cmd) -> bool {
  bool result{false};

  BaseType_t const queue_send_result{xQueueSend(command_queue_, &cmd, /* xTicksToWait= */ 0)};
  if (queue_send_result == pdPASS) {
    result = true;
  } else {
    logger_.Error(F("[CmdHandler] Write to command queue failed!"));
  }

  return result;
}

auto CommandHandler::ProcessCommandQueue() -> void {
  cmd::Command cmd{};

  BaseType_t const queue_receive_result{xQueueReceive(command_queue_, &cmd, /* xTicksToWait= */ 0)};

  if (queue_receive_result == pdTRUE) {
    if (cmd.timer.IsExpired()) {
      logging::status_led_g.Off();

      switch (cmd.action) {
        case cmd::Action::Restart:
          ProcessActionRestart(cmd);
          break;
        case cmd::Action::SysInfo:
          ProcessActionSysInfo(cmd);
          break;
        case cmd::Action::Scan:
          ProcessActionScan(cmd);
          break;
        case cmd::Action::Read:
          ProcessActionRead(cmd);
          break;
        case cmd::Action::Subscribe:
          ProcessActionSubscribe(cmd);
          break;
        case cmd::Action::Unsubscribe:
          ProcessActionUnsubscribe(cmd);
          break;
        default:
          logger_.Error(F("[CmdHandler] Unknown/Unsupport command action type: %u"), cmd.action);
          SendErrorResponse(cmd, "Unknown/Unsupport command action type");
      }

      logging::status_led_g.On();

    } else {
      EnqueueCommand(cmd);
    }
  }
}

auto CommandHandler::SendCommandResponse(Command const& cmd, JsonDocument& json) -> void {
  if (cmd.result_callback.func != nullptr && cmd.result_callback.ctx != nullptr) {
    cmd.result_callback.func(cmd.result_callback.ctx, json);
  } else {
    logger_.Error(F("[CmdHandler] Invalid command result callback / ctx provided"));
  }
}

auto CommandHandler::SendErrorResponse(Command const& cmd, char const* error_message, char const* request_json)
    -> void {
  if (cmd.error_result_callback.func != nullptr && cmd.error_result_callback.ctx != nullptr) {
    cmd.error_result_callback.func(cmd.error_result_callback.ctx, error_message, request_json);
  } else {
    logger_.Error(F("[CmdHandler] Invalid command result callback / ctx provided"));
  }
}

// ---- Private APIs ---------------------------------------------------------------------------------------------------

/*!
 * no parameters
 */
auto CommandHandler::ProcessActionRestart(Command& cmd) -> void {
  JsonDocument response_json{};
  response_json[json::kRootAction] = json::kActionRestart;
  response_json[json::kActionRestartAcknowledge] = true;

  SendCommandResponse(cmd, response_json);

  logger_.Info(F("[CmdHandler] >> RESTART Hardware << (requested via remote command)"));
  ESP.restart();
}

/*!
 * no parameters
 */
auto CommandHandler::ProcessActionSysInfo(Command& cmd) -> void {
  JsonDocument response_json{};
  response_json[json::kRootAction] = json::kActionSysInfo;
  response_json[json::kRootState] = json::kStateOnline;
  response_json[json::kVersion] = String{kOwIfVersion};

  // uptime
  time::FormattedTimeString formatted_uptime{};
  time::TimeUtil::Format(time::TimeUtil::TimeSinceStartup(), formatted_uptime);
  response_json[json::kUptime] = String{formatted_uptime};

  // Board temperature
  float const board_temperature_rounded{roundf(temperatureRead() * 10.0f) / 10.0f};
  response_json[json::kBoardTemp] = board_temperature_rounded;

  // Heap usage [bytes]
  std::uint32_t const heap_total{ESP.getHeapSize()};
  response_json[json::kHeapUsed] = heap_total - ESP.getFreeHeap();
  response_json[json::kHeapTotal] = heap_total;
  response_json[json::kHeapMinFree] = ESP.getMinFreeHeap();

  // Ethernet info
  JsonObject json_eth_info{response_json[json::kEthernetInfo].to<JsonObject>()};
  json_eth_info[json::kEthernetIpAddress] = ETH.localIP().toString();
  json_eth_info[json::kEthernetMacAddress] = ETH.macAddress().c_str();
  json_eth_info[json::kEthernetLinkSpeed] = ETH.linkSpeed();
  json_eth_info[json::kEthernetLinkMode] = ETH.fullDuplex() ? F("FULL_DUPLEX") : F("HALF_DUPLEX");

  SendCommandResponse(cmd, response_json);
}

/*!
 * param1: [Optional] device_id
 * param2: [Optional] family_code
 */
auto CommandHandler::ProcessActionScan(Command& cmd) -> void {
  if (cmd.param1.param_available) {
    presence_command_handler_.ProcessPresenceSingleDevice(cmd, json::kActionScan, /*add_device_attributes=*/true);
  } else if (cmd.param2.param_available) {
    presence_command_handler_.ProcessPresenceDeviceFamily(cmd, json::kActionScan, /*add_device_attributes=*/true);
  } else {
    presence_command_handler_.ProcessPresenceScanAll(cmd);
  }
}

/*!
 * param1: [Optional] device_id
 * param2: [Optional] family_code
 * param3: device_attribute
 */
auto CommandHandler::ProcessActionRead(Command& cmd) -> void {
  logger_.Debug(F("[CmdHandler] Processing command 'read'"));
  if (cmd.param3.param_available) {
    if (cmd.param1.param_available) {
      // ---- Read a specific device ----
      if (cmd.param3.param_value.device_attribute == DeviceAttributeType::Presence) {
        // Dispatch handling of attribute 'presence' to PresenceHandler instead of device family specific handlers.
        presence_command_handler_.ProcessPresenceSingleDevice(cmd, json::kActionRead, /*add_device_attributes=*/false);
      } else {
        one_wire::OneWireAddress const& device_addr{cmd.param1.param_value.device_id};
        one_wire::OneWireAddress::FamilyCode const family_code{device_addr.GetFamilyCode()};
        switch (family_code) {
          case one_wire::Ds2438::kFamilyCode:
            ds2438_command_handler_.ProcessReadSingleDevice(cmd);
            break;
          case one_wire::Ds18b20::kFamilyCode:
            ds18b20_command_handler_.ProcessReadSingleDevice(cmd);
            break;
          default:
            SendErrorResponse(cmd, "Action 'read' for device family not supported");
            break;
        }
      }
    } else if (cmd.param2.param_available) {
      // ---- Read a specific device family ----
      if (cmd.param3.param_value.device_attribute == DeviceAttributeType::Presence) {
        // Dispatch handling of attribute 'presence' to PresenceHandler instead of device family specific handlers.
        presence_command_handler_.ProcessPresenceDeviceFamily(cmd, json::kActionRead, /*add_device_attributes=*/false);
      } else {
        one_wire::OneWireAddress::FamilyCode const& family_code{cmd.param2.param_value.family_code};
        switch (family_code) {
          case one_wire::Ds2438::kFamilyCode:
            ds2438_command_handler_.ProcessReadDeviceFamily(cmd);
            break;
          case one_wire::Ds18b20::kFamilyCode:
            ds18b20_command_handler_.ProcessReadDeviceFamily(cmd);
            break;
          default:
            SendErrorResponse(cmd, "Action 'read' for device family not supported");
            break;
        }
      }
    }
  } else {
    SendErrorResponse(cmd, "Missing device_attribute parameter");
  }
}

/*!
 * param1: [Optional] device_id
 * param2: [Optional] family_code
 * param3: device_attribute
 * param4: interval
 */
auto CommandHandler::ProcessActionSubscribe(Command& cmd) -> void {
  logger_.Debug(F("[CmdHandler] Processing command 'subscribe'"));
  if (cmd.param3.param_available && cmd.param4.param_available) {
    subscriptions_manager_.ProcessActionSubscribe(cmd);
  } else {
    SendErrorResponse(cmd, "Missing device_attribute or interval parameter");
  }
}

/*!
 * param1: [Optional] device_id
 * param2: [Optional] family_code
 * param3: device_attribute
 */
auto CommandHandler::ProcessActionUnsubscribe(Command& cmd) -> void {
  logger_.Debug(F("[CmdHandler] Processing command 'unsubscribe'"));
  if (cmd.param3.param_available) {
    subscriptions_manager_.ProcessActionUnsubscribe(cmd);
  } else {
    SendErrorResponse(cmd, "Missing device_attribute parameter");
  }
}

// ---- Global CommandHandler Instance ----
CommandHandler command_handler_g{};

}  // namespace cmd
}  // namespace owif
