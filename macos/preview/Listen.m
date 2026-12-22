#import <Cocoa/Cocoa.h>

@interface Listen : NSObject <NSApplicationDelegate>
@property(strong) NSWindow *window;
@property(strong) NSTextField *entry, *status;
@property(strong) NSPopUpButton *language;
@property(strong) NSButton *play, *stop;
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
    w.title = @"SoftVoice · 离线试听";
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
    NSTextField *note = [NSTextField labelWithString:@"公开音色  ·  离线合成  ·  不保存文本"];
    note.textColor = NSColor.secondaryLabelColor;
    note.frame = NSMakeRect(27, 31, 270, 22);
    [v addSubview:note];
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
    p.environment = @{
        @"PATH" : @"/usr/bin:/bin",
        @"LANG" : @"en_US.UTF-8",
        @"HOME" : NSHomeDirectory(),
        @"TMPDIR" : NSTemporaryDirectory()
    };
    NSPipe *pipe = [NSPipe pipe];
    p.standardInput = pipe;
    p.standardOutput = NSFileHandle.fileHandleWithNullDevice;
    p.standardError = NSFileHandle.fileHandleWithNullDevice;
    p.terminationHandler = ^(NSTask *ended) {
      dispatch_async(dispatch_get_main_queue(), ^{
        if (self.task != ended)
            return;
        self.task = nil;
        self.play.enabled = YES;
        self.stop.enabled = NO;
        self.status.stringValue = ended.terminationStatus == 0
                                      ? @"播放完成。可修改文字后再次播放。"
                                      : @"播放失败。请检查应用完整性、Metal 支持和输出设备。";
      });
    };
    if (![p launchAndReturnError:NULL]) {
        self.status.stringValue = @"无法启动语音引擎，请确认应用完整。";
        return;
    }
    self.task = p;
    self.play.enabled = NO;
    self.stop.enabled = YES;
    self.status.stringValue = @"正在加载模型并朗读，请稍候…";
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
