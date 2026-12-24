import Foundation
import PDFKit

let args = CommandLine.arguments
guard args.count > 1 else { fputs("usage: pdfkit_text <file.pdf>\n", stderr); exit(2) }
guard let doc = PDFDocument(url: URL(fileURLWithPath: args[1])) else { fputs("cannot open pdf\n", stderr); exit(1) }
if let s = doc.string { print(s) }
