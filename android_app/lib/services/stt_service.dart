import 'dart:async';
import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';
import 'package:speech_to_text/speech_to_text.dart';

import 'host_client.dart';

class SttOutcome {
  final String text;
  final double durationMs;
  final String provider;

  const SttOutcome({
    required this.text,
    required this.durationMs,
    required this.provider,
  });
}

/// Modular Speech-to-Text service.
/// Supports:
/// 1. Android streaming recognizer (en_IN) with partial transcript callbacks.
/// 2. Host-coordinated Deepgram Nova-2 (en-IN) via AudioRecorder -> /api/v1/stt.
class SttService {
  final SpeechToText _speech = SpeechToText();
  final AudioRecorder _recorder = AudioRecorder();
  bool _speechInitialized = false;
  bool _isListening = false;
  String? _activeRecordingPath;
  DateTime? _recordingStartedAt;

  bool get isListening => _isListening;

  Future<bool> initialize() async {
    if (_speechInitialized) return true;
    _speechInitialized = await _speech.initialize(
      onError: (_) => _isListening = false,
      onStatus: (status) {
        if (status == 'done' || status == 'notListening') {
          _isListening = false;
        }
      },
    );
    return _speechInitialized;
  }

  /// Start streaming Android STT (en_IN). Emits partial text live and finalizes cleanly.
  Future<void> startDeviceStreaming({
    required void Function(String partial) onPartial,
    required void Function(SttOutcome outcome) onFinal,
    required void Function(String error) onError,
  }) async {
    final ready = await initialize();
    if (!ready) {
      onError('Speech recognition is unavailable on this device.');
      return;
    }

    _isListening = true;
    final stopwatch = Stopwatch()..start();
    var submitted = false;

    await _speech.listen(
      localeId: 'en_IN',
      listenOptions: SpeechListenOptions(
        partialResults: true,
        cancelOnError: true,
        listenMode: ListenMode.dictation,
      ),
      pauseFor: const Duration(milliseconds: 1600),
      listenFor: const Duration(seconds: 30),
      onResult: (result) {
        final text = result.recognizedWords.trim();
        if (text.isNotEmpty) {
          onPartial(text);
        }
        if (result.finalResult && !submitted) {
          submitted = true;
          _isListening = false;
          stopwatch.stop();
          onFinal(
            SttOutcome(
              text: text,
              durationMs: stopwatch.elapsedMilliseconds.toDouble(),
              provider: 'android-en_IN',
            ),
          );
        }
      },
    );
  }

  /// Stop active Android streaming STT.
  Future<void> stopDeviceStreaming() async {
    if (_isListening) {
      await _speech.stop();
      _isListening = false;
    }
  }

  /// Record 16 kHz mono WAV for Host-side Deepgram Nova-2 (en-IN) transcription.
  Future<void> startHostRecording() async {
    if (!await _recorder.hasPermission()) {
      throw Exception('Microphone permission not granted.');
    }
    final dir = await getTemporaryDirectory();
    _activeRecordingPath =
        '${dir.path}/kamla_utt_${DateTime.now().millisecondsSinceEpoch}.wav';
    _recordingStartedAt = DateTime.now();
    _isListening = true;
    await _recorder.start(
      const RecordConfig(
        encoder: AudioEncoder.wav,
        sampleRate: 16000,
        numChannels: 1,
      ),
      path: _activeRecordingPath!,
    );
  }

  /// Stop WAV recording and submit to Host /api/v1/stt.
  Future<SttOutcome> stopHostRecordingAndTranscribe(HostClient hostClient) async {
    final path = await _recorder.stop();
    _isListening = false;
    final filePath = path ?? _activeRecordingPath;
    if (filePath == null) {
      throw Exception('No audio recording found.');
    }
    final file = File(filePath);
    try {
      final bytes = await file.readAsBytes();
      final result = await hostClient.transcribeOnHost(bytes);
      return SttOutcome(
        text: result.text,
        durationMs: result.sttMs,
        provider: 'host-deepgram-en-IN',
      );
    } finally {
      if (await file.exists()) {
        await file.delete();
      }
      _activeRecordingPath = null;
      _recordingStartedAt = null;
    }
  }

  Future<void> cancel() async {
    _isListening = false;
    await _speech.cancel();
    if (await _recorder.isRecording()) {
      await _recorder.stop();
    }
  }

  void dispose() {
    _speech.cancel();
    _recorder.dispose();
  }
}

