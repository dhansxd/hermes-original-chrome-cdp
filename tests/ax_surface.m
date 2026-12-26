// Cross-process AX test peer. No NSWindow, activation, menus or desktop input.
#import <AppKit/AppKit.h>
#include <poll.h>
#include <unistd.h>

static NSAccessibilityElement *root, *peer, *group, *web, *choice;
static BOOL duplicate;

@interface TestApplication : NSApplication
@end
@implementation TestApplication
- (NSArray *)accessibilityWindows { return !root ? @[] : duplicate ? @[root, peer] : @[root]; }
- (NSArray *)accessibilityChildren { return self.accessibilityWindows; }
@end

static NSAccessibilityElement *node(NSString *role, id parent, NSRect frame) {
    return [NSAccessibilityElement accessibilityElementWithRole:role frame:frame label:nil parent:parent];
}

int main(int argc, const char **argv) {
    @autoreleasepool {
        if (argc != 5 || !getenv("OC_DISPOSABLE_TEST") || isatty(STDIN_FILENO)) return 2;
        TestApplication *app = [TestApplication sharedApplication];
        if (app.activationPolicy != NSApplicationActivationPolicyProhibited &&
            ![app setActivationPolicy:NSApplicationActivationPolicyProhibited]) return 3;
        [app finishLaunching];
        double top = NSMaxY(NSScreen.screens.firstObject.frame);
        NSRect rect = NSMakeRect(atoi(argv[1]), top-atoi(argv[2])-atoi(argv[4]), atoi(argv[3]), atoi(argv[4]));
        root = node(@"AXWindow", app, rect);
        peer = node(@"AXWindow", app, rect);
        [root setAccessibilitySubrole:@"AXStandardWindow"];
        [peer setAccessibilitySubrole:@"AXStandardWindow"];
        group = node(@"AXGroup", root, rect);
        web = node(@"AXWebArea", root, rect);
        [root setAccessibilityChildren:@[web,group]];
        [group setAccessibilityChildren:@[]];
        puts("ready"); fflush(stdout);
        NSDate *until = [NSDate dateWithTimeIntervalSinceNow:60];
        while (until.timeIntervalSinceNow > 0) @autoreleasepool {
            [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
            struct pollfd fd = {STDIN_FILENO, POLLIN, 0};
            if (poll(&fd, 1, 0) <= 0) continue;
            char op;
            if (read(STDIN_FILENO,&op,1) != 1 || op=='q') return 0;
            if (op=='w') [root setAccessibilityDocument:@"https://example.com/"];
            duplicate = op=='d';
            NSString *role = op=='s' ? @"AXSheet" : op=='p' ? @"AXPopover" : op=='a' ? @"AXGroup" : nil;
            choice = role ? node(role, group, rect) : nil;
            if (op=='a') [choice setAccessibilitySubrole:@"AXApplicationDialog"];
            if (op=='l' || op=='g') {
                // Accessibility labels only. These are not interactive controls.
                choice = node(@"AXList", group, rect);
                [choice setAccessibilityTitle:@"Autofill suggestions"];
                NSAccessibilityElement *first = node(@"AXStaticText", choice, rect);
                NSAccessibilityElement *second = node(@"AXStaticText", choice, rect);
                [first setAccessibilityValue:@"ada@example.org Passkey • Apple Passwords"];
                [second setAccessibilityValue:@"Password for ada@example.org, example.com"];
                [choice setAccessibilityChildren:op=='l' ? @[first, second] : @[second]];
            }
            [group setAccessibilityChildren:choice ? @[choice] : @[]];
            puts("updated"); fflush(stdout);
        }
    }
    return 1;
}
