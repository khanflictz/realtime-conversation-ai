// A small helper that keeps one Core ML model loaded and answers over a pipe.
//
//   speech listen <folder>   streaming speech to text
//   speech voice <model>     voiceprints
//
// stdin:  [1-byte command][4-byte big-endian length][16 kHz mono PCM16]
//         listen: A = audio (answers with the text so far), F = finish, R = forget
//         voice:  every clip is answered with its voiceprint
// stdout: one "@@{json}" line per command. Nothing is written to disk.
import AVFoundation
import CoreML
import FluidAudio
import Foundation

let largest = 2_000_000  // bytes in one command, about a minute of audio

func readExactly(_ count: Int) -> Data? {
    var data = Data()
    while data.count < count {
        guard let part = try? FileHandle.standardInput.read(upToCount: count - data.count), !part.isEmpty else { return nil }
        data.append(part)
    }
    return data
}

func nextCommand() -> (UInt8, Data)? {
    guard let head = readExactly(5) else { return nil }
    let size = head.dropFirst().reduce(0) { $0 << 8 | Int($1) }
    guard size < largest, let pcm = size == 0 ? Data() : readExactly(size) else { return nil }
    return (head[head.startIndex], pcm)
}

func emit(_ object: [String: Any]) {
    guard let json = try? JSONSerialization.data(withJSONObject: object) else { return }
    FileHandle.standardOutput.write(Data("@@".utf8) + json + Data("\n".utf8))
}

func floats(_ pcm: Data) -> [Float] {
    pcm.withUnsafeBytes { raw in
        (0..<pcm.count / 2).map { Float(Int16(littleEndian: raw.loadUnaligned(fromByteOffset: $0 * 2, as: Int16.self))) / 32768 }
    }
}

func fail(_ text: String) -> Never {
    FileHandle.standardError.write(Data((text + "\n").utf8))
    exit(2)
}

let args = CommandLine.arguments
guard args.count == 3, ["listen", "voice"].contains(args[1]) else { fail("Usage: speech listen|voice <model>") }
let path = URL(fileURLWithPath: args[2])

if args[1] == "voice" {
    let model = try MLModel(contentsOf: path)
    guard let frames = model.modelDescription.inputDescriptionsByName["mask"]?.multiArrayConstraint?.shape[1].intValue else {
        fail("This is not a voiceprint model.")
    }
    let extractor = EmbeddingExtractor(embeddingModel: model)
    let mask = [Float](repeating: 1, count: frames)
    emit(["ready": true])
    while let (_, pcm) = nextCommand() {
        do {
            let found = try extractor.getEmbeddings(audio: Array(floats(pcm).prefix(160_000)), masks: [mask])
            emit(found.first.map { ["voice": $0] } ?? ["error": "No voiceprint"])
        } catch { emit(["error": "\(error)"]) }
    }
    exit(0)
}

let manager = StreamingEouAsrManager(chunkSize: .ms160, eouDebounceMs: 480)
try await manager.loadModels(from: path)
guard let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: 16000, channels: 1, interleaved: false) else { fail("No audio format") }
emit(["ready": true])

while let (command, pcm) = nextCommand() {
    do {
        switch command {
        case UInt8(ascii: "A") where pcm.count >= 2:
            let samples = floats(pcm)
            guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(samples.count)),
                let channel = buffer.floatChannelData?[0]
            else { throw CocoaError(.coderInvalidValue) }
            buffer.frameLength = AVAudioFrameCount(samples.count)
            for (i, s) in samples.enumerated() { channel[i] = s }
            _ = try await manager.process(audioBuffer: buffer)
            emit(["text": await manager.getPartialTranscript()])
        case UInt8(ascii: "F"):
            let text = try await manager.finish()
            await manager.reset()
            emit(["text": text])
        default:
            await manager.reset()
            emit(["text": ""])
        }
    } catch {
        await manager.reset()
        emit(["error": "\(error)"])
    }
}
