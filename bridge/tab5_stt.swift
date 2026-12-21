import Foundation
import Speech

let args = CommandLine.arguments
guard args.count >= 2 else {
    fputs("usage: tab5_stt <wav>\n", stderr)
    exit(2)
}

let url = URL(fileURLWithPath: args[1])
let sem = DispatchSemaphore(value: 0)
var output = ""

SFSpeechRecognizer.requestAuthorization { status in
    guard status == .authorized, let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "zh-CN")), recognizer.isAvailable else {
        sem.signal()
        return
    }
    let request = SFSpeechURLRecognitionRequest(url: url)
    request.shouldReportPartialResults = false
    recognizer.recognitionTask(with: request) { result, error in
        if let result = result, result.isFinal {
            output = result.bestTranscription.formattedString
            sem.signal()
        } else if error != nil {
            sem.signal()
        }
    }
}

_ = sem.wait(timeout: .now() + 20)
print(output)
