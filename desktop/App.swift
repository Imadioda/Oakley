import AppKit
import UniformTypeIdentifiers
import WebKit

// The file URL must originate in Finder or the native picker. Never accept a
// path supplied by a web message for this reader.
func jsonDocument(_ url: URL, experiment: Bool = false) -> [String: String] {
    let native = !experiment && (["nf","smk"].contains(url.pathExtension.lowercased()) || url.lastPathComponent.lowercased()=="snakefile")
    let limit = native ? 1_048_576 : (experiment ? 8_000_000 : 65_536)
    let sizeError = native ? "Script > 1 MiB" : experiment ? "Expérience supérieure à 8 Mo." : "Modèle supérieur à 64 Kio."
    guard url.isFileURL, native || url.pathExtension.lowercased() == "json" else {
        return ["error": "Format attendu · .json, .nf, .smk ou Snakefile."]
    }
    do {
        let properties = try url.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
        guard properties.isRegularFile == true else { return ["error": "Fichier attendu."] }
        guard (properties.fileSize ?? 0) <= limit else { return ["error": sizeError] }
        let file = try FileHandle(forReadingFrom: url)
        defer { try? file.close() }
        let data = try file.read(upToCount: limit + 1) ?? Data()
        guard data.count <= limit else { return ["error": sizeError] }
        guard let text = String(data: data, encoding: .utf8) else {
            return ["error": "Le fichier doit être encodé en UTF-8."]
        }
        return ["name": url.lastPathComponent, "text": text]
    } catch {
        return ["error": error.localizedDescription]
    }
}

final class StudyView: WKWebView {
    // Let WebKit handle text drags and the editor's internal step reordering.
    private func hasFiles(_ sender: NSDraggingInfo) -> Bool {
        sender.draggingPasteboard.availableType(from: [.fileURL]) != nil
    }

    private func hover(_ active: Bool) {
        evaluateJavaScript("window.oakleyDrag?.(\(active))", completionHandler: nil)
    }

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        guard hasFiles(sender) else { return super.draggingEntered(sender) }
        hover(true)
        return .copy
    }

    override func draggingUpdated(_ sender: NSDraggingInfo) -> NSDragOperation {
        hasFiles(sender) ? .copy : super.draggingUpdated(sender)
    }

    override func draggingExited(_ sender: NSDraggingInfo?) {
        hover(false)
        if let sender = sender, hasFiles(sender) { return }
        super.draggingExited(sender)
    }

    override func prepareForDragOperation(_ sender: NSDraggingInfo) -> Bool {
        hasFiles(sender) || super.prepareForDragOperation(sender)
    }

    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        guard hasFiles(sender) else { return super.performDragOperation(sender) }
        hover(false)
        let urls = sender.draggingPasteboard.readObjects(forClasses: [NSURL.self],
            options: [.urlReadingFileURLsOnly: true]) as? [URL] ?? []
        guard !urls.isEmpty else { return false }
        let point = convert(sender.draggingLocation, from: nil)
        var args: [String: Any] = ["paths": urls.map(\.path), "x": point.x,
            "y": isFlipped ? point.y : bounds.height - point.y, "documentData": NSNull()]
        if urls.count == 1, ["nf","smk","json"].contains(urls[0].pathExtension.lowercased()) || urls[0].lastPathComponent.lowercased()=="snakefile" {
            args["documentData"] = jsonDocument(urls[0])
        }
        callAsyncJavaScript("await window.oakleyDrop(paths, documentData, x, y); return true",
                            arguments: args, in: nil, in: .page) { [weak self] result in
            if case .failure(let error) = result {
                NSLog("Oakley drop: %@", error.localizedDescription)
                self?.evaluateJavaScript("toast('Impossible de traiter le dépôt. Utilisez le sélecteur de fichiers.')")
            }
        }
        return true
    }

    override func concludeDragOperation(_ sender: NSDraggingInfo?) {
        if let sender = sender, hasFiles(sender) { return }
        super.concludeDragOperation(sender)
    }
}


final class Oakley: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKScriptMessageHandlerWithReply {
    // A moved launcher can reuse a prepared checkout without moving its library.
    private var engine: URL?
    private func resolveEngine() -> URL? {
        let files = FileManager.default
        func ready(_ folder: URL) -> Bool {
            files.isExecutableFile(atPath: folder.appendingPathComponent(".venv/bin/python").path)
                && ["oakley/server.py", "desktop/web/index.html", "scripts/nextflow", ".nextflow-version"]
                    .allSatisfy { files.isReadableFile(atPath: folder.appendingPathComponent($0).path) }
        }
        let adjacent = Bundle.main.bundleURL.deletingLastPathComponent()
        let choose = NSEvent.modifierFlags.contains(.option)
        if !choose {
            if ready(adjacent) { return adjacent }
            if let path = UserDefaults.standard.string(forKey: "OakleyEngine") {
                let folder = URL(fileURLWithPath: path, isDirectory: true)
                if ready(folder) { return folder }
            }
        }
        if CommandLine.arguments.contains("--smoke") { return nil }
        if !choose, let archive = Bundle.main.url(forResource: "engine", withExtension: "tar.gz"),
           !files.homeDirectoryForCurrentUser.path.isEmpty {
            let folder = files.homeDirectoryForCurrentUser.appendingPathComponent(".oakley/Engine", isDirectory: true)
            if ready(folder), files.fileExists(atPath: folder.appendingPathComponent(".oakley/ready").path) {
                return folder
            }
            if !files.fileExists(atPath: folder.path) {
                let prompt = NSAlert()
                prompt.messageText = "Installer le moteur Oakley"
                prompt.informativeText = "Télécharge les outils de calcul dans votre dossier utilisateur. Prévoyez plusieurs Go libres. Suivez l’installation dans Terminal puis ouvrez à nouveau Oakley."
                prompt.addButton(withTitle:"Installer")
                prompt.addButton(withTitle:"Choisir un moteur existant")
                prompt.addButton(withTitle:"Annuler")
                switch prompt.runModal() {
                case .alertFirstButtonReturn:
                    do {
                        try files.createDirectory(at:folder, withIntermediateDirectories:true)
                        let unpack = Process()
                        unpack.executableURL = URL(fileURLWithPath:"/usr/bin/tar")
                        unpack.arguments = ["-xzf",archive.path,"-C",folder.path]
                        try unpack.run()
                        unpack.waitUntilExit()
                        if unpack.terminationStatus != 0 || !NSWorkspace.shared.open(folder.appendingPathComponent("Install Oakley.command")) {
                            throw CocoaError(.fileReadUnknown)
                        }
                    } catch { problem(error.localizedDescription) }
                    return nil
                case .alertSecondButtonReturn: break
                default: return nil
                }
            } else if files.isExecutableFile(atPath:folder.appendingPathComponent("Install Oakley.command").path) {
                let prompt = NSAlert()
                prompt.messageText = "Installation incomplète"
                prompt.informativeText = "Attendez la fin de l’installation avant de relancer Oakley. En cas d’échec, ouvrez le dossier et relancez Install Oakley.command."
                prompt.addButton(withTitle:"Ouvrir le dossier")
                prompt.addButton(withTitle:"Annuler")
                if prompt.runModal() == .alertFirstButtonReturn { NSWorkspace.shared.open(folder) }
                return nil
            }
        }
        let panel = NSOpenPanel()
        panel.title = "Retrouver le moteur Oakley"
        panel.message = "Choisissez votre dossier Oakley déjà préparé. Il contient le moteur Python et donne accès à sa bibliothèque. Choisissez uniquement une installation de confiance."
        panel.prompt = "Utiliser ce moteur"
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.allowsMultipleSelection = false
        while panel.runModal() == .OK, let folder = panel.url {
            if ready(folder) { return folder }
            let alert = NSAlert()
            alert.messageText = "Installation incomplète"
            alert.informativeText = "Sélectionnez le dossier qui contient .venv, oakley, desktop et scripts. Sur un nouveau Mac, suivez la section Build and run du README avant de lancer Oakley."
            alert.runModal()
        }
        return nil
    }
    let token = UUID().uuidString + UUID().uuidString
    let backend = Process()
    let pipe = Pipe()
    var port: Int = 0
    var window: NSWindow!
    var web: WKWebView!
    var closing = false
    var saving = false

    func applicationWillFinishLaunching(_ note: Notification) {
        // Read the bundled artwork directly, even when IconServices caches a previous build.
        if let file = Bundle.main.object(forInfoDictionaryKey: "CFBundleIconFile") as? String,
           let url = Bundle.main.url(forResource: file, withExtension: nil),
           let icon = NSImage(contentsOf: url) {
            NSApp.applicationIconImage = icon
        }
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        guard let root = resolveEngine() else {
            if CommandLine.arguments.contains("--smoke") {
                print("OAKLEY_DESKTOP_FAILED · moteur introuvable")
                exit(1)
            }
            NSApp.terminate(nil)
            return
        }
        engine = root
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.addScriptMessageHandler(self, contentWorld: .page, name: "oakley")
        web = StudyView(frame: .zero, configuration: config)
        web.registerForDraggedTypes(web.registeredDraggedTypes + [.fileURL])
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
        let base = ProcessInfo.processInfo.environment["OAKLEY_HOME"].map { URL(fileURLWithPath:$0) } ?? root.appendingPathComponent(".oakley/library")
        let preferences = try? Data(contentsOf:base.appendingPathComponent(".preferences.json"))
        let en = preferences.flatMap { try? JSONSerialization.jsonObject(with:$0) as? [String:Any] }?["language"] as? String == "en"
        for (title, items) in [("Oakley",[(en ? "Quit Oakley" : "Quitter Oakley","terminate:","q")]),
                               (en ? "Edit" : "Édition",[(en ? "Undo" : "Annuler","undo:","z"),(en ? "Cut" : "Couper","cut:","x"),(en ? "Copy" : "Copier","copy:","c"),
                                           (en ? "Paste" : "Coller","paste:","v"),(en ? "Select All" : "Tout sélectionner","selectAll:","a")])] {
            let item=NSMenuItem()
            menu.addItem(item)
            let sub=NSMenu(title:title)
            item.submenu=sub
            for (name, action, key) in items {
                sub.addItem(withTitle:name,action:NSSelectorFromString(action),keyEquivalent:key)
            }
        }
        NSApp.mainMenu=menu
        web.loadHTMLString("<body style='display:grid;place-items:center;background:#fafbff;color:#253761;font:500 17px -apple-system'>Oakley · \(en ? "Opening library" : "Ouverture de la bibliothèque")…</body>",baseURL:nil)
        backend.executableURL=root.appendingPathComponent(".venv/bin/python")
        backend.currentDirectoryURL=root
        backend.arguments=["-u","-m","oakley.server"]
        var env=ProcessInfo.processInfo.environment
        env["PATH"]=root.appendingPathComponent(".oakley/runtime/bin").path+":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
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
        guard port != 0, webView.url?.host == "127.0.0.1" else {return}
        if CommandLine.arguments.contains("--smoke") {
            checkUI(30)
        } else if let path = engine?.path {
            UserDefaults.standard.set(path, forKey:"OakleyEngine")
        }
    }

    func checkUI(_ retries:Int) {
        let query = "Boolean(typeof nativeFiles !== 'undefined' && typeof studio !== 'undefined' && document.querySelector('#quickFind svg') && document.querySelector('[data-nav=home]') && document.querySelector('header h1') && window.webkit.messageHandlers.oakley)"
        web.evaluateJavaScript(query) { value, error in
            if (value as? Bool) == true {
                print("OAKLEY_DESKTOP_OK")
                NSApp.terminate(nil)
            } else if retries > 0 {
                DispatchQueue.main.asyncAfter(deadline:.now()+0.5) { self.checkUI(retries-1) }
            } else {
                self.problem(error?.localizedDescription ?? "Interface indisponible")
            }
        }
    }

    func problem(_ message: String) {
        if CommandLine.arguments.contains("--smoke") {
            if backend.isRunning { backend.terminate() }
            print("OAKLEY_DESKTOP_FAILED",message)
            exit(1)
        }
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
        if req["action"]=="reveal", let path=req["path"], path.hasPrefix("/") {
            var directory: ObjCBool = false
            guard FileManager.default.fileExists(atPath:path,isDirectory:&directory), directory.boolValue else {
                replyHandler(nil,"Dossier introuvable · Directory not found");return
            }
            NSWorkspace.shared.selectFile(nil, inFileViewerRootedAtPath:path)
            replyHandler("",nil)
        } else if req["action"]=="save", let route=req["url"], (route.hasPrefix("/api/jobs/") || route.hasPrefix("/api/resources/")),
           let url=URL(string:"http://127.0.0.1:\(port)"+route), url.path.hasSuffix("/file") {
            let panel=NSSavePanel()
            panel.nameFieldStringValue=(req["name"] ?? "Oakley").components(separatedBy:"/").last!
            panel.beginSheetModal(for:window) { answer in
                guard answer == .OK, let dest=panel.url else {replyHandler("",nil);return}
                var request=URLRequest(url:url)
                request.setValue("Bearer "+self.token,forHTTPHeaderField:"Authorization")
                if let selection=req["selection"], url.path.hasSuffix("/genes/file") {
                    request.httpMethod="POST"
                    request.setValue("application/json",forHTTPHeaderField:"Content-Type")
                    request.httpBody=Data(selection.utf8)
                }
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
        } else if req["action"]=="export", let text=req["text"], text.utf8.count <= 8000000,
                  let name=req["name"], ["oakley-experiment.json","oakley-pipeline.json","oakley-comparison.html","oakley-plot.svg","oakley-genes.tsv","oakley-report.html","main.nf","Snakefile"].contains(name) {
            let panel=NSSavePanel()
            panel.nameFieldStringValue=name
            panel.beginSheetModal(for:window) { answer in
                guard answer == .OK, let dest=panel.url else {replyHandler("",nil);return}
                do {
                    try text.write(to:dest,atomically:true,encoding:.utf8)
                    replyHandler(dest.path,nil)
                } catch { replyHandler(nil,error.localizedDescription) }
            }
        } else if req["action"]=="figure", let text=req["content"], text.utf8.count <= 24_000_000,
                  let format=req["format"], let data=Data(base64Encoded:text),
                  (format=="pdf" && data.starts(with:Data("%PDF-".utf8))) ||
                  (format=="png" && data.starts(with:[137,80,78,71,13,10,26,10])) {
            let panel=NSSavePanel()
            panel.nameFieldStringValue="Oakley-figure."+format
            panel.allowedContentTypes = format=="pdf" ? [.pdf] : [.png]
            panel.beginSheetModal(for: window) { answer in
                guard answer == .OK, let url=panel.url else {replyHandler("",nil);return}
                do {
                    try data.write(to:url,options:.atomic)
                    replyHandler(url.path,nil)
                } catch { replyHandler(nil,error.localizedDescription) }
            }
        } else if req["action"]=="pickPipeline" || req["action"]=="pickExperiment" {
            let experiment=req["action"]=="pickExperiment"
            let panel = NSOpenPanel()
            panel.title = experiment ? "Ouvrir une copie d’expérience" : "Importer un pipeline Oakley"
            panel.prompt = "Importer"
            panel.allowedContentTypes = experiment ? [.json] : [.item]
            panel.canChooseDirectories = false
            panel.allowsMultipleSelection = false
            panel.beginSheetModal(for: window) { answer in
                guard answer == .OK, let url = panel.url else { replyHandler(nil, nil); return }
                replyHandler(jsonDocument(url,experiment:experiment), nil)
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
            if (window.confirmOakleyExit && !(await window.confirmOakleyExit())) return false
            if (window.flushOakley) await window.flushOakley()
            return true
            """, arguments: [:], in: nil, in: .page) { result in
            var quit = true
            if case .success(let answer) = result, (answer as? Bool) == false { quit = false }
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
