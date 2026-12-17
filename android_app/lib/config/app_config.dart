import 'dart:io' show Platform;

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Centralised runtime configuration for the Kamla Android client.
/// Never hardcodes Host IPs or API secrets across widgets.
class AppConfig {
  static const String _keyHostBaseUrl = 'kamla_host_base_url';
  static const String _keyApiToken = 'kamla_api_token';
  static const String _keyWakeWordEnabled = 'kamla_wake_word_enabled';
  static const String _keyPreferHostTts = 'kamla_prefer_host_tts';
  static const String _keyPreferHostStt = 'kamla_prefer_host_stt';

  static const String defaultHostBaseUrl = 'http://192.168.1.100:8765';

  final String hostBaseUrl;
  final String apiToken;
  final bool wakeWordEnabled;
  final bool preferHostTts;
  final bool preferHostStt;

  const AppConfig({
    required this.hostBaseUrl,
    required this.apiToken,
    required this.wakeWordEnabled,
    required this.preferHostTts,
    required this.preferHostStt,
  });

  Uri get healthUri => Uri.parse('${_normalizedBase()}/api/v1/health');
  Uri get sttUri => Uri.parse('${_normalizedBase()}/api/v1/stt');
  Uri get diagnosticsUri =>
      Uri.parse('${_normalizedBase()}/api/v1/diagnostics/latency');

  Uri get voiceWebSocketUri {
    final base = _normalizedBase();
    final wsBase = base.startsWith('https://')
        ? base.replaceFirst('https://', 'wss://')
        : base.replaceFirst('http://', 'ws://');
    return Uri.parse('$wsBase/ws/v1/voice');
  }

  String _normalizedBase() {
    final trimmed = hostBaseUrl.trim();
    if (trimmed.endsWith('/')) {
      return trimmed.substring(0, trimmed.length - 1);
    }
    return trimmed;
  }

  AppConfig copyWith({
    String? hostBaseUrl,
    String? apiToken,
    bool? wakeWordEnabled,
    bool? preferHostTts,
    bool? preferHostStt,
  }) {
    return AppConfig(
      hostBaseUrl: hostBaseUrl ?? this.hostBaseUrl,
      apiToken: apiToken ?? this.apiToken,
      wakeWordEnabled: wakeWordEnabled ?? this.wakeWordEnabled,
      preferHostTts: preferHostTts ?? this.preferHostTts,
      preferHostStt: preferHostStt ?? this.preferHostStt,
    );
  }

  static Future<AppConfig> load() async {
    final prefs = await SharedPreferences.getInstance();
    const secureStorage = FlutterSecureStorage();
    final token = await secureStorage.read(key: _keyApiToken) ?? '';

    return AppConfig(
      hostBaseUrl: prefs.getString(_keyHostBaseUrl) ?? defaultHostBaseUrl,
      apiToken: token,
      wakeWordEnabled: prefs.getBool(_keyWakeWordEnabled) ?? false,
      preferHostTts: prefs.getBool(_keyPreferHostTts) ?? true,
      preferHostStt:
          prefs.getBool(_keyPreferHostStt) ?? (!Platform.isAndroid),
    );
  }

  Future<void> save() async {
    final prefs = await SharedPreferences.getInstance();
    const secureStorage = FlutterSecureStorage();
    await prefs.setString(_keyHostBaseUrl, _normalizedBase());
    await prefs.setBool(_keyWakeWordEnabled, wakeWordEnabled);
    await prefs.setBool(_keyPreferHostTts, preferHostTts);
    await prefs.setBool(_keyPreferHostStt, preferHostStt);
    await secureStorage.write(key: _keyApiToken, value: apiToken.trim());
  }
}

