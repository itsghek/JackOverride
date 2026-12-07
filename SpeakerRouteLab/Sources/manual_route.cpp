#include "manual_route.hpp"
#include "manual_policy.hpp"
#include <Headers/kern_iokit.hpp>
#include <Headers/kern_version.hpp>
#include <IOKit/IOService.h>
#include <IOKit/audio/IOAudioSelectorControl.h>
#include <IOKit/audio/IOAudioTypes.h>
#include <libkern/c++/OSData.h>
#include <libkern/c++/OSNumber.h>

static mach_vm_address_t originalCreateControls = 0;
static mach_vm_address_t originalPriorityPath = 0;
static mach_vm_address_t originalRedirect = 0;
static mach_vm_address_t originalChangePath = 0;
static mach_vm_address_t selectedPathSymbol = 0;
static mach_vm_address_t pathCodeSymbol = 0;
static mach_vm_address_t pathNodeSymbol = 0;
static bool hooksReady = false;

static_assert(CS4208Manual::SpeakerCode == kIOAudioOutputPortSubTypeInternalSpeaker,
              "Unexpected speaker source code");
static_assert(CS4208Manual::HeadphoneCode == kIOAudioOutputPortSubTypeHeadphones,
              "Unexpected headphone source code");

static bool isTargetEngine(IOService *engine) {
    if (!engine || strcmp(engine->getMetaClass()->getClassName(), "AppleHDAEngineOutput"))
        return false;
    IORegistryEntry *entry = engine;
    for (unsigned depth = 0; entry && depth < 16; depth++) {
        auto vendor = OSDynamicCast(OSNumber, entry->getProperty("IOHDACodecVendorID"));
        if (vendor) {
            auto revision = OSDynamicCast(OSNumber, entry->getProperty("IOHDACodecRevisionID"));
            auto address = OSDynamicCast(OSNumber, entry->getProperty("IOHDACodecAddress"));
            return vendor->unsigned32BitValue() == 0x10134208 && revision && address &&
                revision->unsigned32BitValue() == 0x00100300 && address->unsigned32BitValue() == 0;
        }
        entry = entry->getParentEntry(gIOServicePlane);
    }
    return false;
}

static bool publishSelections(IOService *engine) {
    auto iterator = engine->getChildIterator(gIOServicePlane);
    if (!iterator) {
        SYSLOG("csroute", "cannot enumerate output controls; manual selector not enabled");
        return false;
    }
    IOAudioSelectorControl *selector = nullptr;
    bool ambiguous = false;
    while (auto entry = iterator->getNextObject()) {
        // Avoid a link-time IOAudioFamily dependency before the system collection loads.
        auto control = static_cast<IOAudioSelectorControl *>(
            entry->metaCast("IOAudioSelectorControl"));
        if (!control || control->getUsage() != kIOAudioControlUsageOutput ||
            control->getSubType() != kIOAudioSelectorControlSubTypeOutput)
            continue;
        if (selector) {
            ambiguous = true;
            break;
        }
        selector = control;
    }
    if (ambiguous || !selector) {
        SYSLOG("csroute", "expected one output selector; manual selector not enabled");
        iterator->release();
        return false;
    }
    const SInt32 values[] = {
        kIOAudioOutputPortSubTypeInternalSpeaker, kIOAudioOutputPortSubTypeHeadphones
    };
    const char *const names[] = {"Internal Speakers", "Headphones"};
    IOReturn rollback = kIOReturnSuccess;
    IOReturn status = CS4208Manual::ensureSelections(
        *selector, values, names, kIOReturnSuccess, rollback);
    if (status != kIOReturnSuccess) {
        SYSLOG("csroute", "publish output choices failed: %x", status);
        if (rollback != kIOReturnSuccess)
            SYSLOG("csroute", "rollback selection failed: %x", rollback);
        iterator->release();
        return false;
    }
    iterator->release();
    return true;
}

static void *manualPath(IOService *engine) {
    if (!hooksReady || !isTargetEngine(engine) ||
        engine->getProperty("CS4208ManualRoutingV3") != kOSBooleanTrue)
        return nullptr;
    auto selected = reinterpret_cast<void *(*)(IOService *)>(selectedPathSymbol);
    auto code = reinterpret_cast<uint32_t (*)(void *)>(pathCodeSymbol);
    auto node = reinterpret_cast<uint16_t (*)(void *)>(pathNodeSymbol);
    void *path = selected(engine);
    return path && CS4208Manual::isManualPath(code(path), node(path)) ? path : nullptr;
}

static IOReturn createControls(IOService *engine) {
    auto original = reinterpret_cast<IOReturn (*)(IOService *)>(originalCreateControls);
    IOReturn result = original(engine);
    if (result != kIOReturnSuccess || !hooksReady || !isTargetEngine(engine))
        return result;
    if (!publishSelections(engine)) {
        engine->removeProperty("CS4208ManualRoutingV3");
        return result;
    }
    if (!engine->setProperty("CS4208ManualSelectorPublished", kOSBooleanTrue) ||
        !engine->setProperty("CS4208ManualRoutingV3", kOSBooleanTrue)) {
        SYSLOG("csroute", "cannot enable manual routing marker");
        engine->removeProperty("CS4208ManualRoutingV3");
    }
    SYSLOG("csroute", "manual routing v3 initialized; existing selection entries preserved");
    return result;
}

static void *priorityPath(IOService *engine) {
    // Keep native power/cache work; override only the returned route decision.
    void *native = reinterpret_cast<void *(*)(IOService *)>(originalPriorityPath)(engine);
    if (!native)
        return nullptr;
    if (void *path = manualPath(engine))
        return path;
    return native;
}

static IOReturn redirect(IOService *engine, void *oldPath, void *newPath, bool force) {
    auto original = reinterpret_cast<IOReturn (*)(IOService *, void *, void *, bool)>(originalRedirect);
    IOReturn result = original(engine, oldPath, newPath, force);
    if (manualPath(engine) && !publishSelections(engine)) {
        SYSLOG("csroute", "cannot maintain choices after redirect; disabling manual priority");
        engine->removeProperty("CS4208ManualRoutingV3");
    }
    return result;
}

static IOReturn changePath(IOService *engine, IOAudioControl *control,
                           SInt32 oldValue, SInt32 newValue) {
    auto original = reinterpret_cast<IOReturn (*)(IOService *, IOAudioControl *, SInt32, SInt32)>(
        originalChangePath);
    IOReturn result = original(engine, control, oldValue, newValue);
    if (manualPath(engine) && !publishSelections(engine)) {
        SYSLOG("csroute", "cannot maintain choices after selection; disabling manual priority");
        engine->removeProperty("CS4208ManualRoutingV3");
    }
    return result;
}

void cs4208PrepareManualSelector(KernelPatcher &patcher, size_t index,
                                mach_vm_address_t address, size_t size) {
    char model[64] = {};
    if (getKernelVersion() != KernelVersion::Sonoma ||
        !WIOKit::getComputerInfo(model, sizeof(model), nullptr, 0) ||
        strcmp(model, "MacBookAir7,2")) {
        SYSLOG("csroute", "unsupported system; manual selector hook not installed");
        return;
    }
    KernelPatcher::RouteRequest requests[] = {
        {"__ZN20AppleHDAEngineOutput19createAudioControlsEv",
         createControls, originalCreateControls},
        {"__ZN14AppleHDAEngine34getHighestPriorityConnectedPathSetEv",
         priorityPath, originalPriorityPath},
        {"__ZN14AppleHDAEngine8redirectEP15AppleHDAPathSetS1_b",
         redirect, originalRedirect},
        {"__ZN20AppleHDAEngineOutput22protectedChangePathSetEP14IOAudioControlii",
         changePath, originalChangePath}
    };
    for (auto &request : requests) {
        if (!patcher.solveSymbol(index, request.symbol, address, size)) {
            SYSLOG("csroute", "missing manual routing hook symbol");
            patcher.clearError();
            return;
        }
    }
    selectedPathSymbol = patcher.solveSymbol(index,
        "__ZNK14AppleHDAEngine18getSelectedPathSetEv", address, size);
    pathCodeSymbol = patcher.solveSymbol(index,
        "__ZNK15AppleHDAPathSet31getCharCodeForDefaultDeviceTypeEv", address, size);
    pathNodeSymbol = patcher.solveSymbol(index,
        "__ZN15AppleHDAPathSet9pinNodeIDEv", address, size);
    if (!selectedPathSymbol || !pathCodeSymbol || !pathNodeSymbol) {
        SYSLOG("csroute", "missing manual routing accessors");
        patcher.clearError();
        return;
    }
    if (!patcher.routeMultiple(index, requests, address, size)) {
        SYSLOG("csroute", "manual routing hooks failed: %d", patcher.getError());
        patcher.clearError();
        return;
    }
    hooksReady = true;
}
