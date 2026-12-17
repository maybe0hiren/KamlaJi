import 'package:flutter/material.dart';

import '../../models/voice_models.dart';
import '../../services/voice_pipeline.dart';
import '../theme/kamla_theme.dart';
import '../widgets/status_bar.dart';
import '../widgets/transcript_panel.dart';
import '../widgets/voice_orb.dart';
import 'settings_screen.dart';

/// Main voice-first dashboard for Kamla (Phase 1).
class DashboardScreen extends StatelessWidget {
  final VoicePipelineController controller;

  const DashboardScreen({super.key, required this.controller});

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        final isListening = controller.state == AssistantState.listening;
        final isBusy = controller.state == AssistantState.processing ||
            controller.state == AssistantState.speaking;

        return Scaffold(
          appBar: AppBar(
            title: const Text(
              'Kamla',
              style: TextStyle(fontWeight: FontWeight.w600, letterSpacing: 0.5),
            ),
            actions: [
              if (controller.turns.isNotEmpty)
                IconButton(
                  tooltip: 'Reset conversation context',
                  icon: const Icon(Icons.refresh_rounded),
                  onPressed: controller.clearConversation,
                ),
              IconButton(
                tooltip: 'Host & Voice Settings',
                icon: const Icon(Icons.tune_rounded),
                onPressed: () {
                  Navigator.of(context).push(
                    MaterialPageRoute(
                      builder: (_) => SettingsScreen(controller: controller),
                    ),
                  );
                },
              ),
            ],
          ),
          body: SafeArea(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
              child: Column(
                children: [
                  KamlaStatusBar(
                    connectionStatus: controller.connectionStatus,
                    wakeWordActive: controller.wakeWordActive,
                    micGranted: controller.micPermissionGranted,
                    onRequestMic: controller.requestMicrophonePermission,
                  ),
                  const Spacer(),
                  VoiceOrb(
                    state: controller.state,
                    onTap: () {
                      if (isBusy) {
                        controller.stopActiveInteraction();
                      } else if (isListening) {
                        controller.stopListeningAndSubmit();
                      } else {
                        controller.startListening();
                      }
                    },
                  ),
                  const SizedBox(height: 16),
                  Text(
                    controller.statusSubtitle,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 15,
                      color: Colors.white70,
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 20),
                  ConstrainedBox(
                    constraints: const BoxConstraints(maxHeight: 230),
                    child: SingleChildScrollView(
                      child: TranscriptPanel(
                        turn: controller.latestTurn,
                        livePartial: controller.livePartialTranscript,
                      ),
                    ),
                  ),
                  const Spacer(),
                  _PushToTalkControl(
                    isListening: isListening,
                    isBusy: isBusy,
                    onPressStart: controller.startListening,
                    onPressEnd: controller.stopListeningAndSubmit,
                    onStop: controller.stopActiveInteraction,
                  ),
                  const SizedBox(height: 12),
                ],
              ),
            ),
          ),
        );
      },
    );
  }
}

class _PushToTalkControl extends StatelessWidget {
  final bool isListening;
  final bool isBusy;
  final VoidCallback onPressStart;
  final VoidCallback onPressEnd;
  final VoidCallback onStop;

  const _PushToTalkControl({
    required this.isListening,
    required this.isBusy,
    required this.onPressStart,
    required this.onPressEnd,
    required this.onStop,
  });

  @override
  Widget build(BuildContext context) {
    if (isBusy) {
      return FilledButton.tonalIcon(
        onPressed: onStop,
        icon: const Icon(Icons.stop_rounded),
        label: const Text('Stop Speaking'),
        style: FilledButton.styleFrom(
          padding: const EdgeInsets.symmetric(horizontal: 28, vertical: 16),
        ),
      );
    }

    return GestureDetector(
      onLongPressStart: (_) => onPressStart(),
      onLongPressEnd: (_) => onPressEnd(),
      child: FilledButton.icon(
        onPressed: isListening ? onPressEnd : onPressStart,
        icon: Icon(isListening ? Icons.send_rounded : Icons.mic_rounded),
        label: Text(
          isListening ? 'Tap to Send' : 'Hold or Tap to Talk',
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
        style: FilledButton.styleFrom(
          backgroundColor: isListening
              ? KamlaTheme.accentListening
              : KamlaTheme.accentPrimary,
          foregroundColor: Colors.black,
          padding: const EdgeInsets.symmetric(horizontal: 32, vertical: 16),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(32),
          ),
        ),
      ),
    );
  }
}

