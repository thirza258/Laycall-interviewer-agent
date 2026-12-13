import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';

/// Provider-neutral voice contracts. A future realtime voice backend can
/// replace these implementations without changing interview screens.
abstract interface class DictationService {
  Future<bool> initialize();
  Future<void> start({
    required String initialText,
    required void Function(String text) onText,
    required void Function(String message) onError,
    required void Function(bool listening) onListeningChanged,
  });
  Future<void> stop();
  Future<void> cancel();
  void dispose();
}

abstract interface class SpeechSynthesisService {
  Future<void> speak(String text);
  Future<void> stop();
  void dispose();
}

class DeviceDictationService implements DictationService {
  final SpeechToText _speech = SpeechToText();
  bool _initialized = false;
  void Function(bool listening)? _listeningListener;

  @override
  Future<bool> initialize() async {
    if (_initialized) return true;
    try {
      _initialized = await _speech.initialize(
        onStatus: (status) {
          if (status == SpeechToText.doneStatus ||
              status == SpeechToText.notListeningStatus) {
            _listeningListener?.call(false);
          }
        },
      );
    } catch (_) {
      _initialized = false;
    }
    return _initialized;
  }

  @override
  Future<void> start({
    required String initialText,
    required void Function(String text) onText,
    required void Function(String message) onError,
    required void Function(bool listening) onListeningChanged,
  }) async {
    final available = await initialize();
    if (!available) {
      onListeningChanged(false);
      onError('Speech recognition is not available on this device.');
      return;
    }
    _listeningListener = onListeningChanged;
    try {
      await _speech.listen(
        onResult: (result) {
          final prefix = initialText.trim();
          final recognized = result.recognizedWords.trim();
          onText(
            prefix.isEmpty
                ? recognized
                : recognized.isEmpty
                ? initialText
                : '$initialText $recognized',
          );
        },
        listenOptions: SpeechListenOptions(
          cancelOnError: true,
          partialResults: true,
          listenMode: ListenMode.dictation,
          pauseFor: const Duration(seconds: 4),
          listenFor: const Duration(minutes: 2),
          autoPunctuation: true,
        ),
      );
      onListeningChanged(true);
    } catch (_) {
      onListeningChanged(false);
      onError(
        'Microphone access is unavailable. Check permission and try again.',
      );
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _speech.stop();
    } catch (_) {
      // The recognizer may already have stopped.
    }
  }

  @override
  Future<void> cancel() async {
    try {
      await _speech.cancel();
    } catch (_) {
      // Nothing to cancel.
    }
  }

  @override
  void dispose() {
    _listeningListener = null;
    _speech.cancel();
  }
}

class DeviceSpeechSynthesisService implements SpeechSynthesisService {
  final FlutterTts _tts = FlutterTts();
  bool _configured = false;

  Future<void> _configure() async {
    if (_configured) return;
    try {
      await _tts.setLanguage('en-US');
      await _tts.setSpeechRate(0.48);
      await _tts.setPitch(1.0);
      _configured = true;
    } catch (_) {
      // Speaking can still be attempted if configuration is unsupported.
    }
  }

  @override
  Future<void> speak(String text) async {
    if (text.trim().isEmpty) return;
    await _configure();
    try {
      await _tts.stop();
      await _tts.speak(text);
    } catch (_) {
      // TTS is an enhancement; the question is always visible as text.
    }
  }

  @override
  Future<void> stop() async {
    try {
      await _tts.stop();
    } catch (_) {
      // Nothing to stop.
    }
  }

  @override
  void dispose() {
    _tts.stop();
  }
}
