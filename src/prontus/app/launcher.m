// The app you see in Finder. It starts Prontus as its own child, so macOS gives permissions to "Prontus", not to Terminal.
// It is this small on purpose: rebuilding it makes macOS ask for permissions again, and everything else lives in Python.
#import <Cocoa/Cocoa.h>
#include <signal.h>

@interface Delegate : NSObject <NSApplicationDelegate>
@property(strong) NSTask *child;
@end

@implementation Delegate
- (NSTask *)taskWith:(NSArray<NSString *> *)arguments {
  NSString *command = [NSBundle.mainBundle objectForInfoDictionaryKey:@"ProntusCommand"];
  NSTask *task = [NSTask new];
  task.executableURL = [NSURL fileURLWithPath:command];
  task.arguments = arguments;
  return task;
}

- (void)applicationDidFinishLaunching:(NSNotification *)note {
  NSString *folder = [NSHomeDirectory() stringByAppendingPathComponent:@".prontus"];
  [NSFileManager.defaultManager createDirectoryAtPath:folder withIntermediateDirectories:YES attributes:nil error:nil];
  NSString *log = [folder stringByAppendingPathComponent:@"app.log"];
  [NSFileManager.defaultManager createFileAtPath:log contents:nil attributes:@{NSFilePosixPermissions : @0600}];
  NSFileHandle *out = [NSFileHandle fileHandleForWritingAtPath:log];
  self.child = [self taskWith:@[ @"up" ]];
  self.child.standardOutput = out;
  self.child.standardError = out;
  self.child.terminationHandler = ^(NSTask *task) {
    dispatch_async(dispatch_get_main_queue(), ^{
      if (task.terminationStatus != 0 && task.terminationReason == NSTaskTerminationReasonExit) {
        NSAlert *alert = [NSAlert new];
        alert.messageText = @"Prontus stopped";
        alert.informativeText = @"In Terminal, run: prontus doctor";
        [NSApp activateIgnoringOtherApps:YES];
        [alert runModal];
      }
      self.child = nil;
      [NSApp terminate:nil];
    });
  };
  NSError *error = nil;
  if (![self.child launchAndReturnError:&error]) {
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"Prontus could not start";
    alert.informativeText = @"Run the installer again. It repairs the app.";
    [alert runModal];
    self.child = nil;
    [NSApp terminate:nil];
  }
}

// Opening the app again shows the main window.
- (BOOL)applicationShouldHandleReopen:(NSApplication *)app hasVisibleWindows:(BOOL)visible {
  [[self taskWith:@[ @"window" ]] launchAndReturnError:nil];
  return NO;
}

- (void)applicationWillTerminate:(NSNotification *)note {
  if (self.child.isRunning) [self.child terminate];
}
@end

int main(void) {
  @autoreleasepool {
    signal(SIGPIPE, SIG_IGN);
    NSApplication *app = NSApplication.sharedApplication;
    Delegate *delegate = [Delegate new];
    app.delegate = delegate;
    [app run];
  }
  return 0;
}
