import 'dart:async';
import 'dart:collection';
import 'dart:convert';

import 'package:flutter_tts/flutter_tts.dart';

import 'audio_queue_player.dart';

/// Modular Text-to-Speech coordinator supporting:
/// 1. Host-streamed neural female audio chunks (Azure en-IN-NeerjaNeural).
/// 2. Consistent local Android female Indian English voice (flutter_tts en-IN) fallback.
class TtsService {
  final AudioQueuePlayer _audioPlayer = AudioQueuePlayer();
  final FlutterTts _localTts = FlutterTts();
  final Queue<String> _localTextQueue = Queue<String>();

  bool _localInitialized = false;
  bool _localSpeaking = false;
  bool _interrupted = false;

  void Function()? onSpeakingStarted;
  void Function()? onSpeakingFinished;

  TtsService() {
    _audioPlayer.onPlaybackStarted = () => onSpeakingStarted?.call();
    _audioPlayer.onQueueDrained = () {
      if (!_localSpeaking) {
        onSpeakingFinished?.call();
      }
    };
  }

  Future<void> initialize() async {
    if (_localInitialized) return;
    await _localTts.setLanguage('en-IN');
    await _localTts.setSpeechRate(0.50);
    await _localTts.setPitch(1.05);
    await _localTts.setVolume(1.0);

    // Select a consistent Indian English female voice when available on Android
    try {
      final voices = await _localTts.getVoices;
      if (voices is List) {
        Map<dynamic, dynamic>? chosen;
        for (final v in voices) {
          if (v is Map) {
            final locale = (v['locale'] ?? '').toString().toLowerCase();
            final name = (v['name'] ?? '').toString().toLowerCase();
            if (locale.contains('en-in') || locale.contains('en_in')) {
              // Prefer explicit female / network neural voices (e.g. en-in-x-ene-network)
              if (name.contains('ene') ||
                  name.contains('enc') ||
                  name.contains('female')) {
                chosen = v;
                break;
              }
              chosen ??= v;
            }
          }
        }
        if (chosen != null) {
          await _localTts.setVoice({
            'name': chosen['name'].toString(),
            'locale': chosen['locale'].toString(),
          });
        }
      }
    } catch (_) {
      // Keep default en-IN voice cleanly
    }

    _localTts.setCompletionHandler(() {
      _speakNextLocalChunk();
    });
    _localTts.setErrorHandler((_) {
      _localSpeaking = false;
      _localTextQueue.clear();
      onSpeakingFinished?.call();
    });

    _localInitialized = true;
  }

  /// Play an incremental base64 MP3 chunk streamed from the Debian Host (Azure Neural).
  Future<void> enqueueHostAudioBase64(String audioBase64) async {
    _interrupted = false;
    final bytes = base64Decode(audioBase64);
    await _audioPlayer.enqueue(bytes);
  }

  /// Speak an incremental text chunk locally when Host audio is unavailable.
  Future<void> enqueueLocalTextChunk(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return;
    await initialize();
    _interrupted = false;
    _localTextQueue.add(trimmed);
    if (!_localSpeaking) {
      await _speakNextLocalChunk();
    }
  }

  Future<void> _speakNextLocalChunk() async {
    if (_interrupted || _localTextQueue.isEmpty) {
      _localSpeaking = false;
      if (!_audioPlayer.isPlaying) {
        onSpeakingFinished?.call();
      }
      return;
    }

    final phrase = _localTextQueue.removeFirst();
    final wasIdle = !_localSpeaking;
    _localSpeaking = true;
    if (wasIdle) {
      onSpeakingStarted?.call();
    }
    await _localTts.speak(phrase);
  }

  /// Immediately stop any active Host audio or local TTS playback without leaving audio stuck.
  Future<void> stop() async {
    _interrupted = true;
    _localTextQueue.clear();
    _localSpeaking = false;
    await _audioPlayer.stopAndClear();
    try {
      await _localTts.stop();
    } catch (_) {
      // Safe stop
    }
  }

  void dispose() {
    _audioPlayer.dispose();
    _localTts.stop();
  }
}

