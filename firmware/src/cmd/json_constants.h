#ifndef OWIF_CMD_JSON_CONSTANTS_H
#define OWIF_CMD_JSON_CONSTANTS_H

// ---- Includes ----
#include <ArduinoJson.h>

#include <cstdint>

#include "one_wire/one_wire_address.h"

namespace owif {
namespace cmd {
namespace json {

// Status / LWT
static constexpr char const* kRootState{"state"};
static constexpr char const* kStateOnline{"online"};
static constexpr char const* kStateOffline{"offline"};

// Error Handling
static constexpr char const* kRootError{"error"};
static constexpr char const* kErrorMessage{"message"};
static constexpr char const* kErrorRequest{"request"};

// Actions
static constexpr char const* kRootAction{"action"};

static constexpr char const* kActionRestart{"restart"};
static constexpr char const* kActionRestartAcknowledge{"acknowledge"};

static constexpr char const* kActionSysInfo{"sysinfo"};

static constexpr char const* kActionScan{"scan"};
static constexpr char const* kAttributePresence{"presence"};

static constexpr char const* kActionRead{"read"};
static constexpr char const* kActionReadAttributeTemperature{"temperature"};
static constexpr char const* kActionReadAttributeVAD{"VAD"};
static constexpr char const* kActionReadAttributeVDD{"VDD"};

static constexpr char const* kActionSubscribe{"subscribe"};
static constexpr char const* kActionSubscribeInterval{"interval"};
static constexpr char const* kActionSubscribeAcknowledge{"acknowledge"};
static constexpr char const* kActionUnsubscribe{"unsubscribe"};

// SysInfo attributes
static constexpr char const* kVersion{"version"};
static constexpr char const* kUptime{"uptime"};
static constexpr char const* kBoardTemp{"board_temp"};
static constexpr char const* kHeapUsed{"heap_used"};
static constexpr char const* kHeapTotal{"heap_total"};
static constexpr char const* kHeapMinFree{"heap_min_free"};
static constexpr char const* kEthernetInfo{"ethernet"};
static constexpr char const* kEthernetIpAddress{"ip"};
static constexpr char const* kEthernetMacAddress{"mac"};
static constexpr char const* kEthernetLinkSpeed{"link_speed"};
static constexpr char const* kEthernetLinkMode{"link_mode"};

// General attributes
static constexpr char const* kTime{"time"};
static constexpr char const* kDevice{"device"};
static constexpr char const* kDevices{"devices"};
static constexpr char const* kDeviceId{"device_id"};
static constexpr char const* kChannel{"channel"};
static constexpr char const* kFamilyCode{"family_code"};
static constexpr char const* kAttribute{"attribute"};
static constexpr char const* kAttributes{"attributes"};

}  // namespace json
}  // namespace cmd
}  // namespace owif

#endif  // OWIF_CMD_JSON_CONSTANTS_H
