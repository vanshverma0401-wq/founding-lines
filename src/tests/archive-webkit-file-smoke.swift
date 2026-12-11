// Checks the macOS WebKit direct-file engine. This does not drive Safari's
// native folder chooser; opted-in exact test files are injected as File objects.
import AppKit
import WebKit

@MainActor
final class FileCheck: NSObject, WKNavigationDelegate {
    let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1280, height: 720))
    var finished = false
    var loadError: Error?
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { finished = true }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { loadError = error; finished = true }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { loadError = error; finished = true }
    func evaluation(_ text: String) async throws -> Any? {
        try await withCheckedThrowingContinuation { continuation in
            web.evaluateJavaScript(text) { value, error in
                if let error { continuation.resume(throwing: error) }
                else { continuation.resume(returning: value) }
            }
        }
    }
    func asyncScript(_ text: String, arguments: [String: Any]) async throws -> Any? {
        try await withCheckedThrowingContinuation { continuation in
            web.callAsyncJavaScript(text, arguments: arguments, in: nil, in: .page) { result in
                continuation.resume(with: result)
            }
        }
    }
}
@main struct WebKitFileSmoke {
    @MainActor static func main() async throws {
        precondition(CommandLine.arguments.count == 3, "usage: <binary> archive-viewer.html exact-short-archive-directory")
        let url = URL(fileURLWithPath: CommandLine.arguments[1]).standardizedFileURL
        let folder = URL(fileURLWithPath: CommandLine.arguments[2]).standardizedFileURL
        _ = NSApplication.shared
        let f = FileCheck()
        f.web.navigationDelegate = f
        f.web.loadFileURL(url, allowingReadAccessTo: url.deletingLastPathComponent())
        for _ in 0..<120 {
            if f.finished { break }
            try await Task.sleep(for: .milliseconds(50))
        }
        if let error = f.loadError { throw error }
        guard f.finished else { fatalError("Direct file navigation did not finish.") }
        let capabilities = try await f.evaluation("({agent:navigator.userAgent, protocol:location.protocol, secure:isSecureContext, digest:!!crypto.subtle, dialog:typeof HTMLDialogElement.prototype.showModal})") as? [String: Any] ?? [:]
        print(capabilities)
        guard capabilities["protocol"] as? String == "file:", capabilities["digest"] as? Bool == true else {
            fatalError("WebKit direct-file SHA-256 unavailable.")
        }
        let files = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)
            .filter { $0.pathExtension == "json" }.sorted { $0.lastPathComponent < $1.lastPathComponent }
        var pairs: [[String]] = []
        for x in files { pairs.append([x.lastPathComponent, try Data(contentsOf: x).base64EncodedString()]) }
        let payload = String(data: try JSONEncoder().encode(pairs), encoding: .utf8)!
        let output = try await f.asyncScript("""
            const files = JSON.parse(payload).map(([n,value])=>{
               const bytes=Uint8Array.from(atob(value), c=>c.charCodeAt(0));
               const f=new File([bytes],n);
               Object.defineProperty(f,'webkitRelativePath',{value:'verified-fixture/'+n});
               return f;
            });
            await open(files); await seek(5,true);
            const answer={
                round:document.getElementById('time').textContent,
                verification:document.getElementById('status').textContent,
                aria:document.getElementById('turn').getAttribute('aria-valuetext'),
                map:document.getElementById('map').dataset.fields
            };
            document.getElementById('jump-open').click();
            answer.dialog=document.getElementById('jump-dialog').open;
            answer.focus=document.activeElement.id;
            document.getElementById('jump-close').click();
            return answer;
            """, arguments: ["payload": payload]) as? [String: Any] ?? [:]
        print(output)
        guard (output["round"] as? String)?.hasPrefix("Round 5 /") == true,
              output["verification"] as? String == "Selected chunk verified.",
              (output["aria"] as? String)?.hasPrefix("Round 5 of") == true,
              output["dialog"] as? Bool == true, output["focus"] as? String == "jump-value",
              Int(output["map"] as? String ?? "") ?? 0 > 0 else {
            fatalError("WebKit direct-file archive smoke did not meet verification.")
        }
    }
}
