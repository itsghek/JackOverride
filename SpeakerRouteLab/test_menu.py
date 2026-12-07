import subprocess
import tempfile
import unittest
from pathlib import Path


class MenuTests(unittest.TestCase):
    def test_menu_states_and_helper_errors(self):
        source = Path(__file__).parent / "Sources"
        harness = r'''
#define main menuApplicationMain
#include "main.m"
#undef main
#include <assert.h>

@interface StartupMenu : AudioMenu
@property (nonatomic, copy) NSString *requestedSelection;
@end

@implementation StartupMenu
- (void)requestSelection:(NSString *)selection {
    self.requestedSelection = selection;
}
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        assert(argc == 2);
        NSString *failure = nil;
        NSDictionary *state = ReadState(@(argv[1]), nil, &failure);
        assert(state == nil && failure.length > 0);

        AudioMenu *menu = [[AudioMenu alloc] init];
        menu.summary = [[NSMenuItem alloc] init];
        menu.speakers = [[NSMenuItem alloc] init];
        menu.headphones = [[NSMenuItem alloc] init];
        menu.errorItem = [[NSMenuItem alloc] init];
        NSDictionary *both = @{
            @"current": @(SpeakerCode), @"writable": @YES,
            @"available": @[@{@"id": @(SpeakerCode)}, @{@"id": @(HeadphoneCode)}]
        };
        [menu applyState:both error:nil];
        assert(menu.speakers.enabled && menu.headphones.enabled);
        assert(menu.speakers.state == NSControlStateValueOn);
        assert(menu.headphones.state == NSControlStateValueOff);
        assert(menu.errorItem.hidden);

        [menu applyState:@{@"current": @(HeadphoneCode), @"writable": @YES,
                          @"available": @[@{@"id": @(HeadphoneCode)}]} error:nil];
        assert(!menu.speakers.enabled && menu.headphones.enabled);
        assert(menu.headphones.state == NSControlStateValueOn);

        [menu applyState:@{@"current": @(SpeakerCode), @"writable": @NO,
                          @"available": @[@{@"id": @(SpeakerCode)}]} error:nil];
        assert(!menu.speakers.enabled && !menu.headphones.enabled);

        [menu applyState:nil error:@"Explicit error"];
        assert(!menu.speakers.enabled && !menu.headphones.enabled);
        assert(menu.speakers.state == NSControlStateValueOff);
        assert(menu.headphones.state == NSControlStateValueOff);
        assert(!menu.errorItem.hidden && [menu.lastError isEqualToString:@"Explicit error"]);

        StartupMenu *startup = [[StartupMenu alloc] init];
        [startup selectStartupDefault];
        assert([startup.requestedSelection isEqualToString:@"speakers"]);
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix="cs4208-menu-test-") as directory:
            path = Path(directory)
            (path / "menu_test.m").write_text(harness)
            binary = path / "menu_test"
            subprocess.run(
                ["xcrun", "clang", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
                 "-framework", "Cocoa", "-framework", "ServiceManagement",
                 "-I", str(source), str(path / "menu_test.m"),
                 "-o", str(binary)], check=True)
            fixtures = [
                "#!/bin/sh\nprintf 'backend failure' >&2\nexit 1\n",
                "#!/bin/sh\nprintf 'not json'\n",
                "#!/bin/sh\nprintf '{\"current\":1,\"writable\":true,\"available\":[null]}'\n",
            ]
            for index, content in enumerate(fixtures):
                helper = path / f"helper-{index}"
                helper.write_text(content)
                helper.chmod(0o700)
                subprocess.run([str(binary), str(helper)], check=True)
            subprocess.run([str(binary), str(path / "missing-helper")], check=True)


if __name__ == "__main__":
    unittest.main()
