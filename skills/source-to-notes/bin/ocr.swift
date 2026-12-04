import Vision
import AppKit
// One block per image: its lines top to bottom, then a blank line. An unreadable image prints a
// marker line in its place, so later pages keep their position, and the exit status is 1.
var failed: [String] = []
for p in CommandLine.arguments.dropFirst() {
    let req = VNRecognizeTextRequest()
    req.recognitionLanguages = ["zh-Hans","en-US"]
    req.recognitionLevel = .accurate
    guard let img = NSImage(contentsOfFile: p), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil),
          (try? VNImageRequestHandler(cgImage: cg).perform([req])) != nil else {
        let name = (p as NSString).lastPathComponent
        print("[OCR could not read: \(name)]")
        print("")
        FileHandle.standardError.write("could not read \(p)\n".data(using: .utf8)!)
        failed.append(p)
        continue
    }
    let obs = (req.results ?? []).sorted { $0.boundingBox.minY > $1.boundingBox.minY }
    for o in obs { if let c = o.topCandidates(1).first { print(c.string) } }
    print("")
}
if !failed.isEmpty {
    FileHandle.standardError.write("\(failed.count) image(s) not read; their blocks hold a marker line\n".data(using: .utf8)!)
    exit(1)
}
