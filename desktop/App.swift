import AppKit
import WebKit

final class Oakley: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKScriptMessageHandlerWithReply {
    let root = Bundle.main.bundleURL.deletingLastPathComponent()
    let token = UUID().uuidString + UUID().uuidString
    let backend = Process()
    let pipe = Pipe()
    var port: Int = 0
    var window: NSWindow!
    var web: WKWebView!
    var closing = false
    var saving = false

    func applicationDidFinishLaunching(_ note: Notification) {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "oakley")
        web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = self
        let size = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1280, height: 800)
        window = NSWindow(contentRect: NSRect(x:0,y:0,width:min(1320,size.width-50),height:min(880,size.height-75)),
                          styleMask:[.titled,.closable,.resizable,.miniaturizable],backing:.buffered,defer:false)
        window.title="Oakley"
        window.minSize=NSSize(width:880,height:590)
        window.isReleasedWhenClosed=false
        window.contentView=web
        window.delegate=self
        window.center()
        if !CommandLine.arguments.contains("--smoke") {
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps:true)
        }
        let menu = NSMenu()
        for (title, items) in [("Oakley",[("Quitter Oakley","terminate:","q")]),
                               ("Édition",[("Annuler","undo:","z"),("Couper","cut:","x"),("Copier","copy:","c"),
                                           ("Coller","paste:","v"),("Tout sélectionner","selectAll:","a")])] {
            let item=NSMenuItem()
            menu.addItem(item)
            let sub=NSMenu(title:title)
            item.submenu=sub
            for (name, action, key) in items {
                sub.addItem(withTitle:name,action:NSSelectorFromString(action),keyEquivalent:key)
            }
        }
        NSApp.mainMenu=menu
        web.loadHTMLString("<body style='display:grid;place-items:center;background:#fafbff;color:#253761;font:500 17px -apple-system'>Oakley · Ouverture de la bibliothèque…</body>",baseURL:nil)
        backend.executableURL=root.appendingPathComponent(".venv/bin/python")
        backend.currentDirectoryURL=root
        backend.arguments=["-u","-m","oakley.server"]
        var env=ProcessInfo.processInfo.environment
        env["PATH"]="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
        env["OAKLEY_TOKEN"]=token
        env["LC_ALL"]="en_US.UTF-8"
        backend.environment=env
        backend.standardOutput=pipe
        backend.standardError=FileHandle.standardError
        backend.terminationHandler={ _ in DispatchQueue.main.async {
            if !self.closing { self.problem("Le serveur local s’est arrêté. Vérifie le dossier Oakley et son environnement Python.") }
        }}
        do { try backend.run() } catch { problem(error.localizedDescription); return }
        DispatchQueue.global().async {
            let data=self.pipe.fileHandleForReading.availableData
            guard let s=String(data:data,encoding:.utf8), let p=Int(s.trimmingCharacters(in:.whitespacesAndNewlines)) else { return }
            DispatchQueue.main.async {
                self.port=p
                self.web.load(URLRequest(url:URL(string:"http://127.0.0.1:\(p)/#\(self.token)")!))
            }
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard CommandLine.arguments.contains("--smoke"), port != 0,
              webView.url?.host == "127.0.0.1" else {return}
        checkUI(30)
    }

    func checkUI(_ retries:Int) {
        let query = "Boolean(document.querySelector('[data-nav=home]') && document.querySelector('header h1') && window.webkit.messageHandlers.oakley)"
        web.evaluateJavaScript(query) { value, error in
            if (value as? Bool) == true {
                print("OAKLEY_DESKTOP_OK")
                NSApp.terminate(nil)
            } else if retries > 0 {
                DispatchQueue.main.asyncAfter(deadline:.now()+0.5) { self.checkUI(retries-1) }
            } else {
                print("OAKLEY_DESKTOP_FAILED",error?.localizedDescription ?? "HTML")
                NSApp.terminate(nil)
            }
        }
    }

    func problem(_ message: String) {
        let alert=NSAlert()
        alert.messageText="Oakley"
        alert.informativeText=message
        alert.runModal()
        NSApp.terminate(nil)
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy)->Void) {
        let url=action.request.url
        let local = url?.host=="127.0.0.1" && url?.port==port && url?.path=="/"
        decisionHandler(local || url?.absoluteString=="about:blank" ? .allow : .cancel)
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage,
        replyHandler: @escaping (Any?, String?) -> Void) {
        guard message.frameInfo.isMainFrame, message.frameInfo.securityOrigin.host=="127.0.0.1",
              message.frameInfo.securityOrigin.port==port, let req=message.body as? [String:String] else {
            replyHandler(nil,"Origine refusée");return
        }
        if req["action"]=="save", let route=req["url"], (route.hasPrefix("/api/jobs/") || route.hasPrefix("/api/resources/")),
           let url=URL(string:"http://127.0.0.1:\(port)"+route), url.path.hasSuffix("/file") {
            let panel=NSSavePanel()
            panel.nameFieldStringValue=(req["name"] ?? "Oakley").components(separatedBy:"/").last!
            panel.beginSheetModal(for:window) { answer in
                guard answer == .OK, let dest=panel.url else {replyHandler("",nil);return}
                var request=URLRequest(url:url)
                request.setValue("Bearer "+self.token,forHTTPHeaderField:"Authorization")
                URLSession.shared.downloadTask(with:request) { temp,response,error in
                    var issue=error?.localizedDescription
                    do {
                        if let file=temp, (response as? HTTPURLResponse)?.statusCode==200 {
                            let manager=FileManager.default
                            if manager.fileExists(atPath:dest.path) {
                                _ = try manager.replaceItemAt(dest,withItemAt:file)
                            } else {try manager.moveItem(at:file,to:dest)}
                        } else {issue=issue ?? "Erreur de téléchargement"}
                    } catch {issue=error.localizedDescription}
                    let result=issue
                    DispatchQueue.main.async { replyHandler(result == nil ? dest.path : nil,result) }
                }.resume()
            }
        } else if req["action"]=="pick" {
            let panel=NSOpenPanel()
            panel.canChooseDirectories=req["folder"]=="yes"
            panel.canChooseFiles = !panel.canChooseDirectories
            panel.beginSheetModal(for:window) { answer in
                replyHandler(answer == .OK ? (panel.url?.path ?? "") : "",nil)
            }
        } else {replyHandler(nil,"Commande inconnue")}
    }

    func windowShouldClose(_ sender:NSWindow)->Bool {
        NSApp.terminate(nil)
        return false
    }

    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        if closing || port == 0 || !backend.isRunning { return .terminateNow }
        if saving { return .terminateLater }
        saving = true
        // Keep the API alive while WebKit commits its debounced edits.
        web.callAsyncJavaScript("""
            if (window.flushOakley) await window.flushOakley()
            return true
            """, arguments: [:], in: nil, in: .page) { result in
            var quit = true
            if case .failure(_) = result {
                let alert = NSAlert()
                alert.messageText = "Sauvegarde locale incomplète"
                alert.informativeText = "Les dernières modifications risquent d’être perdues. Restez dans Oakley pour réessayer."
                alert.addButton(withTitle: "Rester dans Oakley")
                alert.addButton(withTitle: "Quitter quand même")
                quit = alert.runModal() == .alertSecondButtonReturn
            }
            self.saving = false
            self.closing = quit
            sender.reply(toApplicationShouldTerminate: quit)
        }
        return .terminateLater
    }
    func applicationWillTerminate(_ note: Notification) {
        closing=true
        if backend.isRunning {backend.terminate()}
    }
}
let app=NSApplication.shared
let delegate=Oakley()
app.delegate=delegate
app.setActivationPolicy(.regular)
app.run()
