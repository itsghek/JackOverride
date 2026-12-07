#import <Cocoa/Cocoa.h>
#import <ServiceManagement/ServiceManagement.h>

static const unsigned SpeakerCode = 0x6973706b;
static const unsigned HeadphoneCode = 0x6864706e;

static int ConfigureLogin(BOOL enable) {
    SMAppService *service = SMAppService.mainAppService;
    NSError *error = nil;
    if (enable && service.status != SMAppServiceStatusEnabled &&
        service.status != SMAppServiceStatusRequiresApproval) {
        if (![service registerAndReturnError:&error]) {
            fprintf(stderr, "No se pudo registrar el inicio automatico: %s\n",
                    error.localizedDescription.UTF8String);
            return 1;
        }
    } else if (!enable && service.status != SMAppServiceStatusNotRegistered) {
        if (![service unregisterAndReturnError:&error]) {
            fprintf(stderr, "No se pudo quitar el inicio automatico: %s\n",
                    error.localizedDescription.UTF8String);
            return 1;
        }
    }
    if (enable && service.status == SMAppServiceStatusRequiresApproval) {
        fprintf(stderr, "Falta tu aprobacion en Ajustes del Sistema > General > Items de inicio.\n");
        return 3;
    }
    if (service.status != (enable ? SMAppServiceStatusEnabled : SMAppServiceStatusNotRegistered)) {
        fprintf(stderr, "El estado de inicio automatico no coincide con lo solicitado: %ld\n",
                (long)service.status);
        return 1;
    }
    puts(enable ? "Inicio automatico habilitado." : "Inicio automatico deshabilitado.");
    return 0;
}

static NSDictionary *ReadState(NSString *helper, NSString *selection, NSString **failure) {
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:helper];
    task.arguments = selection ? @[@"--select", selection] : @[@"--list"];
    NSPipe *output = [NSPipe pipe];
    NSPipe *errors = [NSPipe pipe];
    task.standardOutput = output;
    task.standardError = errors;
    NSError *error = nil;
    if (![task launchAndReturnError:&error]) {
        *failure = error.localizedDescription;
        return nil;
    }
    // The bundled helper emits one small JSON object and bounded diagnostics.
    NSData *data = [output.fileHandleForReading readDataToEndOfFile];
    NSData *diagnostics = [errors.fileHandleForReading readDataToEndOfFile];
    [task waitUntilExit];
    if (task.terminationReason != NSTaskTerminationReasonExit || task.terminationStatus != 0) {
        NSString *text = [[NSString alloc] initWithData:diagnostics encoding:NSUTF8StringEncoding];
        *failure = text.length ? text : @"No se pudo consultar o cambiar la salida de audio.";
        return nil;
    }
    id json = [NSJSONSerialization JSONObjectWithData:data options:0 error:&error];
    if (![json isKindOfClass:NSDictionary.class] ||
        ![json[@"available"] isKindOfClass:NSArray.class] ||
        ![json[@"current"] isKindOfClass:NSNumber.class] ||
        ![json[@"writable"] isKindOfClass:NSNumber.class]) {
        *failure = @"El selector devolvio un estado de audio invalido.";
        return nil;
    }
    for (id source in json[@"available"]) {
        if (![source isKindOfClass:NSDictionary.class] ||
            ![source[@"id"] isKindOfClass:NSNumber.class]) {
            *failure = @"El selector devolvio una lista de salidas invalida.";
            return nil;
        }
    }
    return json;
}

@interface AudioMenu : NSObject <NSApplicationDelegate, NSMenuDelegate>
@property NSStatusItem *statusItem;
@property NSMenuItem *summary;
@property NSMenuItem *speakers;
@property NSMenuItem *headphones;
@property NSMenuItem *errorItem;
@property NSString *lastError;
@property NSTimer *timer;
@property BOOL busy;
- (void)requestSelection:(NSString *)selection;
- (void)selectStartupDefault;
@end

@implementation AudioMenu
- (NSMenuItem *)item:(NSString *)title action:(SEL)action menu:(NSMenu *)menu {
    NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:title action:action keyEquivalent:@""];
    item.target = self;
    [menu addItem:item];
    return item;
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    (void)notification;
    self.statusItem = [NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
    self.statusItem.button.image = [NSImage imageWithSystemSymbolName:@"speaker.wave.2"
                                            accessibilityDescription:@"JackOverride"];
    NSMenu *menu = [[NSMenu alloc] init];
    menu.autoenablesItems = NO;
    menu.delegate = self;
    self.summary = [self item:@"Consultando audio..." action:NULL menu:menu];
    self.summary.enabled = NO;
    [menu addItem:NSMenuItem.separatorItem];
    self.speakers = [self item:@"Altavoces" action:@selector(selectSpeakers:) menu:menu];
    self.headphones = [self item:@"Audifonos" action:@selector(selectHeadphones:) menu:menu];
    self.speakers.enabled = self.headphones.enabled = NO;
    [menu addItem:NSMenuItem.separatorItem];
    self.errorItem = [self item:@"Ver detalle del error..." action:@selector(showError:) menu:menu];
    self.errorItem.hidden = YES;
    [self item:@"Actualizar estado" action:@selector(refresh:) menu:menu];
    NSMenuItem *note = [self item:@"Requiere el parche de altavoces y audifonos" action:NULL menu:menu];
    note.enabled = NO;
    [menu addItem:NSMenuItem.separatorItem];
    [self item:@"Salir" action:@selector(quit:) menu:menu];
    self.statusItem.menu = menu;
    self.timer = [NSTimer scheduledTimerWithTimeInterval:3 target:self
                                              selector:@selector(refresh:) userInfo:nil repeats:YES];
    [self selectStartupDefault];
}

- (void)applyState:(NSDictionary *)state error:(NSString *)failure {
    self.lastError = failure;
    self.errorItem.hidden = failure == nil;
    self.speakers.state = self.headphones.state = NSControlStateValueOff;
    self.speakers.enabled = self.headphones.enabled = NO;
    if (!state) {
        self.summary.title = @"Audio no disponible - ver error";
        self.statusItem.button.toolTip = failure;
        self.statusItem.button.image = [NSImage imageWithSystemSymbolName:@"exclamationmark.triangle"
                                                accessibilityDescription:@"Error de audio"];
        return;
    }
    unsigned current = [state[@"current"] unsignedIntValue];
    BOOL writable = [state[@"writable"] boolValue];
    for (NSDictionary *source in state[@"available"]) {
        unsigned code = [source[@"id"] unsignedIntValue];
        if (code == SpeakerCode) self.speakers.enabled = writable;
        if (code == HeadphoneCode) self.headphones.enabled = writable;
    }
    self.speakers.state = current == SpeakerCode ? NSControlStateValueOn : NSControlStateValueOff;
    self.headphones.state = current == HeadphoneCode ? NSControlStateValueOn : NSControlStateValueOff;
    NSString *name = current == SpeakerCode ? @"Altavoces" :
        current == HeadphoneCode ? @"Audifonos" : @"Otra salida";
    self.summary.title = [@"Salida integrada: " stringByAppendingString:name];
    self.statusItem.button.toolTip = self.summary.title;
    self.statusItem.button.image = [NSImage imageWithSystemSymbolName:
        current == HeadphoneCode ? @"headphones" : @"speaker.wave.2"
                                            accessibilityDescription:self.summary.title];
}

- (void)requestSelection:(NSString *)selection {
    if (self.busy) return;
    self.busy = YES;
    self.speakers.enabled = self.headphones.enabled = NO;
    NSString *helper = [NSBundle.mainBundle pathForAuxiliaryExecutable:@"cs4208-route"];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSString *failure = nil;
        NSDictionary *state = helper ? ReadState(helper, selection, &failure) : nil;
        if (!helper) failure = @"Falta cs4208-route dentro de la aplicacion. Vuelve a compilarla.";
        dispatch_async(dispatch_get_main_queue(), ^{
            self.busy = NO;
            [self applyState:state error:failure];
            if (failure) {
                NSLog(@"CS4208: %@", failure);
                if (selection) [self showError:nil];
            }
        });
    });
}

- (void)selectStartupDefault {
    [self requestSelection:@"speakers"];
}

- (void)refresh:(id)sender { (void)sender; [self requestSelection:nil]; }
- (void)menuWillOpen:(NSMenu *)menu { (void)menu; [self refresh:nil]; }
- (void)selectSpeakers:(id)sender { (void)sender; [self requestSelection:@"speakers"]; }
- (void)selectHeadphones:(id)sender { (void)sender; [self requestSelection:@"headphones"]; }
- (void)showError:(id)sender {
    (void)sender;
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"No se pudo acceder a la salida integrada";
    alert.informativeText = self.lastError ?: @"No hay un error registrado.";
    alert.alertStyle = NSAlertStyleWarning;
    [NSApp activateIgnoringOtherApps:YES];
    [alert runModal];
}
- (void)quit:(id)sender { (void)sender; [NSApp terminate:nil]; }
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc == 2 && strcmp(argv[1], "--login-status") == 0) {
            switch (SMAppService.mainAppService.status) {
                case SMAppServiceStatusNotRegistered: puts("not-registered"); return 0;
                case SMAppServiceStatusEnabled: puts("enabled"); return 0;
                case SMAppServiceStatusRequiresApproval: puts("requires-approval"); return 0;
                case SMAppServiceStatusNotFound: puts("not-found"); return 0;
            }
            fprintf(stderr, "Estado de inicio automatico desconocido.\n");
            return 1;
        }
        if (argc == 2 && strcmp(argv[1], "--enable-login") == 0)
            return ConfigureLogin(YES);
        if (argc == 2 && strcmp(argv[1], "--disable-login") == 0)
            return ConfigureLogin(NO);
        if (argc == 2 && strcmp(argv[1], "--can-install") == 0) {
            for (NSRunningApplication *app in
                 [NSRunningApplication runningApplicationsWithBundleIdentifier:
                  NSBundle.mainBundle.bundleIdentifier]) {
                if (app.processIdentifier != NSProcessInfo.processInfo.processIdentifier) {
                    fprintf(stderr, "Cierra JackOverride o IndividualSource desde su menu antes de instalar.\n");
                    return 1;
                }
            }
            return 0;
        }
        if (argc == 2 && strcmp(argv[1], "--check") == 0) {
            NSString *failure = nil;
            NSString *helper = [NSBundle.mainBundle pathForAuxiliaryExecutable:@"cs4208-route"];
            NSDictionary *state = helper ? ReadState(helper, nil, &failure) : nil;
            if (!state) {
                fprintf(stderr, "%s\n", (failure ?: @"Falta el selector integrado.").UTF8String);
                return 1;
            }
            printf("%s\n", state.description.UTF8String);
            return 0;
        }
        if (argc != 1) {
            fprintf(stderr, "Usage: JackOverride [--check | --login-status | --enable-login | --disable-login | --can-install]\n");
            return 2;
        }
        NSApplication *app = NSApplication.sharedApplication;
        AudioMenu *delegate = [[AudioMenu alloc] init];
        app.delegate = delegate;
        [app run];
    }
    return 0;
}