// One private form per child. No browser automation endpoint or persistent URL.
ObjC.import('AppKit');
ObjC.import('WebKit');
ObjC.bindFunction('getppid', ['int', []]);

function makeView(rect, origin, ticket) {
    if (typeof origin !== 'string' || typeof ticket !== 'string' ||
        !/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}$/.test(origin) ||
        Number(origin.split(':')[2]) > 65535 || !/^[A-Za-z0-9_-]{43}$/.test(ticket)) {
        throw Error('invalid launch');
    }
    const url = origin + '/';
    const config = $.WKWebViewConfiguration.alloc.init;
    config.websiteDataStore = $.WKWebsiteDataStore.nonPersistentDataStore;
    config.preferences.javaScriptCanOpenWindowsAutomatically = false;
    const source = 'if (location.href === ' + JSON.stringify(url) +
        ') Object.defineProperty(window, "__ocFormTicket", {configurable:true,value:' +
        JSON.stringify(ticket) + '});';
    const script = $.WKUserScript.alloc.initWithSourceInjectionTimeForMainFrameOnly(
        source, $.WKUserScriptInjectionTimeAtDocumentStart, true);
    config.userContentController.addUserScript(script);
    const view = $.WKWebView.alloc.initWithFrameConfiguration(rect, config);
    if (view.configuration.websiteDataStore.persistent !== false) throw Error('persistent store');
    view.loadRequest($.NSURLRequest.requestWithURL($.NSURL.URLWithString(url)));
    return view;
}

function present(window) {
    window.center;
    window.orderFrontRegardless;
}

function run() {
    const parent = $.getppid();
    const env = $.NSProcessInfo.processInfo.environment;
    if (parent <= 1 || ObjC.unwrap($.NSHomeDirectory()) !== ObjC.unwrap(env.objectForKey('HOME'))) {
        throw Error('unavailable viewer');
    }
    const bytes = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile;
    const launch = JSON.parse(ObjC.unwrap($.NSString.alloc.initWithDataEncoding(bytes, $.NSUTF8StringEncoding)));
    const app = $.NSApplication.sharedApplication;
    app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
    const rect = $.NSMakeRect(0, 0, 460, 640);
    const style = $.NSWindowStyleMaskTitled | $.NSWindowStyleMaskClosable | $.NSWindowStyleMaskResizable;
    const window = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(
        rect, style, $.NSBackingStoreBuffered, false);
    window.title = 'Original Chrome · Input privat';
    window.releasedWhenClosed = false;
    window.restorable = false;
    window.tabbingMode = $.NSWindowTabbingModeDisallowed;
    window.contentMinSize = $.NSMakeSize(320, 320);
    const view = makeView(rect, launch.origin, launch.ticket);
    delete launch.ticket;
    window.contentView = view;
    present(window);
    const until = Date.now() + 315000;
    let started = false;
    while (window.visible && $.getppid() === parent && Date.now() < until) {
        const event = app.nextEventMatchingMaskUntilDateInModeDequeue(
            $.NSEventMaskAny, $.NSDate.dateWithTimeIntervalSinceNow(0.1), $.NSDefaultRunLoopMode, true);
        if (!event.isNil()) app.sendEvent(event);
        app.updateWindows;
        if (!view.loading && !view.URL.isNil()) {
            if (ObjC.unwrap(view.URL.absoluteString) !== launch.origin + '/') throw Error('unexpected page');
            if (!started) {
                view.configuration.userContentController.removeAllUserScripts;
                started = true;
            }
        }
    }
}
