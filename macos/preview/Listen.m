#import <Cocoa/Cocoa.h>
#include <sys/sysctl.h>

@interface Listen : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(strong) NSTextField *entry, *status;
@property(strong) NSPopUpButton *language;
@property(strong) NSButton *play, *stop, *cpu;
@property(strong) NSTask *task;
@end

@implementation Listen
- (void)applicationDidFinishLaunching:(NSNotification *)n {
    NSWindow *w =
        [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, 540, 242)
                                    styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable |
                                              NSWindowStyleMaskMiniaturizable
                                      backing:NSBackingStoreBuffered
                                        defer:NO];
    self.window = w;
    w.releasedWhenClosed = NO;
    w.title = @"SoftVoice 0.3 · 离线试听";
    [w center];
    NSView *v = w.contentView;
    NSTextField *title = [NSTextField labelWithString:@"输入一句话"];
    title.font = [NSFont systemFontOfSize:21 weight:NSFontWeightSemibold];
    title.frame = NSMakeRect(26, 184, 210, 32);
    [v addSubview:title];
    self.language = [[NSPopUpButton alloc] initWithFrame:NSMakeRect(356, 184, 158, 32)
                                               pullsDown:NO];
    [self.language addItemsWithTitles:@[ @"自动识别语言", @"中文", @"English", @"日本語" ]];
    [v addSubview:self.language];
    self.entry = [[NSTextField alloc] initWithFrame:NSMakeRect(26, 122, 488, 41)];
    self.entry.font = [NSFont systemFontOfSize:17];
    self.entry.bezelStyle = NSTextFieldRoundedBezel;
    self.entry.usesSingleLineMode = YES;
    self.entry.stringValue = @"下午好。窗外的风停了，要不要一起去散步？";
    self.entry.placeholderString = @"请输入中文、英文或日文，最多 60 个字符";
    self.entry.target = self;
    self.entry.action = @selector(speak:);
    [v addSubview:self.entry];
    self.status = [NSTextField labelWithString:@"最多 60 个字符，使用默认扬声器或耳机。"];
    self.status.textColor = NSColor.secondaryLabelColor;
    self.status.frame = NSMakeRect(27, 85, 490, 24);
    [v addSubview:self.status];
    self.play = [NSButton buttonWithTitle:@"播放" target:self action:@selector(speak:)];
    self.play.frame = NSMakeRect(402, 25, 114, 36);
    self.play.keyEquivalent = @"\r";
    [v addSubview:self.play];
    self.stop = [NSButton buttonWithTitle:@"停止" target:self action:@selector(stop:)];
    self.stop.enabled = NO;
    self.stop.frame = NSMakeRect(305, 25, 93, 36);
    [v addSubview:self.stop];
    self.cpu = [NSButton checkboxWithTitle:@"CPU 兼容模式（等整句生成后播放）" target:nil action:NULL];
    self.cpu.frame = NSMakeRect(26, 26, 275, 32);
    int guest = 0;
    size_t len = sizeof(guest);
    if (!sysctlbyname("kern.hv_vmm_present", &guest, &len, NULL, 0) && guest)
        self.cpu.state = NSControlStateValueOn;
    [v addSubview:self.cpu];
    [w makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];
    [self.entry selectText:nil];
}
- (void)speak:(id)sender {
    if (self.task)
        return;
    NSString *text = [self.entry.stringValue
        stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    if (![text length] ||
        [text rangeOfCharacterFromSet:NSCharacterSet.alphanumericCharacterSet].location ==
            NSNotFound ||
        [text lengthOfBytesUsingEncoding:NSUTF32LittleEndianStringEncoding] > 240) {
        self.status.stringValue = @"请输入 1 到 60 个字符，至少含一个文字或数字。";
        return;
    }
    NSString *lang = @[ @"auto", @"zh", @"en", @"ja" ][self.language.indexOfSelectedItem];
    NSMutableData *input = [[NSJSONSerialization dataWithJSONObject:@[ text, lang ]
                                                            options:0
                                                              error:NULL] mutableCopy];
    [input appendBytes:"\n" length:1];
    NSURL *r = NSBundle.mainBundle.resourceURL;
    NSTask *p = [NSTask new];
    p.executableURL = [r URLByAppendingPathComponent:@"python/bin/python3.12"];
    p.currentDirectoryURL = r;
    p.arguments = @[ @"-I", @"-B", @"-S", [[r URLByAppendingPathComponent:@"listen.py"] path] ];
    BOOL cpuMode = self.cpu.state == NSControlStateValueOn;
    if (cpuMode) p.arguments = [p.arguments arrayByAddingObject:@"--cpu"];
    p.environment = @{
        @"PATH" : @"/usr/bin:/bin",
        @"LANG" : @"en_US.UTF-8",
        @"HOME" : NSHomeDirectory(),
        @"TMPDIR" : NSTemporaryDirectory()
    };
    NSPipe *pipe = [NSPipe pipe];
    p.standardInput = pipe;
    // Dedicated helper only emits bounded progress labels and two Core Audio counters.
    NSPipe *progress = [NSPipe pipe];
    p.standardOutput = progress;
    p.standardError = NSFileHandle.fileHandleWithNullDevice;
    p.terminationHandler = ^(NSTask *ended) {
      NSData *data = [progress.fileHandleForReading readDataToEndOfFile];
      NSString *events = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] ?: @"";
      dispatch_async(dispatch_get_main_queue(), ^{
        if (self.task != ended)
            return;
        self.task = nil;
        self.play.enabled = YES;
        self.stop.enabled = NO;
        self.cpu.enabled = YES;
        NSString *mode = cpuMode ? @"CPU" : @"Metal";
        for (NSString *line in [events componentsSeparatedByString:@"\n"]) {
            if ([line hasPrefix:@"SV:unsupported:"]) {
                self.status.stringValue = [NSString stringWithFormat:@"Metal 不支持 %@。已选择 CPU，请再点播放。", [line substringFromIndex:[@"SV:unsupported:" length]]];
                self.cpu.state = NSControlStateValueOn;
                return;
            }
        }
        if (ended.terminationStatus == 0) {
            self.status.stringValue = [mode stringByAppendingString:
                [events containsString:@"欠载 0 次"] ? @" 播放完成，未检测到欠载。" : @" 播放完成，请留意是否断音。"];
            return;
        }
        NSString *stage = @"启动 Python 或导入组件";
        if ([events containsString:@"SV:device"]) stage = @"检查计算设备";
        if ([events containsString:@"SV:model"]) stage = @"校验或加载语音模型";
        if ([events containsString:@"SV:synth"]) stage = @"生成语音";
        if ([events containsString:@"SV:output"] && (cpuMode || ![events containsString:@"SV:synth"])) stage = @"打开输出设备";
        if ([events containsString:@"SV:drain"]) stage = @"等待音频输出";
        self.status.stringValue = [NSString stringWithFormat:@"%@ · %@失败（%@ %d）。%@",mode,stage,
            ended.terminationReason == NSTaskTerminationReasonUncaughtSignal ? @"信号" : @"退出码",
            ended.terminationStatus, cpuMode ? @"请检查组件和设备。" : @"可试 CPU 兼容模式。"];
      });
    };
    if (![p launchAndReturnError:NULL]) {
        self.status.stringValue = @"无法启动语音引擎，请确认应用完整。";
        return;
    }
    self.task = p;
    self.play.enabled = NO;
    self.cpu.enabled = NO;
    self.stop.enabled = YES;
    self.status.stringValue = cpuMode ? @"CPU 正在生成整句，完成后会自动播放…" : @"Metal 正在加载模型并朗读，请稍候…";
    [pipe.fileHandleForWriting writeData:input error:NULL];
    [pipe.fileHandleForWriting closeFile];
}
- (void)stop:(id)sender {
    NSTask *p = self.task;
    if (p.running)
        [p terminate];
    self.task = nil;
    self.play.enabled = YES;
    self.stop.enabled = NO;
    self.cpu.enabled = YES;
    self.status.stringValue = @"已停止。";
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)app {
    return YES;
}
- (void)applicationWillTerminate:(NSNotification *)notification {
    if (self.task.running)
        [self.task terminate];
}
@end
int main(void) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        Listen *delegate = [Listen new];
        app.delegate = delegate;
        [app run];
        (void)delegate.window;
    }
    return 0;
}
