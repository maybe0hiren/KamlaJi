import 'dart:async';
import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';
import 'package:permission_handler/permission_handler.dart';
import 'package:uuid/uuid.dart';

import '../config/app_config.dart';
import '../models/voice_models.dart';
import 'host_client.dart';
import 'stt_service.dart';
import 'tts_service.dart';
import 'wake_word_service.dart';

/// Unified voice pipeline controller for both Wake-Word ("Kamlaji") and Push-to-Talk.
/// Owns all application state so Flutter widgets remain purely declarative.
class VoicePipelineController extends ChangeNotifier {
  final Uuid _uuid = const Uuid();
  final String _sessionId = const Uuid().v4();

  late AppConfig _config;
  late HostClient _hostClient;
  final SttService _stt = SttService();
  final TtsService _tts = TtsService();
  final WakeWordService _wakeWord = WakeWordService();

  StreamSubscription? _connSub;
  StreamSubscription? _eventSub;

  AssistantState _state = AssistantState.disconnected;
  HostConnectionStatus _connectionStatus = HostConnectionStatus.disconnected;
  bool _micPermissionGranted = false;
  bool _wakeWordActive = false;
  bool _wakeWordModelInstalled = false;
  String _livePartialTranscript = '';
  String _statusSubtitle = 'Connect to Debian Host in Settings';
  String? _activeRequestId;
  bool _receivedHostAudioForTurn = false;
  DateTime? _utteranceSubmittedAt;
  double? _lastClientTtfaMs;

  final List<TranscriptTurn> _turns = [];

  AssistantState get state => _state;
  HostConnectionStatus get connectionStatus => _connectionStatus;
  bool get micPermissionGranted => _micPermissionGranted;
  bool get wakeWordActive => _wakeWordActive;
  bool get wakeWordModelInstalled => _wakeWordModelInstalled;
  String get livePartialTranscript => _livePartialTranscript;
  String get statusSubtitle => _statusSubtitle;
  AppConfig get config => _config;
  List<TranscriptTurn> get turns => List.unmodifiable(_turns);
  TranscriptTurn? get latestTurn => _turns.isEmpty ? null : _turns.last;

  Future<void> initialize() async {
    _config = await AppConfig.load();
    _hostClient = HostClient(_config);

    _tts.onSpeakingStarted = () {
      if (_utteranceSubmittedAt != null && _lastClientTtfaMs == null) {
        _lastClientTtfaMs = DateTime.now()
            .difference(_utteranceSubmittedAt!)
            .inMilliseconds
            .toDouble();
      }
      _setState(AssistantState.speaking, subtitle: 'Kamla is speaking');
    };
    _tts.onSpeakingFinished = () {
      if (_state == AssistantState.speaking) {
        _setState(
          _connectionStatus == HostConnectionStatus.connected
              ? AssistantState.idle
              : AssistantState.disconnected,
          subtitle: _connectionStatus == HostConnectionStatus.connected
              ? 'Ready — tap mic or say "Kamlaji"'
              : 'Disconnected from Host',
        );
      }
    };

    await _tts.initialize();
    await refreshPermissions();
    _wakeWordModelInstalled = await _wakeWord.checkCustomModelAsset();

    _connSub = _hostClient.connectionStream.listen((conn) {
      _connectionStatus = conn;
      if (conn == HostConnectionStatus.connected) {
        if (_state == AssistantState.disconnected) {
          _setState(AssistantState.idle,
              subtitle: 'Ready — tap mic or say "Kamlaji"');
        }
      } else if (conn == HostConnectionStatus.connecting) {
        _setState(AssistantState.disconnected,
            subtitle: 'Connecting to Debian Host...');
      } else {
        _setState(AssistantState.disconnected,
            subtitle: 'Host unreachable — retrying...');
      }
      notifyListeners();
    });

    _eventSub = _hostClient.events.listen(_handleHostEvent);
    await _hostClient.connect();

    if (_config.wakeWordEnabled && _micPermissionGranted) {
      await setWakeWordEnabled(true);
    }
  }

  Future<void> refreshPermissions() async {
    if (!Platform.isAndroid) {
      _micPermissionGranted = true;
      notifyListeners();
      return;
    }
    final mic = await Permission.microphone.status;
    _micPermissionGranted = mic.isGranted;
    notifyListeners();
  }

  Future<bool> requestMicrophonePermission() async {
    if (!Platform.isAndroid) {
      _micPermissionGranted = true;
      notifyListeners();
      return true;
    }
    final result = await Permission.microphone.request();
    _micPermissionGranted = result.isGranted;
    if (result.isGranted) {
      // Request notification permission for Android 13+ foreground wake-word service
      await Permission.notification.request();
    }
    notifyListeners();
    return _micPermissionGranted;
  }

  Future<void> updateConfig(AppConfig next) async {
    _config = next;
    await next.save();
    _hostClient.updateConfig(next);
    await setWakeWordEnabled(next.wakeWordEnabled);
    notifyListeners();
  }

  Future<void> setWakeWordEnabled(bool enabled) async {
    if (enabled) {
      if (!_micPermissionGranted) {
        final granted = await requestMicrophonePermission();
        if (!granted) return;
      }
      _wakeWordActive = await _wakeWord.start(
        onWakeWordDetected: () {
          // Wake word activates the exact same voice pipeline as Push-to-Talk
          startListening();
        },
      );
    } else {
      await _wakeWord.stop();
      _wakeWordActive = false;
    }
    notifyListeners();
  }

  /// Start capturing speech (shared by both Push-to-Talk and Wake-Word activation).
  Future<void> startListening() async {
    if (_connectionStatus != HostConnectionStatus.connected) {
      _setState(AssistantState.error,
          subtitle: 'Cannot listen — Debian Host is disconnected.');
      return;
    }
    if (!_micPermissionGranted) {
      final granted = await requestMicrophonePermission();
      if (!granted) {
        _setState(AssistantState.error,
            subtitle: 'Microphone permission is required.');
        return;
      }
    }

    // Cleanly interrupt any ongoing playback or in-flight request
    await stopActiveInteraction();
    _livePartialTranscript = '';
    _setState(AssistantState.listening, subtitle: 'Listening...');

    if (_config.preferHostStt) {
      try {
        await _stt.startHostRecording();
      } catch (e) {
        _setState(AssistantState.error, subtitle: e.toString());
      }
      return;
    }

    await _stt.startDeviceStreaming(
      onPartial: (partial) {
        _livePartialTranscript = partial;
        notifyListeners();
      },
      onFinal: (outcome) {
        _submitTranscript(outcome.text, sttMs: outcome.durationMs);
      },
      onError: (err) {
        _setState(AssistantState.error, subtitle: err);
      },
    );
  }

  /// Complete Push-to-Talk capture and submit to the Debian Host.
  Future<void> stopListeningAndSubmit() async {
    if (_state != AssistantState.listening) return;

    if (_config.preferHostStt) {
      _setState(AssistantState.processing, subtitle: 'Transcribing...');
      try {
        final outcome = await _stt.stopHostRecordingAndTranscribe(_hostClient);
        _submitTranscript(outcome.text, sttMs: outcome.durationMs);
      } catch (e) {
        _setState(AssistantState.error,
            subtitle: 'Transcription failed: $e');
      }
      return;
    }

    await _stt.stopDeviceStreaming();
    if (_livePartialTranscript.trim().isNotEmpty &&
        _state == AssistantState.listening) {
      _submitTranscript(_livePartialTranscript.trim());
    } else if (_state == AssistantState.listening) {
      _setState(AssistantState.idle, subtitle: 'No speech detected.');
    }
  }

  void _submitTranscript(String text, {double? sttMs}) {
    final cleaned = text.trim();
    if (cleaned.isEmpty) {
      _setState(AssistantState.idle, subtitle: 'Did not catch that.');
      return;
    }

    final reqId = _uuid.v4();
    _activeRequestId = reqId;
    _receivedHostAudioForTurn = false;
    _utteranceSubmittedAt = DateTime.now();
    _lastClientTtfaMs = null;
    _livePartialTranscript = '';

    _turns.add(TranscriptTurn(requestId: reqId, userSaid: cleaned));
    if (_turns.length > 20) {
      _turns.removeAt(0);
    }

    final sent = _hostClient.sendQuery(
      requestId: reqId,
      sessionId: _sessionId,
      text: cleaned,
      wantAudio: _config.preferHostTts,
      sttMs: sttMs,
    );

    if (!sent) {
      _updateTurn(reqId,
          (t) => t.copyWith(errorMessage: 'Failed to send request to Host.'));
      _setState(AssistantState.disconnected,
          subtitle: 'Lost connection to Host.');
      return;
    }

    _setState(AssistantState.processing, subtitle: 'Thinking...');
  }

  void _handleHostEvent(Map<String, dynamic> evt) {
    final type = (evt['type'] ?? '').toString();
    final reqId = evt['request_id']?.toString();

    if (reqId != null && _activeRequestId != null && reqId != _activeRequestId) {
      return; // Ignore stale frames from a cancelled earlier request
    }

    switch (type) {
      case 'status':
        if (evt['state'] == 'processing') {
          _setState(AssistantState.processing, subtitle: 'Thinking...');
        }
        break;

      case 'understood':
        final understood = (evt['understood_as'] ?? '').toString();
        final searchingQuery = evt['searching_query']?.toString();
        if (reqId != null) {
          _updateTurn(reqId, (t) => t.copyWith(understoodAs: understood));
        }
        if (searchingQuery != null && searchingQuery.isNotEmpty) {
          _setState(AssistantState.processing,
              subtitle: 'Searching Google...');
        }
        break;

      case 'sources':
        final rawSources = evt['sources'];
        if (reqId != null && rawSources is List) {
          final parsed = rawSources
              .whereType<Map<String, dynamic>>()
              .map(SourceLink.fromJson)
              .toList();
          _updateTurn(reqId, (t) => t.copyWith(sources: parsed));
        }
        break;

      case 'text_chunk':
        final chunk = (evt['text'] ?? '').toString();
        if (reqId != null && chunk.isNotEmpty) {
          _updateTurn(reqId, (t) {
            final sep = t.assistantResponse.isEmpty ? '' : ' ';
            return t.copyWith(
              assistantResponse: '${t.assistantResponse}$sep$chunk',
            );
          });
          // If Host TTS is disabled or unavailable, speak chunks incrementally on Android
          if (!_config.preferHostTts) {
            _tts.enqueueLocalTextChunk(chunk);
          }
        }
        break;

      case 'audio_chunk':
        final b64 = (evt['audio_b64'] ?? '').toString();
        if (b64.isNotEmpty) {
          _receivedHostAudioForTurn = true;
          _tts.enqueueHostAudioBase64(b64);
        }
        break;

      case 'done':
        final fullText = (evt['response_text'] ?? '').toString();
        final rawLatency = evt['latency'];
        if (reqId != null) {
          final metrics = rawLatency is Map<String, dynamic>
              ? LatencyMetrics.fromHostJson(
                  rawLatency,
                  clientTtfaMs: _lastClientTtfaMs,
                )
              : null;
          _updateTurn(
            reqId,
            (t) => t.copyWith(
              assistantResponse:
                  fullText.isNotEmpty ? fullText : t.assistantResponse,
              latency: metrics,
            ),
          );
          // Fallback to local female voice if Host TTS wasn't configured on the server
          if (_config.preferHostTts &&
              !_receivedHostAudioForTurn &&
              fullText.isNotEmpty) {
            _tts.enqueueLocalTextChunk(fullText);
          }
        }
        if (_state == AssistantState.processing) {
          _setState(AssistantState.idle,
              subtitle: 'Ready — tap mic or say "Kamlaji"');
        }
        break;

      case 'error':
        final msg = (evt['message'] ?? 'Unknown Host error').toString();
        if (reqId != null) {
          _updateTurn(reqId, (t) => t.copyWith(errorMessage: msg));
        }
        _setState(AssistantState.error, subtitle: msg);
        break;

      case 'cancelled':
        _setState(AssistantState.idle, subtitle: 'Stopped.');
        break;
    }
  }

  /// Interrupt speaking or cancel an in-flight turn cleanly.
  Future<void> stopActiveInteraction() async {
    await _stt.cancel();
    await _tts.stop();
    if (_activeRequestId != null) {
      _hostClient.sendCancel(requestId: _activeRequestId);
    }
    _activeRequestId = null;
    if (_connectionStatus == HostConnectionStatus.connected) {
      _setState(AssistantState.idle,
          subtitle: 'Ready — tap mic or say "Kamlaji"');
    }
  }

  void clearConversation() {
    _turns.clear();
    _hostClient.resetContext(_sessionId);
    notifyListeners();
  }

  void _updateTurn(
    String requestId,
    TranscriptTurn Function(TranscriptTurn) transform,
  ) {
    final idx = _turns.indexWhere((t) => t.requestId == requestId);
    if (idx != -1) {
      _turns[idx] = transform(_turns[idx]);
      notifyListeners();
    }
  }

  void _setState(AssistantState next, {String? subtitle}) {
    _state = next;
    if (subtitle != null) {
      _statusSubtitle = subtitle;
    }
    notifyListeners();
  }

  @override
  void dispose() {
    _connSub?.cancel();
    _eventSub?.cancel();
    _stt.dispose();
    _tts.dispose();
    _wakeWord.dispose();
    _hostClient.dispose();
    super.dispose();
  }
}

