// Only fictional data. From chatradar/ run swift tests/ImageFixtures.swift.
import AppKit

let dir = URL(fileURLWithPath: ".test-artifacts/v3", isDirectory: true)
try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
let dark = NSColor(calibratedWhite: 0.12, alpha: 1)
let green = NSColor(srgbRed: 0.02, green: 0.35, blue: 0.29, alpha: 1)

func render(_ name: String, _ draw: () -> Void) throws {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1200, pixelsHigh: 760,
                                 bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                                 isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    NSColor.white.setFill()
    NSRect(x: 0, y: 0, width: 1200, height: 760).fill()
    draw()
    NSGraphicsContext.restoreGraphicsState()
    let type: NSBitmapImageRep.FileType = name.hasSuffix(".jpg") ? .jpeg : .png
    let data = bitmap.representation(using: type, properties: [.compressionFactor:0.92])!
    try data.write(to: dir.appendingPathComponent(name), options: .atomic)
}

func line(_ text: String, _ y: CGFloat, _ size: CGFloat, x: CGFloat = 80, color: NSColor = dark, bold: Bool = false) {
    let font = NSFont.systemFont(ofSize: size, weight: bold ? .semibold : .regular)
    (text as NSString).draw(at: NSPoint(x: x, y: y), withAttributes: [.font:font,.foregroundColor:color])
}

try render("receipt.png") {
    line("SAMPLE RECEIPT", 575, 66, bold: true)
    line("Workshop supplies", 435, 53)
    line("Subtotal USD 120.00", 327, 48)
    line("Delivery USD 8.50", 232, 48)
    line("Total USD 128.50", 78, 72, bold: true)
}
try render("order.jpg") {
    line("测试订单", 565, 70, color: green, bold: true)
    line("订单号 HK-2048", 410, 64)
    line("付款截止 2026/12/30", 265, 64)
    line("请确认付款时间", 115, 55)
}
try render("screen.png") {
    green.setFill()
    NSRect(x: 0, y: 595, width: 1200, height: 165).fill()
    line("采购群  ·  测试", 640, 54, color: .white, bold: true)
    let tint = NSColor(srgbRed: 0.84, green: 0.96, blue: 0.91, alpha: 1)
    tint.setFill()
    NSBezierPath(roundedRect: NSRect(x: 65, y: 332, width: 770, height: 165), xRadius: 32, yRadius: 32).fill()
    line("请回复报价", 377, 65, x: 125)
    tint.setFill()
    NSBezierPath(roundedRect: NSRect(x: 65, y: 96, width: 980, height: 165), xRadius: 32, yRadius: 32).fill()
    line("可以在周五之前发给我吗？", 146, 58, x: 125)
}
