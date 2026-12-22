import AppKit
import Foundation
import Speech

let args = CommandLine.arguments
guard args.count >= 2 else {
    fputs("usage: tab5_stt <wav> [out.txt] [status.txt]\n", stderr)
    exit(2)
}

let url = URL(fileURLWithPath: args[1])
let outPath = args.count >= 3 ? args[2] : nil
let statusPath = args.count >= 4 ? args[3] : nil
var output = ""
var finished = false

func writeStatus(_ note: String) {
    if let statusPath = statusPath {
        try? note.write(toFile: statusPath, atomically: true, encoding: .utf8)
    }
}

func finish(_ note: String) {
    writeStatus(note)
    if let outPath = outPath {
        try? output.write(toFile: outPath, atomically: true, encoding: .utf8)
    }
    finished = true
    NSApp.stop(nil)
    if let event = NSEvent.otherEvent(
        with: .applicationDefined,
        location: .zero,
        modifierFlags: [],
        timestamp: 0,
        windowNumber: 0,
        context: nil,
        subtype: 0,
        data1: 0,
        data2: 0
    ) {
        NSApp.postEvent(event, atStart: true)
    }
}

func startRecognition() {
    writeStatus("auth=\(SFSpeechRecognizer.authorizationStatus().rawValue)")
    SFSpeechRecognizer.requestAuthorization { status in
        DispatchQueue.main.async {
            writeStatus("auth=\(status.rawValue)")
            guard status == .authorized else {
                finish("auth=\(status.rawValue) denied")
                return
            }
            guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN")) else {
                finish("recognizer-missing")
                return
            }
            writeStatus("available=\(recognizer.isAvailable) onDevice=\(recognizer.supportsOnDeviceRecognition)")
            guard recognizer.isAvailable else {
                finish("unavailable")
                return
            }
            let request = SFSpeechURLRecognitionRequest(url: url)
            request.shouldReportPartialResults = false
            recognizer.recognitionTask(with: request) { result, error in
                DispatchQueue.main.async {
                    if let result = result, result.isFinal {
                        output = result.bestTranscription.formattedString
                        finish("ok len=\(output.count)")
                    } else if let error = error {
                        finish("error \(error.localizedDescription)")
                    }
                }
            }
        }
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
DispatchQueue.main.async {
    startRecognition()
}
DispatchQueue.main.asyncAfter(deadline: .now() + 20) {
    if !finished {
        finish("timeout auth=\(SFSpeechRecognizer.authorizationStatus().rawValue)")
    }
}
app.run()
print(output)
