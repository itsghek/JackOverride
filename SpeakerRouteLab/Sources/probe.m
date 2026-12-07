#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#include <sys/sysctl.h>

static BOOL ReadVerb(io_connect_t connection, uint16_t node, uint16_t verb,
                     uint16_t parameter, uint32_t *value) {
    uint64_t input[] = {node, (verb & 0xff) ? verb : verb >> 8, parameter};
    uint64_t output = 0;
    uint32_t count = 1;
    kern_return_t result = IOConnectCallScalarMethod(connection, 0, input, 3,
                                                     &output, &count);
    if (result != KERN_SUCCESS || count != 1 || output > UINT32_MAX ||
        output == UINT32_MAX || (output & 0xffff0000ULL) == 0xe0000000ULL) {
        fprintf(stderr, "Codec read failed: node=0x%x verb=0x%x status=0x%x response=0x%llx\n",
                node, verb, result, (unsigned long long)output);
        return NO;
    }
    *value = (uint32_t)output;
    return YES;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc == 2 && strcmp(argv[1], "--help") == 0) {
            puts("cs4208-probe: fixed read-only CS4208 diagnostic; no routing changes.\n"
                 "No arguments: print JSON to stdout. Requires an experimental USB\n"
                 "boot with alc-verbs enabled. Does not enable that interface itself.");
            return 0;
        }
        if (argc != 1) {
            fprintf(stderr, "No codec commands or parameters are accepted. Use --help.\n");
            return 2;
        }
        char model[128] = {0};
        size_t size = sizeof(model);
        if (sysctlbyname("hw.model", model, &size, NULL, 0) != 0 ||
            strcmp(model, "MacBookAir7,2") != 0) {
            fprintf(stderr, "This diagnostic is restricted to MacBookAir7,2.\n");
            return 1;
        }
        io_iterator_t iterator = IO_OBJECT_NULL;
        kern_return_t result = IOServiceGetMatchingServices(
            kIOMainPortDefault, IOServiceMatching("ALCUserClientProvider"), &iterator);
        if (result != KERN_SUCCESS) {
            fprintf(stderr, "Cannot enumerate AppleALC diagnostic services: 0x%x\n", result);
            return 1;
        }
        io_service_t service = IOIteratorNext(iterator);
        io_service_t extra = IOIteratorNext(iterator);
        IOObjectRelease(iterator);
        if (!service || extra) {
            if (service) IOObjectRelease(service);
            if (extra) IOObjectRelease(extra);
            fprintf(stderr, "Expected exactly one enabled AppleALC diagnostic service.\n"
                            "No hardware commands sent. Keep the working internal EFI unchanged.\n");
            return 1;
        }
        io_registry_entry_t parent = IO_OBJECT_NULL;
        result = IORegistryEntryGetParentEntry(service, kIOServicePlane, &parent);
        NSDictionary *properties = nil;
        if (result == KERN_SUCCESS) {
            CFMutableDictionaryRef raw = NULL;
            result = IORegistryEntryCreateCFProperties(parent, &raw, kCFAllocatorDefault, 0);
            if (result == KERN_SUCCESS) properties = CFBridgingRelease(raw);
            IOObjectRelease(parent);
        }
        if (![properties[@"IOHDACodecVendorID"] isEqual:@(0x10134208)] ||
            ![properties[@"IOHDACodecRevisionID"] isEqual:@(0x00100300)] ||
            ![properties[@"IOHDACodecAddress"] isEqual:@0]) {
            IOObjectRelease(service);
            fprintf(stderr, "Diagnostic service is not the expected CS4208 revision/address.\n");
            return 1;
        }
        io_connect_t connection = IO_OBJECT_NULL;
        result = IOServiceOpen(service, mach_task_self(), 0, &connection);
        IOObjectRelease(service);
        if (result != KERN_SUCCESS) {
            fprintf(stderr, "Cannot open AppleALC diagnostic service: 0x%x\n", result);
            return 1;
        }
        uint32_t vendor = 0, revision = 0;
        BOOL valid = ReadVerb(connection, 0, 0xf00, 0, &vendor) &&
                     ReadVerb(connection, 0, 0xf00, 2, &revision);
        if (!valid || vendor != 0x10134208 || revision != 0x00100300) {
            IOServiceClose(connection);
            fprintf(stderr, "Codec identity read failed or does not match this Mac.\n");
            return 1;
        }
        struct {
            const char *name;
            uint16_t node, verb, parameter;
        } reads[] = {
            {"gpio_data", 1, 0xf15, 0},
            {"gpio_mask", 1, 0xf16, 0},
            {"gpio_direction", 1, 0xf17, 0},
            {"speaker_pin_control", 18, 0xf07, 0},
            {"speaker_connection", 18, 0xf01, 0},
            {"headphone_pin_control", 16, 0xf07, 0},
            {"headphone_connection", 16, 0xf01, 0},
            {"headphone_pin_sense", 16, 0xf09, 0},
        };
        NSMutableDictionary *values = [NSMutableDictionary dictionary];
        for (size_t i = 0; i < sizeof(reads) / sizeof(reads[0]); i++) {
            uint32_t value = 0;
            if (!ReadVerb(connection, reads[i].node, reads[i].verb, reads[i].parameter, &value)) {
                IOServiceClose(connection);
                return 1;
            }
            values[@(reads[i].name)] = [NSString stringWithFormat:@"0x%08x", value];
        }
        result = IOServiceClose(connection);
        if (result != KERN_SUCCESS) {
            fprintf(stderr, "Cannot close codec diagnostic connection: 0x%x\n", result);
            return 1;
        }
        NSDictionary *report = @{
            @"model": @(model),
            @"codec": @"0x10134208",
            @"revision": @"0x00100300",
            @"read_only": @YES,
            @"routing_changed": @NO,
            @"values": values,
            @"limitation": @"AppleALC upstream does not propagate the underlying executeVerb status; successful transport alone is not proof of every hardware response."
        };
        NSError *error = nil;
        NSData *json = [NSJSONSerialization dataWithJSONObject:report
                                                     options:NSJSONWritingPrettyPrinted
                                                       error:&error];
        if (!json) {
            fprintf(stderr, "Cannot serialize diagnostic: %s\n", error.localizedDescription.UTF8String);
            return 1;
        }
        if (fwrite(json.bytes, 1, json.length, stdout) != json.length || putchar('\n') == EOF) {
            fprintf(stderr, "Cannot write diagnostic output.\n");
            return 1;
        }
        return 0;
    }
}
