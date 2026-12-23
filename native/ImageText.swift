import Foundation
import ImageIO
import Vision

// Read a supported, complete, single-frame image. Never pass a customer
// filename or URL to the decoder. Reject very large headers before decoding.
func image(_ format: String) -> CGImage {
    let allowed = [
        "jpeg": ["public.jpeg"], "png": ["public.png"], "tiff": ["public.tiff"],
        "heif": ["public.heic", "public.heif"], "webp": ["org.webmproject.webp"]
    ]
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard data.count <= 8 * 1024 * 1024 else { exit(3) }
    let options = [kCGImageSourceShouldCache: false] as CFDictionary
    guard let source = CGImageSourceCreateWithData(data as CFData, options),
          let uti = CGImageSourceGetType(source),
          allowed[format]?.contains(uti as String) == true,
          CGImageSourceGetStatus(source) == .statusComplete,
          CGImageSourceGetCount(source) == 1,
          let props = CGImageSourceCopyPropertiesAtIndex(source, 0, options) as? [CFString:Any],
          let width = props[kCGImagePropertyPixelWidth] as? Int,
          let height = props[kCGImagePropertyPixelHeight] as? Int else { exit(2) }
    guard (1...12000).contains(width), (1...12000).contains(height),
          width * height <= 24_000_000 else { exit(3) }
    let params = [
        kCGImageSourceCreateThumbnailFromImageAlways: true,
        kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: 3072,
        kCGImageSourceShouldCacheImmediately: true
    ] as CFDictionary
    guard let decoded = CGImageSourceCreateThumbnailAtIndex(source, 0, params),
          CGImageSourceGetStatusAtIndex(source, 0) == .statusComplete else { exit(2) }
    return decoded
}

func run() throws {
    guard CommandLine.arguments.count == 2 else { exit(2) }
    let kind = CommandLine.arguments[1]
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    request.recognitionLanguages = ["zh-Hans", "zh-Hant", "en-US"]
    if kind == "status" {
        let supported = try request.supportedRecognitionLanguages()
        guard supported.contains("zh-Hans"), supported.contains("en-US") else { exit(5) }
        // Some system sandboxes expose supported languages even though the
        // recognition service itself cannot start. Exercise it without user data.
        guard let sample = CGContext(data: nil, width: 256, height: 160, bitsPerComponent: 8,
                                     bytesPerRow: 0, space: CGColorSpaceCreateDeviceGray(),
                                     bitmapInfo: CGImageAlphaInfo.none.rawValue)?.makeImage() else { exit(5) }
        try VNImageRequestHandler(cgImage: sample, options: [:]).perform([request])
        print("ready")
        return
    }
    let handler = VNImageRequestHandler(cgImage: image(kind), options: [:])
    try handler.perform([request])
    var lines: [String] = []
    for item in request.results ?? [] {
        guard let candidate = item.topCandidates(1).first, candidate.confidence >= 0.3 else { continue }
        let line = candidate.string.trimmingCharacters(in: .whitespacesAndNewlines)
        if !line.isEmpty { lines.append(line) }
    }
    let text = lines.joined(separator: "\n")
    guard !text.isEmpty else { exit(4) }
    guard text.count <= 12000 else { exit(6) }
    print(text)
}

do { try run() } catch { exit(5) }
