import AVFoundation
import Foundation
import Observation

/// Where one answer is in its read-aloud life (Android `isSpeaking` / `isPaused`, BITB-205).
enum SpeechState: Equatable {
    case idle
    case speaking
    case paused
}

/// The system speech engine behind a protocol, so tests drive the controller with a fake.
@MainActor
protocol SpeechEngine: AnyObject {
    /// Called when the current text was read to the end (not when it was stopped).
    var onFinish: (@MainActor () -> Void)? { get set }
    /// Starts reading `text` with a voice for `languageTag` (BCP-47), or the system voice.
    func speak(_ text: String, languageTag: String)
    func pause()
    func resume()
    func stop()
}

/// Regional default voice tag per UI language, same table as Android `REGION_DEFAULTS`.
enum SpeechVoices {
    static let regionDefaults: [String: String] = [
        "en": "en-US", "it": "it-IT", "de": "de-DE", "es": "es-ES", "fr": "fr-FR", "pt": "pt-BR",
        "ar": "ar-SA", "ru": "ru-RU", "zh": "zh-CN", "hi": "hi-IN", "ko": "ko-KR",
    ]

    /// The BCP-47 tag to ask the system for; an unknown code gives the English default.
    static func languageTag(forCode code: String) -> String {
        return regionDefaults[code] ?? regionDefaults[LanguageSupport.fallbackCode] ?? "en-US"
    }
}

/// Reads one answer at a time. Toggling a message speaks it, pauses it while speaking and resumes
/// it while paused; starting another message stops the first. Mirrors the Android listen state.
@MainActor
@Observable
final class SpeechController {
    private(set) var activeMessageId: String?
    private(set) var state: SpeechState = .idle

    @ObservationIgnored private let engine: any SpeechEngine

    init(engine: any SpeechEngine) {
        self.engine = engine
        engine.onFinish = { [weak self] in
            self?.finished()
        }
    }

    /// The state to show on the rail of `messageId`: idle for every message but the active one.
    func state(for messageId: String) -> SpeechState {
        return activeMessageId == messageId ? state : .idle
    }

    func toggle(messageId: String, text: String, languageCode: String) {
        if activeMessageId == messageId {
            switch state {
            case .speaking:
                engine.pause()
                state = .paused
                return
            case .paused:
                engine.resume()
                state = .speaking
                return
            case .idle:
                break
            }
        }
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            stop()
            return
        }
        if activeMessageId != nil {
            engine.stop()
        }
        activeMessageId = messageId
        state = .speaking
        engine.speak(trimmed, languageTag: SpeechVoices.languageTag(forCode: languageCode))
    }

    /// Pauses a running answer when the app leaves the foreground, like Android; a paused or idle one is left alone.
    func pauseIfSpeaking() {
        if state == .speaking {
            engine.pause()
            state = .paused
        }
    }

    /// Stops whatever is being read (new chat, clear, language change, leaving the screen).
    func stop() {
        if activeMessageId != nil {
            engine.stop()
        }
        activeMessageId = nil
        state = .idle
    }

    /// Stops when the answer being read is no longer in the thread (cleared, new or loaded chat).
    func reconcile(presentMessageIds ids: [String]) {
        if let active = activeMessageId, !ids.contains(active) {
            stop()
        }
    }

    private func finished() {
        activeMessageId = nil
        state = .idle
    }
}

/// `AVSpeechSynthesizer` behind `SpeechEngine`. Needs no Info.plist key and no privacy-manifest entry.
@MainActor
final class SystemSpeechEngine: NSObject, SpeechEngine, AVSpeechSynthesizerDelegate {
    var onFinish: (@MainActor () -> Void)?

    private let synthesizer = AVSpeechSynthesizer()
    /// The utterance whose end we report; a stopped one is forgotten first so its callbacks are ignored.
    private var current: AVSpeechUtterance?

    override init() {
        super.init()
        synthesizer.delegate = self
    }

    func speak(_ text: String, languageTag: String) {
        current = nil
        synthesizer.stopSpeaking(at: .immediate)
        let session = AVAudioSession.sharedInstance()
        try? session.setCategory(.playback, mode: .spokenAudio, options: [.duckOthers])
        try? session.setActive(true)
        let utterance = AVSpeechUtterance(string: text)
        // nil when no voice exists for the language: the utterance then uses the system voice.
        utterance.voice = AVSpeechSynthesisVoice(language: languageTag)
        current = utterance
        synthesizer.speak(utterance)
    }

    func pause() {
        _ = synthesizer.pauseSpeaking(at: .immediate)
    }

    func resume() {
        _ = synthesizer.continueSpeaking()
    }

    func stop() {
        current = nil
        synthesizer.stopSpeaking(at: .immediate)
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }

    nonisolated func speechSynthesizer(_ synthesizer: AVSpeechSynthesizer, didFinish utterance: AVSpeechUtterance) {
        Task { @MainActor in
            if self.current === utterance {
                self.current = nil
                // Hand the audio back so music that was ducked for the reading comes back up.
                try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
                self.onFinish?()
            }
        }
    }
}
