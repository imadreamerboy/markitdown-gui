import Foundation
import Vision

struct Paragraph: Encodable {
    let text: String
    let x, y, w, h: Double
}

struct Page: Encodable {
    let transcript: String
    let tables: [[[String?]]]
    let paragraphs: [Paragraph]?
}

// An empty cell has an empty transcript. A position covered by a
// merged cell has no separate transcript and must not consume a line.
func tableRows(_ table: DocumentObservation.Container.Table) -> [[String?]] {
    let width = table.columns.count
    let rows = table.rows
    guard width > 0, width <= 256, rows.count <= 100_000 / width else { return [] }
    var result: [[String?]] = []
    for row in rows {
        var line = [String?](repeating: nil, count: width)
        for cell in row {
            let start = cell.columnRange.lowerBound
            guard start >= 0, cell.columnRange.upperBound < width, line[start] == nil else { return [] }
            line[start] = cell.content.text.transcript
        }
        result.append(line)
    }
    return result
}

@main struct VisionReader {
    static func main() async {
        do {
            var request = RecognizeDocumentsRequest()
            request.textRecognitionOptions.automaticallyDetectLanguage = true
            let encoder = JSONEncoder()
            for path in CommandLine.arguments.dropFirst() {
                let url = URL(fileURLWithPath: path)
                let docs = try await request.perform(on: url).map { $0.document }
                let transcript = docs.map { $0.text.transcript }.joined(separator: "\n")
                let tables = docs.flatMap { $0.tables.map(tableRows) }
                var paragraphs: [Paragraph]?
                if tables.isEmpty, docs.count == 1, transcript.utf8.count <= 16_000,
                   let blocks = docs.first?.paragraphs, (4...200).contains(blocks.count) {
                    paragraphs = blocks.map { block in
                        let box = block.boundingRegion.normalizedPath.boundingBox
                        return Paragraph(text: block.transcript, x: box.minX, y: box.minY,
                                         w: box.width, h: box.height)
                    }
                }
                let page = Page(transcript: transcript, tables: tables, paragraphs: paragraphs)
                FileHandle.standardOutput.write(try encoder.encode(page))
                FileHandle.standardOutput.write(Data([10]))
            }
        } catch {
            FileHandle.standardError.write(Data(error.localizedDescription.utf8))
            exit(1)
        }
    }
}
