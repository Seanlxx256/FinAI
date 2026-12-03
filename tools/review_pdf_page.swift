// Offline OCR of one pinned page. Coordinates are fractions with the origin at bottom left.
import Foundation
import CoreGraphics
import Vision

enum PageError: Error { case invalidPage, invalidImage }
func recognize(_ url: URL, _ index: Int) throws -> [String: Any] {
    guard let pdf = CGPDFDocument(url as CFURL), index >= 1,
          index <= pdf.numberOfPages, let page = pdf.page(at: index) else { throw PageError.invalidPage }
    let bounds = page.getBoxRect(.cropBox)
    guard bounds.width > 0, bounds.height > 0, bounds.width.isFinite, bounds.height.isFinite else {
        throw PageError.invalidPage
    }
    let rotated = abs(Int(page.rotationAngle)) % 180 == 90
    let displayWidth = rotated ? bounds.height : bounds.width
    let displayHeight = rotated ? bounds.width : bounds.height
    let scale = 1800.0 / max(displayWidth, displayHeight)
    let w = max(1, Int((displayWidth * scale).rounded()))
    let h = max(1, Int((displayHeight * scale).rounded()))
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8,
                              bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                              bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { throw PageError.invalidImage }
    let rect = CGRect(x: 0, y: 0, width: w, height: h)
    ctx.setFillColor(gray: 1, alpha: 1)
    ctx.fill(rect)
    ctx.concatenate(page.getDrawingTransform(.cropBox, rect: rect, rotate: 0, preserveAspectRatio: true))
    ctx.drawPDFPage(page)
    guard let image = ctx.makeImage() else { throw PageError.invalidImage }
    let request = VNRecognizeTextRequest()
    request.recognitionLanguages = ["en-US"]
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false
    try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    let lines: [[String: Any]] = (request.results ?? []).compactMap { item in
        guard let best = item.topCandidates(1).first else { return nil }
        let r = item.boundingBox
        return ["text": best.string, "confidence": best.confidence,
                "bbox_bottom_left": [r.minX, r.minY, r.width, r.height]]
    }
    return ["engine":"apple-vision", "engine_revision":request.revision, "page":index,
            "page_count":pdf.numberOfPages, "raster_width":w, "raster_height":h, "lines":lines]
}

do {
    guard CommandLine.arguments.count == 3, let index = Int(CommandLine.arguments[2]) else { throw PageError.invalidPage }
    let result = try recognize(URL(fileURLWithPath: CommandLine.arguments[1]), index)
    FileHandle.standardOutput.write(try JSONSerialization.data(withJSONObject: result))
} catch {
    FileHandle.standardError.write(Data("Unable to recognize the selected PDF page: \(error)\n".utf8))
    exit(1)
}
