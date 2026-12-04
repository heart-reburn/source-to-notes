import Foundation
// Traditional to Simplified through the ICU Hant-Hans transform, one line in, one line out.
let d = FileHandle.standardInput.readDataToEndOfFile()
let s = String(data: d, encoding: .utf8) ?? ""
for l in s.split(separator: "\n", omittingEmptySubsequences: false) {
  let t = String(l)
  print(t.applyingTransform(StringTransform(rawValue: "Hant-Hans"), reverse: false) ?? t)
}
