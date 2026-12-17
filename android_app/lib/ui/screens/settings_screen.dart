import 'package:flutter/material.dart';

import '../../services/voice_pipeline.dart';

/// Central configuration screen for Debian Host endpoint, auth token, and voice options.
class SettingsScreen extends StatefulWidget {
  final VoicePipelineController controller;

  const SettingsScreen({super.key, required this.controller});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late final TextEditingController _hostController;
  late final TextEditingController _tokenController;
  late bool _wakeWordEnabled;
  late bool _preferHostTts;
  late bool _preferHostStt;

  @override
  void initState() {
    super.initState();
    final cfg = widget.controller.config;
    _hostController = TextEditingController(text: cfg.hostBaseUrl);
    _tokenController = TextEditingController(text: cfg.apiToken);
    _wakeWordEnabled = cfg.wakeWordEnabled;
    _preferHostTts = cfg.preferHostTts;
    _preferHostStt = cfg.preferHostStt;
  }

  @override
  void dispose() {
    _hostController.dispose();
    _tokenController.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final updated = widget.controller.config.copyWith(
      hostBaseUrl: _hostController.text.trim(),
      apiToken: _tokenController.text.trim(),
      wakeWordEnabled: _wakeWordEnabled,
      preferHostTts: _preferHostTts,
      preferHostStt: _preferHostStt,
    );
    await widget.controller.updateConfig(updated);
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Settings saved. Reconnecting to Host...')),
      );
      Navigator.of(context).pop();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Host & Voice Settings')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          TextField(
            controller: _hostController,
            decoration: const InputDecoration(
              labelText: 'Debian Host URL',
              hintText: 'http://192.168.1.100:8765',
              border: OutlineInputBorder(),
            ),
            keyboardType: TextInputType.url,
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _tokenController,
            obscureText: true,
            decoration: const InputDecoration(
              labelText: 'Host API Token (KAMLA_API_TOKEN)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 20),
          SwitchListTile(
            title: const Text('Wake Word ("Kamlaji") Foreground Service'),
            subtitle: Text(
              widget.controller.wakeWordModelInstalled
                  ? 'Custom wake-word model detected in assets/wakeword/.'
                  : 'Starts Android foreground microphone service. Add kamlaji.ppn/.onnx for offline trigger.',
            ),
            value: _wakeWordEnabled,
            onChanged: (v) => setState(() => _wakeWordEnabled = v),
          ),
          SwitchListTile(
            title: const Text('Prefer Host Neural Female TTS (Azure en-IN)'),
            subtitle: const Text(
              'Streams natural Indian English female audio from Host; falls back to Android female voice if unconfigured.',
            ),
            value: _preferHostTts,
            onChanged: (v) => setState(() => _preferHostTts = v),
          ),
          SwitchListTile(
            title: const Text('Use Host Deepgram STT (en-IN)'),
            subtitle: const Text(
              'Sends recorded audio to Debian Host for Deepgram transcription (off = Android streaming en_IN STT).',
            ),
            value: _preferHostStt,
            onChanged: (v) => setState(() => _preferHostStt = v),
          ),
          const SizedBox(height: 24),
          FilledButton(
            onPressed: _save,
            child: const Padding(
              padding: EdgeInsets.symmetric(vertical: 14),
              child: Text('Save & Connect'),
            ),
          ),
        ],
      ),
    );
  }
}

