import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:web_socket_channel/io.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

import '../config/app_config.dart';
import '../models/voice_models.dart';

/// Persistent WebSocket + REST client for communicating with the Debian Host.
/// Reuses a single WebSocket connection, monitors heartbeats, and auto-reconnects.
class HostClient {
  AppConfig _config;
  WebSocketChannel? _channel;
  StreamSubscription? _wsSub;
  Timer? _pingTimer;
  Timer? _reconnectTimer;
  bool _disposed = false;
  int _reconnectAttempt = 0;

  final _connectionController =
      StreamController<HostConnectionStatus>.broadcast();
  final _eventController = StreamController<Map<String, dynamic>>.broadcast();
  HostConnectionStatus _status = HostConnectionStatus.disconnected;

  HostClient(this._config);

  Stream<HostConnectionStatus> get connectionStream =>
      _connectionController.stream;
  Stream<Map<String, dynamic>> get events => _eventController.stream;
  HostConnectionStatus get status => _status;

  void updateConfig(AppConfig config) {
    _config = config;
    disconnect();
    connect();
  }

  void _setStatus(HostConnectionStatus next) {
    if (_status != next) {
      _status = next;
      if (!_connectionController.isClosed) {
        _connectionController.add(next);
      }
    }
  }

  Future<void> connect() async {
    if (_disposed) return;
    if (_config.apiToken.trim().isEmpty) {
      _setStatus(HostConnectionStatus.disconnected);
      return;
    }

    _reconnectTimer?.cancel();
    _setStatus(HostConnectionStatus.connecting);

    try {
      final uri = _config.voiceWebSocketUri;
      _channel = IOWebSocketChannel.connect(
        uri,
        headers: {'Authorization': 'Bearer ${_config.apiToken.trim()}'},
        connectTimeout: const Duration(seconds: 6),
      );
      await _channel!.ready;

      _reconnectAttempt = 0;
      _setStatus(HostConnectionStatus.connected);
      _startHeartbeat();

      _wsSub = _channel!.stream.listen(
        (raw) {
          if (raw is String) {
            try {
              final decoded = jsonDecode(raw);
              if (decoded is Map<String, dynamic> &&
                  !_eventController.isClosed) {
                _eventController.add(decoded);
              }
            } catch (_) {
              // Ignore malformed frames cleanly
            }
          }
        },
        onError: (_) => _handleDisconnect(),
        onDone: _handleDisconnect,
        cancelOnError: true,
      );
    } catch (_) {
      _handleDisconnect();
    }
  }

  void _startHeartbeat() {
    _pingTimer?.cancel();
    _pingTimer = Timer.periodic(const Duration(seconds: 25), (_) {
      if (_status == HostConnectionStatus.connected) {
        sendFrame({'type': 'ping'});
      }
    });
  }

  void _handleDisconnect() {
    _pingTimer?.cancel();
    _wsSub?.cancel();
    _wsSub = null;
    _channel = null;
    _setStatus(HostConnectionStatus.disconnected);

    if (!_disposed && _config.apiToken.trim().isNotEmpty) {
      final backoffSeconds = (_reconnectAttempt < 4)
          ? (1 << _reconnectAttempt) * 2
          : 15;
      _reconnectAttempt++;
      _reconnectTimer?.cancel();
      _reconnectTimer = Timer(Duration(seconds: backoffSeconds), connect);
    }
  }

  bool sendFrame(Map<String, dynamic> frame) {
    if (_channel == null || _status != HostConnectionStatus.connected) {
      return false;
    }
    try {
      _channel!.sink.add(jsonEncode(frame));
      return true;
    } catch (_) {
      _handleDisconnect();
      return false;
    }
  }

  bool sendQuery({
    required String requestId,
    required String sessionId,
    required String text,
    required bool wantAudio,
    double? sttMs,
  }) {
    return sendFrame({
      'type': 'query',
      'request_id': requestId,
      'session_id': sessionId,
      'text': text,
      'want_audio': wantAudio,
      if (sttMs != null) 'stt_ms': sttMs,
    });
  }

  void sendCancel({String? requestId}) {
    sendFrame({
      'type': 'cancel',
      if (requestId != null) 'request_id': requestId,
    });
  }

  void resetContext(String sessionId) {
    sendFrame({'type': 'reset_context', 'session_id': sessionId});
  }

  /// Upload recorded audio to Host /api/v1/stt (Deepgram en-IN) so API keys stay on Debian.
  Future<({String text, double sttMs})> transcribeOnHost(
    Uint8List wavBytes,
  ) async {
    final req = http.MultipartRequest('POST', _config.sttUri)
      ..headers['Authorization'] = 'Bearer ${_config.apiToken.trim()}'
      ..files.add(
        http.MultipartFile.fromBytes(
          'file',
          wavBytes,
          filename: 'utterance.wav',
        ),
      );
    final streamed = await req.send().timeout(const Duration(seconds: 15));
    final body = await streamed.stream.bytesToString();
    if (streamed.statusCode != 200) {
      throw Exception('Host STT returned HTTP ${streamed.statusCode}');
    }
    final parsed = jsonDecode(body) as Map<String, dynamic>;
    return (
      text: (parsed['text'] ?? '').toString().trim(),
      sttMs: (parsed['stt_ms'] is num)
          ? (parsed['stt_ms'] as num).toDouble()
          : 0.0,
    );
  }

  Future<Map<String, dynamic>?> fetchHealth() async {
    try {
      final resp = await http
          .get(
            _config.healthUri,
            headers: {'Authorization': 'Bearer ${_config.apiToken.trim()}'},
          )
          .timeout(const Duration(seconds: 5));
      if (resp.statusCode == 200) {
        return jsonDecode(resp.body) as Map<String, dynamic>;
      }
    } catch (_) {
      // Unreachable
    }
    return null;
  }

  void disconnect() {
    _reconnectTimer?.cancel();
    _pingTimer?.cancel();
    _wsSub?.cancel();
    _channel?.sink.close();
    _channel = null;
    _setStatus(HostConnectionStatus.disconnected);
  }

  void dispose() {
    _disposed = true;
    disconnect();
    _connectionController.close();
    _eventController.close();
  }
}

