import 'dart:async';
import 'dart:io' show Platform;

import 'package:flutter/services.dart';

/// Bridges Flutter to the native Kotlin WakeWordForegroundService ("Kamlaji") on Android.
/// Gracefully no-ops on Linux desktop where Push-to-Talk is used.
class WakeWordService {
  static const _methodChannel =
      MethodChannel('com.kamla.assistant/wakeword_methods');
  static const _eventChannel =
      EventChannel('com.kamla.assistant/wakeword_events');

  StreamSubscription? _eventSub;
  bool _running = false;
  bool _hasCustomModel = false;

  bool get isSupported => Platform.isAndroid;
  bool get isRunning => _running;
  bool get hasCustomModel => _hasCustomModel;

  Future<bool> checkCustomModelAsset() async {
    if (!isSupported) {
      _hasCustomModel = false;
      return false;
    }
    try {
      final result =
          await _methodChannel.invokeMethod<bool>('hasCustomModelAsset');
      _hasCustomModel = result ?? false;
      return _hasCustomModel;
    } catch (_) {
      _hasCustomModel = false;
      return false;
    }
  }

  Future<bool> start({
    required void Function() onWakeWordDetected,
  }) async {
    if (!isSupported) {
      _running = false;
      return false;
    }
    await checkCustomModelAsset();
    try {
      final ok = await _methodChannel.invokeMethod<bool>(
        'startWakeWordService',
        {'engine': _hasCustomModel ? 'custom_model' : 'foreground_guard'},
      );
      _running = ok ?? false;
      _eventSub?.cancel();
      _eventSub = _eventChannel.receiveBroadcastStream().listen((event) {
        if (event is Map && event['event'] == 'detected') {
          onWakeWordDetected();
        }
      });
      return _running;
    } catch (_) {
      _running = false;
      return false;
    }
  }

  Future<void> stop() async {
    _eventSub?.cancel();
    _eventSub = null;
    try {
      await _methodChannel.invokeMethod('stopWakeWordService');
    } catch (_) {
      // Service may already be stopped
    }
    _running = false;
  }

  void dispose() {
    _eventSub?.cancel();
  }
}

