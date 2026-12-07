#import <Foundation/Foundation.h>
#import <CoreAudio/CoreAudio.h>
#include <IOKit/audio/IOAudioTypes.h>

static BOOL Check(OSStatus status, const char *operation) {
    if (status == noErr) return YES;
    fprintf(stderr, "%s failed: %d\n", operation, (int)status);
    return NO;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        BOOL selecting = argc == 3 && strcmp(argv[1], "--select") == 0 &&
            (strcmp(argv[2], "speakers") == 0 || strcmp(argv[2], "headphones") == 0);
        if (!(argc == 2 && strcmp(argv[1], "--list") == 0) && !selecting) {
            fprintf(stderr, "Usage: cs4208-route --list | --select speakers | --select headphones\n");
            return 2;
        }
        AudioObjectPropertyAddress address = {
            kAudioHardwarePropertyDevices, kAudioObjectPropertyScopeGlobal,
            kAudioObjectPropertyElementMain
        };
        UInt32 size = 0;
        if (!Check(AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &address, 0, NULL, &size),
                   "Enumerate devices")) return 1;
        NSMutableData *storage = [NSMutableData dataWithLength:size];
        if (!Check(AudioObjectGetPropertyData(kAudioObjectSystemObject, &address, 0, NULL,
                                              &size, storage.mutableBytes), "Read devices")) return 1;
        AudioDeviceID *devices = storage.mutableBytes;
        AudioDeviceID device = kAudioObjectUnknown;
        for (UInt32 i = 0; i < size / sizeof(AudioDeviceID); i++) {
            AudioObjectPropertyAddress transportAddress = {
                kAudioDevicePropertyTransportType, kAudioObjectPropertyScopeGlobal,
                kAudioObjectPropertyElementMain
            };
            UInt32 transport = 0, bytes = sizeof(transport);
            if (!Check(AudioObjectGetPropertyData(devices[i], &transportAddress, 0, NULL,
                                                  &bytes, &transport), "Read transport")) return 1;
            if (transport != kAudioDeviceTransportTypeBuiltIn) continue;
            AudioObjectPropertyAddress sourcesAddress = {
                kAudioDevicePropertyDataSources, kAudioDevicePropertyScopeOutput,
                kAudioObjectPropertyElementMain
            };
            if (!AudioObjectHasProperty(devices[i], &sourcesAddress)) continue;
            if (device != kAudioObjectUnknown) {
                fprintf(stderr, "Ambiguous built-in output devices; no changes made.\n");
                return 1;
            }
            device = devices[i];
        }
        if (device == kAudioObjectUnknown) {
            fprintf(stderr, "No built-in output with advertised data sources; no changes made.\n");
            return 1;
        }
        address = (AudioObjectPropertyAddress){
            kAudioDevicePropertyDataSources, kAudioDevicePropertyScopeOutput,
            kAudioObjectPropertyElementMain
        };
        if (!Check(AudioObjectGetPropertyDataSize(device, &address, 0, NULL, &size),
                   "Read source count")) return 1;
        NSMutableData *sourceStorage = [NSMutableData dataWithLength:size];
        if (!Check(AudioObjectGetPropertyData(device, &address, 0, NULL, &size,
                                              sourceStorage.mutableBytes), "Read sources")) return 1;
        UInt32 *sources = sourceStorage.mutableBytes;
        UInt32 count = size / sizeof(UInt32);
        address.mSelector = kAudioDevicePropertyDataSource;
        UInt32 current = 0, bytes = sizeof(current);
        if (!Check(AudioObjectGetPropertyData(device, &address, 0, NULL, &bytes, &current),
                   "Read selected source")) return 1;
        Boolean writable = false;
        if (!Check(AudioObjectIsPropertySettable(device, &address, &writable),
                   "Read source writability")) return 1;
        NSMutableArray *available = [NSMutableArray array];
        BOOL found = NO;
        UInt32 requested = selecting && strcmp(argv[2], "headphones") == 0 ?
            kIOAudioOutputPortSubTypeHeadphones : kIOAudioOutputPortSubTypeInternalSpeaker;
        for (UInt32 i = 0; i < count; i++) {
            NSString *name = sources[i] == kIOAudioOutputPortSubTypeHeadphones ? @"headphones" :
                sources[i] == kIOAudioOutputPortSubTypeInternalSpeaker ? @"speakers" : @"other";
            [available addObject:@{@"id": @(sources[i]), @"name": name}];
            if (sources[i] == requested) found = YES;
        }
        if (selecting) {
            if (!writable || !found) {
                fprintf(stderr, "Requested source is unavailable or not writable. No changes made.\n");
                return 1;
            }
            if (!Check(AudioObjectSetPropertyData(device, &address, 0, NULL,
                                                  sizeof(requested), &requested),
                       "Select source")) return 1;
            bytes = sizeof(current);
            if (!Check(AudioObjectGetPropertyData(device, &address, 0, NULL, &bytes, &current),
                       "Verify selection")) return 1;
            if (current != requested) {
                fprintf(stderr, "Driver did not retain requested source; selection not confirmed.\n");
                return 1;
            }
        }
        NSError *error = nil;
        NSData *json = [NSJSONSerialization dataWithJSONObject:@{
            @"device_id": @(device), @"available": available, @"current": @(current),
            @"writable": @(writable), @"selection_requested": @(selecting),
            @"audio_audibly_verified": @NO
        } options:NSJSONWritingPrettyPrinted error:&error];
        if (!json) {
            fprintf(stderr, "Cannot serialize sources: %s\n", error.localizedDescription.UTF8String);
            return 1;
        }
        if (fwrite(json.bytes, 1, json.length, stdout) != json.length || putchar('\n') == EOF) {
            fprintf(stderr, "Cannot write source report.\n");
            return 1;
        }
        return 0;
    }
}
